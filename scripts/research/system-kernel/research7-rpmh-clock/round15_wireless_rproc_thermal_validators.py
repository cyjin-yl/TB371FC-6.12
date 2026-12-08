#!/usr/bin/env python3
"""Validators for Round 15: QCA6390 Wi-Fi (PCIe0) & Bluetooth (&uart6) DTS
closure, 18/18 upstream SM8250 PIL reserved-memory alignment + XBL UEFI log
carveout, metadata-only stock firmware inventory (zero MAC/NV/persist/blobs),
quad-TFA9894 PRI_TDM_RX_0 + WCD938x SoundWire capture/headset UCM2 companion,
3-PMIC ADC5 thermal zones + cooling/s2idle/PDC audit, and strict add-only
provenance against PR #62..PR #74 anchors.
"""

from __future__ import annotations

import hashlib
import json
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
from typing import Any

HERE = pathlib.Path(__file__).resolve().parent
REPO_ROOT = HERE.parents[3]
sys.path.insert(0, str(HERE))

import round9_dtb_and_patches_validators as r9
import round11_build_qemu_smoke_validators as r11
import round14_qemu_bringup_validators as r14

CONTRACT_PATH = HERE / "tb371fc_round15_wireless_rproc_thermal_contract.json"
README_PATH = REPO_ROOT / "docs/research/2026-12-08/README-round15-wireless-rproc-thermal-audio.md"
DTS_PATH = (
    REPO_ROOT
    / "mainline-port/arch/arm64/boot/dts/qcom/sm8250-lenovo-tb371fc-round15-wireless-rproc-thermal-6.12.dts"
)
FW_MANIFEST_PATH = REPO_ROOT / "docs/research/2026-12-08/tb371fc-firmware-inventory-manifest.json"
UCM2_CAPTURE_PATH = REPO_ROOT / "mainline-port/ucm2/Lenovo/TB371FC/HiFi-capture-wcd938x-draft.conf"

ADD_ONLY_ANCHORS: tuple[tuple[str, str], ...] = (
    *r14.ADD_ONLY_ANCHORS,
    ("PR #74", "38adb71488c54be1bb33bcb6c442a70a35725405"),
)

HEX64_RE = re.compile(r"^[0-9a-f]{64}$")

FORBIDDEN_SUBSYSTEM_TOKENS: tuple[str, ...] = (
    "wlan_mac.bin",
    "bt_nv.bin",
    "htnv20.bin",
    "htnv10.bin",
    "/persist/",
    "/mnt/vendor/persist",
    "bdaddr",
    "ro.serialno",
)


def verify_deliverable_sha256s(contract: dict[str, Any], repo_root: pathlib.Path) -> dict[str, str]:
    expected = contract.get("deliverable_sha256")
    if not isinstance(expected, dict) or len(expected) != 3:
        raise ValueError("deliverable_sha256 must list exactly 3 Round 15 deliverables")
    actual: dict[str, str] = {}
    for rel, want in expected.items():
        p = repo_root / rel
        if not p.is_file():
            raise ValueError(f"Missing Round 15 deliverable: {rel}")
        text = p.read_text(encoding="utf-8")
        r11.check_sanitized(text, rel)
        got = hashlib.sha256(p.read_bytes()).hexdigest()
        if got != want:
            raise ValueError(f"SHA-256 mismatch for {rel}: expected {want}, got {got}")
        actual[rel] = got
    return actual


