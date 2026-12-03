---
name: formal-verification
description: "Check a design with TLA+ in Vis. Find lost updates, duplicate effects, stale writes, bad workflow steps or work that never finishes, and compare a recorded run with a model."
---

# Formal verification with everystate

A model checker explores every state that a model can reach. Use it when the question is: **can these steps happen in an order that breaks a promise?** Tests rarely find these bugs, because they need an unlucky order.

Use `await tla.check("Model.tla")` in Python or `(tla/check "Model.tla")` in Babashka.
The examples below use Python syntax. In Babashka, put optional arguments in a final map.
For example, use `(tla/conform "Model.tla" "run.jsonl" {:hidden 1})`.

## Method

1. **Name the promise.** One sentence that must always hold ("each increment counts once") or must eventually happen ("each job finishes").
2. **Model the steps.** One variable for each piece of state that can affect the promise. One action for each step that other work can come between. Name the code line in a comment above each action.
3. **Check.** `await tla.check("Model.tla")`. The `.cfg` with the same name is the default. Retell a failure from `verdict.story` in the terms of the code, and check each step against the code.
4. **Break it on purpose.** Before you trust a pass, change the model the way the code could be wrong (remove a guard, split a step, drop a retry check) and see the same promise fail. Never weaken the promise to get a pass.
5. **Report the scope.** The verdict, the promise, the bounds and the assumptions. A pass holds only for the model at those bounds.

## Modeling rules

- **A read and a write are two actions**, unless no relevant step can occur between them, for example when one lock covers both.
- **Faults are actions**: a lost message, a timeout, a crash, a retry. Leave out a fault only if it cannot affect the promise. A timeout does not stop the remote work, and a local transaction does not make a call to another system atomic.
- **A promise about a step is an invariant on a record of it.** For example, to check "only the current lease holder writes", record in the write action whether the writer's token equals the lease token at that step, and check that no write records a mismatch.
- **Small bounds.** Start with two or three workers or requests. Put them in the `.cfg` as `CONSTANT`s.
- **`TypeOK` first.** It catches model mistakes early.
- **`INVARIANT`** for what holds in every state. **`PROPERTY`** for what must happen, such as `\A j \in Jobs : (state[j] = "pending") ~> (state[j] = "done")`. Check it with `SPECIFICATION Spec`. Without fairness, a run can stay in any reachable state forever, so a property that still needs a step fails also on a correct model. Add fairness only on the step that the real system guarantees, for example `Spec == Init /\ [][Next]_vars /\ WF_vars(Dispatch)`. Weak fairness forces a step only when it stays enabled, so a step that a crash can interrupt again and again is not forced. `WF_vars(Next)` is not enough: another step can run forever and starve `Dispatch`. Report the fairness as an assumption. To break it on purpose, keep the fairness and change the step, for example so that it can skip a job.
- **Deadlock.** A state with no enabled step is reported. When finished is a valid end, add `Done == Finished /\ UNCHANGED vars` to `Next`. `deadlock=False` turns off only the deadlock check: a model that stops too early passes if no other check catches it.

## Example: a lost update

Two workers run `x = counter.get()`, then `counter.set(x + 1)`. `Counter.tla`:

```tla
---- MODULE Counter ----
EXTENDS Naturals, FiniteSets
CONSTANT Workers
VARIABLES count, pc, saved
vars == <<count, pc, saved>>

Init == /\ count = 0
        /\ pc = [w \in Workers |-> "read"]
        /\ saved = [w \in Workers |-> 0]

\* worker.increment(), line 1: x = counter.get()
Read(w) == /\ pc[w] = "read"
           /\ saved' = [saved EXCEPT ![w] = count]
           /\ pc' = [pc EXCEPT ![w] = "write"]
           /\ UNCHANGED count

\* worker.increment(), line 2: counter.set(x + 1)
Write(w) == /\ pc[w] = "write"
            /\ count' = saved[w] + 1
            /\ pc' = [pc EXCEPT ![w] = "done"]
            /\ UNCHANGED saved

Finished == \A w \in Workers : pc[w] = "done"
Done == Finished /\ UNCHANGED vars
Next == Done \/ \E w \in Workers : Read(w) \/ Write(w)

TypeOK == /\ count \in 0..Cardinality(Workers)
          /\ pc \in [Workers -> {"read", "write", "done"}]
          /\ saved \in [Workers -> 0..Cardinality(Workers)]
NoLostUpdate == Finished => count = Cardinality(Workers)
====
```

`Counter.cfg`:

