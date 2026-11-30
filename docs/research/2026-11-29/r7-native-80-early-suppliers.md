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

## Actual native observation with QEMU B09

The paired initramfs was actually booted once with the original Image, original
DTB, original signed modules and original DSC panel configuration. QEMU was the
frozen B09 binary built from production commit
`26b954fe8a7dc681ccbf879e31099450841689df`, SHA256
`79534a766af5f1ef83bee0777da4a4dfc17d1c9d199ace16e98237af359cba2d`.
The DTB remained
`c0df167f539e3f68d7aed019a27ac323109c276c016cf5db6ba67326c0e11e49`.
The declared RSC firmware handoff, MDSS UBWC and DPU reference capabilities were
enabled explicitly. Firmware framebuffer and DPU outputs were observed
independently; no host pixel writes, peripheral writes, IRQ injection or device
rebinding was used.

The new loader completed its intended operation:

```
TB371FC_EARLY_SUPPLIERS_V1 COMPLETE uptime=14.655270 kmod_exit=0 enforcing=1
```

Both signed supplier modules (`qcom_rpmh_regulator` and `dispcc_sm8250`) loaded,
and the loader reached its `EXEC_SYSTEMD enforcing=1` marker. The RSC hardware
request and hardware-controlled GDSC power were both observed on. Linux then
successfully wrote the real MDSS UBWC configuration `0x103e`, `2`, `1`; the
earlier `0x0ae00144` power-unknown failure was no longer the stopping point.

This run **did not pass native userspace or display acceptance**. At guest
time 15.253953 seconds the next unmodeled read, physical `0x0af00030` (four
bytes), caused synchronous external abort `0x96000010`. The stack includes
`regmap_mmio_read32le`, `alpha_pll_lucid_prepare`, `of_clk_set_defaults` and
`mdss_probe`. This is the DISPCC PLL0 STATUS register used by the paired
Linux driver to read Lucid `PCAL_DONE` before calibration. The original
v6.12.114 driver source is available in
[clk-alpha-pll.c](https://github.com/gregkh/linux/blob/v6.12.114/drivers/clk/qcom/clk-alpha-pll.c)
and [dispcc-sm8250.c](https://github.com/gregkh/linux/blob/v6.12.114/drivers/clk/qcom/dispcc-sm8250.c).
The public files match the actual retained kernel files byte-for-byte, with
SHA256 `d6936e6e7b6d316ecadd893eb0647465a36dbfa1f978829fc822b0adf33ae85c`
and `3ca29a9e75955aa707d820f5e67a1b94c34b69f901f4b275d45bab07e8538c56`.

No login, simpledrm binding or native DPU frame was observed. The DPU frame and
successful-DMA counters remained zero. Real QMP captures were black on both
the 2944×1840 firmware framebuffer and the separate 640×480 initial DPU console;
these are not synthetic display images or evidence of panel initialization.

The run stopped at that first kernel panic and then completed normal QMP quit
and process reap with QEMU exit 0. The failing acceptance command returned 1.
There was no forced terminate/kill; the isolated container was removed. The
container used 2 CPUs and a 10 GiB memory limit, with the unchanged 8-vCPU/8-GiB
guest. The actual QEMU process was observed at nice 10 and best-effort I/O
priority 7. `/work` and the frozen binary were mounted read-only; the root
drive used a private writable snapshot. Source Image/initrd/DTB/root-image and
binary metadata remained unchanged, and the 4 GiB source root was not rehashed.

Evidence is retained in the Linux build volume at
`/work/r7-native-display-9811-01`:

| Evidence | SHA256 |
| --- | --- |
| `run-01/result.json` | `c1dabdbb4fed919416acc8017c78b06c620736826d2a1f7ae1e6c1a8282828a4` |
| `launcher-result.json` | `bc5320be5138667f0fd49d996c781cc03cef1ce21e442381690be3edeb300b36` |
| Frozen native runner | `796aced3ef8a1014629311434847e504b71a9dbc787cc144358d376c36d59bbb` |
| Actual firmware framebuffer PNG | `6f81b4cc4aac1d536c330c445c62b60cf29362343429f04f00007f311f4b7f25` |
| Actual DPU console PNG | `441da7236f6ffdd8fb4cdfa2d9ce7b8d8df8cf2f7a8e82c530714d92266ce613` |

The paired early loader is now verified through normal supplier completion
under Enforcing. The remaining PLL STATUS/recipe capability is a separate QEMU
change. A subsequent native run must retain these inputs and record that
additional capability explicitly; this failed B09 receipt must remain intact.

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
