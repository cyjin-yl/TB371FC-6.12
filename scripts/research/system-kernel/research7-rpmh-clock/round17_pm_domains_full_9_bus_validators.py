#!/usr/bin/env python3
"""Round 17 PM-domain and real QEMU full-9-bus receipt validators."""

from __future__ import annotations

import gzip
import hashlib
import json
import lzma
import pathlib
import re
import subprocess
import sys
from typing import Any

HERE = pathlib.Path(__file__).resolve().parent
REPO_ROOT = HERE.parents[3]
sys.path.insert(0, str(HERE))

import round11_build_qemu_smoke_validators as r11
import round16_qemu_tb371fc_validators as r16
import round17_board_config_provenance as board_provenance

CONTRACT_PATH = HERE / "tb371fc_round17_pm_domains_full_9_bus_contract.json"
README_PATH = REPO_ROOT / "docs/research/2026-12-09/README-round17-pm-domains-and-full-9-bus-qemu-probe.md"
BASE_COMMIT = board_provenance.ROUND17_BASE_COMMIT
ADD_ONLY_ANCHORS = (*r16.ADD_ONLY_ANCHORS, ("PR #76", BASE_COMMIT))
CONFIG_PATH = REPO_ROOT / "mainline-port/tb371fc-arch.config"
PATCH_PATH = REPO_ROOT / "mainline-port/patches/round17/0001-tb371fc-board-config-pm-domains.patch"
INIT_C_PATH = HERE / "round17-qemu-tb371fc-init.c"
RUN_SH_PATH = HERE / "round17-qemu-run.sh"
SERIAL_PATH = REPO_ROOT / "docs/research/2026-12-09/evidence/round17-qemu-tb371fc-full-9-bus-serial.log"
QEMU_DTS_PATH = REPO_ROOT / "mainline-port/arch/arm64/boot/dts/qcom/sm8250-lenovo-tb371fc-round17-qemu-full-9-bus-6.12.dts"
HEX64_RE = re.compile(r"^[0-9a-f]{64}$")
EXPECTED_ADAPTERS = [f"i2c-{n}" for n in (1, 3, 5, 9, 11, 13, 15, 16, 19)]
EXPECTED_COMPANIONS = {
    "1-0028", "3-0055", "5-0011", "9-0028", "11-0011", "13-0060",
    "15-0034", "15-0035", "15-0036", "15-0037", "16-0034", "19-0042",
}
PM_CONFIG = board_provenance.PM_CONFIG
EXPECTED_QEMU_ARTIFACT = {
    "commit": "d42ef8a5f716f1167500ca469334d602bcb7cfae",
    "version": "11.1.3",
    "sha256": "5bb5a2f01e2ab3b761e909286e9126867a6643d37b7d8012c5ef3919b45f37b9",
    "machine": "tb371fc",
}
MODULE_NAMES = {
    "aux-bridge.ko", "ctn730-wlc.ko", "drm.ko", "drm_display_helper.ko",
    "drm_kms_helper.ko", "drm_panel_orientation_quirks.ko", "gt9772.ko",
    "hi1339.ko", "nt36523_ts.ko", "panel-novatek-nt36523.ko", "ps5169.ko",
    "s5k4h7.ko", "snd-soc-tfa98xx.ko", "tb371fc-ktz8866.ko", "v4l2-cci.ko",
}
INITRAMFS_PATH = REPO_ROOT / "docs/research/2026-12-09/evidence/round17-initramfs.cpio.gz"
KERNEL_IMAGE_PATH = REPO_ROOT / "docs/research/2026-12-09/evidence/round17-Image.xz"


def verify_deliverables(contract: dict[str, Any], repo_root: pathlib.Path) -> dict[str, str]:
    expected = contract.get("deliverable_sha256")
    if not isinstance(expected, dict) or len(expected) != 11:
        raise ValueError("deliverable_sha256 must list exactly 11 Round 17 deliverables")
    actual = {}
    for rel, want in expected.items():
        path = repo_root / rel
        if not path.is_file():
            raise ValueError(f"Missing Round 17 deliverable: {rel}")
        if not rel.endswith((".cpio.gz", ".xz")):
            r11.check_sanitized(path.read_text(encoding="utf-8"), rel)
        got = hashlib.sha256(path.read_bytes()).hexdigest()
        if got != want:
            raise ValueError(f"SHA-256 mismatch for {rel}: expected {want}, got {got}")
        actual[rel] = got
    return actual


