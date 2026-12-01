---- MODULE Dispatch ----
CONSTANT FairDispatch
VARIABLE job
Init == job = "pending"

\* runner.dispatch: start the pending job when the runner gets a turn.
Dispatch == /\ job = "pending" /\ job' = "done"

\* runner.poll: the runner does not have to dispatch on every turn.
Idle == UNCHANGED job
Next == Dispatch \/ Idle
Spec == /\ Init /\ [][Next]_job
        /\ (FairDispatch => WF_job(Dispatch))
TypeOK == job \in {"pending", "done"}
JobFinishes == <>(job = "done")
====
