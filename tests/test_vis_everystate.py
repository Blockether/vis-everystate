"""Tests: every lane through the core API and through the loaded Vis extension."""

import importlib.util
import json
import sys
from pathlib import Path

import pytest
from blockether import vis
from blockether.vis._declare import discover
from blockether.vis._records import callback_result

import vis_everystate as t

LANES = t.lanes().lanes
ROOT = t.LANES_DIR

PLUSCAL = """---- MODULE Inc ----
EXTENDS Naturals
(* --algorithm Inc
variables x = 0;
begin
  A: x := x + 1;
  B: x := x + 1;
end algorithm; *)
\\* BEGIN TRANSLATION
\\* END TRANSLATION
====
"""


def files(lane):
    d = ROOT / lane.example["dir"]
    return d / lane.example["spec"], d / lane.example["pass"], d / lane.example["fail"]


def test_the_matrix_has_every_lane_once_with_its_example():
    ids = [x.id for x in LANES]
    assert ids == [
        "retry",
        "race",
        "lease",
        "queue",
        "workflow",
        "agreement",
        "liveness",
        "conformance",
    ]
    for lane in LANES:
        assert lane.signals and lane.promise and lane.see_it_fail
        for f in files(lane):
            assert f.is_file(), f
        assert lane.example["expect"]["property"] in "".join(lane.properties)


@pytest.mark.parametrize("lane", LANES, ids=lambda x: x.id)
def test_each_lane_passes_and_its_mutant_breaks_the_named_promise(lane):
    spec, good, bad = files(lane)
    ok = t.check(spec, good)
    assert ok.passed and ok.exhaustive and not ok.vacuous, ok
    assert ok.headline.startswith("PASSED") and ok.distinct > 0
    broken = t.check(spec, bad)
    expect = lane.example["expect"]
    assert (broken.passed, broken.status, broken.property) == (
        False,
        expect["status"],
        expect["property"],
    )
    assert broken.headline.startswith("FAILED") and expect["property"] in broken.headline
    assert len(broken.story) >= len(broken.trace) and broken.story[0].startswith("1. Start:")
    assert broken.mermaid and broken.mermaid.startswith("stateDiagram-v2")


def test_the_default_config_is_the_cfg_with_the_same_name():
    spec, good, _ = files(LANES[0])
    assert t.check(spec).distinct == t.check(spec, good).distinct


def test_the_story_names_each_step_and_only_what_changed():
    lane = next(x for x in LANES if x.id == "retry")
    spec, _, bad = files(lane)
    v = t.check(spec, bad)
    assert len(v.story) == len(v.trace)
    for line, step in zip(v.story[1:], v.trace[1:]):
        assert line.split(". ", 1)[1].startswith(step["action"] + ":")
    assert "charges 1 → 2" in v.story[-1]
    assert str(v).splitlines()[0] == v.headline


def test_a_liveness_counterexample_says_how_it_repeats():
    lane = next(x for x in LANES if x.id == "liveness")
    spec, _, bad = files(lane)
    v = t.check(spec, bad)
    assert v.status == "liveness" and v.story[-1].startswith("↺")


def test_a_liveness_loop_names_the_step_that_closes_it(tmp_path):
    spec = tmp_path / "Loop.tla"
    spec.write_text(
        '---- MODULE Loop ----\nVARIABLE stage\nInit == stage = "available"\n'
        'Poll == stage = "available" /\\ stage\' = "paused"\n'
        'Wake == stage = "paused" /\\ stage\' = "available"\n'
        'Deliver == stage = "available" /\\ stage\' = "done"\n'
        "Next == Poll \\/ Wake \\/ Deliver\n"
        "Spec == Init /\\ [][Next]_stage /\\ WF_stage(Next)\n"
        'Delivered == <>(stage = "done")\n====\n'
    )
    v = t.check(spec, "SPECIFICATION Spec\nPROPERTY Delivered\n", deadlock=False)
    assert (v.status, v.property) == ("liveness", "Delivered")
    assert v.story[-1] == "↺ Wake: back to step 1: this cycle can repeat forever."


def test_inline_config_text_and_a_broken_model_give_a_readable_verdict(tmp_path):
    spec = tmp_path / "Bad.tla"
    spec.write_text("---- MODULE Bad ----\nVARIABLE x\nInit == x = \nNext == x' = x\n====\n")
    v = t.check(spec, "INIT Init\nNEXT Next\n")
    assert not v.passed and v.headline.startswith("ERROR")
    assert v.message


def test_a_model_without_initial_states_is_not_a_pass(tmp_path):
    spec = tmp_path / "Empty.tla"
    spec.write_text(
        "---- MODULE Empty ----\nVARIABLE x\nInit == FALSE /\\ x = 0\nNext == x' = x\n====\n"
    )
    v = t.check(spec, "INIT Init\nNEXT Next\n")
    assert not v.passed and v.vacuous and v.headline.startswith("NOT CHECKED")