def verify_firmware_inventory_manifest(contract: dict[str, Any], repo_root: pathlib.Path) -> dict[str, Any]:
    path = repo_root / "docs/research/2026-12-08/tb371fc-firmware-inventory-manifest.json"
    raw = path.read_text(encoding="utf-8")
    r11.check_sanitized(raw, str(path))
    data = json.loads(raw)

    if data.get("schema") != "tb371fc-stock-firmware-inventory-v1":
        raise ValueError(f"Unexpected firmware inventory schema: {data.get('schema')!r}")

    subs = data.get("subsystems", {})
    # Never allow MAC/NV/persist filenames inside the subsystem inventory entries
    subs_serialized = json.dumps(subs, sort_keys=True).lower()
    # Allow explicit nv_note prose explaining exclusion, check all stock_path/name/linux_dest fields strictly
    for group_name, entries in subs.items():
        if not isinstance(entries, list) or not entries:
            raise ValueError(f"Firmware inventory group {group_name!r} must be a non-empty list")
        for entry in entries:
            for field in ("name", "stock_path", "stock_mdt", "linux_dest"):
                val = str(entry.get(field, "")).lower()
                for bad in FORBIDDEN_SUBSYSTEM_TOKENS:
                    if bad in val:
                        raise ValueError(
                            f"Forbidden calibration/NV/persist path {bad!r} in firmware inventory {group_name}.{field}: {val!r}"
                        )
    if "base64" in subs_serialized:
        raise ValueError("Firmware inventory must be metadata-only (no embedded payloads)")

    pil = {e["subsystem"]: e for e in subs["remoteproc_pil"]}
    expected_pil = {
        "adsp": (8220, 19, "0x8a100000", "0x1d00000"),
        "cdsp": (7660, 10, "0x87800000", "0x1400000"),
        "slpi": (8380, 21, "0x88c00000", "0x1500000"),
        "venus": (8220, 12, "0x86e00000", "0x500000"),
        "ipa_fws": (7020, 5, "0x86800000", "0x10000"),
    }
    if set(pil) != set(expected_pil):
        raise ValueError(f"Unexpected PIL subsystem set: {sorted(pil)}")
    for name, (mdt_b, segs, base_hex, size_hex) in expected_pil.items():
        e = pil[name]
        if (
            e["mdt_bytes"] != mdt_b
            or e["magic4_hex"] != "0x7f454c46"
            or e["split_segment_count"] != segs
            or e["reserved_mem_hex"] != base_hex
            or e["reserved_mem_size_hex"] != size_hex
        ):
            raise ValueError(f"PIL entry mismatch for {name}: {e}")

    gpu = {e["name"]: e for e in subs["adreno_gpu"]}
    if (
        gpu["a650_zap"]["bytes"] != 6860
        or gpu["a650_zap"]["split_segment_count"] != 3
        or gpu["a650_sqe.fw"]["bytes"] != 31632
        or gpu["a650_gmu.bin"]["bytes"] != 41548
    ):
        raise ValueError(f"Adreno A650 firmware metadata mismatch: {gpu}")

    wifi = {e["name"]: e for e in subs["qca6390_wifi"]}
    if (
        wifi["amss20.bin"]["bytes"] != 4384928
        or wifi["m3.bin"]["bytes"] != 266684
        or wifi["regdb.bin"]["bytes"] != 19348
        or wifi["Data.msc"]["bytes"] != 653600
        or wifi["bdwlan.elf + 28 bdwlan.e* board files"]["bytes"] != 57976
        or wifi["bdwlan.elf + 28 bdwlan.e* board files"]["board_variant_count"] != 28
    ):
        raise ValueError(f"QCA6390 Wi-Fi firmware metadata mismatch: {wifi}")

    bt = {e["name"]: e for e in subs["qca6390_bluetooth"]}
    if bt["htbtfw20.tlv"]["bytes"] != 205772 or bt["htbtfw10.tlv"]["bytes"] != 129964:
        raise ValueError(f"QCA6390 BT firmware metadata mismatch: {bt}")

    at = {e["name"]: e for e in subs["audio_and_touch"]}
    if (
        at["tfa98xx_QS.cnt"]["bytes"] != 26245
        or at["tfa98xx_YC.cnt"]["bytes"] != 26245
        or at["novatek_ts_tm_fw_6.bin"]["bytes"] != 245760
    ):
        raise ValueError(f"Audio/touch firmware metadata mismatch: {at}")

    total_entries = sum(len(v) for v in subs.values())
    if contract["remoteproc_and_firmware_inventory"]["manifest_entry_count"] != total_entries:
        raise ValueError(
            f"Contract manifest_entry_count mismatch: expected {total_entries}, "
            f"got {contract['remoteproc_and_firmware_inventory']['manifest_entry_count']}"
        )
    return {"firmware_manifest_ok": True, "total_entries": total_entries}


