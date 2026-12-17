# TB371FC wired sink-PD readiness (offline only)

No DT is changed and this gate does not activate a driver. It validates a future **inactive staging** tree, not an enabled connector or operational charging policy.

| Plane | Evidence | Unverified |
|---|---|---|
| Basic Linux charging | #155 patch 0030 is a manual PM8150B control driver with firmware-inherited limits. | Ordinary 5 V charge uptake, current sign/thermal telemetry and fault outcomes. Keep this test separate. |
| Type-C / ordinary USB-PD sink | Round 7 records PM8150B USB PDPHY at 0x1700 and the stock PS5169 binding; stock observation proved PD 3 and a bus above 5 V. | Linux connector/role-switch equivalence, PD PHY supply mapping and any actual fixed-PDO negotiation. |
| PPS / charge pump | Round 12 pins SMB1396 DT and SMB1398_V3 driver evidence. | USB-PD APDO/contract and real pump-active telemetry. Do not interpret stock pd_active=2 without its exact OEM enum. |

The [Linux v6.12 PM8150B DTS](https://github.com/torvalds/linux/blob/v6.12/arch/arm64/boot/dts/qcom/pm8150b.dtsi) has the disabled Type-C/PDPHY block with 0x1500 and 0x1700, and a separate disabled VBUS source regulator. The [binding](https://github.com/torvalds/linux/blob/v6.12/Documentation/devicetree/bindings/usb/qcom%2Cpmic-typec.yaml) pairs that block with connector and supplies; preexisting board redriver evidence does not by itself prove the full TCPM board graph. No board fragment is proposed until the exact boot DT and PD PHY supply/role-switch routes are reconciled. Do not enable this driver as a read-only probe.

Run `python3 -B scripts/research/r34/check_sink_pd_dtb.py --self-test` for host-only positive and negative tests. For a future built candidate pass `--dtb <offline.dtb> --port <pm8150b-typec-node> --vbus <pm8150b-vbus-node>`; pass `--pump <smb1396-div2-child>` whenever the candidate has that node. Verify pump presence separately from the pinned DT inventory; omission is not evidence of its absence. The gate requires disabled Type-C/VBUS (and mapped pump), exact two register windows, sink-only declaration, and no source/sink PDO or operating-power properties. It deliberately does not run regulator, USB or charging probes.

Before a future enablement proposal: pin baseline/candidate DT hashes; prove CC/PDPHY IRQ and regulator phandles, USB role-switch and fitted PS5169 graph against saved stock evidence (Round 7/12); resolve any duplicate schematic/source descriptions; review the Linux driver register writes and the VBUS-provider dependency for sink-only operation. Require a separately approved physical campaign for 5 V fallback, then fixed-PDO sink contract telemetry; PPS and charge pump stay out of that campaign.
