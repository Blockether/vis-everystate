"""Check the public contract and compare both runtimes on the same models."""

import json
import os
import re
import shutil
import subprocess
import tomllib
from pathlib import Path

import pytest
from blockether import vis
from blockether.vis._records import callback_result
from test_vis_everystate import COUNTER, COUNTER_CFG, PLUSCAL, fixed, load_tools

ROOT = Path(__file__).resolve().parents[1]
CONTRACT = json.loads((ROOT / "vis-extension.json").read_text(encoding="utf-8"))


def package_result(result):
    """Give the result validator the package definitions."""
    return {**result, "$defs": CONTRACT["$defs"]}


TOOLS = {tool["id"]: tool for tool in CONTRACT["groups"][0]["methods"]}


def test_contract_matches_python_declaration():
    # load_tools passes dataclass results through the Python callback boundary.
    python_tools = load_tools()
    assert list(TOOLS) == list(python_tools)
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    assert CONTRACT["version"] == project["project"]["version"]
    assert CONTRACT["skills"] == project["tool"]["vis"]["skills"]
    version = re.search(
        r'wheel-version "([^"]+)"',
        (ROOT / "babashka/src/vis_everystate/core.clj").read_text(encoding="utf-8"),
    )[1]
    wheels = [dep for dep in project["project"]["dependencies"] if dep.startswith("everystate @ ")]
    assert len(wheels) == 4
    assert all(f"/python-v{version}/everystate-{version}-" in dep for dep in wheels)


def test_extension_contract_schema():
    schema_dir = os.getenv("VIS_CONTRACT_SCHEMA_DIR")
    if not schema_dir:
        pytest.skip("Set VIS_CONTRACT_SCHEMA_DIR to the Vis contract schema directory.")
    from jsonschema import Draft202012Validator
    from referencing import Registry, Resource

    docs = [
        json.loads(path.read_text(encoding="utf-8")) for path in Path(schema_dir).glob("*.json")
    ]
    registry = Registry().with_resources(
        (doc["$id"], Resource.from_contents(doc)) for doc in docs if "$id" in doc
    )
    contract_schema = registry.contents(CONTRACT_SCHEMA_ID)
    Draft202012Validator(contract_schema, registry=registry).validate(CONTRACT)


CONTRACT_SCHEMA_ID = "https://vis.blockether.com/schema/extension.json"


def comparable(value):
    """Remove elapsed time, the only nondeterministic field in these cases."""
    if "duration_ms" in value:
        del value["duration_ms"]
    if value.get("passed"):
        value["headline"] = re.sub(r" in \d+ ms\.$", ".", value["headline"])
    if "verdict" in value:
        comparable(value["verdict"])
    return value


def round_trip(fn, case):
    """Compare data without the Python record type and display text."""
    try:
        record = callback_result(fn(*case["args"], **case["options"]))
        return {"value": json.loads(json.dumps(record))}
    except Exception as error:
        return {"error": str(error)}


def case(tool, *args, **options):
    return {"tool": tool, "args": args, "options": options}


def test_babashka_and_python_return_the_same_json():
    bb = shutil.which("bb")
    if not bb:
        pytest.skip("Install Babashka to run runtime parity checks.")
    from jsonschema import Draft202012Validator

    tools = load_tools()
    with vis.testing.LocalBackend() as backend, backend.bind(session_id="tla", call=object()):
        root = vis.context.workspace_root()
        (root / "fixed").mkdir()
        for path, model in [("Counter.tla", COUNTER), ("fixed/Counter.tla", fixed(COUNTER))]:
            (root / path).write_text(model, encoding="utf-8")
            (root / Path(path).with_suffix(".cfg")).write_text(COUNTER_CFG, encoding="utf-8")
        (root / "broken.tla").write_text("not TLA+", encoding="utf-8")
        (root / "Inc.tla").write_text(PLUSCAL, encoding="utf-8")
        (root / "run.jsonl").write_text('{"state": {"count": 0}}\n', encoding="utf-8")
        cases = [
            case("check", "Counter.tla", workers=1),
            case("check", "fixed/Counter.tla", config=COUNTER_CFG, workers=1),
            case("check", "broken.tla", config=COUNTER_CFG),
            case("diagram", "fixed/Counter.tla", variables=["count"], max_nodes=10, direction="TB"),
            case("diagram", "broken.tla", config=COUNTER_CFG),
            case("conform", "fixed/Counter.tla", "run.jsonl"),
            case("conform", "fixed/Counter.tla", [{"state": {"count": 9}}], hidden=1),
            case("pcal", "Inc.tla", write=False),
            case("pcal", "Inc.tla"),
            case("pcal", "missing.tla", write=False),
        ]
        python_results = [round_trip(tools[c["tool"]], c) for c in cases]
        translated = (root / "Inc.tla").read_text(encoding="utf-8")
        assert translated != PLUSCAL
        (root / "Inc.tla").write_text(PLUSCAL, encoding="utf-8")
        proc = subprocess.run(
            [bb, "-cp", os.pathsep.join(["src", "test-resources"]), "test/parity.clj"],
            cwd=ROOT / "babashka",
            input=json.dumps({"workspace": str(root), "cases": cases}),
            capture_output=True,
            encoding="utf-8",
            timeout=180,
            check=False,
        )
        assert proc.returncode == 0, proc.stderr
        bb_results = json.loads(proc.stdout)
        assert len(bb_results) == len(python_results) == len(cases)
        for index, (c, a, b) in enumerate(zip(cases, python_results, bb_results, strict=True)):
            if index != len(cases) - 1:
                schema = Draft202012Validator(package_result(TOOLS[c["tool"]]["result"]))
                for result in (a, b):
                    schema.validate(result["value"])
                    comparable(result["value"])
            assert a == b, c
        assert (root / "Inc.tla").read_text(encoding="utf-8") == translated
