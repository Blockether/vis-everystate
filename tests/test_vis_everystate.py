"""Tests: the skill's example and each tool, through the core API and the loaded extension."""

import importlib.util
import json
import sys
from pathlib import Path

import pytest
from blockether import vis
from blockether.vis import _extension_bindings
from blockether.vis._declare import discover
from blockether.vis._records import callback_result

import vis_everystate as t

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


SKILL = (Path(__file__).parents[1] / "skills/formal-verification/SKILL.md").read_text(
    encoding="utf-8"
)
SCHEMA = Path(t.__file__).parent / "trace.schema.json"


def blocks(language):
    """The fenced code blocks of one language in the skill, in order."""
    return [x.split("```")[0] for x in SKILL.split(f"```{language}\n")[1:]]


COUNTER, FIX = blocks("tla")
COUNTER_CFG = blocks("cfg")[0]


def fixed(text):
    """The counter with the skill's fix: one atomic action in place of Read, Write and Next."""
    start = text.index("\\* worker.increment(), line 1")
    finished = text.index("Finished ==")
    done = text.index("Next ==")
    return text[:start] + text[finished:done] + FIX + text[text.index("\n", done) + 1 :]


@pytest.fixture
def counter(tmp_path):
    (tmp_path / "Counter.tla").write_text(COUNTER)
    (tmp_path / "Counter.cfg").write_text(COUNTER_CFG)
    (tmp_path / "fix").mkdir()
    (tmp_path / "fix/Counter.tla").write_text(fixed(COUNTER))
    (tmp_path / "fix/Counter.cfg").write_text(COUNTER_CFG)
    return tmp_path / "Counter.tla", tmp_path / "fix/Counter.tla"


def test_the_skill_example_fails_as_the_skill_says_and_its_fix_passes(counter):
    split, atomic = counter
    v = t.check(split)
    assert (v.status, v.property) == ("invariant", "NoLostUpdate")
    assert v.headline.startswith("FAILED: invariant NoLostUpdate is violated after 4 steps")
    shown = [x.split(":")[0] for x in blocks("text")[0].splitlines()[2:]]
    assert [x.split(":")[0] for x in v.story[1:]] == shown
    assert t.check(atomic).passed


def test_the_default_config_is_the_cfg_with_the_same_name(counter):
    split, _ = counter
    assert t.check(split).distinct == t.check(split, COUNTER_CFG).distinct


def test_the_story_names_each_step_and_only_what_changed(counter):
    v = t.check(counter[0])
    assert len(v.story) == len(v.trace)
    for line, step in zip(v.story[1:], v.trace[1:]):
        assert line.split(". ", 1)[1].startswith(step["action"] + ":")
    assert v.story[3].endswith("count 0 → 1") and "count" not in v.story[4]
    assert str(v).splitlines()[0] == v.headline


def test_workers_give_the_same_answer(counter):
    cfg = COUNTER_CFG.replace("{w1, w2}", "{w1, w2, w3}")
    split, atomic = counter
    assert t.check(atomic, cfg, workers=1).distinct == t.check(atomic, cfg, workers=4).distinct
    assert t.check(split, cfg, workers=1).property == t.check(split, cfg, workers=4).property


def test_trace_values_are_plain_data(counter):
    json.dumps(t.check(counter[0]).trace)
    assert t._data(frozenset({3, 1})) == [1, 3] and t._data((1, "a")) == [1, "a"]


def test_diagram_draws_every_state_and_groups_by_variables(counter):
    d = t.diagram(counter[1])
    assert d.complete and d.states == 4 and "Increment(w1)" in d.mermaid
    grouped = t.diagram(counter[1], variables=["count"])
    assert "4 states to 3 groups" in grouped.mermaid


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


def test_a_quantified_liveness_property_is_named_and_fairness_on_the_step_fixes_it(tmp_path):
    spec = tmp_path / "Jobs.tla"
    spec.write_text(
        "---- MODULE Jobs ----\nEXTENDS Naturals\nCONSTANT Jobs\nVARIABLES state, beat\nvars == <<state, beat>>\n"
        'Init == state = [j \\in Jobs |-> "pending"] /\\ beat = 0\n'
        'Dispatch(j) == state[j] = "pending" /\\ state\' = [state EXCEPT ![j] = "done"] /\\ UNCHANGED beat\n'
        "Housekeeping == beat' = 1 - beat /\\ UNCHANGED state\n"
        "Next == Housekeeping \\/ \\E j \\in Jobs : Dispatch(j)\n"
        "Unfair == Init /\\ [][Next]_vars\n"
        "NextFair == Unfair /\\ WF_vars(Next)\n"
        "StepFair == Unfair /\\ \\A j \\in Jobs : WF_vars(Dispatch(j))\n"
        'Finishes == \\A j \\in Jobs : <>(state[j] = "done")\n====\n'
    )
    cfg = "SPECIFICATION {}\nCONSTANT Jobs = {{j1, j2}}\nPROPERTY Finishes\n"
    for name in ("Unfair", "NextFair"):
        v = t.check(spec, cfg.format(name), deadlock=False)
        assert (v.status, v.property) == ("liveness", "Finishes"), name
        assert v.headline.startswith("FAILED: liveness property Finishes is violated")
    assert t.check(spec, cfg.format("StepFair"), deadlock=False).passed


