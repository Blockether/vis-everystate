"""Check TLA+ designs with the everystate model checker: verdicts, stories, diagrams and lanes."""

from __future__ import annotations

import json
import os
import shutil
from dataclasses import dataclass, field
from functools import cache
from pathlib import Path
from typing import Any

import everystate as es

__all__ = [
    "Conformance",
    "Diagram",
    "Lane",
    "Lanes",
    "Translation",
    "Verdict",
    "check",
    "conform",
    "diagram",
    "example",
    "lanes",
    "pcal",
]

LANES_DIR = Path(__file__).parent / "lanes"
MAX_VALUE = 160
MAX_STORY = 60

_FAILURE = {
    "invariant": "invariant {p} is violated",
    "invariant-init": "invariant {p} is violated in an initial state",
    "deadlock": "the model deadlocks: no step is enabled",
    "action-property": "action property {p} is violated",
    "implied-init": "the initial states break {p}",
    "liveness": "liveness property {p} is violated",
    "assumption": "assumption {p} is false",
}


def _value(value: Any) -> str:
    text = es.fmt(value)
    return text if len(text) <= MAX_VALUE else text[: MAX_VALUE - 1] + "…"


def _data(value: Any) -> Any:
    """A TLA+ value as plain data: sets and sequences become lists, records become objects."""
    if isinstance(value, (bool, int, str)) or value is None:
        return value
    if isinstance(value, es.ModelValue):
        return value.name
    if isinstance(value, tuple):
        return [_data(v) for v in value]
    if isinstance(value, frozenset):
        return [_data(v) for v in sorted(value, key=es.fmt)]
    if isinstance(value, (es.Record, es.Function)):
        if all(isinstance(k, str) for k in value):
            return {k: _data(v) for k, v in value.items()}
        return [
            [_data(k), _data(v)] for k, v in sorted(value.items(), key=lambda kv: es.fmt(kv[0]))
        ]
    return es.fmt(value)


def _closing_action(result: es.CheckResult) -> str | None:
    """The action that closes a liveness loop, when the recorded graph names exactly one."""
    g = result.graph
    src, dst = result.trace[-1].state_id, result.trace[result.loop_to].state_id
    if g is None or src is None or dst is None:
        return None
    found = {a for s, d, a in zip(g.src, g.dst, g.act) if (s, d) == (src, dst)}
    return g.actions[found.pop()].label if len(found) == 1 else None


def _story(result: es.CheckResult) -> tuple[str, ...]:
    """One numbered line per step: the action and only the variables it changed."""
    lines: list[str] = []
    before: dict[str, Any] | None = None
    trace = result.trace
    shown = trace if len(trace) <= MAX_STORY else trace[:10] + trace[-(MAX_STORY - 10) :]
    for n, step in enumerate(trace, 1):
        if step not in shown:
            if lines and not lines[-1].startswith("   …"):
                lines.append(f"   … {len(trace) - len(shown)} steps not shown …")
            before = dict(step.state)
            continue
        state = dict(step.state)
        if before is None:
            values = ", ".join(f"{k} = {_value(v)}" for k, v in state.items())
            lines.append(f"{n}. Start: {values}")
        else:
            changed = [k for k, v in state.items() if before.get(k) != v]
            action = step.action.label if step.action else "Step"
            if changed:
                diff = ", ".join(f"{k} {_value(before[k])} → {_value(state[k])}" for k in changed)
            else:
                diff = "no variable changes"
            lines.append(f"{n}. {action}: {diff}")
        before = state
    if result.loop_to is not None and trace:
        closing = _closing_action(result)
        lead = f"↺ {closing}: back" if closing else "↺ Back"
        lines.append(f"{lead} to step {result.loop_to + 1}: this cycle can repeat forever.")
    elif result.stutters and trace:
        lines.append("↺ Then no step happens again: the run stops here forever.")
    return tuple(lines)


