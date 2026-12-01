---
name: formal-verification
description: "Check a design with TLA+ in Vis. Find duplicate effects, lost updates, stale lease writes, order violations, invalid workflow steps, conflicting commits, or jobs that never finish. Use this skill to turn a story into a state graph or compare a recorded run with a model."
---

# Formal verification with everystate

A model checker explores the orders of steps allowed by a model. Use it when the question is: **Can these steps happen in an order that breaks a promise?**

## Method

1. **Name the promise.** Read the code or design. Write one sentence that says what must always hold or what must eventually happen. Choose the lane that matches the failure you want to find.
2. **Model the steps.** Give each relevant piece of state a variable. Use one action for each step that other work can interrupt or follow. Keep a read and a write separate unless a lock or transaction makes them atomic. Include loss, timeouts, crashes, and retries when they affect the promise. Name the code step in each action's comment.
3. **Set the bounds.** Start with two or three workers or requests. Put the bounds in the `.cfg` when they need to vary. Start with a `TypeOK` invariant. Add an `INVARIANT` for a claim that must hold in every state or a `PROPERTY` for a claim about a run. For progress, state the fairness assumption that the implementation must meet.
4. **Check and retell.** Call `await tla.check(spec)`. Without a `config` argument, the tool uses the `.cfg` with the same base name. Read the verdict first. Use the trace, story, and Mermaid diagram to tell what happened in the terms of the code. Check each step against the implementation. A wrong step can reveal a bug in the code or a mistake in the model.
5. **See it fail.** Remove a guard, split an atomic step, or make another change that represents a possible bug. Check the mutant and confirm that it violates the named promise. Keep that configuration. Do not weaken the promise or remove valid behavior to make a check pass. Do not change product code unless asked.
6. **Report the scope.** Give the result, property, bounds, and assumptions. State whether the checker finished the search and whether the model had any initial states. For a useful counterexample, give the steps and the first broken promise. Save models that you intend to rerun next to the code, with the run command, the action-to-code map, and the commit you compared them with.

## Choose a lane

Choose **conformance** if you already have a run to check. Otherwise start with the row for the promise you want to test. For a design with several promises, use more than one lane: for example, use **retry** for “never charge twice” and **liveness** for “eventually tell the client what happened.”

| Lane | When you see | Promise | Model | Check | See it fail |
| --- | --- | --- | --- | --- | --- |
| Retry | Lost replies, retries with the same key | A key causes at most one charge | Pending sends, applied effects, confirmation | `INVARIANT ChargedAtMostOnce` | Process the same key twice |
| Race | Concurrent read then write | Each completed increment counts once | A saved read per worker and a shared write | `INVARIANT EveryCommitCounts` | Split the atomic increment |
| Lease | An expired holder can resume | An old token cannot write after replacement | Lease epoch, held token, and store writes | `INVARIANT OnlyCurrentLeaseWrites` | Accept a stale token |
| Queue | Out-of-order delivery, batch flush | Jobs arrive in send order | Inbox sequence and delivered prefix | `INVARIANT DeliversInOrder` | Take the newest job first |
| Workflow | A story with approval or cancellation | Payment follows review | Phases, guards, and review state | `INVARIANT PayOnlyAfterReview` | Pay from the review queue |
| Agreement | Quorums or conflicting decisions | A slot has one committed value | Votes per replica and commit quorums | `INVARIANT OneValuePerSlot` | Accept one vote as a quorum |
| Liveness | Work can stay pending forever | A pending job eventually finishes | An enabled action and its fairness assumption | `PROPERTY JobFinishes` | Let the scheduler ignore it forever |
| Conformance | A log to compare with a model | The recorded release follows verification | Ordered observations with action names and state | `tla.conform`; `INVARIANT ReleaseAfterVerification` for the model | Record release before verification and test the same missing guard in the model |

Use `await tla.lanes()` to get this matrix as data, with search signals, bounds, and example paths.

## Run the examples

Each example has a model, its default configuration, and a second configuration with one change. The default checks the promise. The second must fail. `tla.example` copies the files into the directory you give it. Run the calls below in a Vis Python block.

### Retries and duplicate effects (`retry`)

The model has one request key and at most two sends. In the broken run, both sends reach the server before the client sees a reply. The second delivery causes the second charge.

```python
await tla.example("retry", "models/retry")
await tla.check("models/retry/Charge.tla")
await tla.check("models/retry/Charge.tla", config="models/retry/ChargeBroken.cfg")
```

### Shared-state races (`race`)

Both workers can read zero before either writes. Each then writes one. The invariant compares the actual counter to the number of completed increments.