def test_deadlock_is_reported_and_can_be_turned_off(tmp_path):
    spec = tmp_path / "Stop.tla"
    spec.write_text(
        "---- MODULE Stop ----\nEXTENDS Naturals\nVARIABLE x\nInit == x = 0\nNext == x < 2 /\\ x' = x + 1\n====\n"
    )
    cfg = "INIT Init\nNEXT Next\n"
    assert t.check(spec, cfg).status == "deadlock"
    assert t.check(spec, cfg, deadlock=False).passed


def test_workers_give_the_same_answer():
    lane = next(x for x in LANES if x.id == "agreement")
    spec, good, bad = files(lane)
    assert t.check(spec, good, workers=1).distinct == t.check(spec, good, workers=4).distinct
    assert t.check(spec, bad, workers=1).property == t.check(spec, bad, workers=4).property


def test_trace_values_are_plain_data():
    lane = next(x for x in LANES if x.id == "race")
    spec, _, bad = files(lane)
    v = t.check(spec, bad)
    json.dumps(v.trace)
    assert t._data(frozenset({3, 1})) == [1, 3] and t._data((1, "a")) == [1, "a"]


def test_diagram_draws_the_workflow_and_groups_by_variables():
    lane = next(x for x in LANES if x.id == "workflow")
    spec, _, _ = files(lane)
    d = t.diagram(spec)
    assert d.complete and d.states == 5 and "Approve" in d.mermaid and "Pay" in d.mermaid
    grouped = t.diagram(spec, variables=["phase"])
    assert grouped.mermaid.startswith("stateDiagram-v2")


def test_conformance_accepts_the_good_run_and_names_the_bad_line():
    d = ROOT / "conformance"
    assert t.conform(d / "Pickup.tla", d / "pickup-ok.jsonl").conforms
    bad = t.conform(d / "Pickup.tla", d / "pickup-bypass.jsonl")
    assert not bad.conforms and bad.failed_line == 2
    rows = [json.loads(x) for x in (d / "pickup-ok.jsonl").read_text().splitlines() if x.strip()]
    assert t.conform(d / "Pickup.tla", rows).conforms


SHAPES = """---- MODULE Shapes ----
EXTENDS Naturals
CONSTANTS a, b
VARIABLES s, q, f, g, m, r
vars == <<s, q, f, g, m, r>>
Init == /\\ s = {1, 2, 3} /\\ q = <<"x", "y">> /\\ f = [k \\in {a, b} |-> k = a]
        /\\ g = [i \\in {0, 5} |-> i * 10] /\\ m = a /\\ r = [n |-> 1, ok |-> TRUE]
Next == UNCHANGED vars
====
"""
SHAPES_CFG = "INIT Init\nNEXT Next\nCONSTANTS\n  a = a\n  b = b\n"
SHAPE = {"s": [1, 2, 3], "q": ["x", "y"], "f": {"a": True, "b": False}, "g": {"0": 0, "5": 50}}
SHAPE |= {"m": "a", "r": {"n": 1, "ok": True}}


@pytest.mark.parametrize(
    "change, conforms",
    [
        ({"s": [3, 1, 2]}, True),  # a set is an array in any order
        ({"s": [1, 2]}, False),  # ... of the same size
        ({"s": [1, 1, 2, 3]}, False),
        ({"q": ["y", "x"]}, False),  # a sequence is an array in order
        ({"q": {"1": "x", "2": "y"}}, True),  # ... or an object keyed 1, 2, ..
        ({"f": {"a": True}}, False),  # a function object gives every key
        ({"f": {"a": True, "...": 0}}, True),  # ... unless it has "..."
        ({"g": {"5": 50, "0": 0}}, True),  # integer keys are written as strings
        ({"g": [0, 50]}, False),
        ({"m": "b"}, False),  # a model value is its name
        ({"r": {"ok": True}}, False),  # a record object gives every field
        ({"r": {"ok": True, "...": 0}}, True),
        ({"r": {"n": 1.0, "ok": True}}, True),  # 1.0 is the integer 1
        ({"r": {"n": 1.5, "ok": True}}, False),
        ({"r": {"n": 1e-1000, "ok": True}}, False),  # numbers are read exactly
        ({"r": {"n": 1, "ok": 1}}, False),  # 1 is not TRUE
        ({"m": None}, False),  # null matches nothing
        ({"s": "omit"}, True),  # a variable left out can have any value
    ],
)
def test_json_values_match_tla_values_as_the_skill_says(tmp_path, change, conforms):
    spec = tmp_path / "Shapes.tla"
    spec.write_text(SHAPES)
    (tmp_path / "Shapes.cfg").write_text(SHAPES_CFG)
    state = {k: v for k, v in (SHAPE | change).items() if v != "omit"}
    assert t.conform(spec, [{"state": state}]).status == ("conforms" if conforms else "mismatch")


def skill_snippet(language):
    text = (Path(__file__).parents[1] / "skills/formal-verification/SKILL.md").read_text(
        encoding="utf-8"
    )
    section = text.split("## Record a run")[1]
    return section.split(f"```{language}\n")[1].split("```")[0]