def verify_ucm2_capture_companion(repo_root: pathlib.Path) -> dict[str, Any]:
    path = repo_root / "mainline-port/ucm2/Lenovo/TB371FC/HiFi-capture-wcd938x-draft.conf"
    text = path.read_text(encoding="utf-8")
    r11.check_sanitized(text, str(path))

    if text.count("{") != text.count("}") or text.count("[") != text.count("]"):
        raise ValueError("Unbalanced braces or brackets in HiFi-capture-wcd938x-draft.conf")

    required_tokens = (
        "Syntax 4",
        'SectionDevice."Mic"',
        "TX_CDC_DMA_TX_3",
        "TX_CDC_DMA_TX_3 Channels' Two",
        "TX DEC0 MUX' SWR_MIC",
        "TX SMIC MUX0' ADC0",
        "ADC1_MIXER Switch' 1",
        "ADC1 Volume' 6",
        "TX DEC1 MUX' SWR_MIC",
        "TX SMIC MUX1' ADC3",
        "ADC4_MIXER Switch' 1",
        "ADC4 MUX' INP5",
        "ADC4 Volume' 6",
        'SectionDevice."Headphones"',
        "RX_CDC_DMA_RX_0",
        "RX_COMP1 Switch' 1",
        "HPHL_COMP Switch' 1",
        "HPHR_COMP Switch' 1",
    )
    for tok in required_tokens:
        if tok not in text:
            raise ValueError(f"UCM2 capture companion missing token {tok!r}")
    return {"ucm2_capture_companion_ok": True}


