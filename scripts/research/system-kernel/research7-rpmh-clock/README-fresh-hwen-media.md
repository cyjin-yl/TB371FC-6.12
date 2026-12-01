# Fresh SSD HWEN media profile

The fresh SSD kernel uses a newly generated module signing certificate and stores
its installed module cohort under `staging/lib/modules`. The retained HWEN media
recipe consumes the older `modules/lib/modules` generation. The new
`build_native_display_fresh_hwen_media.py` is an explicit independent profile;
it does not expand any historical producer or consumer allowlist.

## Admission and payload mapping

The entry point first loads the actual bound source04 fresh builder from
`/build-hwen-ssd-91bf/control/build_fresh_kernel.py`. Its exact SHA256 must be
supplied. Restoring only its two reviewed binding assignments must reproduce the
published unbound source04 SHA256
`0ef2db945c1a22e480c317fe987d39c848cb17cba413347df26d7e57cac7bc15`.
An unbound builder or any additional code change is rejected. The builder's
original full `qualify_candidate` function executes; its source, tool, instance,
bounded outer, certificate-in-Image, signature and ABI checks are retained.

| Input | Required generation and role |
| --- | --- |
| Kernel work | `/build-hwen-ssd-91bf/kernel-build01` |
| Source inventory | 17,407,395 bytes, `7a6c83e1e86291a0377a0cf6d5d9725a97fa0221d4c96c957bb4d6c8a50a6105` |
| Baseline inventory | 17,407,164 bytes, `e53f5933bb470b3388da103dd3e4af25ed50d0389425dcda4c7f12e27e3dea31` |
| Image and public certificate | `artifacts/Image` and `artifacts/signing-cert.der`, from the same successful fresh build |
| Installed payloads | Exactly 84 files below `staging/lib/modules/6.12.114-tb371fc-research7-rpmh-clock/kernel` |
| Installed metadata | `modules.order`, `modules.builtin`, `modules.builtin.modinfo`, rehashed and equal to that build's artifacts |
| Signature and ABI receipts | The fresh qualifier must bind both receipts to the same 84 payload identities and public certificate |
| Runtime DT | Separate 127,416-byte HWEN runtime DT, SHA256 `80e2d71e7c8294dfb0c07d22119359aed3eee7d2a4e019e96988067bc97eb476` |
| Diagnostic DT | The 127,320-byte `board.dtb` artifact is not substituted for the runtime DT |

Every module is copied without stripping or changing bytes. Destination modes
are explicitly 0600, and depmod must preserve all module and Kbuild metadata
identities. The initramfs retains the 24-module subset. The root image retains
the full 84-module cohort. The fresh qualifier executes again after media
construction; both its producer record and qualification projection must match.
The runtime and system-profile JSON use the fresh profile and preserve the
source inventories and staging prefix in their construction binding.

## Inputs still required before running

This change supplies a consumer for the new kernel generation. It does not
manufacture a successful kernel, reconstruct the lost Fedora source tree, or
replace bootstrap and runtime-DT qualification.

The existing independent userspace inputs remain mandatory: the labelled
4 GiB base image with SHA256
`2332b3c0702c3c66fe01a4b5feb2fe31db2a3825e137697ae043b119c31b5a21`,
the exact source whitelist and early-supplier bootstrap, the separately
qualified runtime-DT receipt, and their current original payloads. Missing or
changed inputs fail. The old partial Fedora stream cannot supply these inputs.

After those inputs exist, the new invocation is:

```sh
python3 scripts/research/system-kernel/research7-rpmh-clock/build_native_display_fresh_hwen_media.py \
  --kernel-work /build-hwen-ssd-91bf/kernel-build01 \
  --build-result-sha256 <actual-fresh-build-receipt-sha256> \
  --fresh-producer-sha256 <actual-bound-source04-sha256> \
  --dt-work <qualified-runtime-dt-directory> \
  --dt-result-sha256 0769c7b594bcbd67a4223cf9b61030f27d00d1797ca5d0f379207d08d4f8c1db \
  --work /build-hwen-ssd-91bf/native-display-fresh-hwen-media-01
```

Use the resulting receipt's Image, initrd, rootfs and runtime-DT paths together.
The required guest arguments remain `rdinit=/init.tmpfs`,
`rd.tb371fc.tmpfs-root=1`, `rd.tb371fc.early-selinux=1`,
`module.sig_enforce=1` and `enforcing=1`.
A later QEMU consumer must explicitly admit the new receipt schema
`tb371fc-native-display-fresh-hwen-media-v1`; renaming it to an older schema
would discard the generation boundary.

## Verification scope

The focused tests exercise the actual consumer against 84 tiny **unsigned test
files** and explicitly synthetic metadata. They reject wrong staging paths,
changed module/metadata bytes, missing members, another or historical signing
certificate, wrong source ancestry, a legacy qualifier, an unbound builder and
unauthorized builder code edits. They do not execute Kbuild, sign modules,
construct a Fedora image or claim a successful guest boot.

```sh
python3 -B scripts/research/system-kernel/research7-rpmh-clock/test_native_display_fresh_hwen_media.py
```
