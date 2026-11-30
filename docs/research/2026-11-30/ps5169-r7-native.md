# PS5169 R7 qualification and native binding observation

The PS5169 candidate from [PR46](https://github.com/cyjin-yl/TB371FC-6.12/pull/46)
has a matching R7 module and a fresh diagnostic initramfs. A real native Linux
run in QEMU loaded the module and bound **9-0028** to the **ps5169** driver.
The bounded diagnostic did **not** finish: no
`PS5169_NATIVE_DIAGNOSTIC_DONE` marker appeared before its 180-second timeout.

This record adds evidence to the already merged driver. It does not change
the driver, replace the earlier R6 compile-only record, or qualify a physical
mainline boot. Full receipts and exact launch argument arrays are in
[ps5169-r7-native.json](ps5169-r7-native.json).

## Evidence chain

The November 30 stock Android observation was `3-0028` on controller
`0xa84000`, node `hq_redriver@28`, bound to `ssusb redriver hq`.
Android's adapter number differs from mainline's SE9 numbering. The FDT
retrieved during this session was originally exported on **November 29**;
it was not a new raw-FDT capture. Its SHA-256 is
`5114262a0dea5ef82b53db69b3d489ddbe57040e1a50b57365e87a28d2946207`.

PR46 uses the explicit TB371FC board match and machine-compatible check for
firmware handoff. Generic PS5169 instances still require their real supply
and reset resources. The board path retains the supplied tuning and avoids
inventing those resources. This session did not establish the physical
revision, rail, reset connection, or USB/DP electrical behavior.

[QEMU PR103](https://github.com/cyjin-yl/qemu-tb371fc/pull/103) supplies a
restricted digital register target on SE9/0x28 with explicit power and an
explicit 256-byte handoff image. Its revision **0xbeef** is synthetic.
PR103 also fixes a concrete GENI model recovery defect: a received partial
FIFO word becomes visible after a later byte fails, while failure remains
set and CMD_DONE remains clear. All **11 actual QTest checks passed**.

PR103 is merged as `efbd6e1a5b1064568b001e89df6e36ee6529bc4b` into
`tb371fc-verified-completeness-r2-9811`, whose PR99 dependency supplies KTZ8866.
That is a named integration branch, not a claim about the repository's default
branch. The tested model head is
`5b0f9b89a35ae52c7eeebe7085b35894bb5a0852`.

## Matching R7 artifacts

The completed R7 build has release
`6.12.114-tb371fc-research7-rpmh-clock` and construction profile
`r7-native-display-v1`. Its existing 84 modules and prepared output were
reused read-only. The PS5169 module was built in a separate output using the
unchanged PR46 source, stripped of DWARF, and signed with the completed R7
build's signing identity in place. No private key was copied or exported.

| Artifact | Bytes | SHA-256 |
| --- | ---: | --- |
| R7 Image | 41,236,488 | `481ecf5173c06ba84a0ddd89734588d7674cbe8d683d3c554e7ff86068dd5859` |
| Signed PS5169 module | 25,537 | `e5eccc1700e622249e322dd907aeb05f69dc4df9c2f412f47d4ee4ed72710776` |
| Candidate board DT | 126,861 | `7adb233e9c7a06c1e7fb337bfbe534e07cb9a12cc993c540199414d354bfa30d` |
| QEMU handoff DT | 126,949 | `9247c393f60ecd25eb44877c79d67e6ddcda3d3046d92b341f875c3f06441faa` |
| Fresh diagnostic initramfs | 3,067,729 | `40e132493e4af4959f51623cefe985fb78fe01eda8657e825a4d7f21d49fbc21` |
| Static diagnostic init | 706,048 | `4d1d02924c91a9ccf1c71bdb20a76b735d7f96c88055d9b756b6838ef7851f97` |
| QEMU binary | 70,580,312 | `b51a07a0bdc4f34574637e44baa7501129240b9da6135a266b36bbece3f56b2c` |

The public signing certificate is 1,324 bytes, SHA-256
`8415f5828f7eaa932637a66f6c3e54c1d1ab31e6d093ac8b71fa86b3d5114893`.
The final offline signature verifier passed CMS/content/signer checks.
The final ABI verifier passed release/vermagic, imported symbol CRCs,
debug-info stripping, and bounded retained-BTF checks. These offline checks
did not themselves establish runtime loading; the later guest log supplies
that distinct observation. Earlier unsuccessful preparation/qualification
attempts remain in their original local logs.

Artifacts are retained inside CT102's existing build containers:

- Linux Image: `/work/r7-rpmh-clock-display-91bf-01/artifacts/Image`
- Signed module: `/work/continue-aadb-linux/r7-ps5169-qualified/ps5169.ko`
- Candidate DT: `/work/continue-aadb-linux/ps5169-board.dtb`
- Runtime DT and media: `/work/continue-aadb-linux/native-media001/`
- QEMU: `/work/continue-aadb-ps5169/build002/qemu-system-aarch64`
  in `qemu-tb371fc-dev`, with the identical binary copied into the Linux
  media directory for the bounded run.

The Image and the 85-module initramfs form a new explicitly recorded pair.
An older 80- or 84-module initramfs was not repurposed for this Image.

## Fresh media construction

[build_ps5169_diagnostic_initramfs.py](../../../scripts/research/usb/build_ps5169_diagnostic_initramfs.py)
checks the completed R7 receipt, every original module hash, the PS5169
signature/ABI receipts, and the common certificate. It creates a new newc
archive directly from ordinary files, containing the 84 original modules,
the additional PS5169 module, and a statically compiled AArch64 init. It
does not open an old initramfs or mount a host filesystem.

[ps5169_diagnostic_init.c](../../../scripts/research/usb/ps5169_diagnostic_init.c)
mounts the guest filesystems, logs the running release and command line,
calls `finit_module` for five real supplier modules followed by PS5169,
waits 20 guest seconds, and reads actual I²C name/driver symlinks. It then
attempts deferred-probe/module diagnostics and emits its completion marker.
The marker is not prewritten. The evidence parser additionally requires
the exact device address and driver basename.

Example construction, using a new output directory:

```sh
python3 scripts/research/usb/build_ps5169_diagnostic_initramfs.py \
  --kernel-work /work/r7-rpmh-clock-display-91bf-01 \
  --ps-module /work/continue-aadb-linux/r7-ps5169-qualified/ps5169.ko \
  --ps-signatures /work/continue-aadb-linux/r7-qualified-signature.json \
  --ps-abi /work/continue-aadb-linux/r7-qualified-abi.json \
  --dtb /work/continue-aadb-linux/ps5169-board.dtb \
  --init-source scripts/research/usb/ps5169_diagnostic_init.c \
  --out /work/continue-aadb-linux/native-media-new
```

The full 85-module manifest, init compiler command and source hashes are
preserved in the adjacent JSON. The construction receipt's
`guest_executed=false` remains accurate for that construction step; the
later run observations are recorded separately.

## Explicit QEMU DT handoff

The original candidate DT remains unchanged. A separate runtime DT applies
exactly four bootloader-reference properties, derived from a previously
validated native model DT:

| Node/property | Runtime handoff |
| --- | --- |
| `/aliases:serial0` | `/soc@0/geniqup@ac0000/serial@a90000` |
| `/memory@80000000:reg` | Cells `0 80000000 0 3bb00000 0 c0000000 1 c0000000` |
| `/soc@0/clock-controller@3d90000:power-domains` | Provider `/soc@0/rsc@18200000/power-controller`, domain 0 |
| GENI UART at `0xa90000:status` | `okay` |

The provider was resolved in the candidate DT before applying its phandle.
The complete four-property diff and fdtput arguments are recorded. This
does not turn those model-specific properties into physical-board fixes.

## Native observations

Both runs use the same four hashed inputs: QEMU, Image, initramfs and runtime
DT. They are finite direct children of a standard timeout in an existing
development container, with recorded memory/CPU resource checks and no
root filesystem drive. The exact argv arrays include the explicit model
profiles and seed path.

### Run 1: unused-clock boundary

The first run had a 90-second host timeout. Its serial output ends with:

```text
[    8.915572] calling  clk_disable_unused+0x0/0x208 @ 1
[    8.915904] clk: Disabling unused clocks
```

No diagnostic-init, module-load, binding, or DONE evidence appeared. The QEMU
console records termination by SIGTERM from timeout. The tmux window was
not retained, so its exact exit code was not observed and is recorded as
null. Serial silence alone does not prove a CPU deadlock.

The original logs and argv were preserved. A single diagnostic variant
added `clk_ignore_unused` to test the clock-handoff boundary with the same
four inputs and a 180-second host limit.

### Run 2: driver bound, diagnostic unfinished

The second run actually entered the diagnostic init. Its command line
included `module.sig_enforce=1` and `clk_ignore_unused`.
All six calls returned result 0 and errno 0:

1. `qcom-rpmh-regulator.ko`
2. `icc-bcm-voter.ko`
3. `interconnect_qcom.ko`
4. `icc-rpmh.ko`
5. `qnoc-sm8250.ko`
6. `extra/ps5169.ko`

The decisive guest output is:

```text
[   13.131664] tb371fc-ps5169: finit_module extra/ps5169.ko result=0 errno=0
[   33.284260] tb371fc-ps5169: i2c 9-0028 name=tb371fc-ps5169 driver=../../../../../../../bus/i2c/drivers/ps5169
```

The repeated console line denotes one device, not two. The final serial
file is 207,326 bytes, SHA-256
`9b455dea2ebf50a6a8b7e338312d945d4d15d0cbf10c351983e2202b85baf3a5`.
The last later output was `random: crng init done` at guest time 133.357868.
The retained tmux pane reports exit **124**.

No `PS5169_NATIVE_DIAGNOSTIC_DONE` appeared. Consequently:

| Check | Result |
| --- | --- |
| Matching offline R7 ABI/signature qualification | Passed |
| Five supplier modules and PS5169 loaded in the real guest kernel | Observed |
| Exact `9-0028` to `ps5169` binding | Observed |
| Full diagnostic completion and acceptance | **False** |
| Production clock-handoff fix | Not established |
| Physical mainline boot or physical USB/DP function | Not established |

The remaining serial/enumeration/diagnostic completion boundary needs further
investigation. `clk_ignore_unused` remains a diagnostic workaround. These
runs do not establish Fedora or display acceptance.

## Cross-track index

- **Physical I²C → Linux → QEMU:** the stock binding informs
  [Linux PR46](https://github.com/cyjin-yl/TB371FC-6.12/pull/46), its candidate
  DT and [QEMU PR103](https://github.com/cyjin-yl/qemu-tb371fc/pull/103).
  The physical observation, digital transport tests and native guest binding
  are separate verification layers.
- **Physical EL0 → UniXNU compatibility:** production QARMA and Linux syscall
  probes support [PR49](https://github.com/cyjin-yl/UniXNU-tb371fc/pull/49)
  and [PR50](https://github.com/cyjin-yl/UniXNU-tb371fc/pull/50).
  PR49 reached main at `04ea45aa`; PR50 entered the PR47 branch at
  `2983875b`, and [PR47](https://github.com/cyjin-yl/UniXNU-tb371fc/pull/47)
  reached main at `88cd551f`. This is compatibility evidence, not native
  UniXNU boot evidence.
- **Physical own-GLSL → QEMU GPU:** the original source/reload capture informs
  [PR100](https://github.com/cyjin-yl/qemu-tb371fc/pull/100)'s full MMIO GPU
  result. Its reviewed head `5ecbb646` merged as `0d942cc8` into
  `feat/tb371fc-native-adreno-execution-cf805`. That separate branch's
  shader execution result is not part of this PS5169 diagnostic binary.