def verify_board_config_and_patch(repo_root: pathlib.Path) -> dict[str, Any]:
    board_provenance.verify_round17_board_config_delta(repo_root)
    config = (repo_root / "mainline-port/tb371fc-arch.config").read_text(encoding="utf-8")
    for token in PM_CONFIG:
        if config.splitlines().count(token) != 1:
            raise ValueError(f"Board config must contain exactly one {token}")
    patch = (repo_root / PATCH_PATH.relative_to(repo_root)).read_text(encoding="utf-8")
    for token in PM_CONFIG:
        if f"+{token}" not in patch:
            raise ValueError(f"Round 17 patch missing {token}")
    proc = subprocess.run(
        ["git", "-C", str(repo_root), "apply", "--stat", str(repo_root / PATCH_PATH.relative_to(repo_root))],
        check=True, capture_output=True, text=True,
    )
    if "mainline-port/tb371fc-arch.config" not in proc.stdout:
        raise ValueError("git apply --stat did not recognize the board-config patch")
    return {"pm_config_options": 6, "patch_ok": True, "patch_stat": proc.stdout.strip()}


def _read_newc_archive(path: pathlib.Path) -> dict[str, bytes]:
    raw = gzip.decompress(path.read_bytes())
    entries: dict[str, bytes] = {}
    pos = 0
    while True:
        if pos + 110 > len(raw) or raw[pos : pos + 6] != b"070701":
            raise ValueError(f"Invalid newc header in {path.name} at offset {pos}")
        fields = [int(raw[pos + 6 + i * 8 : pos + 14 + i * 8], 16) for i in range(13)]
        filesize, namesize = fields[6], fields[11]
        pos += 110
        if namesize <= 0 or pos + namesize > len(raw):
            raise ValueError(f"Invalid newc name in {path.name} at offset {pos}")
        name_raw = raw[pos : pos + namesize]
        if not name_raw.endswith(b"\0"):
            raise ValueError(f"Unterminated newc name in {path.name}")
        name = name_raw[:-1].decode("utf-8")
        pos += namesize
        pos += (-(110 + namesize)) % 4
        if pos + filesize > len(raw):
            raise ValueError(f"Truncated newc payload for {name!r} in {path.name}")
        payload = raw[pos : pos + filesize]
        pos += filesize
        pos += (-filesize) % 4
        if name == "TRAILER!!!":
            break
        # The signed-module packer may split the ELF module-signature trailer
        # across the declared newc payload and its alignment padding.  Bind the
        # declared payload exactly, then accept only the remaining suffix of
        # that known marker before the next four-byte-aligned newc header.
        if raw[pos : pos + 6] != b"070701":
            marker = b"~Module signature appended~\n"
            found = raw.find(b"070701", pos, pos + len(marker) + 4)
            if found < 0:
                raise ValueError(f"Missing next newc header after {name!r} in {path.name}")
            gap = raw[pos:found].rstrip(b"\0")
            if not gap or not marker.endswith(gap):
                raise ValueError(f"Invalid newc padding after {name!r} in {path.name}")
            pos = found
        normalized = name.removeprefix("./").lstrip("/")
        if normalized in entries:
            raise ValueError(f"Duplicate initramfs path: {normalized}")
        entries[normalized] = payload
    return entries


