#!/usr/bin/env bash
# Run the Round 17 full-9-bus GENI I2C companion probe on qemu-tb371fc PR #126.
set -euo pipefail

HERE="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd -- "$HERE/../../../.." && pwd)"
: "${QEMU_BINARY:?set QEMU_BINARY to the downloaded qemu-system-aarch64}"
: "${KERNEL_IMAGE:?set KERNEL_IMAGE to the Round 17 Image}"
: "${QEMU_DTB:?set QEMU_DTB to sm8250-lenovo-tb371fc-round17-qemu-full-9-bus-6.12.dtb}"
: "${INITRAMFS:?set INITRAMFS to the Round 17 signed-module initramfs}"
: "${SERIAL_LOG:?set SERIAL_LOG to the output serial-log path}"

for path in "$QEMU_BINARY" "$KERNEL_IMAGE" "$QEMU_DTB" "$INITRAMFS"; do
    if [[ ! -f "$path" ]]; then
        printf 'missing input: %s\n' "$path" >&2
        exit 2
    fi
done
# GitHub artifact downloads normalize permissions to 0644. The workflow
# restores +x after checking the pinned SHA-256; fail early if a caller did not.
if [[ ! -x "$QEMU_BINARY" ]]; then
    printf 'QEMU binary is not executable: %s\n' "$QEMU_BINARY" >&2
    exit 2
fi
mkdir -p -- "$(dirname -- "$SERIAL_LOG")"

append="console=ttyMSM0,115200 earlycon=qcom_geni,0xa90000 keep_bootcon rdinit=/init loglevel=7 initcall_blacklist=qcom_llcc_driver_init,tsens_driver_init,disp_cc_sm8250_driver_init,gpu_cc_sm8250_driver_init,video_cc_sm8250_driver_init,ufs_qcom_pltform_init,dwc3_qcom_driver_init,qpnp_tm_driver_init,sdhci_msm_driver_init,genpd_power_off_unused,alsa_sound_last_init,clk_disable_unused"
if [[ -n "${QEMU_EXTRA_APPEND:-}" ]]; then
    append+=" $QEMU_EXTRA_APPEND"
fi

cmd=(
    "$QEMU_BINARY"
    -machine "tb371fc,geni-i2c-enabled=on,ctn730-reference=on,ktz8866-reference=on,tfa9894-reference=on,mm8013-reference=on,smb1396-reference=on,kbd-hid-reference=on,nb7vpq904m-reference=on,ps5169-reference=on,ps5169-stock-seq=on,dio4480-reference=on,spmi-profile=reference,pmic-io-reference=on,pon-pshold-reference=on,adc5-reference=on,usb-reference=on,sdcc2-reference=on,psci-cpuidle-reference=on,rpmh-profile=reference"
    -accel tcg,thread=single
    -smp "${QEMU_SMP:-8}"
    -m 8G
    -kernel "$KERNEL_IMAGE"
    -dtb "$QEMU_DTB"
    -initrd "$INITRAMFS"
    # PR #126 leaves PDC/LLCC/TSENS/DISPCC/GPUCC/VIDEOCC MMIO and the QCOM UFS
    # host probe unmodeled for this I2C-focused run. The Round 17 DTS maps PDC
    # registers to dedicated reserved memory (a QEMU-only domain shim); the
    # remaining unmodeled initcalls stay blacklisted. RPMh/RSC, all 9 GENI I2C
    # adapters and PM domains remain intact.
    # keep_bootcon avoids the QEMU-only earlycon unregister_console_locked()
    # -> synchronize_srcu() deadlock while deferred GENI probes register ttyMSM0.
    -append "$append"
    -global qcom-gpu-cx-gdsc.boot-collapsed-reference=off
    -global dio4480-reference.firmware-powered=on
    # The HS UART reference profile publishes wrapper 0's version word at
    # 0x9c0004. Without this opt-in the QUP wrapper has no readable version MMIO.
    -global qcom-sm8250-geni-hs.enabled-reference=on
    # PR #126 provides all three QUP version words through its HS UART and
    # native-I2C fallback. Do not overlay a generic loader on those MMIO windows.
    # The Round 17 DTS keeps the Round 16 QUP topology and disables SE4 only.
    -nographic
    -monitor none
    -no-reboot
)
# Optional whitespace-separated QEMU options for controlled timing experiments.
# Parse without eval; quoting remains the caller's responsibility.
read -r -a qemu_extra_args <<< "${QEMU_EXTRA_ARGS:-}"
if (( ${#qemu_extra_args[@]} )); then
    cmd+=("${qemu_extra_args[@]}")
fi
if [[ -n "${QEMU_GDB_PORT:-}" ]]; then
    cmd+=(-gdb "tcp::$QEMU_GDB_PORT")
fi
if [[ "${QEMU_GDB_WAIT:-0}" == "1" ]]; then
    cmd+=(-S)
fi
printf '%q ' "${cmd[@]}"
printf '\n'
timeout --signal=TERM --kill-after=10s 600s "${cmd[@]}" 2>&1 | tee "$SERIAL_LOG"