def verify_round15_dts_build_and_fdt(contract: dict[str, Any], repo_root: pathlib.Path) -> dict[str, Any]:
    dtc = r9.find_dtc()
    cpp = shutil.which("cpp")
    if not cpp:
        raise RuntimeError("`cpp` preprocessor not found in PATH")

    dts_dir = repo_root / "mainline-port/arch/arm64/boot/dts/qcom"
    r15_dts = dts_dir / "sm8250-lenovo-tb371fc-round15-wireless-rproc-thermal-6.12.dts"
    preflight = r14.load_preflight_module(repo_root)

    with tempfile.TemporaryDirectory(prefix="r15_dts_audit_") as td:
        root = pathlib.Path(td)
        inc = root / "include"
        r9._write_sm8250_stub_includes(inc)

        (inc / "dt-bindings/clock/qcom,camcc-sm8250.h").write_text(
            "#define CAM_CC_MCLK0_CLK 73\n#define CAM_CC_MCLK1_CLK 75\n",
            encoding="utf-8",
        )
        (inc / "dt-bindings/leds").mkdir(parents=True, exist_ok=True)
        (inc / "dt-bindings/leds/common.h").write_text(
            '#define LED_FUNCTION_FLASH "flash"\n#define LED_COLOR_ID_WHITE 0\n',
            encoding="utf-8",
        )
        (inc / "dt-bindings/iio").mkdir(parents=True, exist_ok=True)
        (inc / "dt-bindings/iio/qcom,spmi-vadc.h").write_text(
            "#define ADC5_XO_THERM_100K_PU 0x4c\n"
            "#define ADC5_AMUX_THM1_100K_PU 0x4d\n"
            "#define ADC5_AMUX_THM2_100K_PU 0x4e\n"
            "#define ADC5_AMUX_THM3_100K_PU 0x4f\n",
            encoding="utf-8",
        )
        (inc / "dt-bindings/sound").mkdir(parents=True, exist_ok=True)
        (inc / "dt-bindings/sound/qcom,q6dsp-lpass-ports.h").write_text(
            "#define PRIMARY_TDM_RX_0 24\n#define TX_CODEC_DMA_TX_3 120\n",
            encoding="utf-8",
        )

        extra_dtsi = """
/ {
	reserved-memory {
		gpu_mem: memory@8681a000 {
			reg = <0x0 0x8681a000 0x0 0x2000>;
			no-map;
		};
	};

	soc@0 {
		camcc: clock-controller@ad00000 {
			compatible = "qcom,sm8250-camcc";
			reg = <0 0x0ad00000 0 0x10000>;
			#clock-cells = <1>;
		};

		cci0: cci@ac4f000 {
			#address-cells = <1>;
			#size-cells = <0>;
			reg = <0 0x0ac4f000 0 0x1000>;
			cci0_i2c0: i2c-bus@0 {
				reg = <0>;
				#address-cells = <1>;
				#size-cells = <0>;
			};
		};

		cci1: cci@ac50000 {
			#address-cells = <1>;
			#size-cells = <0>;
			reg = <0 0x0ac50000 0 0x1000>;
			cci1_i2c0: i2c-bus@0 {
				reg = <0>;
				#address-cells = <1>;
				#size-cells = <0>;
			};
		};

		camss: isp@acb3000 {
			reg = <0 0x0acb3000 0 0x1000>;
		};

		pcie0: pcie@1c00000 {
			reg = <0 0x01c00000 0 0x3000>;
			#address-cells = <3>;
			#size-cells = <2>;
			device_type = "pci";
			bus-range = <0x00 0xff>;
			ranges = <0x02000000 0x0 0x60100000 0x0 0x60100000 0x0 0x01f00000>;
			pcieport0: pcie@0 {
				device_type = "pci";
				reg = <0x0 0x0 0x0 0x0 0x0>;
				bus-range = <0x01 0xff>;
				#address-cells = <3>;
				#size-cells = <2>;
				ranges;
			};
		};

		pcie0_phy: phy@1c06000 {
			reg = <0 0x01c06000 0 0x1000>;
		};

		venus: video-codec@aa00000 {
			reg = <0 0x0aa00000 0 0x100000>;
		};

		q6afedai: dais {
			#address-cells = <1>;
			#size-cells = <0>;
			#sound-dai-cells = <1>;
		};

		q6routing: routing {
			#sound-dai-cells = <0>;
		};

		pm8150_adc: adc@3100 {
			reg = <0 0x00003100 0 0x100>;
			#address-cells = <1>;
			#size-cells = <0>;
			#io-channel-cells = <1>;
		};

		pm8150_adc_tm: adc-tm@3500 {
			reg = <0 0x00003500 0 0x100>;
			#address-cells = <1>;
			#size-cells = <0>;
			#thermal-sensor-cells = <1>;
		};

		pm8150b_adc: adc@3101 {
			reg = <0 0x00003101 0 0x100>;
			#address-cells = <1>;
			#size-cells = <0>;
			#io-channel-cells = <1>;
		};

		pm8150b_adc_tm: adc-tm@3501 {
			reg = <0 0x00003501 0 0x100>;
			#address-cells = <1>;
			#size-cells = <0>;
			#thermal-sensor-cells = <1>;
		};

		pm8150l_adc: adc@3102 {
			reg = <0 0x00003102 0 0x100>;
			#address-cells = <1>;
			#size-cells = <0>;
			#io-channel-cells = <1>;
		};

		pm8150l_adc_tm: adc-tm@3502 {
			reg = <0 0x00003502 0 0x100>;
			#address-cells = <1>;
			#size-cells = <0>;
			#thermal-sensor-cells = <1>;
		};

		pm8150l_flash: led-controller@d300 {
			reg = <0 0x0000d300 0 0x100>;
		};
	};
};

&qupv3_id_1 {
	uart12: serial@a90000 {
		reg = <0 0x00a90000 0 0x4000>;
	};
};
"""
        sm_stub = inc / "sm8250.dtsi"
        sm_stub.write_text(sm_stub.read_text(encoding="utf-8") + extra_dtsi, encoding="utf-8")

        pre = root / "r15.pre.dts"
        dtb = root / "r15.dtb"
        subprocess.run(
            [
                cpp,
                "-nostdinc",
                "-I",
                str(inc),
                "-I",
                str(dts_dir),
                "-undef",
                "-x",
                "assembler-with-cpp",
                str(r15_dts),
                "-o",
                str(pre),
            ],
            check=True,
            capture_output=True,
            text=True,
        )
        proc = subprocess.run(
            [
                dtc,
                "-I",
                "dts",
                "-O",
                "dtb",
                "-W",
                "no-unit_address_vs_reg",
                "-W",
                "no-pci_device_reg",
                "-o",
                str(dtb),
                str(pre),
            ],
            check=True,
            capture_output=True,
            text=True,
        )
        if proc.stderr.strip():
            raise ValueError(f"Expected 0 dtc warnings on Round 15 DTS, got:\n{proc.stderr}")

        dtb_bytes = dtb.read_bytes()

    # Confirm Round 14 bring-up invariants still hold on stacked Round 15 DTB
    r14_audit = preflight.audit_round14_dtb_bytes(dtb_bytes)
    nodes = r9.parse_fdt(dtb_bytes)

    # 1. XBL UEFI log carveout
    xbl = nodes.get("/reserved-memory/memory@80880000")
    if xbl is None or "no-map" not in xbl or r9.fdt_u32_list(xbl["reg"]) != [0, 0x80880000, 0, 0x14000]:
        raise ValueError("Missing or malformed /reserved-memory/memory@80880000 (XBL UEFI log)")

    # 2. QCA6390 PCIe0 + swctrl-gpios + PCIe1 disabled
    if "swctrl-gpios" not in nodes.get("/qca6390-pmu", {}):
        raise ValueError("Missing swctrl-gpios on /qca6390-pmu")
    if r9.fdt_strings(nodes["/soc@0/pcie@1c00000"]["status"]) != ["okay"]:
        raise ValueError("&pcie0 must be enabled (status=okay)")
    if r9.fdt_strings(nodes["/soc@0/phy@1c06000"]["status"]) != ["okay"]:
        raise ValueError("&pcie0_phy must be enabled (status=okay)")
    wifi = nodes.get("/soc@0/pcie@1c00000/pcie@0/wifi@0")
    if wifi is None or r9.fdt_strings(wifi["compatible"]) != ["pci17cb,1101"]:
        raise ValueError("Missing pci17cb,1101 wifi@0 endpoint under &pcieport0")
    for supply in (
        "vddrfacmn-supply",
        "vddaon-supply",
        "vddwlcx-supply",
        "vddwlmx-supply",
        "vddrfa0p8-supply",
        "vddrfa1p2-supply",
        "vddrfa1p7-supply",
        "vddpcie0p9-supply",
        "vddpcie1p8-supply",
    ):
        if supply not in wifi:
            raise ValueError(f"QCA6390 wifi@0 missing regulator supply {supply!r}")
    if r9.fdt_strings(nodes["/soc@0/pcie@1c08000"]["status"]) != ["disabled"]:
        raise ValueError("&pcie1 must be disabled (unpopulated in physical TB371FC)")

    # 3. Bluetooth &uart6 + debug &uart12
    bt = nodes.get("/soc@0/geniqup@9c0000/serial@998000/bluetooth")
    if bt is None or r9.fdt_u32_list(bt["max-speed"]) != [3200000] or "wakeup-source" not in bt:
        raise ValueError("&uart6 bluetooth must specify max-speed=<3200000> and wakeup-source")
    if r9.fdt_strings(nodes["/soc@0/geniqup@ac0000/serial@a90000"]["status"]) != ["okay"]:
        raise ValueError("&uart12 debug console must be status=okay")

    # 4. Venus & GPU zap-shader firmware paths
    venus = nodes.get("/soc@0/video-codec@aa00000")
    if (
        venus is None
        or r9.fdt_strings(venus["status"]) != ["okay"]
        or r9.fdt_strings(venus["firmware-name"]) != ["qcom/sm8250/lenovo/tb371fc/venus.mbn"]
    ):
        raise ValueError("&venus must be okay with firmware-name=qcom/sm8250/lenovo/tb371fc/venus.mbn")
    zap = nodes.get("/soc@0/gpu@3d00000/zap-shader")
    if zap is None or r9.fdt_strings(zap["firmware-name"]) != ["qcom/sm8250/lenovo/tb371fc/a650_zap.mbn"]:
        raise ValueError("&gpu zap-shader must set firmware-name=qcom/sm8250/lenovo/tb371fc/a650_zap.mbn")

    # 5. Sound card draft & q6afedai hex unit-address DAI nodes (0x18=24, 0x78=120)
    snd = nodes.get("/sound")
    if (
        snd is None
        or r9.fdt_strings(snd["compatible"]) != ["qcom,sm8250-sndcard"]
        or r9.fdt_strings(snd["status"]) != ["disabled"]
    ):
        raise ValueError("/sound draft card must be qcom,sm8250-sndcard with status=disabled")
    codec_dai = nodes.get("/sound/tfa9894-tdm-dai-link/codec")
    if codec_dai is None or len(r9.fdt_u32_list(codec_dai["sound-dai"])) != 8:
        raise ValueError("/sound/tfa9894-tdm-dai-link/codec must bind all 4 TFA9894 amplifiers (8 cells)")
    dai18 = nodes.get("/soc@0/dais/dai@18")
    dai78 = nodes.get("/soc@0/dais/dai@78")
    if dai18 is None or r9.fdt_u32_list(dai18["reg"]) != [24]:
        raise ValueError("Missing &q6afedai dai@18 (PRIMARY_TDM_RX_0 = 24)")
    if dai78 is None or r9.fdt_u32_list(dai78["reg"]) != [120]:
        raise ValueError("Missing &q6afedai dai@78 (TX_CODEC_DMA_TX_3 = 120)")

    # 6. All 7 PMIC ADC5 thermal zones & exact stock trip thresholds
    expected_trips = {
        "/thermal-zones/xo-thermal/trips/xo-step0": 42000,
        "/thermal-zones/xo-thermal/trips/xo-step1": 46000,
        "/thermal-zones/xo-thermal/trips/xo-step2": 56000,
        "/thermal-zones/skin-thermal/trips/skin-step0": 62000,
        "/thermal-zones/skin-thermal/trips/skin-step1": 65000,
        "/thermal-zones/skin-thermal/trips/skin-step2": 72000,
        "/thermal-zones/pa-therm1-thermal/trips/pa1-step0": 44000,
        "/thermal-zones/pa-therm1-thermal/trips/pa1-step1": 48000,
        "/thermal-zones/pa-therm1-thermal/trips/pa1-step2": 56000,
        "/thermal-zones/conn-thermal/trips/conn-alert0": 125000,
        "/thermal-zones/camera-flash-thermal/trips/cam-flash-alert0": 125000,
        "/thermal-zones/skin-msm-thermal/trips/skin-msm-step0": 46000,
        "/thermal-zones/skin-msm-thermal/trips/skin-msm-passive": 60000,
        "/thermal-zones/pa-therm2-thermal/trips/pa2-step0": 42000,
        "/thermal-zones/pa-therm2-thermal/trips/pa2-step1": 46000,
        "/thermal-zones/pa-therm2-thermal/trips/pa2-step2": 56000,
    }
    for trip_path, want_mc in expected_trips.items():
        node = nodes.get(trip_path)
        if node is None or r9.fdt_u32_list(node["temperature"]) != [want_mc]:
            raise ValueError(f"Thermal trip mismatch at {trip_path}: expected {want_mc} mC")

    return {
        "round15_dtb_ok": True,
        "stub_dtb_bytes": len(dtb_bytes),
        "stub_nodes": len(nodes),
        "r14_audit_preserved": r14_audit["ramoops_collision_free"],
        "thermal_trips_verified": len(expected_trips),
    }


