# Dedicated shared-HWEN kernel candidate

This is a new construction contract for the reviewed KTZ8866 HWEN repair.
The recipe is **build_rpmh_hwen_candidate.py**, schema
**tb371fc-rpmh-hwen-candidate-v1**, profile **r7-native-display-hwen-v1**.
It does not extend any historical constructor or allowlist.

## Exact construction

The source ancestor is the frozen native-display candidate at
/work/r7-rpmh-clock-display-91bf-01, completed build receipt SHA-256
69d5bc9250a498c00f499f55b7f44a7c251b5731873b31a0454178772eb15f9b.
Its full source inventory is
e53f5933bb470b3388da103dd3e4af25ed50d0389425dcda4c7f12e27e3dea31.
The existing pinned de6d56c3 helper enumerates all source entries, rejects
generated source outputs and signing keys, and requires relocatable internal
symlinks. The new recipe uses that public inventory code in owned subprocesses;
it does not separately inspect driver-core debugging sources.

The new source copy must match the complete inventory and have distinct input
inodes. Only these three paths may change: the KTZ driver, backlight Kconfig,
and the added display-hwen-test-6.12 DTS. The exact reviewed source-delta helper
and patch are pinned. Full source inventories after patching and after Kbuild,
and the retained ancestor after construction, must agree with their contracts.

The configuration remains byte-identical at SHA-256
db7c3c966f87f03a21664282ec2dd284ec53a2d8c5612df97b3e3090e1109381;
release remains 6.12.114-tb371fc-research7-rpmh-clock.
The 84-module relative path manifest is pinned to
475a7e0e910618d540c7690eea60c7085e4c725d2c099a3eeda64ec65758eb97.

A fresh output directory generates its own signing key through Kbuild.
No old output, object or private key is copied, and no agent reads private-key
contents. The new public certificate must differ from the ancestor and occur in
the new Image. All 84 installed modules must match that public certificate,
the new Module.symvers/ABI verification, exact path cohort and fresh Kbuild
metadata. The KTZ module's regulator-helper import is explicitly checked.

The built diagnostic DT remains the qualified 6739976f result. Its receipt role
is explicitly diagnostic-only, **not** the runtime board-model DT. A separate
runtime DT derivative and dedicated media constructor are required before boot.

## Failure ownership

Every command has a bounded log and timeout, recorded PID, actual exit status,
and explicit successful wait/reap. Cancellation is latched rather than raised
inside Popen. Immediately after successful Popen, all subsequent setup and
checkpoint writes run inside the same owned-child cleanup region. Even ENOSPC
during the first post-spawn checkpoint terminates the owned process group and
waits for its child. A failed command or validation preserves an incomplete,
failed build-result.json; only all required phases and final byte/signature
checks can set complete/passed true.

Nanosecond stat values are read, compared and serialized directly with Python
integers. No JavaScript numeric round trip occurs. Source/output inventory
contents are not printed wholesale.

## Executed recipe checks

The retained [tests02 receipt](evidence/ktz8866-hwen-candidate/recipe-tests02.json)
and [raw log](evidence/ktz8866-hwen-candidate/recipe-tests02.log) record an actual
Python -B -O run: **16 tests passed**, source identities unchanged, outer child
exit 0 and reaped. These tests are receipt validation, temporary-file and
small-process checks; they are not a full kernel or guest result.

Negative controls cover old/incomplete profile substitution, extra source
changes, altered ancestry/config/DT identity, old or mismatched certificate,
per-module payload/ABI mismatch, a consistently substituted 84-module cohort,
missing reap/nonzero or boolean exit code, inode aliasing, and preservation of
integer nanoseconds.

Real short subprocesses cover success, exit 7, failed spawn, bounded log
overflow, timeout and cancellation. The additional checkpoint regression
starts a real child with a grandchild inheriting stdout, injects ENOSPC at the
first post-spawn checkpoint, verifies actual wait/reap and closed stdout, and
reads a duplicated pipe FD to EOF within a bound. That case guards the
independently found cleanup gap. The earlier tests01 result is retained outside
the repository; it is not attributed to the corrected support code.

Run the small checks with:

    python3 -B -O scripts/research/system-kernel/research7-rpmh-clock/test_rpmh_hwen_candidate.py

## Full build handoff

The full build is a separately admitted, human-visible tmux job. The caller
keeps admission until the wrapper and all recipe children are reaped. It must
use MAKEFLAGS=-j2 and a fresh r7-rpmh-clock-display-hwen-* directory directly
under either /work or the separately approved /build-hwen-91bf root;
the recipe enforces a 12 GiB free-space floor. A launch can use:

    env MAKEFLAGS=-j2 nice -n 10 ionice -c 2 -n 7 \
      python3 -B scripts/research/system-kernel/research7-rpmh-clock/build_rpmh_hwen_candidate.py \
      --repo /work/continue-91bf-linux/ktz-sync-repo \
      --baseline /work/r7-rpmh-clock-display-91bf-01 \
      --work /build-hwen-91bf/r7-rpmh-clock-display-hwen-91bf-01

This source delivery does not claim that the full build, new media or native
boot has happened. It does not establish analog backlight operation, physical
board behavior, DSI traffic or display output. The previous kernel/media stay
unchanged.

## Explicit storage-root follow-up

The first candidate recipe commit is retained as 4ea190ce. Before launch, root
observed that the existing /work filesystem had less than the mandatory 12 GiB
free-space floor, while the same Docker container's separate root filesystem
had sufficient capacity. No candidate was launched on the low-space volume.

This revision explicitly admits only /work and /build-hwen-91bf as canonical
output parents. It does not use a symlink, monkeypatch or relaxed disk check.
The fresh-name prefix, absent destination, canonical parent, copy inode
isolation, source inventories, 12 GiB floor and exact cryptographic contracts
remain enforced. All original inputs remain at their pinned /work paths.
The dedicated /build-hwen-91bf root is created and verified by root before the
first new build. No /tmp output is accepted.

The follow-up recipe tests add both-parent, outside/nested/relative/lexical-alias
rejection checks, an existing destination and a real symlink destination, plus
a real symlinked-parent rejection. The follow-up receipt is published separately
from tests02 so that its actual source identities remain distinct.

The [tests03 receipt](evidence/ktz8866-hwen-candidate/recipe-tests03.json) and
[raw log](evidence/ktz8866-hwen-candidate/recipe-tests03.log) record the actual
follow-up: **18 tests passed** under Python -B -O, exact source identities
unchanged, outer child exit 0 and reaped. Candidate source SHA-256 is
66db3cca4bd8b48f3bf9698e1b19007827b43bb9c1035c837985dd1312d2ae15;
the independently repaired support9a030900 and 84-module manifest475a7e0e
are unchanged. Neither output root was used to launch a full build by these
checks; the two tiny existing/symlink destinations are rejection fixtures only.
