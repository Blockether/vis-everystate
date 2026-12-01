"""vis-everystate: check TLA+ designs in Vis with the everystate model checker."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Annotated

from blockether import vis
from blockether.vis import activity

import vis_everystate as core
from vis_everystate import Conformance, Diagram, Lanes, Translation, Verdict


def _path(path: str | os.PathLike[str]) -> Path:
    p = Path(path).expanduser()
    return p if p.is_absolute() else vis.context.workspace_root() / p


def _config(config: str | None) -> str | Path | None:
    """A `.cfg` path relative to the workspace, or the configuration text itself."""
    if config is None or "\n" in config:
        return config
    return _path(config)


def _check_activity(*, phase, result, **_):
    if phase != "success":
        return None
    content: list = []
    if result.story:
        content.append(activity.ActivityCode("\n".join(result.story)))
    if result.mermaid:
        content.append(activity.ActivityCode(result.mermaid, language="mermaid"))
    return activity.ActivityPresentation(
        "Model check",
        result.headline,
        tuple(content),
        verdict="passed" if result.passed else "failed",
    )


def _diagram_activity(*, phase, result, **_):
    if phase != "success":
        return None
    summary = f"{result.states} states, {result.edges} transitions"
    code = activity.ActivityCode(result.mermaid, language="mermaid")
    return activity.ActivityPresentation("State diagram", summary, (code,))


def _lanes_activity(*, phase, result, **_):
    if phase != "success":
        return None
    rows = tuple((x.id, "; ".join(x.signals), x.promise) for x in result.lanes)
    table = activity.ActivityTable(("Lane", "When you see", "Promise"), rows)
    return activity.ActivityPresentation("Verification lanes", f"{len(rows)} lanes", (table,))


def _conform_activity(*, phase, result, **_):
    if phase != "success":
        return None
    return activity.ActivityPresentation(
        "Trace conformance", str(result), verdict="passed" if result.conforms else "failed"
    )


PROMPT = """\
Use `tla` to check a design with TLA+ (everystate, in process, no Java). Ask: can these steps happen in an order that breaks a promise?
Pick a lane with `tla.lanes()`: retry, race, lease, queue, workflow, agreement, liveness, conformance. Copy its model with `tla.example(lane, dir)`.
Write the model, then `tla.check(spec)` (the `.cfg` with the same name is the default). Retell a failure from `story` in the terms of the code. Make one mutant fail on the same promise before you trust a pass.
Read the `formal-verification` skill before the first model of a session.
"""

ext = vis.Extension(
    name="vis-everystate",
    description="Check TLA+ designs in process: verdicts, step-by-step stories, Mermaid state diagrams, trace conformance.",
    version="0.1.0",
    alias="tla",
    prompt=PROMPT,
)


class Tla:
    """TLA+ model checking with everystate, in the Vis process. No Java.

    Paths are relative to the workspace. `config` is a `.cfg` path or the configuration
    text; without it, the `.cfg` next to the spec with the same base name is used. A model
    that does not parse returns a verdict with status "setup-error" and the message.
    """

    @ext.method(
        tag="verification",
        activity=activity.Activity(label="Model check", render=_check_activity),
    )
    def check(
        self,
        spec: str,
        config: str | None = None,
        *,
        deadlock: Annotated[bool, "Report a state where no step is enabled"] = True,
        workers: Annotated[int | None, "Search threads; None uses one per core"] = None,
        diagram: Annotated[bool, "Draw the counterexample as Mermaid"] = True,
    ) -> Verdict:
        """Explore every reachable state of `spec` and check its invariants and properties.

        `passed` is True only when the search covered every state and found an initial
        state. On a failure, `story` retells the counterexample one step per line with the
        variables that changed, `trace` holds every state as plain data (sets and sequences
        as lists), and `mermaid` draws it. Use `tla.diagram` for the whole state graph.
        """
        return core.check(
            _path(spec),
            _config(config),
            deadlock=deadlock,
            workers=workers,
            diagram=diagram,
        )

    @ext.method(activity=activity.Activity(label="State diagram", render=_diagram_activity))
    def diagram(
        self,
        spec: str,
        config: str | None = None,
        *,
        variables: Annotated[list[str] | None, "Group states by these variables"] = None,
        max_nodes: int = 60,
        direction: Annotated[str, '"LR" or "TB"'] = "LR",
    ) -> Diagram:
        """Draw the reachable state graph of `spec` as a Mermaid state diagram.

        Use it to review a workflow with the people who own it. For a large model, give
        `variables` (for example `["phase"]`) to draw one node per value combination.
        """
        return core.diagram(
            _path(spec),
            _config(config),
            variables=variables,
            max_nodes=max_nodes,
            direction=direction,
        )

    @ext.method(activity=activity.Activity(label="Verification lanes", render=_lanes_activity))
    def lanes(self) -> Lanes:
        """The decision matrix: for each kind of failure, the promise, the model and a check.

        Each lane has search `signals` (words in a bug report or design), the `promise`,
        what to `model`, the `properties`, the `bounds` of its example, a `failure_story`,
        how to `see_it_fail`, and an `example` with a passing and a failing configuration.
        """
        return core.lanes()

    @ext.method(
        tag="mutation",
        activity=activity.Activity(label="Copy lane example", show_start=False),
    )
    def example(self, lane: str, path: str) -> tuple[str, ...]:
        """Copy the example model of `lane` (spec, passing and failing `.cfg`) into the directory `path`.

        Refuses to overwrite a file. Returns the written paths.
        """
        return core.example(lane, _path(path))

    @ext.method(
        tag="verification",
        activity=activity.Activity(label="Trace conformance", render=_conform_activity),
    )
    def conform(
        self,
        spec: str,
        trace: Annotated[str | list[dict], "A .jsonl path, its text, or a list of observations"],
        config: str | None = None,
        *,
        hidden: Annotated[int, "Hidden steps allowed between two observations"] = 0,
        stutter: Annotated[bool, "Allow observations that repeat the state"] = False,
    ) -> Conformance:
        """Check that a recorded run of the real system is a behaviour of the model.

        The first line is the initial state. Each next line is one step:
        `{"action": "Name", "state": {...}}` with the values after the step. Variables
        that a line omits are not constrained. `failed_line` names the first mismatch.
        """
        if isinstance(trace, str) and "\n" not in trace and trace.endswith((".jsonl", ".json")):
            trace = str(_path(trace))
        return core.conform(_path(spec), trace, _config(config), hidden=hidden, stutter=stutter)

    @ext.method(tag="mutation", activity=activity.Activity(label="Translate PlusCal"))
    def pcal(self, spec: str, *, write: bool = True) -> Translation:
        """Translate the PlusCal algorithm in `spec` into TLA+ and update the file when `write`."""
        return core.pcal(_path(spec), write=write)


ext.expose(Tla(), name="tla")
