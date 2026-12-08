#!/usr/bin/env python3
"""Validators for Round 11: real Linux 6.12.114 ARM64 cross-compile receipt,
upstream DTB modalias cross-check, ASoC TFA98xx Linux 6.12 compatibility patch,
live QEMU virt zero-taint 5-module `finit_module()` boot evidence, mkbootimg v2
dry-run sizing, and strict add-only provenance (PR #62 through PR #70).
"""

from __future__ import annotations

import hashlib
import pathlib
import re
import subprocess
import tempfile
from typing import Any

import round9_dtb_and_patches_validators as r9

HERE = pathlib.Path(__file__).resolve().parent
REPO_ROOT = HERE.parents[3]
CONTRACT_PATH = HERE / "tb371fc_round11_linux612_build_qemu_smoke_contract.json"
README_PATH = REPO_ROOT / "docs/research/2026-12-08/README-round11-linux612-build-qemu-smoke.md"
SERIAL_LOG_PATH = REPO_ROOT / "docs/research/2026-12-08/evidence/round11-qemu-boot-serial.log"
INIT_SRC_PATH = HERE / "round11-qemu-modload-init.c"
COMPAT_PATCH_PATH = REPO_ROOT / "mainline-port/patches/round11/0001-asoc-tfa98xx-linux-6.12-compat.patch"
TFA98XX_WIP_PATCH_PATH = (
    REPO_ROOT / "mainline-port/patches/0003-wip-ASoC-codecs-add-support-for-TFA98xx-based-on-dow.patch"
)

SHA256_RE = re.compile(r"^[0-9a-f]{64}$")

ADD_ONLY_ANCHORS: tuple[tuple[str, str], ...] = (
    ("PR #62", "6a88659f20eb8243d2a6459ce092137213af6bd7"),
    ("PR #63", "af5b336e2965a943f9017cf90c9d8bb1cfac60e8"),
    ("PR #64", "3176bad56e1ace84a7f9000e106b30dab9c00e5e"),
    ("PR #65", "af7d8b924a607f4a160a554e73c998bc2967c8a1"),
    ("PR #66", "df8f25aa25bf67d0422d9282309547f72414011e"),
    ("PR #67", "d5ac498f3f2f16a2497bcd5190a060bad2704df2"),
    ("PR #68", "5a45d23f69e0423409ab4522fe1a4927d81e8fed"),
    ("PR #69", "91ea554b9d303382afef042d37f1f6cfef8a0966"),
    ("PR #70", "baa67dc752d7d8ad98dd5b0da23cfac5600d9a6f"),
)

EXPECTED_MODULES = (
    "ps5169",
    "panel_novatek_nt36523",
    "tb371fc_ktz8866",
    "nt36523_ts",
    "snd_soc_tfa98xx",
)

FORBIDDEN_LOG_PATTERNS = (
    re.compile(r"Kernel panic"),
    re.compile(r"\bOops:"),
    re.compile(r"\bBUG:"),
    re.compile(r"Call trace:"),
    re.compile(r"\bWARNING:"),
    re.compile(r"tainting kernel"),
)

FORBIDDEN_EXTRA_LEAKS = (
    re.compile(r"/home/[a-zA-Z0-9._-]+"),
    re.compile(r"/tank/"),
    re.compile(r"\bdev_[0-9a-f]{32}\b"),
    re.compile(r"\blocalhost-[0-9a-f]{4}\b"),
    re.compile(r"persist\.adb\.wifi\.guid"),
)


