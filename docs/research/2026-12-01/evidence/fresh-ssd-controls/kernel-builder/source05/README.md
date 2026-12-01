# Source05: explicit source02 / kernel02 generation

This package preserves source04 and creates a separately bound generation for
the successfully reconstructed source02 pair. `namespace-change.diff` is the
complete source04-to-source05 diff. Only exact namespace/schema constants and
their component identities change.

Producer/outer/profile function and class ASTs remain identical after
normalizing the explicit v2 schema literals to v1. The phase and outer
runtime function/class ASTs are exactly unchanged. The original e53/7a source
inventories, config, release, diagnostic DTB, 84-module cohort, signature/ABI,
fresh certificate, resource, deadline and process-ownership gates remain
mandatory.

## Binding completed before kernel launch

The three reviewed placeholders are still unbound in these preserved
templates. The separately installed executable copies bind only the two
producer literals and the outer owned-tree review literal. Their actual
binding is archived under `../../source02-kernel02-actual/`.

| Role | SHA256 |
| --- | --- |
| Unbound producer template | `d1c9a45a281075b7b3ae1e502cebe76c56cfc1150cc854df3c515b52bb38c564` |
| Bound producer | `64350816cc383e910ff84e1d901b4238f340176da24a954326e8b62877f5543c` |
| Bound outer | `25f1e06c224408ba9054c620c44195a67fd772f535bd33dc55d7f36b02850a21` |
| Actual 21-role input binding | `42cbceaef1279271b61092153e05d877283a3a73897816429d0fa3614ff44987` |

The binding invokes the actual source02 producer/outer validator and all
three original tools/provision pure APIs. It then constructs the full input
admission again and runs the actual bound kernel outer's read-only preflight.
Both passed before any kernel output or launch claim was created.

## Actual execution boundary

The bound outer was started in the persistent
`tb371fc-seed-repair-1c9330:kernelprep` tmux window in the qualified C2 container.
The actual producer started at 07:42:54 UTC on 2026-12-01, created a fresh
`/build-hwen-ssd-91bf/kernel-build02-1c9330` tree, and passed its three real
tool-version phases. At this publication boundary the real build is ongoing;
this package does not assert a completed kernel, module-signature result,
media image, guest boot or tablet result.

The new consumer
`build_native_display_fresh_hwen_media_v2.py` pins the unbound producer
identity above and accepts only the explicit v2 profile, qualification schema,
control directory and output namespace. Its v1 counterpart is unchanged.

Current control root:
`/build-hwen-ssd-91bf/control-source02-1c9330`.

Current source roots:
`/build-hwen-ssd-91bf/reconstructed-hwen02-1c9330/linux` and
`/build-hwen-ssd-91bf/reconstructed-baseline02-1c9330/linux`.

The default fresh-signing policy and `CC=clang --sysroot=/work/research5-services/target-sysroot`
remain exactly as reviewed. The absent sysroot path is neither removed from
the command nor replaced with an alias. Kbuild alone creates and reads its
fresh private signing key.
