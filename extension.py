"""vis-everystate: check TLA+ designs in Vis with the everystate model checker."""

from __future__ import annotations

import os
from pathlib import Path

from blockether import vis
from blockether.vis import activity

import vis_everystate as core
from vis_everystate import Conformance, Diagram, Translation, Verdict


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


def _conform_activity(*, phase, result, **_):
    if phase != "success":
        return None
    return activity.ActivityPresentation(
        "Trace conformance", str(result), verdict="passed" if result.conforms else "failed"
    )


PROMPT = """Use `tla` to check a design with TLA+ (everystate, in process, no Java). Ask: can these steps happen in an order that breaks a promise?
Write the model, then `tla.check(spec)` (the `.cfg` with the same name is the default). Retell a failure from `story` in the terms of the code. Make one mutant fail on the same promise before you trust a pass.
Read the `formal-verification` skill before the first model of a session."""

ext = vis.Extension()


@ext.callback("prompt")
def _prompt(_env):
    return PROMPT.strip()


class Tla:
    """TLA+ model checking with everystate, in the Vis process. No Java.

    Paths are relative to the workspace. `config` is a `.cfg` path or the configuration
    text; without it, the `.cfg` next to the spec with the same base name is used. A model
    that does not parse returns a verdict with status "setup-error" and the message.
    """

    @ext.method(activity=activity.Activity(render=_check_activity))
    def check(
        self,
        spec: str,
        config: str | None = None,
        *,
        deadlock: bool = True,
        workers: int | None = None,
        diagram: bool = True,
    ) -> Verdict:
        return core.check(
            _path(spec),
            _config(config),
            deadlock=deadlock,
            workers=workers,
            diagram=diagram,
        )

    @ext.method(activity=activity.Activity(render=_diagram_activity))
    def diagram(
        self,
        spec: str,
        config: str | None = None,
        *,
        variables: list[str] | None = None,
        max_nodes: int = 60,
        direction: str = "LR",
    ) -> Diagram:
        return core.diagram(
            _path(spec),
            _config(config),
            variables=variables,
            max_nodes=max_nodes,
            direction=direction,
        )

    @ext.method(activity=activity.Activity(render=_conform_activity))
    def conform(
        self,
        spec: str,
        trace: str | list[dict],
        config: str | None = None,
        *,
        hidden: int = 0,
        stutter: bool = False,
    ) -> Conformance:
        if isinstance(trace, str) and "\n" not in trace and trace.endswith((".jsonl", ".json")):
            trace = str(_path(trace))
        return core.conform(_path(spec), trace, _config(config), hidden=hidden, stutter=stutter)

    def pcal(self, spec: str, *, write: bool = True) -> Translation:
        return core.pcal(_path(spec), write=write)


ext.expose(Tla(), name="tla")
