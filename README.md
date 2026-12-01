# vis-everystate

Ask whether a design can break its promise, and get the exact run that breaks it.

vis-everystate gives the agent in [Vis](https://github.com/Blockether/vis) a TLA+ model checker,
[everystate](https://github.com/Blockether/everystate), that runs inside the extension process,
without Java. A TLA+ model describes a system as states and the steps that change them. The agent
turns your design into a small model, checks every order of steps, and retells a failure step by
step in the terms of your code.

```text
FAILED: invariant NoLostUpdate is violated after 4 steps (12 distinct states, 13 generated, depth 5).

1. Start: pc = (w1 :> "read" @@ w2 :> "read"), saved = (w1 :> 0 @@ w2 :> 0), count = 0
2. Read(w1): pc (w1 :> "read" @@ w2 :> "read") → (w1 :> "write" @@ w2 :> "read")
3. Read(w2): pc (w1 :> "write" @@ w2 :> "read") → (w1 :> "write" @@ w2 :> "write")
4. Write(w1): pc (w1 :> "write" @@ w2 :> "write") → (w1 :> "done" @@ w2 :> "write"), count 0 → 1
5. Write(w2): pc (w1 :> "done" @@ w2 :> "write") → (w1 :> "done" @@ w2 :> "done")
```

Two workers run `x = counter.get()`, then `counter.set(x + 1)`. Both read 0, so the second write
also stores 1 and one increment is lost. With the increment under a lock, modeled as one step, the
check covers all 4 reachable states and passes. The skill shows this model in full.

## Install

Requires Vis (`vis-agent`) 0.8.0 or newer and Python 3.12 or newer.

```bash
vis-agent extension install Blockether/vis-everystate --trust
```

Then run `/reload` in Vis. Vis installs the prebuilt everystate wheel for your platform:

| Platform | Requirement |
| --- | --- |
| macOS, Apple silicon | macOS 11 or later |
| Linux x86_64 | glibc 2.35 or later (Ubuntu 22.04, Debian 12, Fedora 36) |
| Linux arm64 | glibc 2.35 or later |
| Windows x64 | Windows 10 or later |

## Tools

The eleven tools, with their arguments and results, are in [Tools](docs/tools.md).

## The skill

The `formal-verification` skill is in [Tools](docs/tools.md#the-skill).

## From your code

`py3` calls the tools as `await tla.check("models/Counter.tla")`. The SDK calls are synchronous and work inside a Vis extension callback:

```python
from blockether import vis


class Gate:
    """Stop a change while a model does not hold."""

    def must_pass(self, model: str) -> str:
        """Check `model` and raise when it fails. Returns the headline."""
        verdict = vis.tools.tla.check(model)
        if not verdict.passed:
            raise RuntimeError("\n".join(verdict.story))
        return verdict.headline


ext = vis.Extension("tla-gate", description="A TLA+ check that gates a change.")
ext.expose(Gate(), name="tla-gate")
```

A `Verdict` also holds `status`, `trace` and `mermaid`. `vis.tools.tla` raises `vis.errors.NoCall` in code that Vis does not call, and `vis.errors.NotBound` outside Vis.

## Correctness and speed

We cross-checked everystate against TLC 2.19, the reference TLA+ model checker, on 81
configurations from the [TLA+ examples](https://github.com/tlaplus/Examples) and six focused
cases. Verdicts, property names, state counts and counterexample lengths
agree, and the state graphs agree for one and four search threads. On an Apple M-series laptop, a
655,200-state Bakery check takes 1.8 s in process.

## Development

```bash
uv sync
uv run --with pytest pytest tests -q
uv run --with ruff ruff format . && uv run --with ruff ruff check .
```

The tests run the skill's example through the core API and through the loaded extension. See
[RELEASING.md](RELEASING.md) to publish a release.