def verify_hardware_closure_sections(contract: dict[str, Any]) -> None:
    w = contract["qca6390_wireless_closure"]
    if (
        w["wifi_pcie_root_complex"] != 0
        or w["wifi_pci_id"] != "17cb:1101"
        or w["pcie1_populated"] is not False
        or w["pcie0_gpios"] != {"perst": 79, "clkreq": 80, "wake": 81}
        or w["qca6390_gpios"] != {"wlan_en": 20, "bt_en": 21, "sw_ctrl": 124}
        or w["bt_uart"]["max_speed_bps"] != 3200000
        or w["bt_uart"]["rx_wakeup_tlmm_gpio"] != 19
        or w["bt_uart"]["wakeup_byte_hex"] != "0xfd"
    ):
        raise ValueError(f"QCA6390 wireless closure mismatch: {w}")

    r = contract["remoteproc_and_firmware_inventory"]
    if (
        r["upstream_sm8250_pil_regions_matched"] != 18
        or r["pil_delete_node_overrides_needed"] != 0
        or r["xbl_uefi_log_base_hex"] != "0x80880000"
        or r["xbl_uefi_log_size_hex"] != "0x14000"
        or r["stock_ipa_enabled"] is not False
    ):
        raise ValueError(f"Remoteproc/PIL memory closure mismatch: {r}")

    a = contract["audio_topology_closure"]
    if (
        a["speaker_playback_dai"] != "PRI_TDM_RX_0"
        or a["speaker_channels"] != 4
        or a["mic_capture_dai"] != "TX_CDC_DMA_TX_3"
        or a["mic_channels"] != 2
        or a["headphone_dai"] != "RX_CDC_DMA_RX_0"
        or a["headphone_sbu_switch"] != "fsa4480 @ 8-0042 (&i2c19)"
    ):
        raise ValueError(f"Audio topology closure mismatch: {a}")

    t = contract["thermal_cooling_and_sleep_audit"]
    if (
        t["stock_thermal_zone_count"] != 98
        or t["adc5_board_thermistors_wired"] != 7
        or t["stock_mem_sleep"] != "s2idle [deep]"
        or t["pdc_wakeup_irqs"] != [6, 9, 11, 12, 13, 14, 15, 16, 17]
    ):
        raise ValueError(f"Thermal/sleep closure mismatch: {t}")

    dtb = contract["round15_upstream_dtb_receipt"]
    if (
        dtb["kbuild_dtc_warnings"] != 0
        or not HEX64_RE.match(dtb["sha256"])
        or dtb["bytes"] < 100000
        or dtb["nodes"] < 1100
    ):
        raise ValueError(f"Invalid Round 15 upstream 6.12.114 DTB receipt: {dtb}")