def sha256_file(path: pathlib.Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def check_sanitized(text: str, label: str) -> None:
    r9.check_no_sensitive_leaks(text, label)
    for pat in FORBIDDEN_EXTRA_LEAKS:
        m = pat.search(text)
        if m:
            raise ValueError(f"Host/device identifier leak in {label}: {m.group(0)!r}")


def _require_sha256(value: Any, label: str) -> None:
    if not isinstance(value, str) or not SHA256_RE.match(value):
        raise ValueError(f"Invalid SHA-256 for {label}: {value!r}")


def extract_file_from_new_file_patch(patch_path: pathlib.Path, target_rel: str) -> str:
    """Extract a newly added file's contents from a unified git diff patch."""
    header = f"diff --git a/{target_rel} b/{target_rel}"
    lines = patch_path.read_text(encoding="utf-8", errors="strict").splitlines(keepends=True)
    in_file = False
    in_hunk = False
    out: list[str] = []
    for line in lines:
        if line.startswith("diff --git "):
            if in_file:
                break
            if line.rstrip("\n") == header:
                in_file = True
            continue
        if not in_file:
            continue
        if line.startswith("@@ "):
            in_hunk = True
            continue
        if not in_hunk:
            continue
        if line.startswith("+"):
            out.append(line[1:])
        elif line.startswith(" "):
            out.append(line[1:])
        elif line.startswith("\\ No newline"):
            if out and out[-1].endswith("\n"):
                out[-1] = out[-1][:-1]
    if not out:
        raise ValueError(f"Could not extract {target_rel} from {patch_path}")
    return "".join(out)


def verify_tfa98xx_compat_patch(repo_root: pathlib.Path = REPO_ROOT) -> dict[str, Any]:
    """Verify 0001-asoc-tfa98xx-linux-6.12-compat.patch applies cleanly to:
    1) the real `tfa98xx.c` extracted directly from `0003-wip-ASoC-codecs...patch`, and
    2) a Linux 6.12 `sound/soc/codecs/Makefile` context fixture (no `tas2783-sdw`).
    """
    compat_patch = repo_root / "mainline-port/patches/round11/0001-asoc-tfa98xx-linux-6.12-compat.patch"
    wip_patch = (
        repo_root / "mainline-port/patches/0003-wip-ASoC-codecs-add-support-for-TFA98xx-based-on-dow.patch"
    )
    if not compat_patch.is_file():
        raise FileNotFoundError(f"Missing Round 11 compat patch: {compat_patch}")
    if not wip_patch.is_file():
        raise FileNotFoundError(f"Missing upstream 0003-wip patch: {wip_patch}")

    patch_text = compat_patch.read_text(encoding="utf-8")
    check_sanitized(patch_text, str(compat_patch))

    # Confirm 0003-wip indeed contains the two documented 6.13+ incompatibilities.
    tfa_c = extract_file_from_new_file_patch(wip_patch, "sound/soc/codecs/tfa98xx-downstream/tfa98xx.c")
    if "snd_soc_component_to_dapm(tfa98xx->codec)" not in tfa_c:
        raise ValueError("Expected snd_soc_component_to_dapm callsite missing from 0003-wip tfa98xx.c")
    wip_head = wip_patch.read_text(encoding="utf-8", errors="ignore")[:8192]
    if "snd-soc-tas2783-sdw-y := tas2783-sdw.o" not in wip_head:
        raise ValueError("Expected 6.13+ snd-soc-tas2783-sdw-y context missing from 0003-wip Makefile hunk")

    # Build a synthetic Linux 6.12 sound/soc/codecs/Makefile matching exact 6.12.114 line numbers.
    mk_lines = [f"# filler line {i}\n" for i in range(1, 720)]
    mk_lines[299:305] = [
        "snd-soc-tas2781-i2c-y := tas2781-i2c.o\n",
        "snd-soc-tfa9879-y := tfa9879.o\n",
        "snd-soc-tfa989x-y := tfa989x.o\n",
        "snd-soc-tlv320adc3xxx-y := tlv320adc3xxx.o\n",
        "snd-soc-tlv320aic23-y := tlv320aic23.o\n",
        "snd-soc-tlv320aic23-i2c-y := tlv320aic23-i2c.o\n",
    ]
    mk_lines[702:708] = [
        "obj-$(CONFIG_SND_SOC_TAS6424)\t+= snd-soc-tas6424.o\n",
        "obj-$(CONFIG_SND_SOC_TDA7419)\t+= snd-soc-tda7419.o\n",
        "obj-$(CONFIG_SND_SOC_TAS2770) += snd-soc-tas2770.o\n",
        "obj-$(CONFIG_SND_SOC_TFA9879)\t+= snd-soc-tfa9879.o\n",
        "obj-$(CONFIG_SND_SOC_TFA989X)\t+= snd-soc-tfa989x.o\n",
        "obj-$(CONFIG_SND_SOC_TLV320ADC3XXX)\t+= snd-soc-tlv320adc3xxx.o\n",
    ]

    with tempfile.TemporaryDirectory() as td:
        root = pathlib.Path(td)
        codecs = root / "sound/soc/codecs"
        down = codecs / "tfa98xx-downstream"
        down.mkdir(parents=True)
        (codecs / "Makefile").write_text("".join(mk_lines), encoding="utf-8")
        (down / "tfa98xx.c").write_text(tfa_c, encoding="utf-8")

        subprocess.run(
            ["git", "apply", "--check", str(compat_patch)],
            cwd=root,
            check=True,
            capture_output=True,
            text=True,
        )
        subprocess.run(
            ["git", "apply", str(compat_patch)],
            cwd=root,
            check=True,
            capture_output=True,
            text=True,
        )
        patched_c = (down / "tfa98xx.c").read_text(encoding="utf-8")
        patched_mk = (codecs / "Makefile").read_text(encoding="utf-8")
        if "snd_soc_component_to_dapm" in patched_c:
            raise ValueError("snd_soc_component_to_dapm still present after applying Round 11 compat patch")
        if "snd_soc_component_get_dapm(tfa98xx->codec)" not in patched_c:
            raise ValueError("snd_soc_component_get_dapm missing after applying Round 11 compat patch")
        for needle in (
            "snd-soc-tfa98xx-objs += tfa98xx-downstream/tfa98xx.o",
            "snd-soc-tfa98xx-objs += tfa98xx-downstream/tfa_container.o",
            "snd-soc-tfa98xx-objs += tfa98xx-downstream/tfa_dsp.o",
            "snd-soc-tfa98xx-objs += tfa98xx-downstream/tfa_init.o",
            "obj-$(CONFIG_SND_SOC_TFA98XX) += snd-soc-tfa98xx.o",
        ):
            if needle not in patched_mk:
                raise ValueError(f"Patched Makefile missing line: {needle}")

    return {
        "compat_patch_ok": True,
        "compat_patch_sha256": sha256_file(compat_patch),
        "extracted_tfa98xx_c_bytes": len(tfa_c.encode("utf-8")),
    }


def verify_qemu_serial_log(
    contract: dict[str, Any], repo_root: pathlib.Path = REPO_ROOT
) -> dict[str, Any]:
    """Verify the sanitized live QEMU boot + signed 5-module load serial log."""
    smoke = contract["qemu_smoke_test"]
    run = smoke["signed_zero_taint_run"]
    log_path = repo_root / run["serial_log_path"]
    if not log_path.is_file():
        raise FileNotFoundError(f"Missing QEMU serial log: {log_path}")

    raw = log_path.read_bytes()
    if b"\r" in raw:
        raise ValueError("QEMU serial log must use LF line endings (no CR)")
    actual_sha = hashlib.sha256(raw).hexdigest()
    if actual_sha != run["serial_log_sha256"]:
        raise ValueError(f"Serial log SHA-256 mismatch: got {actual_sha}, expected {run['serial_log_sha256']}")
    if len(raw) != run["serial_log_bytes"]:
        raise ValueError(f"Serial log byte size mismatch: got {len(raw)}, expected {run['serial_log_bytes']}")

    text = raw.decode("utf-8", errors="strict")
    check_sanitized(text, str(log_path))
    lines = text.splitlines()
    if len(lines) != run["serial_log_lines"]:
        raise ValueError(f"Serial log line count mismatch: got {len(lines)}, expected {run['serial_log_lines']}")

    for pat in FORBIDDEN_LOG_PATTERNS:
        m = pat.search(text)
        if m:
            raise ValueError(f"Unexpected kernel error/taint marker in serial log: {m.group(0)!r}")

    line_set = set(lines)
    required_exact = (
        "TB371FC_R11_INIT_START",
        f"TB371FC_R11_RELEASE={run['observed_release']}",
        f"TB371FC_R11_MACHINE={run['observed_machine']}",
        "TB371FC_R11_PROC_MODULES_BEGIN",
        "TB371FC_R11_PROC_MODULES_END",
        "TB371FC_R11_TAINT_BEGIN",
        "TB371FC_R11_TAINT_END",
        run["el0_ready_marker"],
    )
    for req in required_exact:
        if req not in line_set:
            raise ValueError(f"Missing exact serial marker line: {req!r}")

    for mod in EXPECTED_MODULES:
        marker = f"TB371FC_R11_MODLOAD {mod} rc=0"
        if marker not in line_set:
            raise ValueError(f"Missing live module load success marker: {marker!r}")

    if f"Linux version {run['observed_release']} " not in text:
        raise ValueError("Missing Linux version banner matching observed_release")
    if "SMP: Total of 2 processors activated." not in text:
        raise ValueError("Missing SMP 2-CPU activation line")
    if "TFA98XX driver version v6.7.14" not in text:
        raise ValueError("Missing TFA98XX driver version banner")
    if run["clean_psci_poweroff_marker"] not in text:
        raise ValueError("Missing clean PSCI power-down marker")

    # Parse /proc/modules block and /proc/sys/kernel/tainted block.
    m_start = lines.index("TB371FC_R11_PROC_MODULES_BEGIN") + 1
    m_end = lines.index("TB371FC_R11_PROC_MODULES_END")
    proc_mod_lines = lines[m_start:m_end]
    proc_mods: dict[str, int] = {}
    for entry in proc_mod_lines:
        parts = entry.split()
        if len(parts) < 6 or parts[4] != "Live":
            raise ValueError(f"Unexpected /proc/modules entry: {entry!r}")
        if len(parts) > 6:
            raise ValueError(f"Unexpected taint flag on signed module in /proc/modules: {entry!r}")
        proc_mods[parts[0]] = int(parts[1])

    if set(proc_mods.keys()) != set(EXPECTED_MODULES):
        raise ValueError(f"Loaded /proc/modules mismatch: {sorted(proc_mods.keys())}")

    t_start = lines.index("TB371FC_R11_TAINT_BEGIN") + 1
    t_end = lines.index("TB371FC_R11_TAINT_END")
    taint_lines = lines[t_start:t_end]
    if taint_lines != [str(run["kernel_tainted"])] or run["kernel_tainted"] != 0:
        raise ValueError(f"Expected zero kernel taint, got {taint_lines!r} (contract={run['kernel_tainted']!r})")

    return {
        "serial_log_ok": True,
        "lines": len(lines),
        "bytes": len(raw),
        "proc_modules": proc_mods,
        "tainted": 0,
    }


def validate_round11_contract(
    contract: dict[str, Any], repo_root: pathlib.Path = REPO_ROOT
) -> dict[str, Any]:
    if contract.get("schema") != "tb371fc-round11-linux612-build-qemu-smoke-contract-v1":
        raise ValueError(f"Unexpected schema: {contract.get('schema')!r}")
    if contract.get("round") != 11:
        raise ValueError(f"Unexpected round: {contract.get('round')!r}")

    # Strict anti-overclaim checks.
    scope = contract["scope_flags"]
    for must_be_false in (
        "custom_qemu_tb371fc_machine_executed",
        "physical_hardware_tested",
        "boot_slot_flashed",
        "tablet_mutated",
        "proprietary_blobs_committed",
        "kernel_binaries_committed",
    ):
        if scope.get(must_be_false) is not False:
            raise ValueError(f"Scope flag {must_be_false} must remain false (no overclaim)")
    for must_be_true in (
        "upstream_linux_6_12_114_cross_compile_verified",
        "upstream_dtb_zero_warning_verified",
        "qemu_virt_boot_and_modload_verified",
        "signed_zero_taint_modload_verified",
        "mkbootimg_v2_dry_run_verified",
    ):
        if scope.get(must_be_true) is not True:
            raise ValueError(f"Scope flag {must_be_true} must be true")

    # Verify base kernel archive matches prepare_kernel.py expectations.
    base = contract["base_kernel"]
    if base["version"] != "6.12.114" or base["release"] != "6.12.114-tb371fc-round11":
        raise ValueError("Unexpected base kernel version/release")
    if base["archive_sha256"] != "7a8589912bd7a8adb07fed074283652cf482a35facef8954554654f0154b4af3":
        raise ValueError("Base Linux 6.12.114 archive SHA-256 mismatch")

    # Verify every referenced repo file exists and matches its exact SHA-256.
    for entry in contract["config_inputs"]["base_configs"]:
        p = repo_root / entry["path"]
        if sha256_file(p) != entry["sha256"]:
            raise ValueError(f"Config SHA-256 mismatch for {entry['path']}")

    copied = contract["copied_sources"]
    if len(copied) != 5:
        raise ValueError(f"Expected 5 copied sources, got {len(copied)}")
    for entry in copied:
        p = repo_root / entry["repo_path"]
        if sha256_file(p) != entry["sha256"]:
            raise ValueError(f"Copied source SHA-256 mismatch for {entry['repo_path']}")

    patches = contract["applied_patches"]
    if len(patches) != 21:
        raise ValueError(f"Expected 21 applied patches, got {len(patches)}")
    for entry in patches:
        p = repo_root / entry["path"]
        if sha256_file(p) != entry["sha256"]:
            raise ValueError(f"Applied patch SHA-256 mismatch for {entry['path']}")

    # Verify init probe source SHA-256 and sanitization.
    smoke = contract["qemu_smoke_test"]
    if smoke["qemu_machine"] != "virt":
        raise ValueError(f"Expected honest qemu_machine='virt', got {smoke['qemu_machine']!r}")
    init_src = repo_root / smoke["init_source_path"]
    if sha256_file(init_src) != smoke["init_source_sha256"]:
        raise ValueError("init probe C source SHA-256 mismatch")
    check_sanitized(init_src.read_text(encoding="utf-8"), str(init_src))

    # Verify Round 11 compat patch SHA-256 + live git apply against 0003-wip tfa98xx.c.
    compat_info = contract["round11_compat_patch"]
    compat_report = verify_tfa98xx_compat_patch(repo_root)
    if compat_report["compat_patch_sha256"] != compat_info["sha256"]:
        raise ValueError("Round 11 compat patch SHA-256 mismatch")

    # Verify build output receipt integrity.
    outputs = contract["build_outputs"]
    if outputs["total_ko_modules"] != 85:
        raise ValueError(f"Expected 85 total built .ko modules, got {outputs['total_ko_modules']}")
    _require_sha256(outputs["kernel_image"]["sha256"], "Image")
    _require_sha256(outputs["kernel_image_gz"]["sha256"], "Image.gz")
    if outputs["kernel_image_gz"]["bytes"] >= outputs["kernel_image"]["bytes"]:
        raise ValueError("Image.gz must be smaller than uncompressed Image")

    base_dtb = outputs["dtbs"]["base"]
    fixup_dtb = outputs["dtbs"]["round8_round10_fixups"]
    for label, d in (("base_dtb", base_dtb), ("fixup_dtb", fixup_dtb)):
        _require_sha256(d["sha256"], label)
        if d["dtc_warnings"] != 0 or d["fdt_version"] != 17 or not d["compiled_against_upstream_sm8250_dtsi"]:
            raise ValueError(f"Invalid DTB metadata for {label}")
    if fixup_dtb["bytes"] <= base_dtb["bytes"] or fixup_dtb["node_count"] <= base_dtb["node_count"]:
        raise ValueError("Round 8/10 fixup DTB must be larger than base DTB")

    fixes = fixup_dtb["verified_fixes"]
    if fixes["ps5169_old_1c_nodes"] != []:
        raise ValueError("Unbound PS5169 @1c node must be absent in Round 8/10 DTB")
    expected_slots = [
        {"addr": "0x34", "slot": 0},
        {"addr": "0x37", "slot": 1},
        {"addr": "0x36", "slot": 2},
        {"addr": "0x35", "slot": 3},
    ]
    if fixes["tfa9894_slot_order"] != expected_slots:
        raise ValueError("TFA9894 0x35/0x37 slot swap order mismatch")
    if fixes["camera_regulator_min_uv"] != {
        "vreg_l13a": 2800000,
        "vreg_l7c": 2800000,
        "vreg_l2c": 1100000,
    }:
        raise ValueError("Camera regulator voltage floor mismatch")
    if fixes["spi14_irq_cells"] != [68, 1] or fixes["spi14_dimensions_mm"] != [171, 274]:
        raise ValueError("SPI14 touch IRQ/dimensions mismatch")

    # Verify QEMU live serial log & cross-check /proc/modules sizes against contract.
    log_report = verify_qemu_serial_log(contract, repo_root)
    key_mods = outputs["key_tb371fc_modules"]
    if [m["module_name"] for m in key_mods] != list(EXPECTED_MODULES):
        raise ValueError("key_tb371fc_modules ordering/membership mismatch")
    for m in key_mods:
        _require_sha256(m["unsigned_sha256"], f"{m['module_name']} unsigned")
        _require_sha256(m["signed_rsa_sha512_sha256"], f"{m['module_name']} signed")
        if m["signed_rsa_sha512_bytes"] <= m["unsigned_bytes"]:
            raise ValueError(f"Signed {m['module_name']} must be larger than unsigned copy")
        if m["depends"] != [] or m["finit_module_rc"] != 0:
            raise ValueError(f"Invalid depends/rc for {m['module_name']}")
        if not m["matched_of_compatibles"] or not m["matched_dtb_nodes"]:
            raise ValueError(f"Missing OF modalias / DTB match for {m['module_name']}")
        if log_report["proc_modules"][m["module_name"]] != m["proc_modules_core_bytes"]:
            raise ValueError(f"/proc/modules core size mismatch for {m['module_name']}")

    # Verify mkbootimg v2 dry-run sizing and stock offsets.
    boot = contract["mkbootimg_v2_dry_run"]
    if (
        boot["header_magic"] != "ANDROID!"
        or boot["header_version"] != 2
        or boot["header_size"] != 1660
        or boot["pagesize"] != 4096
        or boot["dtb_offset_hex"] != "0x01f00000"
        or boot["kernel_offset_hex"] != "0x00008000"
        or boot["ramdisk_offset_hex"] != "0x01000000"
        or boot["tags_offset_hex"] != "0x00000100"
    ):
        raise ValueError("mkbootimg v2 header layout mismatch against stock boot_a")
    if boot["flashed_to_device"] is not False or boot["committed_to_git"] is not False:
        raise ValueError("mkbootimg dry-run must remain unflashed and uncommitted (no overclaim)")
    for variant in ("signed_initrd_boot_img", "unsigned_initrd_boot_img"):
        v = boot[variant]
        _require_sha256(v["sha256"], variant)
        if not (0 < v["boot_img_bytes"] < boot["stock_boot_partition_bytes"]):
            raise ValueError(f"{variant} exceeds 96 MiB stock boot_a partition")
        if v["boot_img_bytes"] % boot["pagesize"] != 0:
            raise ValueError(f"{variant} size must be 4096-byte page aligned")

    return {
        "schema": contract["schema"],
        "applied_patches_verified": len(patches),
        "copied_sources_verified": len(copied),
        "compat_patch": compat_report,
        "qemu_serial": log_report,
    }


def verify_git_add_only_provenance(repo_root: pathlib.Path = REPO_ROOT) -> None:
    """Ensure every commit anchor from PR #62 through PR #70 is strictly add-only to HEAD."""
    for label, commit in ADD_ONLY_ANCHORS:
        proc = subprocess.run(
            ["git", "diff", "--name-status", "--diff-filter=MDTRCU", f"{commit}..HEAD"],
            cwd=repo_root,
            check=True,
            capture_output=True,
            text=True,
        )
        violations = [line for line in proc.stdout.splitlines() if line.strip()]
        if violations:
            raise ValueError(
                f"Strict add-only violation against {label} ({commit}):\n" + "\n".join(violations)
            )