```python
await tla.example("race", "models/race")
await tla.check("models/race/Counter.tla")
await tla.check("models/race/Counter.tla", config="models/race/CounterBroken.cfg")
```

### Leases and stale writers (`lease`)

Expiry alone does not stop a paused worker from writing. The store must compare its token to the current epoch. The broken run shows an old token writing after replacement.

```python
await tla.example("lease", "models/lease")
await tla.check("models/lease/FencedWrite.tla")
await tla.check("models/lease/FencedWrite.tla", config="models/lease/FencedWriteBroken.cfg")
```

### Queues and message order (`queue`)

Enqueue two jobs before a flush. Taking the newest first violates the delivered prefix at once. This example checks order. Add drop and replay actions if your real queue can lose or repeat messages.

```python
await tla.example("queue", "models/queue")
await tla.check("models/queue/Mailbox.tla")
await tla.check("models/queue/Mailbox.tla", config="models/queue/MailboxBroken.cfg")
```

### Workflows from a story (`workflow`)

Start the story with “support submits, a manager approves, and payments pays.” Write one action per verb. Add cancellation as a separate path. Check that payment needs review, then use the diagram to review the paths with the people who own the workflow.

```python
await tla.example("workflow", "models/workflow")
await tla.check("models/workflow/Refund.tla")
await tla.check("models/workflow/Refund.tla", config="models/workflow/RefundBroken.cfg")
await tla.diagram("models/workflow/Refund.tla")
```

### Distributed agreement (`agreement`)

Two votes out of three guarantee that any two quorums share a replica. Each replica votes only once in this model. If one vote is enough, two separate replicas can authorize two different values.

```python
await tla.example("agreement", "models/agreement")
await tla.check("models/agreement/Quorum.tla")
await tla.check("models/agreement/Quorum.tla", config="models/agreement/QuorumBroken.cfg")
```

### Progress and fairness (`liveness`)

Weak fairness requires dispatch to run if it stays enabled. Without that assumption, the counterexample stays in the pending state forever. Read the repeating part of the trace, not just its last state.

```python
await tla.example("liveness", "models/liveness")
await tla.check("models/liveness/Dispatch.tla")
await tla.check("models/liveness/Dispatch.tla", config="models/liveness/DispatchBroken.cfg")
```

### Recorded runs (`conformance`)

