# Current-C1 compiler closure: one-shot host execution preparation

This template is prepared, not executed. It is for the already running fixed
C1 instance only. It is not live compiler qualification for a new SSD container.

The constructor source is the reviewed 17,022-byte ca3077a3fc363b7ed73e67e8f38679eade4f9a3bd66a3b00a0a12fc154c15f28.
Its private work is CONTROL/hwen-compiler-closure-construction01; its sole
canonical publication is CONTROL/compiler-closure.json. Both remain fresh
requirements enforced by the constructor. This host also uses an exclusive
execution-start marker and refuses pre-existing result/log/capture paths.

The actual baseline-recovery attempt01 failed its first source-verification
phase. This constructor does not call that qualifier or change its receipts.
The formal f0 producer and 595 outer, all four None gates, and the source
promotion proposal remain unchanged.

## Bounds and reuse

Constructor total budget: 180 seconds, no children, 12 GiB floor.
Docker constructor client: 300 seconds.
Whole host controller: 480 seconds, enforced together with each child budget.
Container inspections: at most 45 seconds each.
Read-only capture client: at most 120 seconds; capture body checks 90 seconds.

The original compiler-only host run/wait/reap, TERM5/KILL5, PID ownership,
source identity and final receipt logic are reused. The helper AST comparison
is in ast-reuse.json. A timed-out Docker client is reported as requiring
inspection of remote state; killing a client is not claimed to have reaped
a remote process. No automatic retry occurs.

Only three originals are retained: the C1 canonical closure, the C1
constructor build-result, and the original doesvm-host constructor stdout.
Each is at most 1 MiB, combined at most 3 MiB. The C1 files retain their
C1 path/full9stat in the capture record. Their host copies have separate
descriptors. The host stdout is explicitly a host-namespace object.

## Success requires all boundaries

- Exact canonical closure: 10,058 bytes /
  d95416b747a11486e5696c7929504b6c194a3a9447a86e0fbb4db87ba4691c28.
- Original constructor receipt complete/passed, no cancellation, elapsed
  below 180 seconds, commands empty, no-child ECHILD before/after, zero
  forbidden audit counts and all scope flags false.
- Canonical bytes and full9stat equal the constructor's publication
  descriptor; nlink is one. Its eleven evidence descriptors match the
  validated closure and remain equal at the final boundary.
- Constructor sources and actual admission inputs remain unchanged.
- Exact C1 ID/name/image/running instance are equal before and after.
- All four actual host clients exit 0 and have explicit wait/reap/ECHILD,
  with no forced cleanup. The constructor stdout and terminal receipt agree.

A nonzero constructor, incomplete/missing receipt, bad capture, changed
instance or late cancellation is retained as failure. A possibly published
closure is not relabelled qualified by the host. No failed result is overwritten
or retried.

## Exact future command — root authorization still required

```sh
PYTHONOPTIMIZE=0 python3 -B /home/ezra/tmp/tb371fc-publish-91bf/hwen-compiler-closure-construction01-host/run.py
```

run.py: 12074 bytes / 178f6574fc0f2b296aae85b1bde7d50d7761c244cc69964edf92732cda16ba18
capture.py: 1771 bytes / 3ae72b2ce2faa0410f0d0f411dccc28de60859b94284dcdd92b447bfcb7ee647

The root can launch this once in a durable tmux wrapper after reviewing the
prepared source. This preparation does not start the controller or a C1
command.