def test_a_liveness_failure_of_several_properties_has_a_plain_headline(tmp_path):
    spec = tmp_path / "Two.tla"
    spec.write_text(
        "---- MODULE Two ----\nVARIABLE x\nInit == x = 0\nSpec == Init /\\ [][UNCHANGED x]_x\n"
        "A == <>(x = 1)\nB == <>(x = 2)\n====\n"
    )
    v = t.check(spec, "SPECIFICATION Spec\nPROPERTY A\nPROPERTY B\n", deadlock=False)
    assert v.status == "liveness" and v.property is None
    assert v.headline.startswith("FAILED: liveness property is violated (")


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


def test_a_trace_from_the_skill_python_logger_conforms(counter, tmp_path, monkeypatch):
    jsonschema = pytest.importorskip("jsonschema")
    schema = jsonschema.Draft202012Validator(json.loads(SCHEMA.read_text(encoding="utf-8")))
    scope = {}
    exec(blocks("python")[0], scope)
    observe = scope["observe"]
    observe(None, count=0)  # TLA_TRACE unset: nothing is written
    runs = {
        "ok": [("w1", 1), ("w2", 2)],
        "lost": [("w1", 1), ("w2", 1)],
        "twice": [("w1", 1), ("w1", 2)],
    }
    results = {}
    for name, steps in runs.items():
        trace = tmp_path / f"{name}.jsonl"
        monkeypatch.setenv("TLA_TRACE", str(trace))
        observe(None, count=0)
        for worker, count in steps:
            observe("Increment", [worker], count=count)
        rows = [json.loads(x) for x in trace.read_text(encoding="utf-8").splitlines()]
        assert all(schema.is_valid(x) for x in rows)
        results[name] = t.conform(counter[1], trace)
    assert results["ok"].conforms
    assert not results["lost"].conforms and results["lost"].failed_line == 3
    assert not results["twice"].conforms and results["twice"].failed_line == 3
    assert not list(Path.cwd().glob("*.jsonl"))


def test_merged_writers_and_unlogged_steps(counter):
    atomic = counter[1]
    main = [{"seq": 1, "state": {"count": 0}}]
    main += [{"seq": 3, "action": "Increment", "params": ["w1"], "state": {"count": 2}}]
    other = [{"seq": 2, "action": "Increment", "params": ["w2"], "state": {"count": 1}}]
    merged = sorted(main + other, key=lambda x: x["seq"])
    assert t.conform(atomic, merged).conforms
    assert not t.conform(atomic, main + other).conforms
    assert not t.conform(atomic, main).conforms
    assert t.conform(atomic, main, hidden=1).conforms


def test_pcal_translates_and_the_result_checks(tmp_path):
    spec = tmp_path / "Inc.tla"
    spec.write_text(PLUSCAL)
    tr = t.pcal(spec)
    assert tr.ok and "Spec ==" in spec.read_text()
    assert t.check(spec, "SPECIFICATION Spec\n", deadlock=False).passed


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
    binding = _extension_bindings.PackageBindings(
        json.loads((path.parent / "vis-extension.json").read_text())
    )
    token = _extension_bindings.current.set(binding)
    try:
        spec.loader.exec_module(module)
        discover(module).to_declaration()
    finally:
        _extension_bindings.current.reset(token)
        del sys.modules[spec.name]
    return {
        key.removeprefix("tool:tla."): wire(fn)
        for key, fn in binding.callbacks.items()
        if key.startswith("tool:tla.")
    }


def test_the_loaded_extension_works_from_the_workspace():
    tools = load_tools()
    assert set(tools) == {"check", "diagram", "conform", "pcal"}
    with vis.testing.LocalBackend() as backend, backend.bind(session_id="tla", call=object()):
        root = vis.context.workspace_root()
        (root / "models").mkdir(exist_ok=True)
        (root / "models/Counter.tla").write_text(fixed(COUNTER))
        (root / "models/Counter.cfg").write_text(COUNTER_CFG)
        assert tools["check"]("models/Counter.tla").passed
        three = COUNTER_CFG.replace("w2}", "w2, w3}")
        assert tools["check"]("models/Counter.tla", three).passed
        trace = '{"state": {"count": 0}}\n{"action": "Increment", "state": {"count": 1}}\n'
        (root / "models/run.jsonl").write_text(trace)
        assert tools["conform"]("models/Counter.tla", "models/run.jsonl").conforms
        assert tools["conform"]("models/Counter.tla", trace.replace("1}", "2}")).failed_line == 2
        assert tools["diagram"]("models/Counter.tla").complete
        (root / "Inc.tla").write_text(PLUSCAL)
        assert tools["pcal"]("Inc.tla").ok
        assert tools["check"]("Inc.tla", config="SPECIFICATION Spec\n", deadlock=False).passed