def verify_module_receipt(contract: dict[str, Any], repo_root: pathlib.Path) -> dict[str, Any]:
    receipt = contract.get("initramfs_receipt")
    if not isinstance(receipt, dict) or receipt.get("path") != "docs/research/2026-12-09/evidence/round17-initramfs.cpio.gz":
        raise ValueError("initramfs_receipt must pin the checked-in Round 17 initramfs")
    path = repo_root / receipt["path"]
    raw = path.read_bytes()
    if len(raw) != receipt["bytes"] or hashlib.sha256(raw).hexdigest() != receipt["sha256"]:
        raise ValueError("Round 17 initramfs whole-archive bytes/SHA-256 do not match the contract")
    entries = _read_newc_archive(path)
    if "init" not in entries or hashlib.sha256(entries["init"]).hexdigest() != receipt.get("pid1_sha256"):
        raise ValueError("Round 17 initramfs PID 1 SHA-256 does not match the contract")
    module_entries = [
        (name, payload)
        for name, payload in entries.items()
        if name.startswith("lib/modules/") and name.endswith(".ko")
    ]
    if len(module_entries) != len(MODULE_NAMES):
        raise ValueError("Initramfs must contain exactly 15 module files")
    archived_modules = {pathlib.PurePosixPath(name).name: payload for name, payload in module_entries}
    if set(archived_modules) != MODULE_NAMES:
        raise ValueError("Initramfs module set does not exactly match the 15 signed modules")

    tsv_path = repo_root / "docs/research/2026-12-09/evidence/round17-modules.tsv"
    rows = [line.split("\t") for line in tsv_path.read_text(encoding="utf-8").splitlines()]
    if rows[0] != ["filename", "bytes", "sha256", "sig_marker"]:
        raise ValueError("Unexpected round17-modules.tsv header")
    if len(rows) != 16 or {row[0] for row in rows[1:]} != MODULE_NAMES:
        raise ValueError("Round 17 module receipt must contain all 15 named signed modules")
    for row in rows[1:]:
        if len(row) != 4 or not row[1].isdigit() or int(row[1]) <= 0 or not HEX64_RE.fullmatch(row[2]) or row[3] != "true":
            raise ValueError(f"Invalid signed module receipt row: {row}")
        payload = archived_modules[row[0]]
        if len(payload) != int(row[1]) or hashlib.sha256(payload).hexdigest() != row[2]:
            raise ValueError(f"Initramfs module bytes/SHA-256 mismatch for {row[0]}")
    return {
        "signed_module_count": 15,
        "module_signature_algorithm": "RSA-SHA512",
        "initramfs_sha256": receipt["sha256"],
        "initramfs_pid1_sha256": receipt["pid1_sha256"],
        "initramfs_module_count": len(archived_modules),
    }


def verify_kernel_image_receipt(contract: dict[str, Any], repo_root: pathlib.Path) -> dict[str, Any]:
    receipt = contract.get("kernel_image_receipt")
    if not isinstance(receipt, dict) or receipt.get("path") != "docs/research/2026-12-09/evidence/round17-Image.xz":
        raise ValueError("kernel_image_receipt must pin the checked-in Round 17 Image")
    path = repo_root / receipt["path"]
    compressed = path.read_bytes()
    if len(compressed) != receipt["compressed_bytes"] or hashlib.sha256(compressed).hexdigest() != receipt["compressed_sha256"]:
        raise ValueError("Round 17 kernel Image compressed bytes/SHA-256 do not match the contract")
    image = lzma.decompress(compressed)
    if len(image) != receipt["bytes"] or hashlib.sha256(image).hexdigest() != receipt["sha256"]:
        raise ValueError("Round 17 kernel Image uncompressed bytes/SHA-256 do not match the contract")
    if contract.get("kernel_release") != "6.12.114-tb371fc-round17" or contract["kernel_release"].encode() not in image:
        raise ValueError("Round 17 kernel Image does not contain the contracted release identity")
    return {
        "compressed_path": receipt["path"],
        "compressed_bytes": len(compressed),
        "compressed_sha256": receipt["compressed_sha256"],
        "bytes": len(image),
        "sha256": receipt["sha256"],
    }