def verify_scope_flags(contract: dict[str, Any]) -> None:
    flags = contract.get("scope_flags")
    if not isinstance(flags, dict) or len(flags) < 8:
        raise ValueError("scope_flags must declare all 8 anti-overclaim flags")
    for k, v in flags.items():
        if v is not False:
            raise ValueError(
                f"Anti-overclaim violation (no overclaim): scope_flags[{k!r}] must be False, got {v!r}"
            )


def verify_git_add_only_provenance(repo_root: pathlib.Path) -> None:
    for label, commit in ADD_ONLY_ANCHORS:
        proc = subprocess.run(
            ["git", "-C", str(repo_root), "diff", "--name-status", f"{commit}..HEAD"],
            check=True,
            capture_output=True,
            text=True,
        )
        for line in proc.stdout.splitlines():
            if not line.strip():
                continue
            status = line.split("\t", 1)[0]
            if status != "A":
                raise ValueError(f"Add-only provenance violated against {label} ({commit}): {line}")


def validate_round15_contract(contract: dict[str, Any], repo_root: pathlib.Path) -> dict[str, Any]:
    if contract.get("schema") != "tb371fc-round15-wireless-rproc-thermal-contract-v1":
        raise ValueError(f"Unexpected schema: {contract.get('schema')!r}")
    verify_scope_flags(contract)
    sha_report = verify_deliverable_sha256s(contract, repo_root)
    verify_hardware_closure_sections(contract)
    fw_report = verify_firmware_inventory_manifest(contract, repo_root)
    ucm_report = verify_ucm2_capture_companion(repo_root)
    dts_report = verify_round15_dts_build_and_fdt(contract, repo_root)
    return {
        "deliverables_verified": len(sha_report),
        "firmware_inventory": fw_report,
        "ucm2_capture": ucm_report,
        "dts_build": dts_report,
    }
