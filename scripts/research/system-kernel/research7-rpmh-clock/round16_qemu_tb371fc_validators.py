#!/usr/bin/env python3
"""Validators for Round 16: Real Linux 6.12.114 QEMU `-M tb371fc` (PR #123)
live boot receipt, complete board DTS closure (shared KTZ8866 `backlight_hwen`
regulator fix, PS5169 `parade,soft-reset`, `&sdhc_2` microSD, `&camss`/MCLK/
rear EEPROM, `&usb_1_dwc3` SuperSpeed+, `serial0 = &uart12` alias), QEMU
full-9-bus overlay DTS (including `&epss_l3` disabled fix), `ctn730-wlc`
`reset-gpios` + DT IRQ trigger patch, 11 RSA-SHA512 signed `.ko` build
receipts, and strict add-only provenance against all 14 anchors (PR #62..PR #75).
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
import round15_wireless_rproc_thermal_validators as r15

CONTRACT_PATH = HERE / "tb371fc_round16_qemu_tb371fc_contract.json"
README_PATH = REPO_ROOT / "docs/research/2026-12-08/README-round16-qemu-tb371fc-live-boot-and-closure.md"
COMPLETE_DTS_PATH = (
    REPO_ROOT / "mainline-port/arch/arm64/boot/dts/qcom/sm8250-lenovo-tb371fc-round16-complete-6.12.dts"
)
QEMU_DTS_PATH = (
    REPO_ROOT / "mainline-port/arch/arm64/boot/dts/qcom/sm8250-lenovo-tb371fc-round16-qemu-full-probe-6.12.dts"
)
CTN730_PATCH_PATH = (
    REPO_ROOT / "mainline-port/patches/round16/0001-misc-ctn730-wlc-accept-reset-gpios-and-dt-irq-type.patch"
)
INIT_C_PATH = HERE / "round16-qemu-tb371fc-init.c"
SERIAL_LOG_PATH = REPO_ROOT / "docs/research/2026-12-08/evidence/round16-qemu-tb371fc-boot-serial.log"

ADD_ONLY_ANCHORS: tuple[tuple[str, str], ...] = (
    *r15.ADD_ONLY_ANCHORS,
    ("PR #75", "e67e3a290da5dba3157a42292f1fae6b317a19bb"),
)

HEX64_RE = re.compile(r"^[0-9a-f]{64}$")


def verify_deliverable_sha256s(contract: dict[str, Any], repo_root: pathlib.Path) -> dict[str, str]:
    expected = contract.get("deliverable_sha256")
    if not isinstance(expected, dict) or len(expected) != 5:
        raise ValueError("deliverable_sha256 must list exactly 5 Round 16 deliverables")
    actual: dict[str, str] = {}
    for rel, want in expected.items():
        p = repo_root / rel
        if not p.is_file():
            raise ValueError(f"Missing Round 16 deliverable: {rel}")
        text = p.read_text(encoding="utf-8")
        r11.check_sanitized(text, rel)
        got = hashlib.sha256(p.read_bytes()).hexdigest()
        if got != want:
            raise ValueError(f"SHA-256 mismatch for {rel}: expected {want}, got {got}")
        actual[rel] = got
    return actual


def verify_ctn730_patch(repo_root: pathlib.Path) -> dict[str, Any]:
    patch_path = repo_root / "mainline-port/patches/round16/0001-misc-ctn730-wlc-accept-reset-gpios-and-dt-irq-type.patch"
    text = patch_path.read_text(encoding="utf-8")
    r11.check_sanitized(text, str(patch_path))
    for tok in (
        "diff --git a/drivers/misc/ctn730-wlc.c b/drivers/misc/ctn730-wlc.c",
        'devm_gpiod_get_optional(&client->dev, "reset", GPIOD_OUT_LOW)',
        'devm_gpiod_get_optional(&client->dev, "rst", GPIOD_OUT_LOW)',
        "-					IRQF_TRIGGER_RISING | IRQF_ONESHOT,",
        "+					IRQF_ONESHOT,",
    ):
        if tok not in text:
            raise ValueError(f"Round 16 ctn730-wlc patch missing expected hunk token {tok!r}")
    proc = subprocess.run(
        ["git", "-C", str(repo_root), "apply", "--stat", str(patch_path)],
        check=True,
        capture_output=True,
        text=True,
    )
    if "drivers/misc/ctn730-wlc.c" not in proc.stdout:
        raise ValueError(f"git apply --stat did not recognize ctn730-wlc.c patch:\n{proc.stdout}")
    return {"ctn730_patch_ok": True, "stat": proc.stdout.strip()}


def verify_qemu_tb371fc_serial_log(contract: dict[str, Any], repo_root: pathlib.Path) -> dict[str, Any]:
    receipt = contract["qemu_tb371fc_live_boot_receipt"]
    log_path = repo_root / receipt["serial_log_path"]
    if not log_path.is_file():
        raise ValueError(f"Missing live boot serial log: {log_path}")
    raw_bytes = log_path.read_bytes()
    text = raw_bytes.decode("utf-8")
    r11.check_sanitized(text, receipt["serial_log_path"])

    sha = hashlib.sha256(raw_bytes).hexdigest()
    lines = text.splitlines()
    if (
        sha != receipt["serial_log_sha256"]
        or len(raw_bytes) != receipt["serial_log_bytes"]
        or len(lines) != receipt["serial_log_lines"]
    ):
        raise ValueError(
            f"Serial log receipt mismatch: got bytes={len(raw_bytes)} lines={len(lines)} sha={sha}"
        )

    for bad in ("Kernel panic", "Internal error:", "Oops:", "BUG:", "WARNING:", "Tainted:"):
        if bad in text:
            raise ValueError(f"Clean -M tb371fc serial boot log must not contain {bad!r}")

    required_lines = (
        "Linux version 6.12.114-tb371fc-round16",
        "Machine model: Lenovo Xiaoxin Pad Pro 12.7 (TB371FC, Round 16 QEMU Full-9-Bus Probe)",
        "earlycon: qcom_geni0 at MMIO 0x0000000000a90000",
        "ramoops@b0100000",
        "arm-smmu 15000000.iommu: SMMUv2 with:",
        "96 context banks",
        "spmi_pmic_arb c440000.spmi: PMIC arbiter version v5 (0x50000000)",
        "rtc-pm8xxx c440000.spmi:pmic@0:rtc@6000: registered as rtc0",
        "input: pm8941_pwrkey as",
        "input: pm8941_resin as",
        "input: gpio-keys as",
        "gpi 800000.dma-controller: Adding to iommu group 0",
        "gpi 900000.dma-controller: Adding to iommu group 1",
        "gpi a00000.dma-controller: Adding to iommu group 2",
        "Loaded X.509 cert 'Build time autogenerated kernel key:",
        "Run /init as init process",
        "reboot: Power down",
    )
    for tok in required_lines:
        if tok not in text:
            raise ValueError(f"Live -M tb371fc serial log missing expected marker: {tok!r}")

    if (
        receipt["reached_el0_pid1_init"] is not True
        or receipt["clean_power_down"] is not True
        or receipt["kernel_panics_oops_bugs"] != 0
        or receipt["kernel_warnings"] != 0
    ):
        raise ValueError(f"Unexpected live boot summary flags: {receipt}")

    return {"serial_log_ok": True, "lines": len(lines), "bytes": len(raw_bytes)}


def _build_round16_stub_includes(inc: pathlib.Path) -> None:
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

		sdhc_2: mmc@8804000 {
			compatible = "qcom,sm8250-sdhci", "qcom,sdhci-msm-v5";
			reg = <0 0x08804000 0 0x1000>;
			status = "disabled";
		};

		epss_l3: interconnect@18590000 {
			compatible = "qcom,sm8250-epss-l3", "qcom,epss-l3";
			reg = <0 0x18590000 0 0x1000>;
			status = "okay";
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


def _compile_dts(cpp: str, dtc: str, inc: pathlib.Path, dts_dir: pathlib.Path, dts_path: pathlib.Path, work: pathlib.Path, stem: str) -> bytes:
    pre = work / f"{stem}.pre.dts"
    dtb = work / f"{stem}.dtb"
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
            str(dts_path),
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
        raise ValueError(f"Expected 0 dtc warnings on {dts_path.name}, got:\n{proc.stderr}")
    return dtb.read_bytes()


def verify_round16_dts_builds_and_fdts(repo_root: pathlib.Path) -> dict[str, Any]:
    dtc = r9.find_dtc()
    cpp = shutil.which("cpp")
    if not cpp:
        raise RuntimeError("`cpp` preprocessor not found in PATH")

    dts_dir = repo_root / "mainline-port/arch/arm64/boot/dts/qcom"
    complete_dts = dts_dir / "sm8250-lenovo-tb371fc-round16-complete-6.12.dts"
    qemu_dts = dts_dir / "sm8250-lenovo-tb371fc-round16-qemu-full-probe-6.12.dts"
    preflight = r14.load_preflight_module(repo_root)

    with tempfile.TemporaryDirectory(prefix="r16_dts_audit_") as td:
        root = pathlib.Path(td)
        inc = root / "include"
        _build_round16_stub_includes(inc)

        complete_bytes = _compile_dts(cpp, dtc, inc, dts_dir, complete_dts, root, "r16_complete")
        qemu_bytes = _compile_dts(cpp, dtc, inc, dts_dir, qemu_dts, root, "r16_qemu")

    r14_complete = preflight.audit_round14_dtb_bytes(complete_bytes)
    r14_qemu = preflight.audit_round14_dtb_bytes(qemu_bytes)
    if not (r14_complete["ramoops_collision_free"] and r14_qemu["ramoops_collision_free"]):
        raise ValueError("Round 14 ramoops collision-free invariant failed on Round 16 DTB")

    cnodes = r9.parse_fdt(complete_bytes)
    qnodes = r9.parse_fdt(qemu_bytes)

    # 1. serial0 alias -> &uart12
    aliases = cnodes.get("/aliases", {})
    if r9.fdt_strings(aliases.get("serial0", b"")) != ["/soc@0/geniqup@ac0000/serial@a90000"]:
        raise ValueError(f"Missing or wrong /aliases/serial0: {aliases.get('serial0')!r}")

    # 2. Shared backlight_hwen regulator + both backlight_a & backlight_b consumers + sde_bl_active without gpio54
    hwen = cnodes.get("/regulator-backlight-hwen")
    if hwen is None or r9.fdt_strings(hwen["regulator-name"]) != ["tb371fc-backlight-hwen"]:
        raise ValueError("Missing /regulator-backlight-hwen fixed regulator")
    bl_a = cnodes.get("/soc@0/geniqup@9c0000/i2c@994000/backlight@11")
    bl_b = cnodes.get("/soc@0/geniqup@ac0000/i2c@a8c000/backlight@11")
    if bl_a is None or "hwen-gpios" in bl_a or "hwen-supply" not in bl_a:
        raise ValueError("&backlight_a must drop hwen-gpios and wire hwen-supply")
    if bl_b is None or "hwen-supply" not in bl_b:
        raise ValueError("&backlight_b must wire hwen-supply")
    sde_bl = cnodes.get("/soc@0/pinctrl@f100000/sde-bl-active-state")
    if sde_bl is None or r9.fdt_strings(sde_bl["pins"]) != ["gpio33", "gpio77", "gpio78"]:
        raise ValueError("&sde_bl_active must exclude gpio54 (owned by backlight_hwen)")

    # 3. PS5169 parade,soft-reset
    ps = cnodes.get("/soc@0/geniqup@ac0000/i2c@a84000/typec-retimer@28")
    if ps is None or "parade,soft-reset" not in ps or "parade,fine-tune-lfps-swing" not in ps:
        raise ValueError("&ps5169_redriver must set both parade,soft-reset and parade,fine-tune-lfps-swing")

    # 4. SDCC2 microSD (&sdhc_2 @ 0x8804000)
    sd2 = cnodes.get("/soc@0/mmc@8804000")
    if (
        sd2 is None
        or r9.fdt_strings(sd2["status"]) != ["okay"]
        or r9.fdt_u32_list(sd2["bus-width"]) != [4]
        or r9.fdt_u32_list(sd2["max-frequency"]) != [201500000]
        or "vmmc-supply" not in sd2
        or "vqmmc-supply" not in sd2
        or "cd-gpios" not in sd2
        or "redriver-power-gpios" not in sd2
        or "sd-uhs-sdr104" not in sd2
    ):
        raise ValueError("&sdhc_2 microSD node incomplete or disabled")

    # 5. Camera subsystem (&camss supplies + MCLK0/MCLK1 pinctrl + rear EEPROM @ 0x50)
    camss = cnodes.get("/soc@0/isp@acb3000")
    if camss is None or "vdda-phy-supply" not in camss or "vdda-pll-supply" not in camss:
        raise ValueError("&camss must wire vdda-phy-supply and vdda-pll-supply")
    eeprom = cnodes.get("/soc@0/cci@ac4f000/i2c-bus@0/eeprom@50")
    if (
        eeprom is None
        or r9.fdt_strings(eeprom["compatible"]) != ["atmel,24c64"]
        or r9.fdt_u32_list(eeprom["reg"]) != [0x50]
        or "read-only" not in eeprom
    ):
        raise ValueError("Missing rear camera calibration eeprom@50 on &cci0_i2c0")

    # 6. USB3 SuperSpeed+
    usb1 = cnodes.get("/soc@0/usb@a6f8800/usb@a600000")
    if usb1 is None or r9.fdt_strings(usb1["maximum-speed"]) != ["super-speed-plus"]:
        raise ValueError("&usb_1_dwc3 must specify maximum-speed = super-speed-plus")

    # 7. QEMU full-9-bus overlay specifics: populated 8 GiB memory, stdout-path serial0,
    #    companions enabled, and &epss_l3 disabled to avoid unmodeled 0x18590000 abort
    if r9.fdt_strings(qnodes["/chosen"]["stdout-path"]) != ["serial0:115200n8"]:
        raise ValueError("QEMU overlay must set stdout-path = serial0:115200n8")
    mem_reg = r9.fdt_u32_list(qnodes["/memory@80000000"]["reg"])
    if mem_reg != [0, 0x80000000, 0, 0x3BB00000, 0, 0xC0000000, 1, 0xC0000000]:
        raise ValueError(f"Unexpected QEMU overlay memory@80000000 reg: {mem_reg}")
    for path in (
        "/soc@0/geniqup@9c0000/i2c@984000/pen-charger@28",
        "/soc@0/geniqup@9c0000/i2c@994000/backlight@11",
        "/soc@0/geniqup@ac0000/i2c@a8c000/backlight@11",
        "/soc@0/geniqup@8c0000/i2c@884000/amplifier@34",
        "/soc@0/geniqup@8c0000/i2c@884000/amplifier@35",
        "/soc@0/geniqup@8c0000/i2c@884000/amplifier@36",
        "/soc@0/geniqup@8c0000/i2c@884000/amplifier@37",
        "/soc@0/geniqup@8c0000/i2c@888000/pmic@34",
    ):
        node = qnodes.get(path)
        if node is None or r9.fdt_strings(node.get("status", b"")) != ["okay"]:
            raise ValueError(f"QEMU full-probe overlay must enable {path}")
    epss = qnodes.get("/soc@0/interconnect@18590000")
    if epss is None or r9.fdt_strings(epss.get("status", b"")) != ["disabled"]:
        raise ValueError("QEMU full-probe overlay must disable &epss_l3 (interconnect@18590000)")

    return {
        "round16_complete_dtb_ok": True,
        "round16_qemu_dtb_ok": True,
        "complete_stub_bytes": len(complete_bytes),
        "qemu_stub_bytes": len(qemu_bytes),
    }


def verify_receipts_and_hardware_sections(contract: dict[str, Any]) -> None:
    dtbs = contract["round16_upstream_dtb_receipts"]
    for key in ("complete_dts", "qemu_full_probe_dts"):
        rec = dtbs[key]
        if (
            rec["kbuild_dtc_warnings"] != 0
            or not HEX64_RE.match(rec["sha256"])
            or rec["bytes"] < 130000
            or rec["nodes"] < 1150
            or rec["ramoops_collision_free"] is not True
            or rec["usb_pd_max_mw"] != 27000
        ):
            raise ValueError(f"Invalid Round 16 upstream DTB receipt {key}: {rec}")

    k = contract["round16_kernel_and_signed_modules_receipt"]
    if (
        k["kernel_release"] != "6.12.114-tb371fc-round16"
        or not HEX64_RE.match(k["image_sha256"])
        or k["module_signature_algorithm"] != "RSA-SHA512"
        or k["signed_module_count"] != 11
        or len(k["modules"]) != 11
    ):
        raise ValueError(f"Invalid Round 16 kernel/modules receipt: {k}")
    for mod in k["modules"]:
        if not HEX64_RE.match(mod["sha256"]) or mod["bytes"] <= 0 or mod["sig_marker"] is not True:
            raise ValueError(f"Invalid signed module receipt: {mod}")

    c = contract["sdcc2_camera_usb_closure"]
    if (
        c["sdhc_2"]["mmio_hex"] != "0x8804000"
        or c["sdhc_2"]["cd_gpio"] != 14
        or c["sdhc_2"]["redriver_power_gpio"] != 75
        or c["sdhc_2"]["max_frequency_hz"] != 201500000
        or c["camera_subsystem"]["rear_mclk_gpio"] != 94
        or c["camera_subsystem"]["front_mclk_gpio"] != 95
        or c["camera_subsystem"]["rear_eeprom_i2c_addr_hex"] != "0x50"
        or c["usb_1_dwc3"]["maximum_speed"] != "super-speed-plus"
        or c["backlight_hwen_fix"]["gpio"] != 54
        or c["backlight_hwen_fix"]["consumers"] != ["backlight_a", "backlight_b"]
        or c["ps5169_soft_reset_enabled"] is not True
    ):
        raise ValueError(f"Round 16 hardware closure mismatch: {c}")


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


def validate_round16_contract(contract: dict[str, Any], repo_root: pathlib.Path) -> dict[str, Any]:
    if contract.get("schema") != "tb371fc-round16-qemu-tb371fc-contract-v1":
        raise ValueError(f"Unexpected schema: {contract.get('schema')!r}")
    verify_scope_flags(contract)
    sha_report = verify_deliverable_sha256s(contract, repo_root)
    verify_receipts_and_hardware_sections(contract)
    patch_report = verify_ctn730_patch(repo_root)
    log_report = verify_qemu_tb371fc_serial_log(contract, repo_root)
    dts_report = verify_round16_dts_builds_and_fdts(repo_root)
    return {
        "deliverables_verified": len(sha_report),
        "ctn730_patch": patch_report,
        "serial_log": log_report,
        "dts_builds": dts_report,
    }
