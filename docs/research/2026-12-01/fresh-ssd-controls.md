# Fresh SSD source/build controls and the tool-image failure

Date: 2026-12-01 (Asia/Shanghai). This is an add-only evidence and source-preparation increment for Linux PR #50. Route A userland automation is tracked separately in [UniXNU PR #55](https://github.com/cyjin-yl/UniXNU-tb371fc/pull/55).

**The new builder's limited consumer tests passed: seven groups and 29 rejecting cases. The public tool-image build failed at its original deadline, and its matching BuildKit record was subsequently confirmed canceled. No new SSD namespace, actual source reconstruction, kernel/module cohort, media or guest boot is qualified by this increment.**

## Results and readiness

| Component | Actual state in this increment |
| --- | --- |
| Public tools image attempt04 | Failed at the unchanged 1,800-second build-client deadline; the corresponding BuildKit record is canceled. No qualified output image. |
| Public tools image attempt05 | A new controller was launched with separately fixed limits and a bootstrap installation layer; no terminal success is included in this snapshot. |
| New instance and tool qualification | Prepared sources only. No successful runtime02 provision or five-query qualification is supplied. |
| Public source factory03 | Reviewed source and deployment controls only; the public archive was not downloaded and the source construction was not run. |
| Fresh kernel builder04 | Reviewed, still unbound. The three production gates remain None. |
| Limited consumer test attempt01 | Failed after two completed groups; original source, body, parent, host and log remain failed. |
| Corrected limited test attempt02 | Passed seven groups and 29 rejecting cases. Qualification APIs, filesystem, phase receipts and module payloads remain explicitly synthetic. |
| Actual test-process lifecycle | One test child exited 0 and was actually waited/reaped, with ECHILD and absent PID. The three host transport clients also exited 0 and were actually reaped. |
| Kernel, module and media construction | Not executed by this increment. |

## Why the source changes are needed

The independent SSD route needs a complete chain from a public source archive through a newly built and signed kernel/module generation. A historical tool observation, a matching release string or a successful metadata fixture cannot supply the actual current source, tool, image or namespace evidence that chain consumes.

The prepared source factory accepts the fixed public Linux archive, audits contained extraction, applies the recorded 30 generation steps through 34 commands, checks the e53 baseline, makes a separate candidate copy and checks the 7a candidate. The source producer and outer receipt must both succeed before any later fresh kernel build may consume their result. These are requirements encoded in the source; no successful execution is reported here.

The fresh builder retains the exact configuration, the fixed 84-path module cohort and the fourteen-phase ledger. Its output and staging directories must be new. Kbuild generates its own signing key; the controller's contract reads the public certificate and requires the new Image and all installed module payloads to match it and the recorded ABI. No private key was inspected, copied, hashed or exported by this work.

### Corrected interfaces

Source04 repairs three calls to the inherited outer read method. The method accepts a bytes/SHA payload for a content pin; each caller now supplies that payload and independently compares the returned full path and nine-field stat descriptor. The runtime also imports hashlib in the module that owns the inherited method. The read and lifecycle method bodies remain unchanged. The prior source03 pair and exact diff remain in the packet.

The source factory and tool APIs distinguish their three-field content identities from full current descriptors. The current provision validator names all three preserved existing instances explicitly. Current new-instance qualification remains separate from historical C1 compiler/source coverage.

The deployment installer now imports datetime, which its publication clock uses. The host launcher compares the stable nine stat fields, excluding atime, so a normal access-time update cannot falsely invalidate a reviewed source read. It retains ordinary-file, single-link, size and digest checks. The original deployment preparation and the focused diff remain separately identifiable.

## Limited validation: two actual attempts

The seven groups cover unbound gates, the closed 21-role input set, source/tool/provision relationships, fresh output and certificate policy, the fourteen-phase ledger, the same 84 module payloads, and the joint outer proof. Their live filesystem and qualification APIs are fake; phase receipts, module bytes and owned-process proof fixtures are synthetic.

### Retained first failure

Attempt01 completed two groups. Its virtual filesystem omitted the disk-usage operation called by the real inherited preflight. That produced a TypeError. Formatting the error then triggered a lazy Python module read rejected by the fixture's audit hook. Both traces remain in the original log.

The test child actually exited 1 and was waited/reaped. The host successfully captured that failure; three successful host transport exits do not convert the failed test into a pass. The original body, parent and host records remain unchanged.

### Corrected second attempt

Fixture03 only supplies disk usage for the exact virtual root and records exception type, message and frame metadata without loading source text. Production source04, the seven-group scope and the body/child/parent budgets of 60/75/90 seconds did not change. Attempt02 uses a separate output directory.

The normal import loader executes the complete fresh_profile, kernel_outer_runtime and run_fresh_kernel modules, including their own imports and bootstrap logic. The real preflight performs 31 inherited reads; the real final tracked-read loop performs 27. The runtime resolves hashlib from its own import. The virtual backend opens and closes 61 handles; these counts describe simulated handles, not measured operating-system file descriptors.

All seven groups and all 29 rejecting cases passed. The forbidden-open, mutation and spawn audit counts are zero. The nine body inputs and ten parent inputs retain identical content and full descriptors before and after execution. The seven production source identities match the tested bytes, the three production gates remain None, and the three C1 production attempt paths remain absent.

