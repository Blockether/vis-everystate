---- MODULE Counter ----
EXTENDS Naturals, FiniteSets
CONSTANT Atomic
Workers == {"left", "right"}
Unread == 2  \* A worker reads only before the second commit.
VARIABLES count, saved, done
vars == <<count, saved, done>>
Init == /\ count = 0 /\ saved = [w \in Workers |-> Unread] /\ done = {}

\* increment.read: save the current value without holding a lock.
Read(w) == /\ ~Atomic /\ w \notin done /\ saved[w] = Unread
           /\ saved' = [saved EXCEPT ![w] = count]
           /\ UNCHANGED <<count, done>>

\* increment.commit: use an atomic increment, or write the saved value plus one.
Commit(w) == /\ w \notin done /\ (Atomic \/ saved[w] # Unread)
             /\ count' = (IF Atomic THEN count ELSE saved[w]) + 1
             /\ done' = done \cup {w} /\ UNCHANGED saved

\* join: both workers have finished.
Idle == /\ done = Workers /\ UNCHANGED vars
Next == Idle \/ \E w \in Workers : Read(w) \/ Commit(w)
TypeOK == /\ count \in 0..2 /\ saved \in [Workers -> (0..Unread)]
          /\ done \subseteq Workers
EveryCommitCounts == count = Cardinality(done)
====
