# Tools

```python
await tla.check("models/Counter.tla")                   # verdict, story, trace, Mermaid
await tla.check("models/Counter.tla", config="models/Counter3.cfg")  # another configuration
await tla.diagram("models/Workflow.tla", variables=["phase"])        # the state graph as Mermaid
await tla.conform("models/Counter.tla", "run.jsonl")    # is a recorded run a behaviour of the model?
await tla.pcal("models/MyAlgorithm.tla")                # translate PlusCal into TLA+ in place
```

Without `config`, `tla.check` uses the `.cfg` with the same base name. `config` can also be the
configuration text (more than one line). A pass holds for the model at its bounds, for example two
or three workers. The first word of `verdict.headline` is the result:

- **PASSED**: the search covered every reachable state and no property failed.
- **FAILED**: an invariant, a property or the deadlock check failed. `story` retells the run, `trace` holds every state as plain
  data and `mermaid` draws it. A liveness story ends with the cycle that can repeat forever.
- **INCOMPLETE**: the search stopped early. It is not a pass.
- **NOT CHECKED**: the model has no initial state.
- **ERROR**: the model does not parse or evaluate. The message gives the location.

The extension ships the `formal-verification` skill, and Vis loads it with the extension. It
teaches one method: name the promise, model the steps that can interleave, check, retell the
failure in the terms of the code, break the model on purpose before you trust a pass, and report
the bounds. It has a few modeling rules and one worked example, the lost update above.

To compare a real run with a model, the skill gives a short `observe` logger that appends a JSON
line only when `TLA_TRACE` names a file, and the rules to merge the logs of several processes.
The trace format is in [`trace.schema.json`](src/vis_everystate/trace.schema.json).

