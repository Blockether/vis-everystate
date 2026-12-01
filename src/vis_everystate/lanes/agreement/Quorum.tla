---- MODULE Quorum ----
EXTENDS Naturals, FiniteSets
CONSTANT QuorumSize
Replicas == {"a", "b", "c"}
Values == {"red", "blue"}
VARIABLES vote, committed
vars == <<vote, committed>>
Init == /\ vote = [r \in Replicas |-> "none"] /\ committed = {}

\* replica.persistVote: save one vote for this slot; never replace it.
Vote(r, v) == /\ vote[r] = "none" /\ vote' = [vote EXCEPT ![r] = v]
              /\ UNCHANGED committed

\* coordinator.commit: commit only after enough replicas agree.
Commit(v) == /\ v \notin committed
             /\ Cardinality({r \in Replicas : vote[r] = v}) >= QuorumSize
             /\ committed' = committed \cup {v} /\ UNCHANGED vote

\* coordinator.wait: the process can wait without changing its state.
Idle == UNCHANGED vars
Next == Idle \/ \E v \in Values : Commit(v) \/ (\E r \in Replicas : Vote(r, v))
TypeOK == /\ vote \in [Replicas -> Values \cup {"none"}]
          /\ committed \subseteq Values
OneValuePerSlot == Cardinality(committed) <= 1
====
