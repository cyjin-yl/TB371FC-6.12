# Actual Docker transport coverage for the HWEN exporter

The three small, real Docker transport cases passed on 2026-11-30. This supplements the exporter's earlier 16 tiny-file tests, whose remote cleanup hook was mocked. The production exporter remains the exact source reviewed at commit 961f148efa6d6ba6f2a162cb3655a4286e34b315, SHA256 2acb93a7bcfadbf65378528323d54ff88ba3773e0f2dd0f9f73a984ac7fdfa29.

This result qualifies the tested transport lifecycle only. PR #50 must remain draft until the real candidate build, matching media construction and four-public-file export pass their own receipt contracts. No completed kernel/media/export or guest result is claimed by this fixture.

## Observed results

| Case | Bytes retained | Docker client exit | Completion and cleanup |
| --- | ---: | ---: | --- |
| normal | 99 | 0 | Actual START, GO and matching DONE; exact bytes/hash; original worker absent after client wait |
| timeout | 17 | 137 | Expected 15-second production phase deadline; no DONE; real remote_stop exited 0; partial prefix retained; original worker absent |
| closed lease | 17 | 1 | Actual Docker stdin EOF reached production check_lease and raised InterruptedError; no DONE; cleanup command exited 0; partial prefix retained; original worker absent |

The timeout worker intentionally ignored its input lease and slept. Production remote_stop therefore exercised its actual observed-PID/start-time/process-group/session guarded termination path. In the lease case the worker exited on EOF; a successful subsequent cleanup command must not be described as proof that it killed an already exited worker.

All 12 local Docker clients were actually reaped, verified by ECHILD: three transport clients, two cleanup clients, three exact-PID absence probes and four container/volume inspect clients. Their exit codes were ten 0s, one expected 137 and one expected 1. The three original worker identities were absent from /proc after client wait; a matching zombie was not accepted as absent.

Every worker emitted one actual post-GO witness through stderr. Each exact six-field witness matched the START PID/start-time token, PGID=SID=PID, case and after-real-GO phase. Production Runner passed that line through unchanged. The absence checks read only /proc/<observed fixture PID>/stat and did not scan or signal other processes.

The fixture took 24.108371458016336 seconds. Its outer wrapper exited 0, was actually waited/reaped, and took 24.608126437000465 seconds. The wrapper did not need forced termination. The timeout case's intentional production remote_stop termination is a separate event.

See the original-byte [fixture result](evidence/ktz8866-hwen-docker-transport/result02.json) and [outer wrapper](evidence/ktz8866-hwen-docker-transport/wrapper02.json). Fixture and production source hashes and the original integer nanosecond metadata matched before and after the run. This is a before/after comparison, not continuous monitoring of every intermediate instant.

## Preserved first attempt and output placement

Attempt 01 did not reach a transport worker. Its initial Docker inspect exited 0, then Runner refused before adding a transport command. The fixture incorrectly indexed the empty command list after catching ValueError, obscuring that original exception with IndexError. The original ValueError text was not retained and is not reconstructed as an observed log message here.

A subsequent readonly sample found 526,385,152 bytes free under HOT, below production Runner's unchanged 1,073,741,824-byte floor. Together with the pinned source and pre-spawn boundary, this supports the low-space admission diagnosis; the original admission error string was not captured. The raw [failed result](evidence/ktz8866-hwen-docker-transport/result01.json), [failed wrapper](evidence/ktz8866-hwen-docker-transport/wrapper01.json), and exact [readonly tool-return text](evidence/ktz8866-hwen-docker-transport/attempt01-space-sample.txt) are preserved. The sample was taken after the failed attempt; its exact UTC time was not recorded in that return.

Revision 02 keeps the production 1 GiB floor. It moves only the small fixture outputs to this independent CT namespace:

    /tank/docker/doescontainer/docker/volumes/qemu-tb371fc-build/_data/continue-91bf/hwen-export-transport-02/ct-run01

Before creating it, the fixture validates the actual named Docker volume, exact mountpoint, canonical parent, absence of the new namespace and available space. It rechecks the container and volume identities after the run. It does not overwrite or remove any earlier attempt or formal native/media directory.

The worker emits its identity witness through the unique HWEN_FIXTURE_WITNESS stderr prefix, avoiding a dependency on writable HOT paths. A pre-spawn refusal now saves the original ValueError and explicit no-child/no-authorization facts and fails immediately. The original failed attempt remains intact.

## Exact executed code and isolation

The archived [fixture](evidence/ktz8866-hwen-docker-transport/transport-fixture02.py) is the exact 18,448-byte executed source, SHA256 7b36790e6a36626458244703dda26024279b5607e0d3a5bccaddbb01119b5548. The [wrapper](evidence/ktz8866-hwen-docker-transport/transport-wrapper02.py) is the exact 5,019-byte outer source, SHA256 9f12dc6e6738a686e0c08f0ad8cbfb5c5af7ed4146c0e7f4fa86e815d89c8b9a.

All development occurred in the Linux Docker. The actual execution was CT-host orchestration using this command:

    python3 -B -O /tank/hot/tb371fc-build-20261123/continue-91bf-linux/hwen-export-transport-02/transport_fixture.py --execute-fixture --harness-sha256 7b36790e6a36626458244703dda26024279b5607e0d3a5bccaddbb01119b5548

The production Runner.run, Runner.remote_stop, worker_main, START/GO/DONE, setsid, handshake alarm and check_lease were unchanged. The Popen observer delegated every invocation to the actual Popen and returned the actual process; it supplied no fake output, process status or cleanup result. The isolated worker work function generated only the fixed 99-byte payload, returned, slept, or checked its lease.

The worker was given no production admission paths/constants and never invoked source-admit. It read no real kernel source/output, media or signing-key contents. No VM was launched and the QEMU container was not entered. The volume was used only as a fresh storage location for this small fixture.

The script has intentionally exact container, source, output and source-hash guards. The archived filename is not its runtime path. It must not be run directly from the evidence directory, and the completed output namespace cannot be reused. Reproducing this protocol requires a separately reviewed fresh namespace and corresponding source identity; it must not delete, overwrite or silently retarget these completed records.

## Limits and next gates

This run does not validate completed-build/media admission, transfer the four real public media files, check the QEMU consumer namespace, or exercise media-sized throughput. Deliberately invalid tokens and PID reuse were not injected. The actual positive cleanup path used the exact observed fixture token and its measured owned group/session.

The 99-byte payload SHA256 is 016aecbc3257325e41b33320252db685f0faab5052f5184eb3a558eb41003149. Each retained 17-byte prefix has SHA256 feb132a607b7ddfef98b5535bf1c698ec9f043a768728935dfdceaa190b690f3.

The candidate recipe's four inputs and the production exporter were not modified. This increment adds only the experimental source, faithful evidence and this report. The earlier five-commit/28-file preparation remains an immutable historical delivery. Actual build, media and export receipts are still separate prerequisites for using the HWEN-fixed cohort.
