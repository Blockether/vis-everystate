# vis-everystate

Ask whether a design can break its promise, and get the exact run that breaks it.

vis-everystate gives the agent in [Vis](https://github.com/Blockether/vis) a TLA+ model checker,
[everystate](https://github.com/Blockether/everystate), that runs inside the extension process,
without Java. A TLA+ model describes a system as states and the steps that change them. The agent
turns your design into a small model, checks every order of steps, and retells a failure step by
step in the terms of your code.

```text
FAILED: invariant ChargedAtMostOnce is violated after 4 steps (7 distinct states, 8 generated, depth 5).

1. Start: pending = 0, sent = 0, confirmed = FALSE, charges = 0
2. Send: pending 0 → 1, sent 0 → 1
3. Send: pending 1 → 2, sent 1 → 2
4. Handle: pending 2 → 1, charges 0 → 1
5. Handle: pending 1 → 0, charges 1 → 2
```

The client sent the same request twice before the first reply came back. The server handled both
and charged twice. The same check, with idempotent handling turned on, covers all 9 reachable
states and passes.

## Install

```bash
vis-agent extension install blockether/vis-everystate --global --trust
```

Then run `/reload` in Vis. Vis installs the prebuilt everystate wheel for your platform:

| Platform | Requirement |
| --- | --- |
| macOS, Apple silicon | macOS 11 or later |
| Linux x86_64 | glibc 2.35 or later (Ubuntu 22.04, Debian 12, Fedora 36) |
| Linux arm64 | glibc 2.35 or later |
| Windows x64 | Windows 10 or later |

## Pick a lane

Each lane is one kind of bug that tests rarely find, because it needs an unlucky order of
events. Each lane comes with a model that passes and a mutant that fails, so you can see the bug
before you look for it in your own design.

| Lane | When you see | The promise | The mutant that breaks it |
| --- | --- | --- | --- |
| `retry` | lost replies, retries with the same key | a key causes at most one charge | process the same key twice |
| `race` | read, then write, on shared state | each completed increment counts once | split the atomic increment |
| `lease` | an expired holder can wake up | an old token cannot write after replacement | accept a stale token |
| `queue` | batch flushes, out-of-order delivery | jobs arrive in send order | take the newest job first |
| `workflow` | a story with approvals and cancels | payment only follows review | pay from the review queue |
| `agreement` | quorums, replicas, split brain | a slot commits one value | accept one vote as a quorum |
| `liveness` | jobs stuck pending forever | a pending job eventually finishes | drop the fairness assumption |
| `conformance` | a production log or test trace | the recorded run is allowed by the model | replay a log that releases the parcel before verification |

```python
await tla.lanes()                                   # the matrix, with signals and bounds
await tla.example("lease", "models/lease")          # copy the model and both configurations
await tla.check("models/lease/FencedWrite.tla")     # passes: the store checks the token
await tla.check("models/lease/FencedWrite.tla",
                config="models/lease/FencedWriteBroken.cfg")   # fails: a stale write lands
```

## Tools

After `tla.example("workflow", "models/workflow")` and `tla.example("conformance", "models/conformance")`:

```python
await tla.check("models/workflow/Refund.tla")                 # verdict, story, trace, Mermaid
await tla.check("models/workflow/Refund.tla",
                config="models/workflow/RefundBroken.cfg")    # another configuration
await tla.diagram("models/workflow/Refund.tla")               # the state graph as Mermaid
await tla.diagram("models/workflow/Refund.tla", variables=["phase"])  # one node per phase
await tla.conform("models/conformance/Pickup.tla",
                  "models/conformance/pickup-ok.jsonl")       # does a recorded run match?
await tla.pcal("models/MyAlgorithm.tla")                      # translate your PlusCal in place
```

Read each verdict from its first word:

- **PASSED**: the search covered every reachable state and no property failed.
- **FAILED**: a property failed. `story` retells the run, `trace` holds every state as plain
  data and `mermaid` draws it. A liveness story ends with the cycle that can repeat forever, or
  the state where the run can stay forever.
- **INCOMPLETE**: the search stopped early. It is not a pass.
- **NOT CHECKED**: the model has no initial state. Fix the model.
- **ERROR**: the model does not parse or evaluate. The message gives the location.

A pass holds for the model at its bounds, for example two workers and two retries. Most
ordering bugs show up at those sizes. The skill tells the agent to make a mutant fail on the
same promise before it reports a pass, so a model that checks nothing is caught early.

## The skill

The extension ships the `formal-verification` skill. It teaches the agent one method: name the
promise, model the steps that can interleave, set small bounds, check, retell the failure, make
the mutant fail, and report the bounds and assumptions. Vis loads it with the extension.

To compare a real run with a model, the skill gives a short `observe` logger for Python,
TypeScript, Clojure, Go, Rust and Java. Each one appends a JSON line only when `TLA_TRACE`
names a file. It also shows how to merge the logs of several processes. The trace format is
in [`trace.schema.json`](src/vis_everystate/lanes/conformance/trace.schema.json).

## Correctness and speed

We cross-checked everystate against TLC 2.19, the reference TLA+ model checker, on 81
configurations from the [TLA+ examples](https://github.com/tlaplus/Examples), six focused cases
and all 16 lane configurations. Verdicts, property names, state counts and counterexample lengths
agree, and the state graphs agree for one and four search threads. On an Apple M-series laptop, a
655,200-state Bakery check takes 1.8 s in process.

## Development

```bash
uv sync
uv run --with pytest pytest tests -q
uv run --with ruff ruff format . && uv run --with ruff ruff check .
```

The tests run every lane through the core API and through the loaded extension. See
[RELEASING.md](RELEASING.md) to publish a release.
