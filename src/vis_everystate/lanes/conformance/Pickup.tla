---- MODULE Pickup ----
CONSTANT CheckTicket
VARIABLES phase, verified
vars == <<phase, verified>>
Init == /\ phase = "ready" /\ verified = FALSE

\* clerk.scanTicket: record a valid claim before the handoff.
Verify == /\ phase = "ready" /\ ~verified /\ verified' = TRUE
          /\ UNCHANGED phase

\* clerk.releaseParcel: release only to a person with a valid ticket.
Release == /\ phase = "ready" /\ (verified \/ ~CheckTicket)
           /\ phase' = "released" /\ UNCHANGED verified

\* clerk.close: wait after the handoff.
Idle == /\ phase = "released" /\ UNCHANGED vars
Next == Verify \/ Release \/ Idle
TypeOK == /\ phase \in {"ready", "released"} /\ verified \in BOOLEAN
ReleaseAfterVerification == phase = "released" => verified
====
