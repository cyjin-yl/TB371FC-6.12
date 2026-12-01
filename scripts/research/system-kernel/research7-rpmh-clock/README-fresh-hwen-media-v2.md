# Fresh HWEN media v2: source02 / kernel02

The separate `build_native_display_fresh_hwen_media_v2.py` entry point consumes
the explicit source02/kernel02 generation. The v1 consumer is retained byte
for byte and continues to accept only its own source04 template.

## Exact generation mapping

| Role | Required v2 value |
| --- | --- |
| Control directory | `/build-hwen-ssd-91bf/control-source02-1c9330` |
| Kernel output | `/build-hwen-ssd-91bf/kernel-build02-1c9330` |
| Unbound source05 producer SHA256 | `d1c9a45a281075b7b3ae1e502cebe76c56cfc1150cc854df3c515b52bb38c564` |
| Construction profile | `r7-native-display-hwen-fresh-ssd-v2` |
| Kernel qualification schema | `tb371fc-hwen-fresh-ssd-kernel-qualification-v2` |
| Media schema | `tb371fc-native-display-fresh-hwen-media-v2` |
| New media directory prefix | `/build-hwen-ssd-91bf/native-display-fresh-hwen-media-v2-` |
| Installed input module prefix | `staging/lib/modules/6.12.114-tb371fc-research7-rpmh-clock/` |

Only `REVIEWED_OUTER_SHA` and `REVIEWED_INPUT_BINDING_SHA` may differ from the
source05 producer template. Both must contain explicit SHA256 values. The
consumer restores exactly those assignments and requires the complete source
to hash to the value above before importing its full qualification API.

The completed builder must bind all 84 installed module payloads to the same
new public certificate, signature receipt, ABI receipt and Image. The source
inventories remain the original `e53f5933…` baseline and `7a6c83e1…` HWEN
candidate. No source, certificate, module-path or DT allowlist is widened.

## Invocation after the kernel succeeds

Supply the actual completed kernel build receipt hash and the bound producer
hash from `kernel-binding-result.json`:

~~~sh
python3 -B scripts/research/system-kernel/research7-rpmh-clock/build_native_display_fresh_hwen_media_v2.py \
  --repo /path/to/TB371FC-6.12 \
  --kernel-work /build-hwen-ssd-91bf/kernel-build02-1c9330 \
  --build-result-sha256 ACTUAL_COMPLETED_BUILD_RECEIPT_SHA256 \
  --fresh-producer-sha256 64350816cc383e910ff84e1d901b4238f340176da24a954326e8b62877f5543c \
  --dt-work QUALIFIED_RUNTIME_DT_WORK \
  --dt-result-sha256 0769c7b594bcbd67a4223cf9b61030f27d00d1797ca5d0f379207d08d4f8c1db \
  --work /build-hwen-ssd-91bf/native-display-fresh-hwen-media-v2-01
~~~

The inherited independent bootstrap and labelled Fedora root-image inputs
remain mandatory. Their original receipt identities and current payloads must
be available and pass qualification. The runtime board-model DTB remains
127416 bytes / `80e2d71e7c8294dfb0c07d22119359aed3eee7d2a4e019e96988067bc97eb476`;
the diagnostic kernel-built DTB is a separate 127320-byte object. Successful
source reconstruction alone supplies neither media nor guest evidence.

A future QEMU consumer must explicitly admit the v2 media schema and its
bound generation. It must not rename a v2 receipt into a historical schema.
Guest policy continues to require `module.sig_enforce=1`.

## Verification scope

Seventeen consumer tests use the production consumer with small, explicitly
unsigned fixture payloads. They cover the exact staging layout, all 84 paths,
payload and metadata mutation, certificate/ancestry mismatch, v1/v2 schema and
profile mixing, bidirectional rejection of the other producer template, and
the precise new output namespace. These tests do not establish kernel,
signature, boot or hardware success.

The real source02 producer/outer receipts and the real kernel02 input binding
are archived under
`docs/research/2026-12-01/evidence/fresh-ssd-controls/source02-kernel02-actual/`.
