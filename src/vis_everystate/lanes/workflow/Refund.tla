---- MODULE Refund ----
CONSTANT NeedsReview
VARIABLES phase, reviewed
vars == <<phase, reviewed>>
Init == /\ phase = "new" /\ reviewed = FALSE

\* support.submit: send a new refund request to the review queue.
Submit == /\ phase = "new" /\ phase' = "pending" /\ UNCHANGED reviewed

\* manager.approve: record a decision on a pending request.
Approve == /\ phase = "pending" /\ phase' = "approved" /\ reviewed' = TRUE

\* payments.issue: pay only approved requests when the review guard is on.
Pay == /\ (phase = "approved" \/ (~NeedsReview /\ phase = "pending"))
       /\ phase' = "paid" /\ UNCHANGED reviewed

\* support.cancel: close a pending request without a payment.
Cancel == /\ phase = "pending" /\ phase' = "canceled" /\ UNCHANGED reviewed

\* support.archive: keep the final decision.
Idle == /\ phase \in {"paid", "canceled"} /\ UNCHANGED vars
Next == Submit \/ Approve \/ Pay \/ Cancel \/ Idle
TypeOK == /\ phase \in {"new", "pending", "approved", "paid", "canceled"}
          /\ reviewed \in BOOLEAN
PayOnlyAfterReview == phase = "paid" => reviewed
====