The actual process result is separate: test child PID 416608 exited 0, was waited/reaped, produced ECHILD on the later wait check and was absent afterward. No forced cleanup occurred. All three host clients exited 0 with actual wait/reap/ECHILD. The recorded body, parent and host elapsed times are respectively 0.3092225840082392, 2.016110869939439 and 28.936325362999924 seconds.

The focused source and actual receipts received independent review. No additional old lifecycle matrix, source inventory, compiler query or Kbuild was run for these tests.

## Public tool image attempt04

The image build used the pinned public Debian base and a Dockerfile supplied on stdin, with no old source/output/key directory as build context. Its complete explicit tool package set was unchanged. The original build-client limit was 1,800 seconds; the host limit was 2,100 seconds.

The actual log reports 274 MB downloaded in 46 seconds. The libc6 unpacking and setup log lines are 579.2 seconds apart, and at 1,770.2 seconds the build was still unpacking libllvm19. This locates the observed delay after download, within installation. It does not identify a unique disk, memory or CPU cause.

The host attempt ended at 2026-12-01T04:46:12.058506Z after 1,804.100 seconds. The first three metadata clients completed. The build client reached its original limit, received SIGTERM, exited -15 and was actually waited/reaped, with ECHILD. The post-build image and prior-instance checks were not reached. The original receipt remains failed and retains remote_state_requires_inspection=true.

### Separate read-only observations

An exact-tag read found no output image at that observation. A narrowly time-filtered history read returned the build started at 04:16:15.855010603Z and completed at 04:46:22.85844424Z. Reads using its composite ref first returned explicit errors; those failures and their empty stdout files remain preserved. Reads using the same observed bare build ID then succeeded.

The actual detail record reports Context="-", status canceled and Error.Message="context canceled", with five of six steps complete. This establishes the matching BuildKit record's terminal state; it is not independent wait/reap proof for every operating-system descendant. The original build failure has not been rewritten by later observations.

History logs were emitted on stderr. The original stdout artifact remains empty. A separate extraction retains the complete 47,494-byte stderr and verifies its recorded digest. Starting at the unique APT RUN header, all 46,961 bytes of the original RUN output match the history prefix exactly. History adds 79 bytes ending with the CANCELED line. This ties the terminal record to the actual attempt rather than relying only on a similar timestamp.

The read-only API usage follows Docker's [history list](https://docs.docker.com/reference/cli/docker/buildx/history/ls/), [inspect](https://docs.docker.com/reference/cli/docker/buildx/history/inspect/) and [logs](https://docs.docker.com/reference/cli/docker/buildx/history/logs/) documentation. Each observation retains its actual argv, output, exit and bounded cleanup result.

## New bounded image attempt05

After the exact image04 cancellation was established and the new source received independent review, a new image05 controller was launched at 2026-12-01T05:15:17.021Z (13:15:17 Asia/Shanghai). Its launch client exited 0 and was actually waited/reaped, with ECHILD. This packet includes the stable launch receipt, not a successful image-build result.

The new Dockerfile adds one preceding normal APT transaction for ca-certificates, Python, pyelftools and build-essential. The original full 27-package transaction, public Debian base digest, PATH and package-version manifest command remain intact. A successfully completed bootstrap layer can reduce repeated installation work if a later stage fails; the canceled image04 transaction is not resumed, and no speedup is measured or guaranteed. This use of completed layers follows Docker's [instruction-cache rules](https://docs.docker.com/build/cache/invalidation/).

The new tag is tb371fc-hwen-public-tools:91bf-02 and the output namespace is separate. The build-client limit is fixed at 7,200 seconds and the host limit at 7,500 seconds. The seven lifecycle helpers remain unchanged. Before claiming its output, the new runner checks the exact original image04 failure and the completed same-record cancellation observation. This is a new bounded attempt; the old attempt's limits and result remain unchanged.

No new image ID or terminal result is invented. Provisioning and downstream qualification still require a successful actual image05 record and a separately reviewed provision revision.

## Packet layout and publication

[The evidence index](evidence/fresh-ssd-controls/README.md) and [final manifest](evidence/fresh-ssd-controls/manifest.json) identify the published bytes.

The packet includes 101 exact previously prepared source/evidence files, plus this report, the index and the final manifest. Original JSON and log bytes are preserved, including nanosecond integers and log carriage returns. The final manifest is constructed with Python integer metadata; original receipts are not parsed and reserialized through JavaScript.

The builder subpacket's original publication list contains suggested repository paths from its preparation. Those suggestions remain original evidence; the final combined manifest supplies the actual paths in this increment.

## Remaining actual prerequisites

A later tools-image attempt needs its own reviewed source, fixed execution budget and successful immutable image identity. The provision-source snapshot in this packet is tied to the failed image04 construction contract and therefore cannot be promoted using this failed receipt. Any later image/provision revision must be reviewed and bound explicitly.

After a successful image, the chain still requires a real new-instance provision, three version queries plus the ordinary/compat include queries, current tool/source identities, the tools host envelope, actual source producer/outer results, and a new kernel/module generation. Only then can matching media and guest execution provide further evidence. The passing consumer fixtures supply none of those actual construction results.
