# Diagnostic early display suppliers in the R7 initramfs

This is an explicit diagnostic builder and initramfs derivation. It is not
selected by the canonical R7 constructor, generic-VM wrapper or native input
contract. The corrected diagnostic reached the next actual hardware failure:
an unmapped MDSS UBWC register. The original formal 80-module result and its
inputs remain reproducible without this helper.

The built-in MDSS and simple-framebuffer drivers need providers whose signed
modules are already present in the R7 initramfs. In the diagnostic baseline,
MDSS and simple-framebuffer reached the deferred-probe timeout at about
13.73 guest seconds; DISPCC initialized at 21.95–22.14 seconds. Adding another
copy of the module to the archive would not change that loading order.

The candidate keeps the kernel, device tree, SELinux policy, module bytes and
boot arguments unchanged. After the existing early SELinux loader has loaded
its policy, completed the full recursive relabel and checked Enforcing, it
invokes the archive's normal kmod to load `qcom_rpmh_regulator`,
`qnoc_sm8250` and `dispcc_sm8250`, before starting systemd. It does not alter
the kernel's deferred-probe timeout. Module signature enforcement remains a
kernel decision; no force or signature-bypass option is used.

The new helper uses the exact TB371FC compatible string and kernel release.
Generic `linux,dummy-virt` guests emit an explicit skip marker and follow the
original systemd path. On TB371FC, a nonzero kmod result or a 20-second guest
monotonic deadline is an explicit failure. A timed-out child is killed and
reaped. Successful module insertion alone is not a display-device probe result.

## Match the existing policy and both native entry programs

The two existing development environments have distinct parent loaders:

| Parent profile | Policy bytes | Parent loader SHA-256 prefix | Module inventory |
| --- | ---: | --- | --- |
| `portable-v1` | 3,835,468 | `f454b8b3` | 80 in the root, 20 in this initramfs |
| `oomd-journal-v1` | 3,835,480 | `39b88fad` | 84 in the root, 24 in this initramfs |

The complete parent C sources differ only in the exact policy-size check.
The builder pins each parent source, recipe, ELF and policy independently and
adds the same supplier fragment. The OOMD/journal diagnostic policy is not
substituted into the canonical 80-module environment.

The actual entry chain remains `/init.tmpfs` → `/init.tmpfs-wait` → `/init`.
The waiter checks the byte length of `/init`; therefore its fixed V2 source is
also rebuilt with only `HELPER_SIZE` changed from 72,528 to the new loader's
actual byte length, recorded in the paired build receipt. Its PID 1, saved-root descriptor, child-cleanup, old-root
emptiness, file ownership, mode, SELinux state and timeout checks are retained.

The diagnostic image derivation replaces exactly `init` and
`init.tmpfs-wait`. Every other newc record and payload is copied unchanged,
including the raw early archive, the stage-0 wrapper, policy, libraries,
modules, metadata and symbolic links. The main archive is recompressed with
a deterministic gzip timestamp. The receipt records both changed members and
does not inherit a generic-VM or native-userspace pass.

Supplier discovery reads the actual `modules.dep` and `modules.builtin`
inventories. It records the signed module dependency closure without assuming
the total archive module count. The 84-module kernel has a loadable QNoC
closure; the 80-module kernel declares QNoC built in.

## Build and derive in new output directories

`build_early_suppliers.py` accepts an explicit parent profile and the SHA-256
of its completed build receipt. It checks the fixed compiler, package versions
and SELinux headers, compiles both AArch64 programs, and records their source,
ELF and target bindings. It never executes a guest, loads a policy or loads a
module.

`derive_early_suppliers_initrd.py` requires the exact source initramfs digest
and the new completed build receipt digest. The source policy and original
`/init` must belong to the same parent profile. A fresh output directory is
required. Existing roots, initramfs images and receipts are left unchanged.

The focused regression suite is:

```sh
python3 -B -O scripts/research/system-kernel/research7-rpmh-clock/test_early_suppliers.py
```

It covers exact parent-source recovery, policy-profile separation, the waiter's
single-constant derivation, real newc record preservation, gzip boundaries,
ordinary-file requirements and loadable-versus-built-in supplier resolution.
Synthetic fixtures make no runtime claim.

## Runtime qualification boundary

Generation 004 passed construction checks but failed its real TB371FC run:
PID 1 exited after policy loading. The actual AArch64 kmod ELF subsequently
rejected `kmod modprobe --help` with exit status 1 and `invalid command
'modprobe'`. Invoking that same ELF with `argv[0]` set to `modprobe` returned
the normal modprobe help and exit status 0. No modules were loaded by those
CLI checks.

Generation 005 uses the verified multicall invocation. It also mirrors failure
phase/reason, supplier begin/completion and child status to `/dev/kmsg` on a
best-effort basis, while preserving stderr and all original success/failure
decisions. The extra sink is needed before the serial console is ready; a
logging failure is never treated as a module-loading failure or success.
The failed generation and runtime records are retained.

The bounded generation-005 run then provided actual timing evidence:

| Kernel timestamp | Observation |
| --- | --- |
| `8.219647` | Early supplier BEGIN marker |
| `8.590` to `8.618` | DISPCC initialization, return code 0 |
| `9.243523` | COMPLETE marker, kmod exit 0 and Enforcing still 1 |
| `9.262` | MDSS begins probing |
| `9.285` | External abort in `mdss_runtime_resume` at its UBWC write |
| `9.345` | Kernel panic |

The faulting instruction writes `0x103e` to physical `0x0ae00144`.
That MDSS core word is separate from the modeled GDSC and DISPCC resources.
Early loading resolved the observed supplier ordering problem and exposed
the next missing hardware operation; it did not complete a display probe,
simple-framebuffer initialization or a usable userspace boot. The controller
correctly recorded failure and normal QMP shutdown/reaping. Its six bound
inputs matched their pre-run digests when checked after the run.

The paired generation-005 diagnostic image is 32,434,857 bytes, SHA-256
`ddca5ac944634cebbdfb26e740893d8c6f52b5b2f332e5dd935b2f5576067ab5`.
Its derivation receipt is 4,918 bytes, SHA-256
`3b54cf5332f202a6b7ba48c83ff02c50f05edde20a3a14d2e5185404ea814110`.
The loader is 73,176 bytes, SHA-256
`f47926f16dd2be78d252e43d3cc71d60ad820363e232dbae7f33a1a596073223`;
the paired waiter is 71,872 bytes, SHA-256
`3fcc8b94529b20814d6cc0a598bd7462a091fa6fe66f471af94f044fa146ee4e`.
These are the 84-module `oomd-journal-v1` diagnostic artifacts, not the
80-module `portable-v1` artifacts.

The helper remains opt-in while the MDSS hardware boundary is addressed.
A new matching 80-module construction and generic-VM qualification are
required before a formal native result can be attached to this generation.
Neither the earlier canonical pass nor a new QEMU model alone supplies that
qualification.