def test_a_trace_from_the_skill_python_logger_conforms(tmp_path, monkeypatch):
    jsonschema = pytest.importorskip("jsonschema")
    d = ROOT / "conformance"
    schema_text = (d / "trace.schema.json").read_text(encoding="utf-8")
    schema = jsonschema.Draft202012Validator(json.loads(schema_text))
    scope = {}
    exec(skill_snippet("python"), scope)
    observe = scope["observe"]
    observe(None, phase="ready", verified=False)  # TLA_TRACE unset: nothing is written
    for name, steps in {
        "ok": [("Verify", "ready", True), ("Release", "released", True)],
        "bypass": [("Release", "released", False)],
    }.items():
        trace = tmp_path / f"{name}.jsonl"
        monkeypatch.setenv("TLA_TRACE", str(trace))
        observe(None, phase="ready", verified=False)
        for action, phase, verified in steps:
            observe(action, phase=phase, verified=verified)
        rows = [json.loads(x) for x in trace.read_text(encoding="utf-8").splitlines()]
        assert all(schema.is_valid(x) for x in rows)
        result = t.conform(d / "Pickup.tla", trace)
        assert result.conforms is (name == "ok")
    assert result.failed_line == 2
    assert not list(Path.cwd().glob("*.jsonl"))


def test_merged_writers_and_unlogged_steps(tmp_path):
    d = ROOT / "conformance"
    clerk = [{"seq": 1, "state": {"phase": "ready", "verified": False}}]
    clerk += [{"seq": 3, "action": "Release", "state": {"phase": "released"}}]
    scanner = [{"seq": 2, "action": "Verify", "state": {"verified": True}}]
    merged = sorted(clerk + scanner, key=lambda x: x["seq"])
    assert t.conform(d / "Pickup.tla", merged).conforms
    assert not t.conform(d / "Pickup.tla", clerk + scanner).conforms
    assert not t.conform(d / "Pickup.tla", clerk).conforms
    assert t.conform(d / "Pickup.tla", clerk, hidden=1).conforms


def test_example_copies_files_and_never_overwrites(tmp_path):
    written = t.example("retry", tmp_path / "m")
    assert sorted(Path(p).name for p in written) == ["Charge.cfg", "Charge.tla", "ChargeBroken.cfg"]
    with pytest.raises(FileExistsError):
        t.example("retry", tmp_path / "m")
    with pytest.raises(KeyError):
        t.example("nope", tmp_path / "x")


def test_pcal_translates_and_the_result_checks(tmp_path):
    spec = tmp_path / "Inc.tla"
    spec.write_text(PLUSCAL)
    tr = t.pcal(spec)
    assert tr.ok and "Spec ==" in spec.read_text()
    assert t.check(spec, "SPECIFICATION Spec\n", deadlock=False).passed


def test_the_matrix_prints_as_a_table():
    text = str(t.lanes())
    assert text.startswith("| Lane |") and all(f"`{x.id}`" in text for x in LANES)


def wire(fn):
    """Call a tool and pass its result through the Vis callback boundary, as the host does."""

    def call(*args, **kwargs):
        result = fn(*args, **kwargs)
        callback_result(result)
        return result

    return call


def load_tools():
    path = Path(__file__).resolve().parents[1] / "extension.py"
    spec = importlib.util.spec_from_file_location("tla_extension", path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    try:
        spec.loader.exec_module(module)
        declaration = discover(module).to_declaration()
    finally:
        del sys.modules[spec.name]
    return {item["name"]: wire(item["fn"]) for item in declaration["symbols"][0]["methods"]}


def test_the_loaded_extension_runs_every_lane_from_the_workspace():
    tools = load_tools()
    assert set(tools) == {"check", "diagram", "lanes", "example", "conform", "pcal"}
    with vis.testing.LocalBackend() as backend, backend.bind(session_id="tla", call=object()):
        root = vis.context.workspace_root()
        matrix = tools["lanes"]()
        assert [x.id for x in matrix.lanes] == [x.id for x in LANES]
        for lane in matrix.lanes:
            ex = lane.example
            written = tools["example"](lane.id, f"models/{lane.id}")
            assert all(Path(p).is_relative_to(root) for p in written)
            spec = f"models/{lane.id}/{ex['spec']}"
            assert tools["check"](spec).passed, lane.id
            broken = tools["check"](spec, f"models/{lane.id}/{ex['fail']}")
            assert (broken.status, broken.property) == (
                ex["expect"]["status"],
                ex["expect"]["property"],
            ), lane.id
        assert tools["conform"](
            "models/conformance/Pickup.tla", "models/conformance/pickup-ok.jsonl"
        ).conforms
        bad = tools["conform"](
            "models/conformance/Pickup.tla", "models/conformance/pickup-bypass.jsonl"
        )
        assert bad.failed_line == 2
        assert tools["diagram"]("models/workflow/Refund.tla").states == 5
        (root / "Inc.tla").write_text(PLUSCAL)
        assert tools["pcal"]("Inc.tla").ok
        assert tools["check"]("Inc.tla", "SPECIFICATION Spec\n", deadlock=False).passed