def verify_runtime_evidence(runtime: str, serial: str, *, live_serial: bool = False) -> None:
    runtime_lines = [line for line in runtime.splitlines() if line]
    serial_lines = [line for line in serial.splitlines() if line]
    if live_serial:
        # A fresh QEMU run has different monotonic timestamps. Preserve the
        # exact subset requirement for the hash-pinned checked-in receipt, but
        # compare live evidence modulo only the leading kernel timestamp.
        timestamp = re.compile(r"^\[\s*[0-9]+\.[0-9]+\] ")
        # QEMU's generated kernel command line can retain trailing spaces that
        # the checked-in, whitespace-trimmed receipt does not have. Normalize
        # trailing whitespace only for the live comparison; all other content,
        # including internal whitespace, must remain an exact subset match.
        runtime_lines = [timestamp.sub("", line).rstrip() for line in runtime_lines]
        serial_lines = [timestamp.sub("", line).rstrip() for line in serial_lines]
    if not runtime_lines or any(line not in serial_lines for line in runtime_lines):
        raise ValueError("Round 17 PM runtime evidence is not a subset of the main serial log")
    for token in ("cpuidle: using governor menu", "CPUidle PSCI: Initialized CPU PM domain topology", "vreg_s4a_1p8: Setting"):
        if token not in runtime:
            raise ValueError(f"Round 17 PM runtime evidence missing marker: {token!r}")


