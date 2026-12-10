#!/usr/bin/env python3
"""Round 10 validator: firmware staging pipeline & ELF32/ELF64 pil-squasher checks,
Round 10 audio/touch/companion DTS patch apply + real cpp+dtc compilation,
build-readiness & Android boot v2 checklist, and strict add-only provenance.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import pathlib
import re
import shutil
import struct
import subprocess
import sys
import tempfile
from typing import Any

HERE = pathlib.Path(__file__).resolve().parent
REPO_ROOT = HERE.parents[3]
CONTRACT_PATH = HERE / "tb371fc_round10_fw_pipeline_drivers_build_contract.json"
README_PATH = REPO_ROOT / "docs/research/2026-12-08/README-round10-fw-pipeline-drivers-build.md"

if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import round9_dtb_and_patches_validators as r9
import round17_board_config_provenance as board_provenance

ADD_ONLY_ANCHORS = (
    ("PR #62", "6a88659f20eb8243d2a6459ce092137213af6bd7"),
    ("PR #63", "af5b336e2965a943f9017cf90c9d8bb1cfac60e8"),
    ("PR #64", "3176bad56e1ace84a7f9000e106b30dab9c00e5e"),
    ("PR #65", "af7d8b924a607f4a160a554e73c998bc2967c8a1"),
    ("PR #66", "df8f25aa25bf67d0422d9282309547f72414011e"),
    ("PR #67", "d5ac498f3f2f16a2497bcd5190a060bad2704df2"),
    ("PR #68", "5a45d23f69e0423409ab4522fe1a4927d81e8fed"),
    ("PR #69", "91ea554b9d303382afef042d37f1f6cfef8a0966"),
)


def load_stager_module(repo_root: pathlib.Path = REPO_ROOT):
    path = repo_root / "mainline-port/scripts/stage-tb371fc-firmware.py"
    spec = importlib.util.spec_from_file_location("stage_tb371fc_firmware", path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Failed to load stager module from {path}")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def build_synthetic_elf32_mdt(seg_specs: list[tuple[int, bytes]]) -> tuple[bytes, dict[int, bytes], bytes]:
    """Create a synthetic ELF32 split MDT + segment map and expected squashed ELF bytes.

    `seg_specs` is a list of `(p_offset, payload)` pairs for segments 1..N (segment 0
    is auto-created as the ELF header + phdr table at offset 0). Empty `payload`
    models Qualcomm's `p_filesz == 0` BSS/unpopulated program headers.
    """
    e_phnum = 1 + len(seg_specs)
    e_ehsize = 52
    e_phentsize = 32
    hdr_end = e_ehsize + e_phnum * e_phentsize

    ehdr = struct.pack(
        "<16sHHIIIIIHHHHHH",
        b"\x7fELF\x01\x01\x01" + b"\x00" * 9,
        2,  # ET_EXEC
        0xA4,  # EM_QDSP6
        1,
        0,
        e_ehsize,
        0,
        0,
        e_ehsize,
        e_phentsize,
        e_phnum,
        0,
        0,
        0,
    )
    phdrs = bytearray()
    # phdr 0: ELF header + phdr table
    phdrs.extend(struct.pack("<8I", 0, 0, 0, 0, hdr_end, 0, 0x07000000, 0))
    for off, payload in seg_specs:
        phdrs.extend(struct.pack("<8I", 1, off, 0x10000 + off, 0x10000 + off, len(payload), max(len(payload), 16), 7, 0x1000))

    b00 = bytes(ehdr + phdrs)
    # Qualcomm .mdt packs b00 + hash segment (b01) back-to-back without alignment gap
    b01 = seg_specs[0][1] if seg_specs else b""
    mdt = b00 + b01

    segs: dict[int, bytes] = {0: b00}
    total = hdr_end
    for idx, (off, payload) in enumerate(seg_specs, start=1):
        if payload:
            segs[idx] = payload
            total = max(total, off + len(payload))

    expected = bytearray(total)
    expected[:hdr_end] = b00
    for idx, (off, payload) in enumerate(seg_specs, start=1):
        if payload:
            expected[off : off + len(payload)] = payload
    return mdt, segs, bytes(expected)


def build_synthetic_elf64_mdt(seg_specs: list[tuple[int, bytes]]) -> tuple[bytes, dict[int, bytes], bytes]:
    """Create a synthetic ELF64 split MDT + segment map and expected squashed ELF bytes."""
    e_phnum = 1 + len(seg_specs)
    e_ehsize = 64
    e_phentsize = 56
    hdr_end = e_ehsize + e_phnum * e_phentsize

    ehdr = struct.pack(
        "<16sHHIQQQIHHHHHH",
        b"\x7fELF\x02\x01\x01" + b"\x00" * 9,
        2,
        183,  # EM_AARCH64
        1,
        0,
        e_ehsize,
        0,
        0,
        e_ehsize,
        e_phentsize,
        e_phnum,
        0,
        0,
        0,
    )
    phdrs = bytearray()
    phdrs.extend(struct.pack("<II6Q", 0, 0x07000000, 0, 0, 0, hdr_end, 0, 0))
    for off, payload in seg_specs:
        phdrs.extend(struct.pack("<II6Q", 1, 7, off, 0x20000 + off, 0x20000 + off, len(payload), max(len(payload), 16), 0x1000))

    b00 = bytes(ehdr + phdrs)
    mdt = b00 + (seg_specs[0][1] if seg_specs else b"")
    segs: dict[int, bytes] = {0: b00}
    total = hdr_end
    for idx, (off, payload) in enumerate(seg_specs, start=1):
        if payload:
            segs[idx] = payload
            total = max(total, off + len(payload))
    expected = bytearray(total)
    expected[:hdr_end] = b00
    for idx, (off, payload) in enumerate(seg_specs, start=1):
        if payload:
            expected[off : off + len(payload)] = payload
    return mdt, segs, bytes(expected)


def verify_firmware_stager_end_to_end(repo_root: pathlib.Path = REPO_ROOT) -> dict[str, Any]:
    """Exercise ELF32/ELF64 pil-squasher, dry-run, QS/YC staging, verify-only, and privacy guard."""
    stager = load_stager_module(repo_root)

    # 1. Pure-Python ELF32 & ELF64 pil-squasher checks with zero-filled gaps + empty phdrs
    mdt32, segs32, exp32 = build_synthetic_elf32_mdt([(0x1000, b"HASH32" * 8), (0x2000, b""), (0x3000, b"CODE32" * 17)])
    got32, meta32 = stager.squash_mdt_bytes("synth32", mdt32, segs32)
    if got32 != exp32 or meta32["elf_bits"] != 32 or meta32["zero_filesz_segments"] != ["synth32.b02"]:
        raise ValueError("Synthetic ELF32 pil-squasher mismatch")
    # Confirm alignment gap between hdr_end and 0x1000 is zero-filled (no stale MDT bytes!)
    if got32[len(segs32[0]) : 0x1000] != b"\x00" * (0x1000 - len(segs32[0])):
        raise ValueError("ELF32 inter-segment gap was not zero-filled")

    mdt64, segs64, exp64 = build_synthetic_elf64_mdt([(0x1000, b"HASH64" * 6), (0x2000, b"CODE64" * 13)])
    got64, meta64 = stager.squash_mdt_bytes("synth64", mdt64, segs64)
    if got64 != exp64 or meta64["elf_bits"] != 64 or meta64["nonzero_segments"] != 3:
        raise ValueError("Synthetic ELF64 pil-squasher mismatch")

    # 2. Full synthetic stock dump -> dry-run + QS staging + verify-only + YC variant
    with tempfile.TemporaryDirectory(prefix="tb371fc-r10-fw-") as td:
        root = pathlib.Path(td)
        fw_mnt = root / "firmware_mnt_image"
        v_fw = root / "vendor_firmware"
        bt_fw = root / "bt_firmware_image"
        (fw_mnt / "qca6390").mkdir(parents=True)
        v_fw.mkdir(parents=True)
        bt_fw.mkdir(parents=True)

        for prefix in ("adsp", "cdsp", "slpi", "venus"):
            mdt, segs, _ = build_synthetic_elf32_mdt(
                [(0x1000, f"{prefix}-hash".encode() * 4), (0x2000, b""), (0x3000, f"{prefix}-code".encode() * 8)]
            )
            (fw_mnt / f"{prefix}.mdt").write_bytes(mdt)
            for idx, payload in segs.items():
                (fw_mnt / f"{prefix}.b{idx:02d}").write_bytes(payload)
        for jsn in ("adspr.jsn", "adspua.jsn", "cdspr.jsn", "slpir.jsn", "slpius.jsn"):
            (fw_mnt / jsn).write_text('{"sr_version":{"major":1}}\n', encoding="utf-8")
        (fw_mnt / "qca6390/amss20.bin").write_bytes(b"AMSS20" * 16)
        (fw_mnt / "qca6390/m3.bin").write_bytes(b"M3BIN" * 16)
        (fw_mnt / "qca6390/bdwlan.elf").write_bytes(b"BDWLAN0" * 8)
        (fw_mnt / "qca6390/bdwlan.e01").write_bytes(b"BDWLAN1" * 8)

        for prefix in ("a650_zap", "ipa_fws"):
            mdt, segs, _ = build_synthetic_elf32_mdt([(0x1000, f"{prefix}-h".encode() * 4), (0x2000, f"{prefix}-c".encode() * 6)])
            (v_fw / f"{prefix}.mdt").write_bytes(mdt)
            for idx, payload in segs.items():
                (v_fw / f"{prefix}.b{idx:02d}").write_bytes(payload)
        (v_fw / "a650_sqe.fw").write_bytes(b"SQE" * 32)
        (v_fw / "a650_gmu.bin").write_bytes(b"GMU" * 32)
        (v_fw / "novatek_ts_tm_fw_6.bin").write_bytes(b"NVT_TM" * 32)
        (v_fw / "novatek_ts_fw_boe_6.bin").write_bytes(b"NVT_BOE" * 32)
        (v_fw / "tfa98xx_QS.cnt").write_bytes(b"TFA_QS_CONTAINER")
        (v_fw / "tfa98xx_YC.cnt").write_bytes(b"TFA_YC_CONTAINER")
        (v_fw / "CAMERA_ICP.elf").write_bytes(b"ICP" * 16)

        (bt_fw / "htbtfw20.tlv").write_bytes(b"HTBTFW20" * 8)
        (bt_fw / "htnv20.bin").write_bytes(b"HTNV20" * 8)

        out_dry = root / "out_dry"
        dry_manifest = stager.execute_staging(fw_mnt, v_fw, bt_fw, out_dry, speaker_variant="QS", panel_variant="tianma", dry_run=True)
        if out_dry.exists() or dry_manifest["dry_run"] is not True or dry_manifest["staged_count"] < 20:
            raise ValueError("Dry-run created output directory or staged too few entries")

        out_qs = root / "out_qs"
        man_path = root / "manifest-qs.json"
        rc = stager.main([
            "--firmware-mnt", str(fw_mnt),
            "--vendor-firmware", str(v_fw),
            "--bt-firmware", str(bt_fw),
            "--output", str(out_qs),
            "--speaker-variant", "QS",
            "--panel-variant", "tianma",
            "--include-camera-icp",
            "--manifest-out", str(man_path),
        ])
        if rc != 0:
            raise ValueError(f"stage-tb371fc-firmware.py CLI exited with {rc}")
        if (out_qs / "tfa98xx.cnt").read_bytes() != b"TFA_QS_CONTAINER":
            raise ValueError("QS speaker variant did not populate active tfa98xx.cnt")
        verified_count = stager.verify_staged_directory(out_qs, man_path)
        if verified_count < 21:
            raise ValueError(f"Expected >= 21 verified staged files, got {verified_count}")

        # YC speaker variant switch check
        out_yc = root / "out_yc"
        stager.execute_staging(fw_mnt, v_fw, bt_fw, out_yc, speaker_variant="YC", panel_variant="boe", dry_run=False)
        if (out_yc / "tfa98xx.cnt").read_bytes() != b"TFA_YC_CONTAINER":
            raise ValueError("YC speaker variant did not populate active tfa98xx.cnt")

        # Negative control: privacy guard must refuse wlan_mac.bin
        try:
            stager._assert_not_forbidden(pathlib.Path("/vendor/firmware/wlan/qca_cld/qca6390/wlan_mac.bin"))
        except ValueError:
            pass
        else:
            raise ValueError("Privacy guard failed to reject wlan_mac.bin")

    return {"elf32_ok": True, "elf64_ok": True, "staged_verified_count": verified_count}


def verify_round10_dts_patch_and_compile(
    repo_root: pathlib.Path, contract: dict[str, Any]
) -> dict[str, Any]:
    """Verify Round 10 DTS patch applies cleanly and compiles via cpp+dtc with 0 warnings."""
    patch_path = repo_root / contract["anchors"]["round10_dts_patch_path"]
    r = subprocess.run(
        ["git", "apply", "--check", str(patch_path)],
        cwd=repo_root,
        capture_output=True,
        text=True,
        timeout=30,
    )
    if r.returncode != 0:
        raise ValueError(f"git apply --check failed for Round 10 DTS patch: {r.stderr}")

    with tempfile.TemporaryDirectory(prefix="tb371fc-r10-dts-") as td:
        troot = pathlib.Path(td)
        dts_dir = troot / "mainline-port/arch/arm64/boot/dts/qcom"
        dts_dir.mkdir(parents=True)
        for name in (
            "sm8250-lenovo-tb371fc.dts",
            "sm8250-lenovo-tb371fc-round8-hw-fixups-6.12.dts",
        ):
            shutil.copyfile(
                repo_root / "mainline-port/arch/arm64/boot/dts/qcom" / name,
                dts_dir / name,
            )
        r = subprocess.run(
            ["git", "apply", str(patch_path)],
            cwd=troot,
            capture_output=True,
            text=True,
            timeout=30,
        )
        if r.returncode != 0:
            raise ValueError(f"Temp apply of Round 10 DTS patch failed: {r.stderr}")

        nodes, dtb_bytes = r9.compile_dts_to_nodes(
            dts_dir / "sm8250-lenovo-tb371fc-round8-hw-fixups-6.12.dts", dts_dir
        )

        def phandle_of(path: str) -> int:
            return r9.fdt_u32_list(nodes[path]["phandle"])[0]

        tlmm_ph = phandle_of("/soc@0/pinctrl@f100000")
        # 1. Verify quad TFA9894 TDM slots 0..3 and GPIO 71 speaker-id metadata
        amp_checks = {
            "/soc@0/geniqup@8c0000/i2c@884000/amplifier@34": (0, "Primary Left"),
            "/soc@0/geniqup@8c0000/i2c@884000/amplifier@37": (1, "Primary Right"),
            "/soc@0/geniqup@8c0000/i2c@884000/amplifier@36": (2, "Secondary Left"),
            "/soc@0/geniqup@8c0000/i2c@884000/amplifier@35": (3, "Secondary Right"),
        }
        for path, (slot, prefix) in amp_checks.items():
            node = nodes[path]
            if r9.fdt_u32_list(node["lenovo,tdm-slot"]) != [slot]:
                raise ValueError(f"{path} lenovo,tdm-slot mismatch")
            if r9.fdt_strings(node["sound-name-prefix"]) != [prefix]:
                raise ValueError(f"{path} sound-name-prefix mismatch")
            if r9.fdt_strings(node["status"]) != ["disabled"]:
                raise ValueError(f"{path} must remain disabled")

        amp34 = nodes["/soc@0/geniqup@8c0000/i2c@884000/amplifier@34"]
        if r9.fdt_u32_list(amp34["speaker-id-gpios"]) != [tlmm_ph, 71, 0]:
            raise ValueError("amplifier@34 speaker-id-gpios != TLMM 71 ACTIVE_HIGH")
        if r9.fdt_strings(amp34["lenovo,qs-firmware-name"]) != ["tfa98xx_QS.cnt"]:
            raise ValueError("amplifier@34 qs firmware name mismatch")
        if r9.fdt_strings(amp34["lenovo,yc-firmware-name"]) != ["tfa98xx_YC.cnt"]:
            raise ValueError("amplifier@34 yc firmware name mismatch")
        if r9.fdt_u32_list(amp34["pinctrl-0"]) != [
            phandle_of("/soc@0/pinctrl@f100000/pri-tdm-active-state"),
            phandle_of("/soc@0/pinctrl@f100000/speaker-id-default-state"),
        ]:
            raise ValueError("amplifier@34 pinctrl-0 != pri_tdm_active + speaker_id_default")

        # 2. Verify SPI14 NT36532 touch metadata + CTN730 phandle link
        touch = nodes["/soc@0/geniqup@8c0000/spi@880000/touchscreen@0"]
        ctn_path = "/soc@0/geniqup@9c0000/i2c@984000/pen-charger@28"
        if r9.fdt_strings(touch["firmware-name"]) != ["lenovo/tb371fc/novatek_ts_tm_fw_6.bin"]:
            raise ValueError("SPI14 touch Tianma firmware-name mismatch")
        if r9.fdt_u32_list(touch["touchscreen-x-mm"]) != [171] or r9.fdt_u32_list(touch["touchscreen-y-mm"]) != [274]:
            raise ValueError("SPI14 touch physical dimensions mismatch")
        if r9.fdt_u32_list(touch["lenovo,pen-charger"]) != [phandle_of(ctn_path)]:
            raise ValueError("SPI14 touch lenovo,pen-charger phandle mismatch")
        if r9.fdt_strings(touch["status"]) != ["disabled"]:
            raise ValueError("SPI14 touch must remain disabled")

        # 3. Verify &i2c1 clock-frequency + SMB1396 periph-map & parallel modes
        i2c1 = nodes["/soc@0/geniqup@9c0000/i2c@984000"]
        if r9.fdt_u32_list(i2c1["clock-frequency"]) != [400000]:
            raise ValueError("&i2c1 clock-frequency != 400000")
        smb = nodes["/soc@0/geniqup@8c0000/i2c@888000/pmic@34"]
        if (
            r9.fdt_u32_list(smb["qcom,periph-map"]) != [0x06, 0x26, 0x27]
            or r9.fdt_u32_list(smb["qcom,parallel-input-mode"]) != [1]
            or r9.fdt_u32_list(smb["qcom,parallel-output-mode"]) != [2]
            or r9.fdt_strings(smb["status"]) != ["disabled"]
        ):
            raise ValueError("SMB1396 Round 10 DTB metadata mismatch")

    return {"round10_patched_dtb_bytes": dtb_bytes, "round10_dts_patch_ok": True}


def validate_round10_contract(
    contract: dict[str, Any], repo_root: pathlib.Path = REPO_ROOT
) -> dict[str, Any]:
    if contract.get("schema") != "tb371fc-round10-fw-pipeline-drivers-build-contract-v1":
        raise ValueError(f"Unexpected schema: {contract.get('schema')!r}")

    r9.check_no_sensitive_leaks(json.dumps(contract, sort_keys=True), "round10 contract JSON")

    flags = contract["scope_flags"]
    for must_true in (
        "pure_python_pil_squasher_verified_against_stock_elf",
        "firmware_stager_synthetic_and_verify_only_tested",
        "round10_dts_alignment_patch_dtc_compiled",
        "driver_and_config_alignment_audited",
        "build_host_and_boot_v2_header_audited",
    ):
        if flags.get(must_true) is not True:
            raise ValueError(f"Expected scope_flags[{must_true!r}] == True")
    for must_false in (
        "physical_device_tested",
        "physical_device_modified",
        "boot_slot_flashed",
        "kernel_cross_compiled_yet",
        "qemu_tb371fc_booted_yet",
        "vendor_binaries_committed",
        "private_key_read",
        "sensitive_identifiers_included",
    ):
        if flags.get(must_false) is not False:
            raise ValueError(f"Expected scope_flags[{must_false!r}] == False (no overclaim)")

    anchors = contract["anchors"]
    for pk, sk in (
        ("firmware_stager_path", "firmware_stager_sha256"),
        ("round10_dts_patch_path", "round10_dts_patch_sha256"),
        ("round8_fixup_dts_path", "round8_fixup_dts_sha256"),
        ("nt36523_patch_path", "nt36523_patch_sha256"),
        ("tfa98xx_patch_path", "tfa98xx_patch_sha256"),
        ("arch_config_path", "arch_config_sha256"),
    ):
        p = repo_root / anchors[pk]
        if not p.is_file():
            raise ValueError(f"Missing anchor file: {p}")
        actual = r9.sha256_file(p)
        if actual != anchors[sk]:
            raise ValueError(f"Anchor SHA256 mismatch for {anchors[pk]}: {actual} != {anchors[sk]}")

    pil = contract["pil_squasher_real_stock_verification"]
    if pil.get("temp_stock_blobs_removed") is not True:
        raise ValueError("temp_stock_blobs_removed must be True")
    exact_map = {row["prefix"]: row for row in pil["byte_for_byte_elf_matches"]}
    if set(exact_map) != {"a650_zap", "ipa_fws"} or not all(r["exact_sha256_match"] is True for r in exact_map.values()):
        raise ValueError("Expected byte-for-byte pil-squasher verification on a650_zap and ipa_fws")
    mdt_map = {row["prefix"]: row for row in pil["mdt_header_vs_disk_segment_checks"]}
    if set(mdt_map) != {"adsp", "cdsp", "slpi", "venus"} or any(r["size_mismatches"] != 0 for r in mdt_map.values()):
        raise ValueError("Expected 0 mismatches across adsp/cdsp/slpi/venus MDT phdr checks")

    align = contract["driver_and_dts_alignment"]
    tfa = align["quad_tfa9894_audio"]
    if tfa["speaker_id_tlmm_gpio"] != 71 or tfa["fitted_unit_variant"] != "QS":
        raise ValueError("TFA9894 GPIO 71 / QS variant mismatch")
    if [(a["addr"], a["tdm_slot"], a["reset_gpio"]) for a in tfa["amp_slots"]] != [
        ("0x34", 0, 115),
        ("0x37", 1, 116),
        ("0x36", 2, 118),
        ("0x35", 3, 117),
    ]:
        raise ValueError("Quad TFA9894 slot/GPIO mapping mismatch")

    nvt = align["spi14_nt36532_touch_and_stylus"]
    if (
        nvt["spi_max_frequency_hz"] != 9600000
        or nvt["reset_tlmm_gpio"] != 56
        or nvt["irq_tlmm_gpio"] != 68
        or nvt["super_resolution_factor"] != 10
        or nvt["reported_max_x"] != 18400
        or nvt["reported_max_y"] != 29440
        or nvt["point_data_len"] != 108
        or nvt["pen_data_len"] != 14
        or nvt["pen_dock_suppress_host_cmd_hex"] != "0x7b"
    ):
        raise ValueError("SPI14 NT36532 contract parameters mismatch")

    # Cross-check arch config contains expected driver symbols
    cfg_txt = (repo_root / anchors["arch_config_path"]).read_text(encoding="utf-8")
    for sym in (tfa["config_symbol"], nvt["config_symbol"], "CONFIG_QCOM_Q6V5_ADSP=y", "CONFIG_ATH11K_PCI=y"):
        if sym not in cfg_txt:
            raise ValueError(f"Expected {sym} in tb371fc-arch.config")

    # Verify Android boot v2 parameters
    boot = contract["linux_6_12_build_readiness_and_boot_checklist"]["stock_android_boot_v2_layout"]
    if (
        boot["active_slot"] != "_a"
        or boot["inactive_slot"] != "_b"
        or boot["header_version"] != 2
        or boot["pagesize"] != 4096
        or boot["kernel_offset_hex"] != "0x00008000"
        or boot["ramdisk_offset_hex"] != "0x01000000"
        or boot["dtb_offset_hex"] != "0x01f00000"
        or boot["boot_a_partition_bytes"] != 100663296
    ):
        raise ValueError("Stock Android boot v2 header parameters mismatch")

    stager_report = verify_firmware_stager_end_to_end(repo_root)
    dts_report = verify_round10_dts_patch_and_compile(repo_root, contract)
    return {"stager": stager_report, "dts": dts_report}


def verify_git_add_only_provenance(repo_root: pathlib.Path = REPO_ROOT) -> None:
    for label, commit in ADD_ONLY_ANCHORS:
        chk = subprocess.run(
            ["git", "cat-file", "-e", f"{commit}^{{commit}}"],
            cwd=repo_root,
            capture_output=True,
        )
        if chk.returncode != 0:
            raise RuntimeError(f"Anchor commit {label} ({commit}) missing from git history")
        diff_out = subprocess.check_output(
            ["git", "diff", "--name-status", commit, "HEAD"],
            cwd=repo_root,
            text=True,
        ).splitlines()
        for line in diff_out:
            status, _, path = line.partition("\t")
            if status == "M" and path == "mainline-port/tb371fc-arch.config":
                # Round 17 may only append its six PM options to the PR #76
                # base; every other board-config edit remains prohibited.
                board_provenance.verify_round17_board_config_delta(repo_root)
                continue
            if status != "A":
                raise ValueError(
                    f"Strict add-only provenance violated vs {label} ({commit}): {status} {path}"
                )
