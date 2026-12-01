---- MODULE Mailbox ----
EXTENDS Naturals, Sequences
CONSTANT FIFO
VARIABLES sent, inbox, delivered
vars == <<sent, inbox, delivered>>
Init == /\ sent = 0 /\ inbox = <<>> /\ delivered = <<>>

\* producer.enqueue: add each numbered job to the end of the inbox.
Enqueue == /\ sent < 2 /\ sent' = sent + 1
           /\ inbox' = Append(inbox, sent') /\ UNCHANGED delivered

\* consumer.flush: take the oldest job, or take the newest when FIFO is off.
Flush == /\ inbox # <<>>
         /\ LET i == IF FIFO THEN 1 ELSE Len(inbox) IN
              /\ delivered' = Append(delivered, inbox[i])
              /\ inbox' = IF FIFO THEN Tail(inbox) ELSE SubSeq(inbox, 1, i - 1)
         /\ UNCHANGED sent

\* consumer.idle: wait after all jobs have been delivered.
Idle == /\ sent = 2 /\ inbox = <<>> /\ UNCHANGED vars
Next == Enqueue \/ Flush \/ Idle
TypeOK == /\ sent \in 0..2 /\ Len(inbox) <= 2 /\ Len(delivered) <= 2
          /\ \A i \in 1..Len(inbox) : inbox[i] \in 1..2
          /\ \A i \in 1..Len(delivered) : delivered[i] \in 1..2
DeliversInOrder == delivered = SubSeq(<<1, 2>>, 1, Len(delivered))
====