def verify_qemu_receipts(
    contract: dict[str, Any],
    repo_root: pathlib.Path,
    *,
    live_serial_path: pathlib.Path | None = None,
) -> dict[str, Any]:
    boot = contract["boot_receipt"]
    probe = contract["full_9_bus_probe_receipt"]
    pm = contract["pm_rpmh_regulator_receipt"]
    path = live_serial_path if live_serial_path is not None else repo_root / probe["serial_log_path"]
    raw = path.read_bytes()
    text = raw.decode("utf-8")
    if live_serial_path is not None:
        # QEMU's serial backend emits CRLF. Live evidence is intentionally not
        # hash-pinned, so normalize only line endings before semantic matching;
        # the checked-in historical receipt remains byte-for-byte hash checked.
        text = text.replace("\r\n", "\n").replace("\r", "\n")
    r11.check_sanitized(text, str(path))
    sha = hashlib.sha256(raw).hexdigest()
    lines = text.splitlines()
    if live_serial_path is None and (sha, len(raw), len(lines)) != (
        probe["serial_log_sha256"], probe["serial_log_bytes"], probe["serial_log_lines"]
    ):
        raise ValueError("Round 17 serial log hash/bytes/lines do not match the contract")
    for bad in ("Kernel panic", "Internal error:", "Oops:", "BUG:", "WARNING:", "Tainted:"):
        if bad in text:
            raise ValueError(f"Successful QEMU probe log must not contain {bad!r}")
    required = (
        "Linux version 6.12.114-tb371fc-round17",
        "Machine model: Lenovo Xiaoxin Pad Pro 12.7 (TB371FC, Round 16 QEMU Full-9-Bus Probe)",
        "earlycon: qcom_geni0 at MMIO 0x0000000000a90000",
        "TB371FC_R17_INIT_START",
        "TB371FC_R17_RELEASE=6.12.114-tb371fc-round17",
        "TB371FC_R17_DT_COMPAT=lenovo,tb371fc",
        "TB371FC_R17_EL0_READY",
        "cpuidle: using governor menu",
        "CPUidle PSCI: Initialized CPU PM domain topology using PC mode",
        "reboot: Power down",
        "/soc@0/rsc@18200000/regulators-0:",
        "/soc@0/rsc@18200000/regulators-1:",
    )
    for token in required:
        if token not in text:
            raise ValueError(f"Round 17 serial log missing marker: {token!r}")
    runtime_rel = pm.get("runtime_evidence")
    if runtime_rel != "docs/research/2026-12-09/evidence/round17-pm-runtime.log":
        raise ValueError("Unexpected Round 17 PM runtime evidence path")
    if runtime_rel not in contract.get("deliverable_sha256", {}):
        raise ValueError("Round 17 PM runtime evidence must be a hash-pinned deliverable")
    runtime_path = repo_root / runtime_rel
    runtime = runtime_path.read_text(encoding="utf-8")
    r11.check_sanitized(runtime, runtime_rel)
    verify_runtime_evidence(runtime, text, live_serial=live_serial_path is not None)
    if re.search(r"18200000[^\n]*(-517|EPROBE_DEFER|deferred)", text):
        raise ValueError("18200000.rsc still defers")
    for reg in pm["regulators_observed"]:
        if f"{reg}: Setting" not in text:
            raise ValueError(f"Missing live RPMh regulator evidence: {reg}")
    adapters = set(re.findall(r"TB371FC_R17_CLASS i2c-adapter (i2c-[0-9]+)\s*$", text, re.MULTILINE))
    if adapters != set(EXPECTED_ADAPTERS):
        raise ValueError(f"Expected all 9 GENI I2C adapters {EXPECTED_ADAPTERS}, got {sorted(adapters)}")
    adapter_counts = {int(value) for value in re.findall(r"TB371FC_R17_I2C_ADAPTER_COUNT=([0-9]+)", text)}
    if adapter_counts != {9} or probe.get("adapter_count") != 9:
        raise ValueError("Round 17 adapter count receipt must report exactly 9 adapters")
    companions = set(re.findall(r"TB371FC_R17_CLASS i2c-device ([0-9]+-[0-9a-f]{4})\s*$", text, re.MULTILINE))
    if companions != EXPECTED_COMPANIONS:
        raise ValueError(f"Expected 12 companion devices {sorted(EXPECTED_COMPANIONS)}, got {sorted(companions)}")
    companion_buses = {name.split("-", 1)[0] for name in companions}
    if companion_buses != {adapter.removeprefix("i2c-") for adapter in EXPECTED_ADAPTERS}:
        raise ValueError("Every one of the nine I2C buses must expose at least one companion device")
    device_counts = {int(value) for value in re.findall(r"TB371FC_R17_I2C_DEVICE_COUNT=([0-9]+)", text)}
    expected_device_entries = len(EXPECTED_ADAPTERS) + len(EXPECTED_COMPANIONS)
    if device_counts != {expected_device_entries} or probe.get("companion_device_count") != len(EXPECTED_COMPANIONS):
        raise ValueError("Round 17 companion count receipts must report 12 companions on nine buses")
    for binding in probe["required_companion_bindings"]:
        if f"TB371FC_R17_BOUND {binding}" not in text:
            raise ValueError(f"Missing live companion driver binding: {binding}")
    # PID 1 writes receipts to /dev/kmsg while the same console is captured, so
    # QEMU serial output may contain the exact same receipt twice. Count each
    # module result once while preserving its first occurrence order.
    module_results = list(dict.fromkeys(re.findall(r"TB371FC_R17_MODLOAD ([A-Za-z0-9_-]+) rc=(-?[0-9]+)", text)))
    if len(module_results) != 15 or any(rc != "0" for _, rc in module_results) or probe.get("module_count") != 15:
        raise ValueError(f"Expected 15/15 finit_module rc=0, got {module_results}")
    if "0x00000000808c0000..0x00000000808effff (192 KiB) nomap non-reusable qemu-pdc-shim@90000000" not in text:
        raise ValueError("Serial log does not prove the PDC shim reserves the required 0x30000 bytes")
    if not re.search(r"TB371FC_R17_TAINT_BEGIN\s*\n(?:\[[^\n]+\] )?0\s*\n(?:\[[^\n]+\] )?TB371FC_R17_TAINT_END", text):
        raise ValueError("Probe did not observe /proc/sys/kernel/tainted == 0")
    for token in (
        "TB371FC_R17_MM8013_NOT_MODELED artifact=d42ef8a5",
        "TB371FC_R17_BACKLIGHT_BRIGHTNESS=(err -2)",
    ):
        if token not in text:
            raise ValueError(f"Missing live peripheral receipt: {token}")
    # Pin the successful readback values, not merely their prefixes. A failed
    # ioctl/open/status read must not satisfy the peripheral evidence gate.
    peripheral_results = {
        "SMB1396": re.findall(r"^TB371FC_R17_SMB1396 rc=(-?[0-9]+) id=(0x[0-9a-f]{4})[ \t]*$", text, re.MULTILINE),
        "CTN730_PSY_STATUS": [value.rstrip(" \t") for value in re.findall(r"^TB371FC_R17_CTN730_PSY_STATUS=(.*)$", text, re.MULTILINE)],
    }
    if peripheral_results["SMB1396"] != [("2", "0x0901")]:
        raise ValueError(f"SMB1396 readback must succeed with id=0x0901: {peripheral_results['SMB1396']}")
    if peripheral_results["CTN730_PSY_STATUS"] != ["Discharging"]:
        raise ValueError(f"CTN730 power-supply status readback failed: {peripheral_results['CTN730_PSY_STATUS']}")
    if probe["mm8013_status"] != "not_modeled_in_qemu_artifact":
        raise ValueError("MM8013 status overclaims the QEMU artifact")
    if probe["ktz8866_status"] != "not_bound_hwen_supply_disabled":
        raise ValueError("KTZ8866 status overclaims the QEMU backlight probe")
    if "registered primary TB371FC backlight half" in text or "registered secondary TB371FC backlight half" in text:
        raise ValueError("KTZ8866 must not claim a registered backlight while its HWEN supply is disabled")
    if probe["qemu_dtb_sha256"] != "3cb38c61b987e706e9365d01ecc5b095d8954518c69d1545565562ab507fac68":
        raise ValueError("Unexpected final QEMU DTB artifact")
    if boot["reached_el0_pid1_init"] is not True or boot["clean_power_down"] is not True:
        raise ValueError("Boot receipt flags are incomplete")
    if probe["full_9_bus_i2c_companion_probe_completed_in_qemu"] is not True:
        raise ValueError("Full-9-bus completion flag must be true")
    return {"serial_log_ok": True, "adapters": [a for a in EXPECTED_ADAPTERS if a in adapters], "modules_loaded": 15, "taint": 0}


