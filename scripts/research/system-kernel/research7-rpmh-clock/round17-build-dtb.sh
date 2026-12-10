#!/usr/bin/env bash
# Build the current Round 17 QEMU overlay with a pinned Linux 6.12.114 dtc.
set -euo pipefail

HERE="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd -- "$HERE/../../../.." && pwd)"
: "${LINUX_SRC:?set LINUX_SRC to a Linux 6.12.114 source tree}"
: "${OUTPUT_DTB:?set OUTPUT_DTB to the output DTB path}"
DTC="${DTC:-$LINUX_SRC/scripts/dtc/dtc}"

if [[ ! -x "$DTC" ]]; then
    printf 'missing executable dtc: %s\n' "$DTC" >&2
    exit 2
fi
if [[ ! -f "$LINUX_SRC/arch/arm64/boot/dts/qcom/sm8250.dtsi" ]]; then
    printf 'missing Linux SM8250 DTS includes: %s\n' "$LINUX_SRC" >&2
    exit 2
fi
# include/dt-bindings/input/linux-event-codes.h is a relative symlink to
# ../../uapi/linux/input-event-codes.h.  Extracting only include/dt-bindings
# leaves that symlink dangling and makes pm8150.dtsi -> input/input.h fail.
if [[ ! -f "$LINUX_SRC/include/uapi/linux/input-event-codes.h" ]]; then
    printf 'missing Linux UAPI input-event-codes.h (required by the dt-bindings input symlink): %s\n' "$LINUX_SRC" >&2
    exit 2
fi

out_dir="$(dirname -- "$OUTPUT_DTB")"
mkdir -p -- "$out_dir"
work="$(mktemp -d "$out_dir/round17-dtb.XXXXXX")"
trap 'rm -rf -- "$work"' EXIT
overlay="$work/overlay"
mkdir -p -- "$overlay"
cp -- "$REPO_ROOT"/mainline-port/arch/arm64/boot/dts/qcom/sm8250-lenovo-tb371fc*.dts "$overlay/"

# Vanilla Linux 6.12 does not label the SoC's zap-shader child.  The
# checked-in board DTS references that label, while the original QEMU build
# used the equivalent nested-node form.  Normalize only that exact block in
# the temporary overlay so the current tree can be compiled reproducibly
# without changing the checked-in provenance surface.
python3 - "$overlay/sm8250-lenovo-tb371fc.dts" <<'PY'
import pathlib
import sys

path = pathlib.Path(sys.argv[1])
text = path.read_text(encoding="utf-8")
old = '''&gpu {
\tstatus = "okay";
};

&gpu_zap_shader {
\tfirmware-name = "qcom/sm8250/lenovo/tb371fc/a650_zap.mbn";
};'''
new = '''&gpu {
\tstatus = "okay";

\tgpu_zap_shader: zap-shader {
\t\tfirmware-name = "qcom/sm8250/lenovo/tb371fc/a650_zap.mbn";
\t};
};'''
if text.count(old) != 1:
    raise SystemExit("unexpected base GPU block; refusing implicit DTS normalization")
text = text.replace(old, new, 1)
# These two macros were removed from the public clock bindings after the
# original local build.  The SoC's own DSI nodes use indices 0 and 1.
old = '''\tassigned-clock-parents = <&mdss_dsi0_phy DSI_BYTE_PLL_CLK>,
\t\t\t\t <&mdss_dsi0_phy DSI_PIXEL_PLL_CLK>;'''
new = '''\tassigned-clock-parents = <&mdss_dsi0_phy 0>,
\t\t\t\t <&mdss_dsi0_phy 1>;'''
if text.count(old) != 1:
    raise SystemExit("unexpected base DSI clock block; refusing implicit DTS normalization")
path.write_text(text.replace(old, new, 1), encoding="utf-8")
# The known-good final88 QEMU DTB also kept the fixed backlight-HWEN
# regulator disabled.  The checked-in board source predates that QEMU-only
# choice, so apply the same exact temporary normalization here.  Otherwise the
# regulator probes and the reference boot stalls before PID 1.
path = pathlib.Path(sys.argv[1]).with_name("sm8250-lenovo-tb371fc-round16-complete-6.12.dts")
text = path.read_text(encoding="utf-8")
old = '''\t\tregulator-always-on;
\t\tstartup-delay-us = <150>;
\t};
};

&backlight_a {'''
new = '''\t\tregulator-always-on;
\t\tstartup-delay-us = <150>;
\t\tstatus = "disabled";
\t};
};

&backlight_a {'''
if text.count(old) != 1:
    raise SystemExit("unexpected backlight-HWEN regulator block; refusing implicit DTS normalization")
path.write_text(text.replace(old, new, 1), encoding="utf-8")
PY

cpp -nostdinc -undef -D__DTS__ -x assembler-with-cpp \
    -I"$LINUX_SRC/scripts/dtc/include-prefixes" \
    -I"$LINUX_SRC/include" \
    -I"$LINUX_SRC/arch/arm64/boot/dts/qcom" \
    -I"$overlay" \
    "$overlay/sm8250-lenovo-tb371fc-round17-qemu-full-9-bus-6.12.dts" \
    -o "$work/round17.dts.pp"
if ! "$DTC" -I dts -O dtb -o "$OUTPUT_DTB" "$work/round17.dts.pp" 2>"$work/dtc.log"; then
    cat "$work/dtc.log" >&2
    exit 1
fi
sha256sum "$OUTPUT_DTB"
