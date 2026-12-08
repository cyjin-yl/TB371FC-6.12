#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Reproducible Linux 6.12 `/lib/firmware` staging pipeline for Lenovo TB371FC.

Transforms a local read-only dump of stock Android `/vendor/firmware_mnt/image`,
`/vendor/firmware`, and `/vendor/bt_firmware/image` into the exact directory layout
expected by mainline Linux 6.12 SM8250 / TB371FC drivers:

  - Pure-Python ELF32/ELF64 `pil-squasher` combining split `.mdt` + `.bXX` files
    into single `.mbn` images (`adsp`, `cdsp`, `slpi`, `venus`, plus optional
    `a650_zap` / `ipa_fws` when squashed from MDT).
  - Exact renames & directory placement for Adreno A650 (`a650_zap.mbn`,
    `a650_sqe.fw`, `a650_gmu.bin`), IPA v4.5 (`ipa_fws.mbn`), QCA6390 Hastings
    Wi-Fi (`ath11k/QCA6390/hw2.0/{amss.bin,m3.bin}` + raw `bdwlan.*` staging),
    QCA6390 Hastings Bluetooth (`qca/{htbtfw20.tlv,htnv20.bin}`), Novatek NT36532
    SPI14 touch+pen (`lenovo/tb371fc/novatek_ts_{tm_fw,fw_boe}_6.bin`), quad
    TFA9894 smart amps (`tfa98xx_{QS,YC}.cnt` + active `tfa98xx.cnt` alias), and
    `pd-mapper` JSON maps (`adspr.jsn`, `adspua.jsn`, `cdspr.jsn`, `slpir.jsn`,
    `slpius.jsn`).
  - Privacy guard: explicitly refuses to stage per-unit MAC, calibration, or
    persist files (`wlan_mac.bin`, `bt_nv.bin`, `persist/*`).
  - Emits a deterministic SHA-256 JSON manifest and supports `--dry-run` and
    `--verify-only`.

No proprietary firmware binaries are shipped in this repository; users must supply
local read-only dumps extracted from their own device.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import shutil
import struct
import sys
from typing import Any

ELF_MAGIC = b"\x7fELF"
ELFCLASS32 = 1
ELFCLASS64 = 2
ELFDATA2LSB = 1

FORBIDDEN_UNIT_FILENAMES = frozenset(
    {
        "wlan_mac.bin",
        "bt_nv.bin",
        "bdaddr",
        "macaddr",
        "persist.bin",
    }
)


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: pathlib.Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def parse_elf_phdrs(mdt: bytes) -> tuple[int, int, int, int, list[dict[str, int]]]:
    """Parse ELF32 or ELF64 little-endian program headers from a Qualcomm .mdt file."""
    if len(mdt) < 52 or mdt[:4] != ELF_MAGIC:
        raise ValueError("Invalid ELF magic in MDT header")
    ei_class = mdt[4]
    ei_data = mdt[5]
    if ei_data != ELFDATA2LSB:
        raise ValueError(f"Unsupported ELF endianness EI_DATA={ei_data} (expected little-endian)")

    phdrs: list[dict[str, int]] = []
    if ei_class == ELFCLASS32:
        e_phoff = struct.unpack_from("<I", mdt, 28)[0]
        e_phentsize, e_phnum = struct.unpack_from("<HH", mdt, 42)
        if e_phentsize < 32 or e_phoff + e_phentsize * e_phnum > len(mdt):
            raise ValueError(
                f"ELF32 program header table out of bounds: off={e_phoff} entsz={e_phentsize} num={e_phnum} len={len(mdt)}"
            )
        for idx in range(e_phnum):
            p_type, p_offset, p_vaddr, p_paddr, p_filesz, p_memsz, p_flags, p_align = struct.unpack_from(
                "<8I", mdt, e_phoff + idx * e_phentsize
            )
            phdrs.append(
                {
                    "index": idx,
                    "p_type": p_type,
                    "p_offset": p_offset,
                    "p_vaddr": p_vaddr,
                    "p_paddr": p_paddr,
                    "p_filesz": p_filesz,
                    "p_memsz": p_memsz,
                    "p_flags": p_flags,
                    "p_align": p_align,
                }
            )
    elif ei_class == ELFCLASS64:
        if len(mdt) < 64:
            raise ValueError("Truncated ELF64 header")
        e_phoff = struct.unpack_from("<Q", mdt, 32)[0]
        e_phentsize, e_phnum = struct.unpack_from("<HH", mdt, 54)
        if e_phentsize < 56 or e_phoff + e_phentsize * e_phnum > len(mdt):
            raise ValueError(
                f"ELF64 program header table out of bounds: off={e_phoff} entsz={e_phentsize} num={e_phnum} len={len(mdt)}"
            )
        for idx in range(e_phnum):
            p_type, p_flags, p_offset, p_vaddr, p_paddr, p_filesz, p_memsz, p_align = struct.unpack_from(
                "<II6Q", mdt, e_phoff + idx * e_phentsize
            )
            phdrs.append(
                {
                    "index": idx,
                    "p_type": p_type,
                    "p_offset": p_offset,
                    "p_vaddr": p_vaddr,
                    "p_paddr": p_paddr,
                    "p_filesz": p_filesz,
                    "p_memsz": p_memsz,
                    "p_flags": p_flags,
                    "p_align": p_align,
                }
            )
    else:
        raise ValueError(f"Unsupported ELF class EI_CLASS={ei_class}")

    return ei_class, e_phoff, e_phentsize, e_phnum, phdrs