```cfg
INIT Init
NEXT Next
CONSTANT Workers = {w1, w2}
INVARIANT TypeOK
INVARIANT NoLostUpdate
```

`await tla.check("Counter.tla")` gives:

```text
FAILED: invariant NoLostUpdate is violated after 4 steps
...
2. Read(w1): pc ...
3. Read(w2): pc ...
4. Write(w1): pc ..., count 0 → 1
5. Write(w2): pc ...
```

Both workers read 0, so the second write also stores 1. The fix in the code is to hold one lock from the read through the write. Model it as one action, in place of `Read`, `Write` and the old `Next`, and check it with the same `Counter.cfg`:

```tla
\* worker.increment() under counter.lock
Increment(w) == /\ pc[w] = "read"
                /\ count' = count + 1
                /\ pc' = [pc EXCEPT ![w] = "done"]
                /\ UNCHANGED saved

Next == Done \/ \E w \in Workers : Increment(w)
```

Now the check passes for two workers. The split model is the proof that the check can fail.

## Read the verdict

| Start of `verdict.headline` | Meaning |
| --- | --- |
| `PASSED` | Every reachable state was checked and no property failed. |
| `FAILED` | An invariant, a property, an assumption or the deadlock check failed. When there is a counterexample, `story` retells it, `trace` has each state as plain data and `mermaid` draws it. A liveness story ends with `↺`: the cycle that can repeat forever, or the state where the run can stay. |
| `INCOMPLETE` | The search stopped early, for example at `TLCSet("exit", TRUE)`. It is not a pass. |
| `NOT CHECKED` | No state satisfies the initial conditions. Check `Init` and the configuration. |
| `ERROR` | The model does not parse or evaluate. Read `message` and `location`. |

`config` is a `.cfg` path or the `.cfg` text (more than one line). `tla.diagram(spec, variables=["phase"])` draws the state graph as Mermaid, to review a workflow with its owners. `tla.pcal(spec)` translates a PlusCal algorithm into TLA+ in place.

## Record a run

`tla.conform(spec, trace)` checks that a recorded run of the real code matches a finite run of the model. A trace is JSON Lines, one observation on each line:

| Key | Value |
| --- | --- |
| `action` | The model action that occurred. Leave it out to let any action match. |
| `params` | The arguments of that action, in parameter order, such as `["w1"]` for `Increment(w)` in `\E w \in Workers : Increment(w)`. |
| `state` | Model variables **after** the step. A variable that you leave out can have any value. |

Log the initial values on line 1 with no action. If line 1 names an action, it is a step, and the checker finds an initial state before it. Each later line is one step. Other keys, such as `seq` or `time`, are ignored. Write a set as an array in any order, a record or function as an object with all keys as strings (add `"...": 0` to let the other keys have any value), and a model value as its name. A number must have an integer value to match the model, such as `1` or `1.0`. `trace.schema.json` in the extension package checks the shape of one line, not whether its values match the model.

Call `observe` where the step takes effect, after the change. It writes only when `TLA_TRACE` names a file, and it appends, so start each run with a new file:

```python
import json, os

def observe(action=None, params=None, **state):
    if path := os.environ.get("TLA_TRACE"):
        with open(path, "a", encoding="utf-8") as f:
            row = {"action": action, "params": params, "state": state}
            f.write(json.dumps(row, default=list, allow_nan=False) + "\n")
```

In another language, append the same JSON object. For the fixed counter: `observe(count=0)` before the workers start, then `observe("Increment", [worker_id], count=counter.get())` after the increment and before the lock is released, with the ids `w1` and `w2`. Run the test with `TLA_TRACE=run.jsonl`, then `await tla.conform("Counter.tla", "run.jsonl")`. A run that logs `count=1` twice fails at line 3. If the logging is correct, the code still loses an update.

With many threads or processes, the file order must be the order in which the steps took effect:

- **Shared lock:** call `observe` before you release the lock that makes the step take effect.
- **Transactions:** record a step only after its commit, in commit order. A line written inside a transaction stays after a rollback.
- **Many writers:** give each line a `"seq"` from one source of order and sort all lines by `seq` before `tla.conform`. Clocks of different machines do not give a reliable order.
- **Partial views:** a process leaves out the variables that it does not know.
- **Unlogged steps:** `tla.conform(spec, trace, hidden=N)` lets up to `N` unlogged steps occur before each line.

## Limits

- A pass covers the model at its bounds, not all inputs and not the code.
- A liveness pass holds only under the fairness in the model. Check that the real system gives it.
- A conforming trace covers only that run. Put the check in a test that exercises the failure paths.
