---- MODULE FencedWrite ----
EXTENDS Naturals
CONSTANT Fenced
VARIABLES epoch, token, lastWrite, resumed
vars == <<epoch, token, lastWrite, resumed>>
Init == /\ epoch = 0 /\ token = 0 /\ lastWrite = 0 /\ resumed = FALSE

\* first.acquireThenPause: a worker keeps token 1 while it is paused.
Pause == /\ epoch = 0 /\ epoch' = 1 /\ token' = epoch'
         /\ UNCHANGED <<lastWrite, resumed>>

\* second.acquire: replace the expired lease with token 2.
Replace == /\ epoch = 1 /\ epoch' = 2
           /\ UNCHANGED <<token, lastWrite, resumed>>

\* second.write: the current holder writes with token 2.
Write == /\ epoch = 2 /\ lastWrite # epoch /\ lastWrite' = epoch
         /\ UNCHANGED <<epoch, token, resumed>>

\* first.resumeAndWrite: the store rejects an old token only if it fences writes.
Resume == /\ epoch = 2 /\ ~resumed /\ resumed' = TRUE
          /\ lastWrite' = IF ~Fenced \/ token = epoch THEN token ELSE lastWrite
          /\ UNCHANGED <<epoch, token>>

\* second.wait: keep the current lease after the first worker returns.
Idle == /\ resumed /\ UNCHANGED vars
Next == Pause \/ Replace \/ Write \/ Resume \/ Idle
TypeOK == /\ epoch \in 0..2 /\ token \in 0..2
          /\ lastWrite \in 0..2 /\ resumed \in BOOLEAN
OnlyCurrentLeaseWrites == lastWrite = 0 \/ lastWrite = epoch
====