def squash_mdt_bytes(prefix: str, mdt: bytes, segments: dict[int, bytes]) -> tuple[bytes, dict[str, Any]]:
    """Combine Qualcomm split MDT + .bXX segment payloads into a single ELF/MBN image.

    Zero-fills inter-segment alignment gaps (matching Qualcomm's own `.elf` output
    byte-for-byte, verified against TB371FC `a650_zap.elf` and `ipa_fws.elf`).
    """
    ei_class, e_phoff, e_phentsize, e_phnum, phdrs = parse_elf_phdrs(mdt)
    hdr_end = e_phoff + e_phentsize * e_phnum
    total_size = hdr_end
    nonzero_indices: list[int] = []
    zero_indices: list[int] = []

    for ph in phdrs:
        idx = ph["index"]
        filesz = ph["p_filesz"]
        if filesz == 0:
            zero_indices.append(idx)
            continue
        nonzero_indices.append(idx)
        seg = segments.get(idx)
        if seg is None:
            raise FileNotFoundError(f"Missing required segment {prefix}.b{idx:02d} (p_filesz={filesz})")
        if len(seg) != filesz:
            raise ValueError(
                f"Segment size mismatch for {prefix}.b{idx:02d}: got {len(seg)} bytes, phdr p_filesz={filesz}"
            )
        end = ph["p_offset"] + filesz
        if end > total_size:
            total_size = end

    out = bytearray(total_size)
    out[:hdr_end] = mdt[:hdr_end]
    for ph in phdrs:
        idx = ph["index"]
        filesz = ph["p_filesz"]
        if filesz == 0:
            continue
        off = ph["p_offset"]
        out[off : off + filesz] = segments[idx]

    meta = {
        "prefix": prefix,
        "elf_bits": 32 if ei_class == ELFCLASS32 else 64,
        "phdr_count": e_phnum,
        "nonzero_segments": len(nonzero_indices),
        "zero_filesz_segments": [f"{prefix}.b{i:02d}" for i in zero_indices],
        "output_bytes": len(out),
    }
    return bytes(out), meta


def squash_mdt_file(mdt_path: pathlib.Path, out_path: pathlib.Path | None = None) -> tuple[bytes, dict[str, Any]]:
    """Squash `<dir>/<prefix>.mdt` + `<dir>/<prefix>.bXX` into `<out_path>` (or memory)."""
    if not mdt_path.is_file() or mdt_path.suffix != ".mdt":
        raise ValueError(f"Expected existing .mdt file, got {mdt_path}")
    prefix = mdt_path.stem
    parent = mdt_path.parent
    mdt = mdt_path.read_bytes()
    _, _, _, _, phdrs = parse_elf_phdrs(mdt)
    segments: dict[int, bytes] = {}
    for ph in phdrs:
        if ph["p_filesz"] == 0:
            continue
        seg_path = parent / f"{prefix}.b{ph['index']:02d}"
        if not seg_path.is_file():
            raise FileNotFoundError(f"Missing segment file: {seg_path}")
        segments[ph["index"]] = seg_path.read_bytes()

    data, meta = squash_mdt_bytes(prefix, mdt, segments)
    if out_path is not None:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_bytes(data)
    return data, meta