Record the initial state, then one JSON line per step where the change takes effect. Use the model action name and the state values **after** the step. Include the variables that the promise uses; omitted variables remain unconstrained. [Record a run](#record-a-run) gives the format and a logger for each language.

```python
await tla.example("conformance", "models/conformance")
await tla.check("models/conformance/Pickup.tla")
await tla.check("models/conformance/Pickup.tla", config="models/conformance/PickupBroken.cfg")
await tla.conform("models/conformance/Pickup.tla", "models/conformance/pickup-ok.jsonl")
await tla.conform("models/conformance/Pickup.tla", "models/conformance/pickup-bypass.jsonl")
```

The first trace conforms. The second fails at line 2 because `Release` is not enabled. Keep the observations in the order the steps took effect. On a mismatch, check the code, the log, and the model before you change any of them.

## Record a run

A trace is JSON Lines: one observation on each line. `trace.schema.json` in the `conformance` example is the JSON Schema of one line.

| Key | Value |
| --- | --- |
| `action` | The name of the model action that occurred. Leave it out to let any action match. |
| `params` | The arguments of that action: an array in parameter order, or an object by parameter name. It needs `action`. Use it only for an action that the model takes with fixed arguments, such as `Handle(i)` in `\E i \in Ids : Handle(i)`. |
| `state` | Model variables and their values **after** the step. A variable that you leave out can have any value. |

The first line gives the initial state. If it names an action, the initial state is not logged. With `hidden=N`, the first state can also be up to `N` steps after an initial state. Every later line is one step. The checker ignores other keys, such as `seq` or `time`, and lines without `action`, `params` and `state`. A trace needs at least one line that it does not ignore.

The model value decides how a JSON value is read:

| Model value | JSON |
| --- | --- |
| Boolean, integer, string | `true`, `1` (also `1.0`), `"text"` |
| Model value | its name: `"a"` |
| Sequence | an array in order, or `{"1": .., "2": ..}` |
| Set | an array of the same size, in any order |
| Record | an object with all fields |
| Function with string, model value or integer keys | an object with all keys, written as strings: `{"0": 0, "5": 50}` |

Add `"...": 0` to a record or function object to let the other keys have any value. The key `"..."` is reserved, so a function key named `...` cannot be observed. `null` and `1.5` match no value.

Call `observe` where the step takes effect, after the change, with the model's action name and variable names. It writes only when `TLA_TRACE` names a file. Each snippet appends one JSON line, so start each run with a new file. The Python, TypeScript, Clojure and Java snippets write sets as arrays. In Go and Rust, pass a set as a slice or array.

Python:

```python
import json, os

def observe(action=None, **state):
    if path := os.environ.get("TLA_TRACE"):
        with open(path, "a", encoding="utf-8") as f:
            f.write(json.dumps({"action": action, "state": state}, default=list) + "\n")
```

TypeScript or JavaScript (Node.js):

```ts
import { appendFileSync } from "node:fs";

export function observe(action: string | null, state: Record<string, unknown>) {
  const path = process.env.TLA_TRACE;
  const sets = (_: string, v: unknown) => (v instanceof Set ? [...v] : v);
  if (path) appendFileSync(path, JSON.stringify({ action, state }, sets) + "\n");
}
```

Clojure (`org.clojure/data.json`; keywords become strings):

```clojure
(require '[clojure.data.json :as json])

(defn observe [action state]
  (when-let [path (System/getenv "TLA_TRACE")]
    (when (seq path)
      (spit path (str (json/write-str {:action action :state state}) "\n") :append true))))
```

Go:

```go
func Observe(action string, state map[string]any) {
	path := os.Getenv("TLA_TRACE")
	if path == "" {
		return
	}
	o := map[string]any{"state": state}
	if action != "" {
		o["action"] = action
	}
	line, _ := json.Marshal(o)
	if f, err := os.OpenFile(path, os.O_APPEND|os.O_CREATE|os.O_WRONLY, 0o644); err == nil {
		defer f.Close()
		f.Write(append(line, '\n'))
	}
}
```

Rust (`serde_json`):

```rust
use std::io::Write;

pub fn observe(action: Option<&str>, state: serde_json::Value) {
    let Ok(path) = std::env::var("TLA_TRACE") else { return };
    if path.is_empty() {
        return;
    }
    let line = serde_json::json!({ "action": action, "state": state });
    if let Ok(mut f) = std::fs::OpenOptions::new().create(true).append(true).open(path) {
        let _ = writeln!(f, "{line}");
    }
}
```

Java (Jackson):

```java
static final ObjectMapper JSON = new ObjectMapper();

static void observe(String action, Map<String, Object> state) throws IOException {
    String path = System.getenv("TLA_TRACE");
    if (path == null || path.isEmpty()) return;
    Map<String, Object> o = new HashMap<>();
    o.put("action", action);
    o.put("state", state);
    Files.writeString(Path.of(path), JSON.writeValueAsString(o) + "\n",
        StandardOpenOption.CREATE, StandardOpenOption.APPEND);
}
```

For the `Pickup` example, the calls are `observe(None, phase="ready", verified=False)`, `observe("Verify", phase="ready", verified=True)` and `observe("Release", phase="released", verified=True)`. Run the test with `TLA_TRACE=run.jsonl`, then call `await tla.conform("Pickup.tla", "run.jsonl")`.

### Many threads or processes

The checker reads the lines in file order, so that order must be the order in which the steps took effect.

- **One writer.** For an in-memory step, call `observe` inside the lock that makes the step take effect. Then the file order is the effect order.
- **Transactions.** Record a step only after its transaction commits. A line that you write inside the transaction stays after a rollback. Take the order from the commit order, for example a log sequence number or a change-data stream. A sequence number that you take before the commit can be in a different order than the commits.
- **Many writers.** Give each line a `"seq"` from that one source of order. Each process writes its own file. Sort all lines by `seq` before `tla.conform`. Timestamps from different machines do not give a reliable order.
- **Partial views.** A process that does not know a variable leaves it out of `state`.
- **Unlogged steps.** If some steps do not write a line, call `tla.conform(spec, trace, hidden=N)`. Up to `N` unlogged steps can then occur before each line. A larger `N` searches more states and accepts more runs.

## Limits

- A completed search checks the model at the configured bounds, not all inputs or the product code. A check that stops early or starts with no states is not evidence that the design keeps the promise.
- A liveness result holds under the fairness assumptions in the model. Check that the real scheduler or protocol provides them.
- A conforming trace covers only that recorded run and the observations it includes. Put the check in an integration test that exercises the failure paths.
- Request a whole graph when you need to inspect states and transitions, not for every check. A Mermaid diagram can show a witness or a view of the graph; use the verdict to decide whether the search finished.
