# Native GENI UART provider build and same-build media

This directory retains the exact executed incremental construction, validation,
media refresh and DT derivation scripts. They have fixed historical input and
output paths and are evidence for this attempt, not the portable fresh-build
entry. Do not rerun them against the existing output directories.

The supported fresh kernel entry is
`scripts/research/system-kernel/research7-rpmh-clock/build_rpmh_candidate.py
--native-console` with a new work directory. Its normal source inventory,
fresh output, newly generated signing certificate, exact Kconfig, signature
and module ABI checks still apply. The existing default build remains the
84-module R7 profile. The executed incremental build retained its previous
certificate and output cache; it is explicitly a development input and does
not claim completion of that fresh construction or generic-VM qualification.

## Required built-in dependency closure

Linux 6.12.114 `qcom_geni_serial_probe()` obtains the GENI interconnect paths
and sets their bandwidth before adding the UART port. In this DT the
`qup-core` path uses QUP virtual interconnect; `qup-config` traverses GEM NoC
and configuration NoC. These nodes all use the SM8250 RPMh interconnect
provider and BCM voter. Loading them from the eventual root filesystem is
too late for an early console before unused-clock shutdown.

The optional fragment explicitly enables `INTERCONNECT_QCOM` and
`INTERCONNECT_QCOM_SM8250`. The resolved config changes exactly five existing
module symbols to built-in: those two plus `INTERCONNECT_QCOM_BCM_VOTER`,
`INTERCONNECT_QCOM_RPMH_POSSIBLE` and `INTERCONNECT_QCOM_RPMH`. The GENI UART,
console, GENI SE, GCC, pinctrl, Command DB, RPMh, RPMh power-domain and PM OPP
prerequisites were already built-in. RPMh regulator remains a module because
it is not a direct dependency of this UART's probe path.

The default resolved config retains SHA256
`cd721e940ae899b57296af7370615a1b135947cde2eb943818d001dab9556f7f`.
The optional profile's actual `olddefconfig` output is byte-identical to the
builder expectation, SHA256
`58e6fe28260aba83236eb5865963fad6f51dfa321414291adae75335f102cbb5`.
Four actual former modules become built-ins; the installed module path set
changes from 84 to 80. The verifier now accepts an explicitly bound expected
count; its unchanged default is 84, and the exact path set, import CRCs,
vermagic and BTF section bounds remain mandatory.

## Executed media refresh

`incremental-build.py` copied the previous output cache into a new directory,
enabled only the two explicit Kconfig options, ran `olddefconfig`, built the
Image and modules and installed all 80 modules. Its first terminal receipt
remains failed: the old ABI verifier hard-coded 84 modules after the
successful build. `incremental-validate.py` used the count-aware verifier with
the exact 80-path set, verified all signatures and retained a new
`validated-result.json` without rewriting the failed attempt.

`repack.py` consumed that validated build. It refreshed all 80 modules in a
copy of the original ext4 root and all 20 retained initramfs modules from the
same build, removed the four now-built-in stale modules, installed the matching
Kbuild metadata and reran the target Fedora `depmod`. It read back the actual
ext4 payloads, file modes and SELinux labels; checked absence of each removed
module; checked unchanged unrelated archive members; and passed read-only
`e2fsck -f -n`. The original root identity remains unchanged.

The earlier PSCI-only build demonstrated why matching release, signature
certificate and symbol CRCs is insufficient for old module reuse: its BTF
base changed. This refresh uses kernel and module payloads from the same
Kbuild output rather than inferring compatibility from CRCs alone. These
offline checks do not prove guest module loading or root boot.

## Explicit development DT

`derive-dtb.py` made only three semantic changes to a copy of the retained
board DT: enable existing `/soc@0/geniqup@ac0000/serial@a90000`, add `serial0`
pointing there, and select it as `stdout-path`. It changed no pinmux,
register, clock, interrupt or power-domain property.

The first `fdtput` serialization left nonzero property padding, which the
paused Linux07 layout gate correctly rejected before executing a guest.
`normalize-dtb.py` used a DTB-to-DTB `dtc` round trip, checked identical
semantic trees, and required the unchanged strict DT parser to accept the
new bytes. The original DT and failed first derivative remain retained.
The canonical second derivative is embedded in media02 and is clearly
declared a development DT, not an original or physically tested DT.

## Runtime boundary

Linux08 used the new Image, media02 and canonical DT with both
`cpuidle.off=1` and `clk_ignore_unused` removed. The paused input/layout gate
passed and the guest executed. QUP wrapper version and several I2C probes
advanced, but the real UART did not register and the run did not reach init
or mount the real root.

A bounded diagnostic request stopped the owned process, captured CPU/GIC/UART
state, then quit and reaped QEMU without termination or kill. Seven CPUs
were in `local_cpu_stop`, and the remaining CPU was in the die-lock path
while early-console clocks were unavailable. Inspection then proved that
the QEMU board connected a90000 to wrapper 2 while both the mainline and
captured vendor DT bindings identify wrapper 1. That board/GCC correction
is a separate QEMU change. A clean controller exit and absence of a printed
panic are not userspace success.

`result-summary.json` binds the executed scripts and retained receipts,
artifact identities, exact config delta, module counts and Linux08 stop
evidence. No fresh-recipe, full userspace, physical UART or physical-device
acceptance is claimed here.