def _assert_not_forbidden(path: pathlib.Path) -> None:
    name = path.name.lower()
    if name in FORBIDDEN_UNIT_FILENAMES or "persist" in path.parts:
        raise ValueError(f"Refusing to stage per-unit/PII file: {path}")


def build_staging_plan(
    firmware_mnt: pathlib.Path,
    vendor_firmware: pathlib.Path,
    bt_firmware: pathlib.Path,
    speaker_variant: str = "QS",
    panel_variant: str = "tianma",
    include_camera_icp: bool = False,
) -> list[dict[str, Any]]:
    """Build the ordered deterministic staging plan for Lenovo TB371FC Linux 6.12."""
    if speaker_variant not in ("QS", "YC"):
        raise ValueError(f"Unsupported speaker variant: {speaker_variant}")
    if panel_variant not in ("tianma", "boe"):
        raise ValueError(f"Unsupported panel variant: {panel_variant}")

    plan: list[dict[str, Any]] = [
        # Split MDT -> squashed MBN remoteproc firmware
        {
            "subsystem": "adsp",
            "op": "pil_squash",
            "src": firmware_mnt / "adsp.mdt",
            "dst_rel": "qcom/sm8250/lenovo/tb371fc/adsp.mbn",
            "required": True,
        },
        {
            "subsystem": "cdsp",
            "op": "pil_squash",
            "src": firmware_mnt / "cdsp.mdt",
            "dst_rel": "qcom/sm8250/lenovo/tb371fc/cdsp.mbn",
            "required": True,
        },
        {
            "subsystem": "slpi",
            "op": "pil_squash",
            "src": firmware_mnt / "slpi.mdt",
            "dst_rel": "qcom/sm8250/lenovo/tb371fc/slpi.mbn",
            "required": True,
        },
        {
            "subsystem": "venus",
            "op": "pil_squash",
            "src": firmware_mnt / "venus.mdt",
            "dst_rel": "qcom/venus-5.4/venus.mbn",
            "required": True,
        },
        # pd-mapper protection domain JSON maps
        *[
            {
                "subsystem": "pd-mapper",
                "op": "copy",
                "src": firmware_mnt / jsn,
                "dst_rel": f"qcom/sm8250/lenovo/tb371fc/{jsn}",
                "required": True,
            }
            for jsn in ("adspr.jsn", "adspua.jsn", "cdspr.jsn", "slpir.jsn", "slpius.jsn")
        ],
        # Adreno A650 GPU + GMU + Zap shader (prefer squashing MDT if present, else direct ELF)
        {
            "subsystem": "a650_zap",
            "op": "pil_squash" if (vendor_firmware / "a650_zap.mdt").is_file() else "copy",
            "src": vendor_firmware / ("a650_zap.mdt" if (vendor_firmware / "a650_zap.mdt").is_file() else "a650_zap.elf"),
            "dst_rel": "qcom/sm8250/lenovo/tb371fc/a650_zap.mbn",
            "required": True,
        },
        {
            "subsystem": "a650_sqe",
            "op": "copy",
            "src": vendor_firmware / "a650_sqe.fw",
            "dst_rel": "qcom/a650_sqe.fw",
            "required": True,
        },
        {
            "subsystem": "a650_gmu",
            "op": "copy",
            "src": vendor_firmware / "a650_gmu.bin",
            "dst_rel": "qcom/a650_gmu.bin",
            "required": True,
        },
        # IPA v4.5
        {
            "subsystem": "ipa_fws",
            "op": "pil_squash" if (vendor_firmware / "ipa_fws.mdt").is_file() else "copy",
            "src": vendor_firmware / ("ipa_fws.mdt" if (vendor_firmware / "ipa_fws.mdt").is_file() else "ipa_fws.elf"),
            "dst_rel": "qcom/sm8250/ipa_fws.mbn",
            "required": True,
        },
        # QCA6390 Hastings Wi-Fi (ath11k_pci, PCI 17cb:1101)
        {
            "subsystem": "qca6390_wifi",
            "op": "copy",
            "src": firmware_mnt / "qca6390/amss20.bin",
            "dst_rel": "ath11k/QCA6390/hw2.0/amss.bin",
            "required": True,
        },
        {
            "subsystem": "qca6390_wifi",
            "op": "copy",
            "src": firmware_mnt / "qca6390/m3.bin",
            "dst_rel": "ath11k/QCA6390/hw2.0/m3.bin",
            "required": True,
        },
        # QCA6390 Hastings Bluetooth (hci_qca, &uart6)
        {
            "subsystem": "qca6390_bt",
            "op": "copy",
            "src": bt_firmware / "htbtfw20.tlv",
            "dst_rel": "qca/htbtfw20.tlv",
            "required": True,
        },
        {
            "subsystem": "qca6390_bt",
            "op": "copy",
            "src": bt_firmware / "htnv20.bin",
            "dst_rel": "qca/htnv20.bin",
            "required": True,
        },
        # Novatek NT36532 SPI14 touch + AP500U pen
        {
            "subsystem": "nt36532_touch",
            "op": "copy",
            "src": vendor_firmware / "novatek_ts_tm_fw_6.bin",
            "dst_rel": "lenovo/tb371fc/novatek_ts_tm_fw_6.bin",
            "required": panel_variant == "tianma",
        },
        {
            "subsystem": "nt36532_touch",
            "op": "copy",
            "src": vendor_firmware / "novatek_ts_fw_boe_6.bin",
            "dst_rel": "lenovo/tb371fc/novatek_ts_fw_boe_6.bin",
            "required": panel_variant == "boe",
        },
        # Quad TFA9894 smart amps: preserve both QS/YC and stage active tfa98xx.cnt
        {
            "subsystem": "tfa9894_audio",
            "op": "copy",
            "src": vendor_firmware / "tfa98xx_QS.cnt",
            "dst_rel": "tfa98xx_QS.cnt",
            "required": speaker_variant == "QS",
        },
        {
            "subsystem": "tfa9894_audio",
            "op": "copy",
            "src": vendor_firmware / "tfa98xx_YC.cnt",
            "dst_rel": "tfa98xx_YC.cnt",
            "required": speaker_variant == "YC",
        },
        {
            "subsystem": "tfa9894_audio",
            "op": "copy",
            "src": vendor_firmware / f"tfa98xx_{speaker_variant}.cnt",
            "dst_rel": "tfa98xx.cnt",
            "required": True,
        },
    ]

    if include_camera_icp:
        plan.append(
            {
                "subsystem": "camera_icp",
                "op": "copy",
                "src": vendor_firmware / "CAMERA_ICP.elf",
                "dst_rel": "qcom/sm8250/CAMERA_ICP.elf",
                "required": False,
            }
        )

    # Also include raw QCA6390 bdwlan.* inputs for external ath11k-bdencoder board-2.bin packing
    qca_dir = firmware_mnt / "qca6390"
    if qca_dir.is_dir():
        for bdw in sorted(qca_dir.glob("bdwlan.*")):
            if bdw.is_file():
                plan.append(
                    {
                        "subsystem": "qca6390_bdwlan_raw",
                        "op": "copy",
                        "src": bdw,
                        "dst_rel": f"ath11k/QCA6390/hw2.0/bdwlan-raw/{bdw.name}",
                        "required": False,
                    }
                )

    return plan