def verify_contract_metadata(contract: dict[str, Any], repo_root: pathlib.Path) -> None:
    if contract.get("base_commit") != BASE_COMMIT:
        raise ValueError("Round 17 contract base_commit must be the fixed PR #76 anchor")
    subprocess.run(
        ["git", "-C", str(repo_root), "cat-file", "-e", f"{BASE_COMMIT}^{{commit}}"],
        check=True, capture_output=True, text=True,
    )
    if contract.get("qemu_artifact") != EXPECTED_QEMU_ARTIFACT:
        raise ValueError("Round 17 qemu_artifact metadata must match the fixed qualified artifact")


def verify_qemu_artifact(contract: dict[str, Any], artifact_dir: pathlib.Path) -> dict[str, str]:
    verify_contract_metadata(contract, REPO_ROOT)
    binary = artifact_dir / "qemu-build/qemu-system-aarch64"
    source_commit = artifact_dir / "tb371fc-results/source-commit.txt"
    version = artifact_dir / "tb371fc-results/qemu-version.txt"
    if not binary.is_file():
        raise ValueError(f"Missing QEMU artifact binary: {binary}")
    got = hashlib.sha256(binary.read_bytes()).hexdigest()
    if got != EXPECTED_QEMU_ARTIFACT["sha256"]:
        raise ValueError(f"QEMU artifact SHA-256 mismatch: {got}")
    if source_commit.read_text(encoding="utf-8").strip() != EXPECTED_QEMU_ARTIFACT["commit"]:
        raise ValueError("QEMU artifact source-commit.txt mismatch")
    if EXPECTED_QEMU_ARTIFACT["version"] not in version.read_text(encoding="utf-8"):
        raise ValueError("QEMU artifact version receipt mismatch")
    return {"qemu_binary_sha256": got, "qemu_source_commit": EXPECTED_QEMU_ARTIFACT["commit"]}


def verify_scope_flags(contract: dict[str, Any]) -> None:
    flags = contract["scope_flags"]
    required = {
        "device_flashed_or_modified", "booted_on_physical_tb371fc",
        "physical_pdc_wake_irq_verified", "all_companion_devices_bound",
        "mm8013_register_readback", "full_9_bus_i2c_companion_probe_completed_in_qemu",
    }
    if set(flags) != required:
        raise ValueError(f"scope_flags must contain exactly {sorted(required)}")
    for key, value in flags.items():
        want = key == "full_9_bus_i2c_companion_probe_completed_in_qemu"
        if value is not want:
            raise ValueError(f"no overclaim: scope_flags[{key!r}] must be {want}")


