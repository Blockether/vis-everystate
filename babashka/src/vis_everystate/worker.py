"""One JSON request to the native everystate wheel, without the Vis Python SDK."""

import json
import sys
from dataclasses import asdict
from pathlib import Path

# The installer keeps the package source. Isolated Python only imports that source and its wheel.
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "src"))
import vis_everystate as core  # noqa: E402


def run(request):
    workspace = Path(request["workspace"])

    def path(value):
        return workspace / Path(value).expanduser()

    tool = request["tool"]
    spec = path(request["spec"])
    opts = request["options"]
    if tool != "pcal":
        config = opts.get("config")
        if config is not None and "\n" not in config:
            opts["config"] = path(config)
    if tool == "conform":
        trace = opts["trace"]
        if isinstance(trace, str) and "\n" not in trace and trace.endswith((".jsonl", ".json")):
            opts["trace"] = str(path(trace))
    fn = {"check": core.check, "diagram": core.diagram, "conform": core.conform, "pcal": core.pcal}
    return asdict(fn[tool](spec, **opts))


def main():
    try:
        response = {"value": run(json.load(sys.stdin))}
    except Exception as error:
        response = {"error": str(error) or type(error).__name__}
    print(json.dumps(response, allow_nan=False))


if __name__ == "__main__":
    main()
