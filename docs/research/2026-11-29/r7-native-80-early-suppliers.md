# Paired native-development-v1 early suppliers for the 80-module R7 image

The retained native R7 input is not the portable-v1 bootstrap receipt. Its
loader is the optional-audit native development descendant, with marker
`TB371FC_EARLY_SELINUX_V4`. The supplier builder now accepts this one explicitly
pinned parent through `--parent-profile native-development-v1` and
`--native-media-result`; it does not relabel that artifact as portable.

The parent source differs from the portable source in its marker and one
comment. The adaptation preserves all executable code outside the existing
supplier/failure-diagnostic insertion. Eighteen source tests pass, including
exact source recovery and refusal to interchange native and portable receipts.

## Actual construction

The construction ran in `tb371fc-build-ssd-20261123` at
`/work/r7-display-suppliers-9811/construction03`. It used the original toolchain
and compiled both AArch64 programs with `-Wall -Wextra -Werror`. The aggregate
receipt records successful loader, waiter and initramfs construction; no guest
was executed by this construction.

| Input or output | SHA256 |
| --- | --- |
| Unchanged Image, 41,228,296 bytes | `932b52845cd593cce0dd5835f43176df074cb10e1224634c63f326368f9eac69` |
| Paired 80-module media receipt | `3b72378eecaf66fa1441e3b36766a3dfbf14585e89625646430adb387df439bf` |
| Native parent build receipt | `2d57399772baa84d6c7be0b336a7fb5bd137f0eb64daac4fd92af2d31cbe485d` |
| Original initramfs, 32,410,635 bytes | `51a76d026b9270dc232177418266b4a7765e06dd29f26920b9e97abf0c9a3a22` |
| New loader, 73,176 bytes | `1b0605e2db84cd63651f4f963ef7db4497446448b9f02cb911cada51afb24cee` |
| Paired waiter, 71,872 bytes | `3fcc8b94529b20814d6cc0a598bd7462a091fa6fe66f471af94f044fa146ee4e` |
| New initramfs, 32,412,110 bytes | `524058710c06a4e93456941276f0743d0edb8a987dcf7867a2750b322f4af6ea` |
| Loader/waiter build receipt | `8bf2e2c4206322519a0b0f32808e4c6f1c36a46d4e1d7985484b265f78b04249` |
| Derived initramfs receipt | `d5104f9852c125a094c92fdd033e5fd7f6f74a460fbbf6ac784cc0c75229b339` |

The new media is
`/work/r7-display-suppliers-9811/construction03/initrd/initramfs-early-suppliers.img`.
The derivation changes only the archive members `init` and `init.tmpfs-wait`.
The waiter's only source edit updates the expected loader size from 72,528 to
73,176 bytes. Every other archive record and payload remains identical.

There are 20 modules inside this initramfs and 80 modules in the paired root
media receipt. The builder checks the actual archive inventory and every
included payload against that receipt. In this Image, `qnoc_sm8250` is built in;
the signed `qcom_rpmh_regulator` and `dispcc_sm8250` modules are unchanged. The
policy, kmod ELF, module indexes, stage-zero script and module signatures are
unchanged. Suppliers still run through normal kmod only after policy loading,
complete relabeling and verification of Enforcing mode.

The 4 GiB root image was not rehashed as part of this lightweight construction.
The receipts explicitly record `root_image_reverified=false`, and neither a
portable qualification nor a prior native runtime pass is inherited. Runtime
acceptance must separately verify the original root image's read-only binding,
the new supplier COMPLETE marker, signed modules, Enforcing, real userspace
proof, and the actual display outcome. This artifact alone does not establish
that the QEMU MDSS power, DPU or panel paths are complete.

## Reproduction

Use the retained parent paths and receipt hashes above with:

```
python3 scripts/research/system-kernel/research7-rpmh-clock/build_early_suppliers.py \
  --repo /path/to/checkout \
  --parent-profile native-development-v1 \
  --parent-build-result /work/r7-init-bootstrap-1248-20261129-02/build-result.json \
  --portable-build-result-sha256 2d57399772baa84d6c7be0b336a7fb5bd137f0eb64daac4fd92af2d31cbe485d \
  --native-media-result /work/r7-uart-icc-media-1248-20261129-02/result.json \
  --work /private/output/bootstrap
```

`--portable-build-result-sha256` is the existing compatibility spelling for the
expected parent receipt hash; `--parent-build-result` makes the native parent
path explicit. Feed the resulting build receipt to
`derive_early_suppliers_initrd.py` with the exact original initrd/hash and a new
output directory. The native profile refuses a different kernel, module media,
parent source, parent ELF, recipe, policy or initrd ancestry.