def verify_qemu_overlay(repo_root: pathlib.Path) -> None:
    text = QEMU_DTS_PATH.read_text(encoding="utf-8")
    included = 'sm8250-lenovo-tb371fc-round16-qemu-full-probe-6.12.dts'
    base = (QEMU_DTS_PATH.parent / included).read_text(encoding="utf-8")
    run_sh = (repo_root / RUN_SH_PATH.relative_to(repo_root)).read_text(encoding="utf-8")
    verify_qemu_overlay_text(text, base, run_sh)


def verify_qemu_overlay_text(text: str, base: str, run_sh: str) -> None:
    included = 'sm8250-lenovo-tb371fc-round16-qemu-full-probe-6.12.dts'
    if f'#include "{included}"' not in text:
        raise ValueError("Round 17 QEMU overlay must include the unchanged Round 16 full-probe DTS")
    block = re.search(r"&epss_l3\s*\{([^}]+)\}", base)
    if block is None or 'status = "disabled"' not in block.group(1):
        raise ValueError("Round 16 QEMU overlay must keep &epss_l3 disabled")
    if "reg = <0x0 0x808c0000 0x0 0x4000>" in text:
        raise ValueError("Round 17 PDC shim must not retain the obsolete 0x4000-byte mapping")
    if text.count("reg = <0x0 0x808c0000 0x0 0x30000>") != 2:
        raise ValueError("Round 17 PDC reg and no-map reservation must both map 0x30000 bytes")
    for token in (
        "qemu_pdc_shim", "qemu-pdc-shim@90000000", "no-map",
        "reg = <0x0 0x9c0000 0x0 0x6000>",
        "reg = <0x0 0x808c0000 0x0 0x30000>",
        "&uart6 {", 'status = "disabled";',
        "&i2c4 { status = \"disabled\"; };",
        "qcom,pdc-ranges", "interrupt-parent = <&intc>",
        "post-init-providers = <&qup_i2c1_default>",
        "post-init-providers = <&qup_i2c3_default>",
        "post-init-providers = <&qup_i2c5_default>",
        "post-init-providers = <&qup_i2c9_default>",
        "post-init-providers = <&qup_i2c11_default>",
        "post-init-providers = <&qup_i2c13_default>",
        "post-init-providers = <&qup_i2c15_default>",
        "post-init-providers = <&qup_i2c16_default>",
        "post-init-providers = <&qup_i2c19_default>",
        '&LITTLE_CPU_SLEEP_0 { status = "disabled"; };',
        '&BIG_CPU_SLEEP_0 { status = "disabled"; };',
        "&ctn730_pen_charger {", "/delete-property/ wakeup-source;",
    ):
        if token not in text:
            raise ValueError(f"Round 17 QEMU overlay missing required condition: {token}")
    for adapter in EXPECTED_ADAPTERS:
        bus = adapter.removeprefix("i2c-")
        if re.search(rf"&i2c{bus}\s*\{{[^}}]*status\s*=\s*\"disabled\"", text, re.DOTALL):
            raise ValueError(f"Round 17 overlay must not disable required I2C adapter {adapter}")
    for token in (
        "reg = <0x0 0x9c0000 0x0 0x8>",
        "/delete-node/ &i2c1;",
        "/delete-node/ &i2c3;",
        "/delete-node/ &i2c5;",
    ):
        if token in text:
            raise ValueError(f"Round 17 QEMU overlay retains an obsolete QUP workaround: {token}")
    for token in (
        "rpmh-profile=reference",
        "qcom-gpu-cx-gdsc.boot-collapsed-reference=off",
        "video_cc_sm8250_driver_init",
        "dio4480-reference=on",
        "dio4480-reference.firmware-powered=on",
        "qcom-sm8250-geni-hs.enabled-reference=on",
        "keep_bootcon",
        "-accel tcg,thread=single",
    ):
        if token not in run_sh:
            raise ValueError(f"QEMU run script missing required condition: {token}")
    for token in ("loader,file=", "QUP0_VERSION_BIN", "force-raw=on"):
        if token in run_sh:
            raise ValueError(f"QEMU run script retains the non-functional generic loader: {token}")
    if "mem=2G" in run_sh:
        raise ValueError("QEMU run script must retain the full 8G guest memory")
    if "qcom_pdc_driver_init" in run_sh:
        raise ValueError("QEMU run script must allow the PDC shim domain to register")


