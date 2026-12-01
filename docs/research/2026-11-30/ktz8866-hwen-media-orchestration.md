# HWEN media orchestration: reviewed preparation and failure handling

This evidence records the preparation of a controlled HWEN media construction wrapper. The final wrapper is version 03, with source SHA256 `d7a167099064d485439426fc50864ead04898812e45fcc389ed98b8bd26ce8c8`. The archive contains four retained real lifecycle cases from version 02 and two actual terminal-publication checks from version 03.

**Actual media construction was not executed in this preparation.** No final candidate receipt is bound in the archived argv. The evidence establishes wrapper behavior under small, controlled tests; it does not establish new kernel/media acceptance, runtime module signature enforcement, export, guest boot, or display success.

The [manifest](evidence/ktz8866-hwen-media-orchestration/manifest.json) lists repository-relative file names, exact bytes/SHA256, and original source identities. Thirteen preparation artifacts and two failed-candidate receipts are copied byte-for-byte, preserving Python integer timestamps in the raw JSON.

## Two defects found during static review

### 1. Independent tool sessions were outside the original cleanup group

[Version 01](evidence/ktz8866-hwen-media-orchestration/preparation01/run_media.py) launched the media Python process in a new session and cleaned that process group. The already reviewed media recipe also launches each construction tool with `start_new_session=True`. Consequently, a tool has its own session/process group. If the media parent abruptly exits or requires forced termination, cleaning only its group cannot prove recovery of those tools. Direct-child ECHILD is insufficient to prove descendant cleanup.

[Version 02's diff](evidence/ktz8866-hwen-media-orchestration/preparation02/change.diff) adds subreaper operation before the sole Popen, ownership derived from observed PPID chains or actual adoption, and PID/starttime plus pidfd signal targeting. It rejects pre-existing children. Normal parent exit with remaining descendants is also failure. Every Popen.wait is bounded; unresolved live/unreaped identities remain failure evidence. This is an outer-wrapper change: the pinned media recipe and common support code were not modified.

### 2. Correcting an already published success could itself fail

Version 02 initially published a successful terminal receipt, then checked pending cancellation and rewrote it as failure when needed. Static review identified a specific counterexample: SIGTERM arrives during the successful write, then the correcting failure write encounters ENOSPC. A successful public receipt could remain despite the failed attempt.

[Version 03's diff](evidence/ktz8866-hwen-media-orchestration/preparation03/terminal-change.diff) changes only terminal publication and the private preparation path. Success remains in an exclusive private draft until it is fsynced, ownership of the existing incomplete RESULT is checked, and pending signals/deadline are evaluated. A changed decision creates another private draft. A failure before the final single atomic replace leaves the public RESULT incomplete. The final check and atomic publication define the completion boundary; later signals do not revise the completed attempt.

These were review findings in preparation code, not observed corruption of real media. The original versions and their historical receipts remain available.

## What actually ran

| Evidence | Actual checks | Scope |
|---|---:|---|
| [Version 02 lifecycle receipt](evidence/ktz8866-hwen-media-orchestration/preparation02/selfcheck-01/result.json) | 4 passed | Normal parent/independent-session grandchild; abrupt parent exit; timeout; first post-Popen checkpoint ENOSPC. Records include actual child waits, adopted reaps and empty remaining ownership sets. The normal case also exercises cancellation during version 02 publication. |
| [Version 03 terminal receipt](evidence/ktz8866-hwen-media-orchestration/preparation03/terminal-selfcheck-01/result.json) | 2 passed | Real SIGTERM after a private success draft: publish only failure. The added ENOSPC counterexample: fail the second private draft, perform zero public replacements, retain the old incomplete RESULT byte-for-byte. |

The four lifecycle cases were retained and **not rerun** for version 03. Their ownership implementation and all Launch methods except `publish_terminal` are AST-identical to version 02; the [source preparation receipt](evidence/ktz8866-hwen-media-orchestration/preparation03/preparation-result.json) records that comparison. The two new terminal checks launch no additional child processes; they use real signals and small private receipt files.

The receipts show source identities unchanged across their corresponding checks. They do not imply that the wrapper's actual media child was executed.

## Historical preparation fields

The two archived `preparation-result.json` files describe the moment their sources were frozen, before the corresponding tests ran. In particular, `selfcheck_executed=false` and `tests_executed=false` are preserved historical fields. They must not be interpreted as contradicting the later, separately pinned passing test receipts. No historical record was rewritten to make it look like a later result.

The recorded state of the argv is still `unbound-not-launched`. The formerly observed `f381a9bd…` candidate checkpoint was incomplete and is not an admissible final build receipt.

## Candidate 01 reached a terminal timeout

After the wrapper preparation, the separately running candidate build ended unsuccessfully. The [original build receipt](evidence/ktz8866-hwen-media-orchestration/candidate-failed01/build-result.json) is preserved at 25,644 bytes, SHA256 `281fd993d581305bbc6d36fc7d9648ab3463dc729bc37758e76e72c733da3d49`; the [original outer result](evidence/ktz8866-hwen-media-orchestration/candidate-failed01/wrapper-result.json) is 4,836 bytes, SHA256 `2828f89c3fff74ee042ff20b797eef230fd999bfde1f373b18ab38ea00a7e092`.

The first nine phases exited 0 and were reaped. Phase ten, `kernel-modules`, ran from 08:16:38 UTC until its original 7,200-second timeout at 10:16:38 UTC, with the log reaching `LD vmlinux`. Its actual child exit was -15 and it was reaped. The remaining eight phases were not executed. The outer construction process exited 1 and was reaped, and its four recorded input identities were unchanged.

The final kernel log identity, recorded in that failed build receipt, is 174,274 bytes / SHA256 `be4eea809d9f510a9497080f31eb3464c168528423b0c7dd5f6907aca5577c1d`; the full log is not copied here. The -15 exit does not establish that no SIGKILL was attempted during group cleanup, and no such claim is made.

This is a **failed candidate**, with complete=false and passed=false. It does not satisfy the eighteen-phase gate and does not qualify modules, media, or runtime execution. Neither its terminal SHA nor the earlier `f381a9bd…` checkpoint may fill the unbound successful-candidate argument. Any later bounded continuation must have its own explicit provenance and qualification; these original failed receipts are retained unchanged.

## Admission and remaining work

The [archived final README](evidence/ktz8866-hwen-media-orchestration/preparation03/README.md) and [structured argv template](evidence/ktz8866-hwen-media-orchestration/preparation03/execution-argv.unbound.json) describe the exact private CT/Docker paths and launch contract. These are records of controlled execution preparation, not portable paths or instructions to run the archived copies from this checkout.

The final candidate gate requires an explicitly supplied completed receipt SHA, all eighteen exact construction phases exited 0 and reaped, unchanged configuration/source ancestry, and the new public certificate bound to the complete 84-module signature/ABI cohort. The media child independently requalifies public artifact bytes. Its final gate requires all thirteen media phases, verified base copy before image writes, 84 root modules, 24 initrd modules, the exact archive closure, and the independently derived runtime DT.

The wrapper retains the original argv, 8 GiB admission and 5 GiB running space floors, 64 MiB outer log bound and 7,200-second construction deadline. Cleanup retains explicit TERM, KILL and final-wait bounds, and does not call an unrecovered process successful.

The media recipe `031ff940…`, candidate `66db3cca…`, support `9a030900…`, and exporter `2acb93a7…` are unchanged by this documentation/evidence addition. Publication CI and any later media/native results remain separate evidence.