@dataclass(frozen=True)
class Verdict:
    """The result of one check, in words and as data."""

    passed: bool
    status: str
    headline: str
    property: str | None
    message: str | None
    distinct: int
    generated: int
    depth: int
    exhaustive: bool
    vacuous: bool
    duration_ms: float
    story: tuple[str, ...] = ()
    trace: tuple[dict, ...] = ()
    loop_to: int | None = None
    mermaid: str | None = None
    location: str | None = None
    output: tuple[str, ...] = ()

    def __str__(self) -> str:
        parts = [self.headline]
        if self.location:
            parts.append(f"at {self.location}")
        if self.message and not self.passed and self.status not in _FAILURE:
            parts.append(self.message)
        if self.story:
            parts += ["", *self.story]
        if self.output:
            parts += ["", "Print output:", *self.output[-20:]]
        if self.mermaid:
            parts += ["", "Diagram: the `mermaid` field holds it as Mermaid text."]
        return "\n".join(parts)


def _headline(r: es.CheckResult) -> str:
    counts = f"{r.distinct:,} distinct states, {r.generated:,} generated, depth {r.depth}"
    if r.is_passed:
        return f"PASSED: every reachable state checked ({counts}) in {r.duration_ms:.0f} ms."
    if r.status in _FAILURE:
        what = _FAILURE[r.status].format(p=r.property or "?")
        steps = len(r.trace) - 1
        tail = f" after {steps} step{'s' if steps != 1 else ''}" if steps > 0 else ""
        return f"FAILED: {what}{tail} ({counts})."
    if r.status == "ok" and r.vacuous:
        return "NOT CHECKED: the model has no initial state, so it shows nothing."
    if r.status == "ok" or r.status == "incomplete":
        return f"INCOMPLETE: the search stopped before it covered every state ({counts})."
    return f"ERROR ({r.status}): {(r.message or 'the check did not run').splitlines()[0]}"


def _verdict(r: es.CheckResult, *, with_diagram: bool) -> Verdict:
    loc = r.location
    location = f"{loc.module}:{loc.line}:{loc.column}" if loc else None
    has_picture = bool(r.trace)
    return Verdict(
        passed=r.is_passed,
        status=r.status,
        headline=_headline(r),
        property=r.property,
        message=r.message,
        distinct=r.distinct,
        generated=r.generated,
        depth=r.depth,
        exhaustive=r.exhaustive,
        vacuous=r.vacuous,
        duration_ms=round(r.duration_ms, 3),
        story=_story(r),
        trace=tuple(
            {
                "action": s.action.label if s.action else None,
                "state": {k: _data(v) for k, v in s.state.items()},
            }
            for s in r.trace
        ),
        loop_to=r.loop_to,
        mermaid=r.mermaid() if with_diagram and has_picture else None,
        location=location,
        output=tuple(r.output),
    )


def check(
    spec: str | os.PathLike[str],
    config: str | os.PathLike[str] | None = None,
    *,
    deadlock: bool = True,
    workers: int | None = None,
    diagram: bool = True,
) -> Verdict:
    """Check every reachable state of `spec` against the properties in its configuration."""
    r = es.check(spec, config=config, deadlock=deadlock, workers=workers)
    if r.status == "liveness" and r.loop_to is not None:
        # Only the recorded graph names the step that closes the loop.
        r = es.check(spec, config=config, deadlock=deadlock, workers=workers, graph=True)
    return _verdict(r, with_diagram=diagram)


@dataclass(frozen=True)
class Diagram:
    mermaid: str
    states: int
    edges: int
    complete: bool
    verdict: Verdict = field(repr=False)

    def __str__(self) -> str:
        scope = "complete" if self.complete else "partial"
        return f"{self.states} states, {self.edges} transitions ({scope})\n\n{self.mermaid}"


def diagram(
    spec: str | os.PathLike[str],
    config: str | os.PathLike[str] | None = None,
    *,
    variables: tuple[str, ...] | list[str] | None = None,
    max_nodes: int = 60,
    direction: str = "LR",
    deadlock: bool = False,
) -> Diagram:
    """Draw the state graph of `spec` as Mermaid; `variables` groups states by those values."""
    r = es.check(spec, config=config, deadlock=deadlock, graph=True)
    view = es.View(
        mode="projection" if variables else "graph",
        variables=tuple(variables) if variables else None,
        max_nodes=max_nodes,
        direction=direction,
    )
    g = r.graph
    return Diagram(
        mermaid=r.mermaid(view) if g is not None else es.render(None, view=view),
        states=g.n_states if g is not None else 0,
        edges=g.n_edges if g is not None else 0,
        complete=bool(g and g.complete),
        verdict=_verdict(r, with_diagram=False),
    )


