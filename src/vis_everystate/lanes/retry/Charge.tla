---- MODULE Charge ----
EXTENDS Naturals
CONSTANTS MaxSends, Idempotent
VARIABLES sent, pending, charges, confirmed
vars == <<sent, pending, charges, confirmed>>

Init == /\ sent = 0 /\ pending = 0 /\ charges = 0 /\ confirmed = FALSE

\* client.sendCharge: send the same request key after a timeout.
Send == /\ ~confirmed /\ sent < MaxSends
        /\ sent' = sent + 1 /\ pending' = pending + 1
        /\ UNCHANGED <<charges, confirmed>>

\* server.handleCharge: process a request; the reply need not reach the client.
Handle == /\ pending > 0
          /\ pending' = pending - 1
          /\ charges' = IF Idempotent /\ charges > 0 THEN charges ELSE charges + 1
          /\ UNCHANGED <<sent, confirmed>>

\* client.acceptReply: a reply confirms the charge and stops new sends.
Receive == /\ charges > 0 /\ ~confirmed /\ confirmed' = TRUE
           /\ UNCHANGED <<sent, pending, charges>>

\* client.idle: wait when there is no more work.
Idle == /\ confirmed /\ pending = 0 /\ UNCHANGED vars
Next == Send \/ Handle \/ Receive \/ Idle
TypeOK == /\ sent \in 0..MaxSends /\ pending \in 0..MaxSends
          /\ charges \in 0..MaxSends /\ confirmed \in BOOLEAN
ChargedAtMostOnce == charges <= 1
====
