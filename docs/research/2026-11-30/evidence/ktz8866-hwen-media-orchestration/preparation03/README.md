# HWEN media outer wrapper 03 — reviewed, not yet launched

This preparation is ready for a separately approved, completed HWEN kernel candidate. It does not constitute media construction or guest acceptance. Do not execute the wrapper merely to obtain a dry-run: after its admission gates pass, its sole child constructs the new media.

## Fixed source and tests

- Wrapper: `run_media.py`, 38,126 bytes, SHA256 `d7a167099064d485439426fc50864ead04898812e45fcc389ed98b8bd26ce8c8`.
- Terminal tests: `test_terminal.py`, 5,623 bytes, SHA256 `50b153a74d5c2051c9acfbd30fb1e18f7f1e62754402396d5a9bba97146d1853`.
- Terminal-only revision: `terminal-change.diff`, 4,550 bytes, SHA256 `b24b7eea161aac7bc1b010e3dc1663ca1f51d77989dc7e26602047d23e83a18b`.
- The reviewed plan remains `/work/continue-91bf-linux/hwen-media-launch-preparation01/plan.json`, SHA256 `3dcd4de772fac31f36dd755005d3e8c60666cc60e14a414f825c2d30ae3587ae`.
- The pinned media child remains `build_native_display_hwen_media.py`, SHA256 `031ff940b6f39d545cd0b6b0ae204cae2bfd61774fe928c96c4612685919ef8e`.

Preparations 01 and 02, their sources, and their results remain intact. Version 03 changes only its private preparation path and terminal publication. Its OwnedTree implementation and the other eleven Launch methods are AST-identical to version 02. No candidate, media child, source inventory, private key, or native input was modified.

## Qualification required before launch

The caller must independently accept the final candidate receipt and its actual construction wrapper result. Supply the exact SHA256 of the completed file:

`/build-hwen-91bf/r7-rpmh-clock-display-hwen-91bf-01/build-result.json`

A running checkpoint is not admissible. In particular, the previously observed `f381a9bd2ce4799d81d643ffa32c2f251779e91e94adfc50b8eee4ec6ea88d6a` receipt had complete=false and passed=false; it must never replace the unbound argument.

The wrapper requires complete=true, passed=true, a finished timestamp, no error or cancellation, all eighteen exact candidate phases actually exited 0 and were reaped, the unchanged configuration and three-source delta, and the new public certificate bound to all 84 signed modules and their ABI evidence. It verifies the final small receipts and metadata; the pinned media child independently revalidates public artifact and module bytes. The wrapper does not read a private signing key.

The runtime DT remains independently qualified by receipt `0769c7b594bcbd67a4223cf9b61030f27d00d1797ca5d0f379207d08d4f8c1db`, with DTB `80e2d71e7c8294dfb0c07d22119359aed3eee7d2a4e019e96988067bc97eb476`. The original reviewed bootstrap receipt and base-image identity remain fixed.

## Exact host invocation template

`execution-argv.unbound.json` contains the structured CT102-host argv. Its sole `UNBOUND_COMPLETED_BUILD_RESULT_SHA256` token must be replaced in a new caller-owned launch record with the separately reviewed final SHA. The template itself is preserved. No final candidate SHA has been chosen by this preparation.

The argv enters the existing `tb371fc-build-ssd-20261123` Docker and invokes:

```text
python3 -B /work/continue-91bf-linux/hwen-media-wrapper-preparation03/run_media.py
  --build-result-sha256 UNBOUND_COMPLETED_BUILD_RESULT_SHA256
  --wrapper-sha256 d7a167099064d485439426fc50864ead04898812e45fcc389ed98b8bd26ce8c8
```

Use the reviewed durable host orchestration and record its real child exit and wait/reap. Do not run a second attempt against an occupied output path, remove a claim, or automatically retry a failed construction.

The fixed output paths are:

- Work: `/build-hwen-91bf/native-display-hwen-media-91bf-01`
- Log: `/build-hwen-91bf/hwen-native-media01.log`
- Wrapper result: `/build-hwen-91bf/hwen-native-media01-wrapper-result.json`
- Exclusive launch claim: `/build-hwen-91bf/hwen-native-media01-launch.json`

All must pass the existing freshness checks. The initial free-space requirement is 8 GiB; the running floor is 5 GiB. The outer log is limited to 64 MiB and the construction deadline is 7,200 seconds. Owned cleanup has a 60-second TERM phase, a 10-second KILL phase, and a bounded final 1-second wait. Failure to recover a live or unreaped process is retained as failure, with its observed identity.

## Process ownership and terminal publication

Before Popen, the dedicated wrapper enables Linux subreaper operation and rejects pre-existing children. It admits descendants through observed PPID chains or actual subreaper adoption. PID/starttime and pidfd bind each signal to its observed owned process, including tools that create independent sessions. A normally exiting parent that leaves descendants also causes failure and cleanup.

During terminal preparation, the public RESULT remains the last incomplete checkpoint. A candidate is written and fsynced only as an exclusive private draft. After checking ownership of RESULT and the final pending-signal/deadline state, one atomic replace publishes the selected terminal state. If a failure draft encounters ENOSPC, RESULT remains incomplete. The final decision and atomic publication form the completion boundary; later signals do not revise the completed attempt.

The caller must require both the terminal receipt and the actual wrapper exit/reap result. A successful child exit alone, an incomplete checkpoint, or a private draft is not acceptance.

## Actual limited verification

Version 02's four real lifecycle cases are retained, not rerun:

`/work/continue-91bf-linux/hwen-media-wrapper-preparation02/selfcheck-01/result.json`

15,985 bytes, SHA256 `6e6c1e0be32e9d1b22d87eb3d5dbfb9652185126bf83c35373dfd0fa1aa7c8a9`. They cover an independent-session grandchild, normal exit, abrupt parent exit, timeout, and post-Popen checkpoint failure with actual recovery.

Version 03's two terminal checks actually passed:

`terminal-selfcheck-01/result.json`

7,540 bytes, SHA256 `280987760d7dab9b1075d1aa2c5e64902ac971c03c633f7a67edce89a624ecda`. One repeats cancellation during a private success-draft write and publishes only failure. The new counterexample raises real SIGTERM, then injects ENOSPC on the failure draft; it confirms zero canonical publications and byte-identical preservation of the old incomplete receipt.

The host test child actually exited 0 and was reaped in 4.979 seconds. Host receipt: `/home/ezra/tmp/tb371fc-publish-91bf/hwen-outer03-terminal01-result.json`, 435 bytes, SHA256 `3bd7dcaf1dbae078ffb20eae20444b6ac05722aa3a7865942fa5a09f3eb2fc18`.

These checks used small private receipts and test processes/signals. They did not construct media, rehash large payloads, inspect private keys, export media, or start a guest.

## Final media acceptance

After the sole child returns, the wrapper still requires the exact thirteen media phases, each actual exit 0 and reap, base-copy verification before any image write, 84 root modules, 24 initrd modules, 574 archive paths and 409 regular files, fixed runtime DT and kernel/certificate bindings, current stat for all four public outputs, and unchanged tracked input identities.

Runtime module-signature enforcement, successful display initialization, and guest boot acceptance require their own later observations; none is established by this preparation.
