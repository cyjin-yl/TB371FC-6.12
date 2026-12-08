# Round 6 Hardware Contract: Type-C/DP Redriver, Dual-DSI Panel, Touch/Pen SPI, QCA6390 & Open Porting Gaps

Date: 2026-12-08  
Scope: **Static mainline Linux 6.12 DTS graph + sanitized read-only Android observation + upstream driver register contract.** Does **not** claim physical Linux 6.12 boot, DP Alt-Mode link training, native dual-DSI panel illumination, interactive touch/pen acceptance, RF connectivity, or charging validation.

## Verified Cross-Repo Hardware Matrix

| Subsystem | Mainline Linux 6.12 DTS (`sm8250-lenovo-tb371fc.dts`) | Live Android / Upstream Driver Anchor | Status & Next Action |
| --- | --- | --- | --- |
| **Type-C / PD / DP Alt-Mode (`PM8150B` + `NB7VPQ904M`)** | `&pm8150b_typec` (`okay`, `svid=0xff01`, `vdo=0x00001c46`) ↔ `&i2c15` `typec-mux@1c` (`onnn,nb7vpq904m`, `data-lanes = <0 1 2 3>`) ↔ `&usb_1_qmpphy` ↔ `&mdss_dp_out` | Live `6-001c` on `884000.i2c`; upstream Linux 6.12 `drivers/usb/typec/mux/nb7vpq904m.c` (`GEN_DEV_SET 0x00`, `EQ 0x01..0x07`, `OUT_COMP 0x02..0x08`, `AUX_CC 0x09`, `CHIP_VERSION 0x17`, `FLAT_GAIN/LOSS_MATCH 0x18..0x1f`) | Next `qemu-tb371fc` GENI SE15 companion model alongside quad TFA9894; physical DP Alt-Mode test pending |
| **Type-C SBU Audio Switch (`FSA4480`)** | `&i2c19` `typec-mux@42` (`fcs,fsa4480`) ↔ `&pm8150b_typec_sbu_out` | Live `8-0042` on `894000.i2c`; already modeled in `qemu-tb371fc` (`fsa4480-reference.c`) | Staged; audio routing & physical verification pending |
| **Dual-DSI 2944×1840 Panel** | `&mdss_dsi0` + `&mdss_dsi1` (`qcom,dual-dsi-mode`, `qcom,sync-dual-dsi`, `display_panel: panel@0`, `lenovo,tb371fc-boe-nt36532`, `reset-gpios = GPIO69 ACTIVE_LOW`, `rotation = 270`, `disabled`) | Live Android `available_refreshrates = 30_60_120_144`, `ro.sf.lcd_density = 340` | Requires fitted BOE/Tianma variant confirmation before enabling native DSI |
| **Novatek NT36532 Touch & AP500U Pen** | `&spi14` `touchscreen@0` (`novatek,NVT-ts-spi`, `9.6 MHz`, `reset GPIO56`, `irq GPIO68`, `panel-id GPIO82`, `swrst-n8-addr 0x1fb43e`, `disabled`) | BOE & Tianma fw paths staged; TLMM `gpio40..43` | Physical reset polarity & interactive touch/pen acceptance pending |
| **QCA6390 Wi-Fi / BT & Remoteprocs** | `&pcie1` (`wake-gpios = GPIO81`, remapped from `GPIO84`), `wlan_en = GPIO20`, `bt_en = GPIO21`, `&uart6` `qcom,qca6390-bt`; `&adsp`/`&cdsp`/`&slpi` `qcom/sm8250/lenovo/tb371fc/*.mbn` | Staged in mainline DTS | Mainline 6.12 RF & DSP runtime validation pending |
| **NXP CTN730 Pen Wireless Charger (Open Gap)** | Absent from mainline DTS (`&i2c1` comment placeholder only) | Live `0-0028` on `984000.i2c`, reset `GPIO84`, enable `GPIO160`, IRQ `GPIO111` | Open porting gap: downstream protocol audit & mainline driver required |
| **Qualcomm SMB1396 Charge Pump (Open Gap)** | Absent from mainline DTS (`&i2c16` unconfigured) | Live `7-0034` on `888000.i2c` (`qcom,i2c-pmic`, child `qcom,smb1396-div2-cp-master` in `2026-11-24-live-android-baseline.json`) | Open porting gap: exact SM8250/PM8150B + SMB1396 charging policy required |

## Verification

```bash
python3 -B scripts/research/system-kernel/research7-rpmh-clock/test_typec_dsi_touch_connectivity_contract.py -v
python3 -B -O scripts/research/system-kernel/research7-rpmh-clock/test_typec_dsi_touch_connectivity_contract.py -v
python3 -B -O scripts/research/system-kernel/research7-rpmh-clock/test_typec_dsi_touch_connectivity_contract.py --verify-git-add-only
```