def execute_staging(
    firmware_mnt: pathlib.Path,
    vendor_firmware: pathlib.Path,
    bt_firmware: pathlib.Path,
    output_dir: pathlib.Path,
    speaker_variant: str = "QS",
    panel_variant: str = "tianma",
    include_camera_icp: bool = False,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Execute (or dry-run) the TB371FC Linux 6.12 firmware staging plan."""
    plan = build_staging_plan(
        firmware_mnt=firmware_mnt,
        vendor_firmware=vendor_firmware,
        bt_firmware=bt_firmware,
        speaker_variant=speaker_variant,
        panel_variant=panel_variant,
        include_camera_icp=include_camera_icp,
    )
    entries: list[dict[str, Any]] = []
    skipped_optional: list[str] = []

    for item in plan:
        src: pathlib.Path = item["src"]
        _assert_not_forbidden(src)
        if not src.is_file():
            if item["required"]:
                raise FileNotFoundError(f"Missing required stock firmware source: {src}")
            skipped_optional.append(item["dst_rel"])
            continue

        dst = output_dir / item["dst_rel"]
        row: dict[str, Any] = {
            "subsystem": item["subsystem"],
            "op": item["op"],
            "src_name": src.name,
            "dst_rel": item["dst_rel"],
        }

        if item["op"] == "pil_squash":
            data, meta = squash_mdt_file(src, None if dry_run else dst)
            row["bytes"] = len(data)
            row["sha256"] = sha256_bytes(data)
            row["pil_meta"] = meta
        elif item["op"] == "copy":
            if not dry_run:
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(src, dst)
            row["bytes"] = src.stat().st_size
            row["sha256"] = sha256_file(src)
        else:
            raise ValueError(f"Unknown op: {item['op']}")

        entries.append(row)

    return {
        "schema": "tb371fc-linux-6.12-staged-firmware-manifest-v1",
        "dry_run": dry_run,
        "speaker_variant": speaker_variant,
        "panel_variant": panel_variant,
        "board_2_bin_note": (
            "Pack ath11k/QCA6390/hw2.0/bdwlan-raw/bdwlan.* into "
            "ath11k/QCA6390/hw2.0/board-2.bin using qca-swiss-army-knife ath11k-bdencoder "
            "or install upstream linux-firmware QCA6390/hw2.0/board-2.bin."
        ),
        "staged_count": len(entries),
        "skipped_optional": skipped_optional,
        "entries": entries,
    }


def verify_staged_directory(output_dir: pathlib.Path, manifest_path: pathlib.Path) -> int:
    """Verify every staged file in `output_dir` against `manifest_path` SHA-256 & byte size."""
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if manifest.get("schema") != "tb371fc-linux-6.12-staged-firmware-manifest-v1":
        raise ValueError(f"Unexpected manifest schema: {manifest.get('schema')!r}")
    verified = 0
    for row in manifest["entries"]:
        p = output_dir / row["dst_rel"]
        _assert_not_forbidden(p)
        if not p.is_file():
            raise FileNotFoundError(f"Missing staged firmware file: {p}")
        if p.stat().st_size != row["bytes"]:
            raise ValueError(f"Size mismatch for {row['dst_rel']}: {p.stat().st_size} != {row['bytes']}")
        actual = sha256_file(p)
        if actual != row["sha256"]:
            raise ValueError(f"SHA-256 mismatch for {row['dst_rel']}: {actual} != {row['sha256']}")
        verified += 1
    return verified


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Stage stock TB371FC firmware for Linux 6.12")
    parser.add_argument("--firmware-mnt", type=pathlib.Path, help="Local copy of /vendor/firmware_mnt/image")
    parser.add_argument("--vendor-firmware", type=pathlib.Path, help="Local copy of /vendor/firmware")
    parser.add_argument("--bt-firmware", type=pathlib.Path, help="Local copy of /vendor/bt_firmware/image")
    parser.add_argument("--output", type=pathlib.Path, required=True, help="Target /lib/firmware staging directory")
    parser.add_argument("--speaker-variant", choices=("QS", "YC"), default="QS", help="Fitted TFA9894 variant (GPIO 71: 1=QS, 0=YC)")
    parser.add_argument("--panel-variant", choices=("tianma", "boe"), default="tianma", help="Fitted NT36532 panel variant")
    parser.add_argument("--include-camera-icp", action="store_true", help="Also stage optional CAMERA_ICP.elf")
    parser.add_argument("--manifest-out", type=pathlib.Path, help="Path to write JSON staging manifest")
    parser.add_argument("--dry-run", action="store_true", help="Validate sources & pil-squash in memory without writing files")
    parser.add_argument("--verify-only", type=pathlib.Path, metavar="MANIFEST", help="Verify existing --output tree against MANIFEST")
    args = parser.parse_args(argv)

    if args.verify_only is not None:
        count = verify_staged_directory(args.output, args.verify_only)
        print(f"OK: verified {count} staged TB371FC firmware files against {args.verify_only}")
        return 0

    if not (args.firmware_mnt and args.vendor_firmware and args.bt_firmware):
        parser.error("--firmware-mnt, --vendor-firmware, and --bt-firmware are required unless --verify-only is used")

    manifest = execute_staging(
        firmware_mnt=args.firmware_mnt,
        vendor_firmware=args.vendor_firmware,
        bt_firmware=args.bt_firmware,
        output_dir=args.output,
        speaker_variant=args.speaker_variant,
        panel_variant=args.panel_variant,
        include_camera_icp=args.include_camera_icp,
        dry_run=args.dry_run,
    )
    rendered = json.dumps(manifest, indent=2) + "\n"
    if args.manifest_out is not None:
        args.manifest_out.parent.mkdir(parents=True, exist_ok=True)
        args.manifest_out.write_text(rendered, encoding="utf-8")
    else:
        sys.stdout.write(rendered)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
