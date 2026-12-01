# Recovery-v3 twelve-group metadata selfcheck (unexecuted)

This independent preparation tests the add-only compiler/recovery revision
8227b656 against the frozen original f0fc/595 and e722/853 sources. It does not
promote that revision, bind any production gate, run a builder, qualify the
baseline, or execute compiler queries.

The test body reads only its source and 21 pinned public input files, including
the two actual failure histories and original small compiler evidence. It does
not read the 17 MiB inventory. The actual 3165 selected construction-file rows,
1701 previously read members, 1464 streamed members, 15 hit source texts, db7
configuration and exact five-query probe are retained; irrelevant inventory
envelope entries are explicitly synthetic to exercise the pure validators.
This is a negative-test fixture, not the independent actual compiler admission.

Twelve groups cover the closed 43-origin mapping, exact current-copy identities,
the single unavailable old certificate, full integer stat fields, both unchanged
failure histories, paired baseline delegation, pre-effect None gates, compiler
source/probe coverage and fake live metadata, thirteen fresh phases/inventory
read requirements, the 84 signature and ABI metadata relationships, input drift,
and explicit version/claim scope. A synthetic positive construction control
must pass before any negative is counted. Rejections must be ValueError; assertion
sentinels and unexpected exceptions are never accepted as negative-test passes.

The baseline pair adapter is explicitly fake and exercises only delegation of
both documents to the fixed qualifier interface. It does not call or import
the real baseline qualifier. Compiler live checks use a fake metadata backend.
Module contents, signature checks, ABI checks and current tool binary contents
are not read or executed. Test-only AST namespaces may bind synthetic identities;
the production source files and constants remain unchanged.

A permanent audit hook plus Popen sentinel forbids all child processes, writes
and unknown file opens inside the body. Protected production work/claim/result
paths must remain absent. All 21 original inputs plus the test source are read
before and after with raw hashes and complete nine-integer stat equality.
Python optimization must be exactly zero. Nanoseconds stay Python integers.
Only the parent starts one real Python test body and proves exit/wait/reap,
ECHILD and absent PID. That execution is distinguished from the fake adapters.

The parent reuses unchanged ContinuationRunner and private-draft publication
AST from the frozen producer in a separate harness namespace. The body deadline
is 180 s, child timeout 210 s, total parent 240 s and log limit 1 MiB. The 12 GiB
floor remains. A durable host client may allow 420 s for Docker startup and
cleanup. No old lifecycle matrix is repeated. Sources are fixed and preserved
on failure; the unique actual selfcheck is not yet authorized or run.

C1 preparation:
  /build-hwen-91bf/hwen-control-recovery-01/hwen-continuation03-metadata-preparation01
Future independent work:
  /build-hwen-91bf/hwen-control-recovery-01/hwen-continuation03-metadata-selfcheck-01

The exact child JSON will be result.json. The parent's build-result.json is
only a metadata execution receipt, never a kernel build qualification. The
metadata-tests.log preserves original stdout. An unsuccessful or partially
published attempt is retained; no automatic retry or assertion relaxation.
