# TB371FC Round 5 Cross-Repo Hardware Contract: Quad TFA9894, Keyboard Cover I2C-HID, PM8150 SPMI RTC & Adreno 650

## Summary

Building strictly add-only on top of [PR #64](https://github.com/cyjin-yl/TB371FC-6.12/pull/64) (`3176bad56e1ace84a7f9000e106b30dab9c00e5e`), this contract anchors the next wave of TB371FC hardware bring-up across all three repositories and the physical Lenovo TB371FC (`4.19.157-perf+`):

| Subsystem | Physical TB371FC (sanitized read-only sysfs) | Mainline Linux 6.12 DTS (`sm8250-lenovo-tb371fc.dts`) | `qemu-tb371fc` Reference Model | `UniXNU-tb371fc` (macOS) |
|---|---|---|---|---|
| **Quad NXP TFA9894 Smart Amps** | `6-0034..6-0037` on `884000.i2c`, driver `tfa98xx` | `&i2c15` (`nxp,tfa9894`, TLMM active-high reset GPIO `115/117/118/116`, `status = "disabled"` pending acoustic container ID) | PR #118 (`ac864e30`), `tfa9894-reference=on` (`0x47493238`, `REV=0x1a94`) | Future ASoC/Audio driver target |
| **Lenovo Keyboard Cover I2C-HID** | `5-0060` on `a94000.i2c`, driver `i2c_hid` (`/soc/i2c@a94000/mouse@60`) | `&i2c13` (`hid-over-i2c`, `0x60`, TLMM GPIO114 active-low reset, GPIO108 active-high wake, GPIO110 level-low IRQ, `status = "okay"`) | PR #119, `kbd-hid-reference=on` (`0x47493239`, VID `17ef:6175`) | Future `IOHIDFamily` input target |
| **PM8150 SPMI RTC** | `c440000.qcom,spmi:qcom,pm8150@0:qcom,pm8150_rtc`, driver `rtc-pm8xxx` (`pmic_model=65566`, `pmic_die_revision=196608`) | SM8250 SPMI PMIC Arbiter v5 (`core 0x0c440000`, `chnls 0x0c600000`, `obsrvr 0x0e600000`, `cnfg 0x0c40a000`, `PPID 0x060/0x061`) | `spmi-profile=reference,usb-reference=on` (`qcom-pm8150-usb.c`) | PR #89 (`98e552b`), `scripts/route_a_tb371fc_rtc` (`IORTC` UTC backend) |
| **ON Semi NB7VPQ904M Redriver** | `6-001c` on `884000.i2c` (`/soc/i2c@884000/redriver@1c`) | `&i2c15` `typec-mux@1c` (`onnn,nb7vpq904m`) | Pending reference model | Future USB-C/DP alt-mode target |
| **CTN730 Pen Wireless Charger** | `0-0028` on `984000.i2c`, driver `ctn730` | Pending mainline DT binding | Pending reference model | Future accessory target |
| **Adreno 650 GPU** | `3d00000.qcom,kgsl-3d0`, driver `kgsl-3d`, live `Adreno650v3`, `max_gpuclk=683000000 Hz` | `&gpu` / `&gmu` `status = "okay"`, `&gpu_zap_shader` (`qcom/sm8250/lenovo/tb371fc/a650_zap.mbn`) | GPUCC + SMMU modeled; command submission/rendering pending | Native `Adreno650` driver target |

## Explicit Scope Boundaries

- Verifies static DTS consistency against sanitized physical TB371FC read-only sysfs contracts (`sysfs_dump_sha256: 8731a56a...`, `pmic_dump_sha256: 22cbff1a...`) and cross-repo QEMU/UniXNU contracts.
- Keeps `physical_device_tested: false`, `physical_device_modified: false`, `audio_acoustics_verified: false`, `dsp_firmware_verified: false`, `gpu_rendering_verified: false`, and `sensitive_identifiers_included: false`.
- Enforces strict add-only provenance relative to PR #62, PR #63, and PR #64.