@dataclass(frozen=True)
class Lane:
    id: str
    title: str
    signals: tuple[str, ...]
    promise: str
    model: str
    properties: tuple[str, ...]
    bounds: str
    failure_story: str
    see_it_fail: str
    example: dict


@dataclass(frozen=True)
class Lanes:
    """The decision matrix: which kind of model answers which kind of question."""

    lanes: tuple[Lane, ...]

    def __str__(self) -> str:
        rows = [
            "| Lane | When you see | Promise | Check | See it fail |",
            "| --- | --- | --- | --- | --- |",
        ]
        for lane in self.lanes:
            check_ = ", ".join(p for p in lane.properties if "TypeOK" not in p)
            rows.append(
                f"| `{lane.id}` {lane.title} | {'; '.join(lane.signals)} | {lane.promise} | "
                f"{check_} | {lane.see_it_fail} |"
            )
        rows.append("")
        rows.append('Copy a lane\'s model with `tla.example("<lane>", "models/<lane>")`.')
        return "\n".join(rows)

    def get(self, lane_id: str) -> Lane:
        for lane in self.lanes:
            if lane.id == lane_id:
                return lane
        raise KeyError(f"unknown lane {lane_id!r}; lanes: {', '.join(x.id for x in self.lanes)}")


@cache
def lanes() -> Lanes:
    """The lanes of the decision matrix, each with its signals, promise and example model."""
    data = json.loads((LANES_DIR / "lanes.json").read_text(encoding="utf-8"))
    return Lanes(
        tuple(
            Lane(
                **{
                    **x,
                    "signals": tuple(x["signals"]),
                    "properties": tuple(x["properties"]),
                }
            )
            for x in data["lanes"]
        )
    )


def example(lane: str, path: str | os.PathLike[str]) -> tuple[str, ...]:
    """Copy the example model of `lane` into the directory `path`; never overwrites a file."""
    source = LANES_DIR / lanes().get(lane).example["dir"]
    target = Path(path)
    files = sorted(p for p in source.iterdir() if p.is_file())
    taken = [str(target / p.name) for p in files if (target / p.name).exists()]
    if taken:
        raise FileExistsError(f"refusing to overwrite: {', '.join(taken)}")
    target.mkdir(parents=True, exist_ok=True)
    return tuple(str(shutil.copyfile(p, target / p.name)) for p in files)


@dataclass(frozen=True)
class Conformance:
    conforms: bool
    status: str
    failed_line: int | None
    message: str | None
    duration_ms: float

    def __str__(self) -> str:
        if self.conforms:
            return "CONFORMS: the recorded run is a behaviour of the model."
        where = f" at trace line {self.failed_line}" if self.failed_line else ""
        return f"DOES NOT CONFORM ({self.status}){where}: {self.message or ''}".rstrip(": ")


def conform(
    spec: str | os.PathLike[str],
    trace: str | os.PathLike[str] | list[dict],
    config: str | os.PathLike[str] | None = None,
    *,
    hidden: int = 0,
    stutter: bool = False,
) -> Conformance:
    """Check that a recorded run (JSON Lines: one observation per step) is a behaviour of `spec`."""
    r = es.conform(spec, trace, config=config, hidden=hidden, stutter=stutter)
    return Conformance(
        r.status == "conforms", r.status, r.failed_line, r.message, round(r.duration_ms, 3)
    )


@dataclass(frozen=True)
class Translation:
    ok: bool
    path: str | None
    messages: tuple[str, ...]

    def __str__(self) -> str:
        head = f"Translated into {self.path}." if self.ok else "PlusCal translation failed."
        return "\n".join([head, *self.messages])


def pcal(spec: str | os.PathLike[str], *, write: bool = True) -> Translation:
    """Translate the PlusCal algorithm in `spec` and, with `write`, update the file in place."""
    path = Path(spec)
    text, messages = es.translate(path.read_text(encoding="utf-8"))
    if text is not None and write:
        path.write_text(text, encoding="utf-8")
    return Translation(text is not None, str(path) if text is not None else None, messages)