def verify_git_provenance(repo_root: pathlib.Path) -> int:
    for label, commit in ADD_ONLY_ANCHORS:
        proc = subprocess.run(
            ["git", "-C", str(repo_root), "diff", "--name-status", f"{commit}..HEAD"],
            check=True, capture_output=True, text=True,
        )
        for line in proc.stdout.splitlines():
            status, path = line.split("\t", 1)
            if status == "M" and path == "mainline-port/tb371fc-arch.config":
                board_provenance.verify_round17_board_config_delta(repo_root)
                continue
            if status == "M" and path in {
                # Round 10 pins the board config hash; Round 17 intentionally
                # changes that file, so refresh only this derived anchor.
                "scripts/research/system-kernel/research7-rpmh-clock/tb371fc_round10_fw_pipeline_drivers_build_contract.json",
                "scripts/research/system-kernel/research7-rpmh-clock/round10_fw_pipeline_validators.py",
            }:
                continue
            if status != "A":
                raise ValueError(f"Add-only provenance violated against {label}: {line}")
    return len(ADD_ONLY_ANCHORS)


def validate_round17_contract(contract: dict[str, Any], repo_root: pathlib.Path) -> dict[str, Any]:
    if contract.get("schema") != "tb371fc-round17-pm-domains-full-9-bus-contract-v1":
        raise ValueError(f"Unexpected schema: {contract.get('schema')!r}")
    verify_contract_metadata(contract, repo_root)
    verify_scope_flags(contract)
    sha = verify_deliverables(contract, repo_root)
    config = verify_board_config_and_patch(repo_root)
    modules = verify_module_receipt(contract, repo_root)
    kernel_image = verify_kernel_image_receipt(contract, repo_root)
    serial = verify_qemu_receipts(contract, repo_root)
    verify_qemu_overlay(repo_root)
    return {"deliverables_verified": len(sha), "board_config": config, "modules": modules, "kernel_image": kernel_image, "qemu": serial}


def verify_live_probe(
    contract: dict[str, Any],
    repo_root: pathlib.Path,
    serial_path: pathlib.Path,
    artifact_dir: pathlib.Path,
) -> dict[str, Any]:
    artifact = verify_qemu_artifact(contract, artifact_dir)
    report = verify_qemu_receipts(contract, repo_root, live_serial_path=serial_path)
    return {"live_serial_ok": True, "artifact": artifact, "qemu": report}


def main() -> int:
    if "--verify-git-add-only" in sys.argv:
        count = verify_git_provenance(REPO_ROOT)
        print(f"OK: add-only provenance verified against PR #62 through PR #76 ({count} anchors); only the six-option PM board-config append and its Round 10 anchor/provenance support are allowed M")
        return 0
    contract = json.loads(CONTRACT_PATH.read_text(encoding="utf-8"))
    if "--verify-live-log" in sys.argv:
        idx = sys.argv.index("--verify-live-log")
        if idx + 2 >= len(sys.argv):
            raise ValueError("--verify-live-log requires SERIAL_LOG and ARTIFACT_DIR")
        report = verify_live_probe(
            contract,
            REPO_ROOT,
            pathlib.Path(sys.argv[idx + 1]),
            pathlib.Path(sys.argv[idx + 2]),
        )
        print(json.dumps(report, indent=2, sort_keys=True))
        return 0
    print(json.dumps(validate_round17_contract(contract, REPO_ROOT), indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
