#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Add the GPUCC RPMh CX parent to an explicit QEMU model DT, never a hardware default."""
import argparse
import json
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile

from derive_second_stage_dtb import require, sha
from native_dt import _parse_tree

GPUCC = "/soc@0/clock-controller@3d90000"
RPMHPD = "/soc@0/rsc@18200000/power-controller"
ONE_CELL = struct.pack(">I", 1)


def derive(board, output_dir):
    before, header = _parse_tree(board)
    require(before["/"].get("compatible") == b"lenovo,tb371fc\0qcom,sm8250\0",
            "expected TB371FC SM8250 model DT")
    gpucc, provider = before.get(GPUCC, {}), before.get(RPMHPD, {})
    require(gpucc.get("compatible") == b"qcom,sm8250-gpucc\0"
            and gpucc.get("reg") == struct.pack(">4I", 0, 0x3d90000, 0, 0x9000)
            and gpucc.get("#power-domain-cells") == ONE_CELL
            and gpucc.get("status", b"okay\0") in (b"okay\0", b"ok\0"),
            "unexpected GPUCC model node")
    require("power-domains" not in gpucc, "GPUCC already declares a parent")
    handle = provider.get("phandle", b"")
    require(provider.get("compatible") == b"qcom,sm8250-rpmhpd\0"
            and provider.get("#power-domain-cells") == ONE_CELL
            and provider.get("status", b"okay\0") in (b"okay\0", b"ok\0")
            and len(handle) == 4 and 0 < int.from_bytes(handle, "big") < 0xffffffff
            and provider.get("linux,phandle", handle) == handle,
            "unexpected RPMh CX provider")
    require([path for path, props in before.items()
             if props.get("phandle") == handle or props.get("linux,phandle") == handle]
            == [RPMHPD], "ambiguous RPMh CX provider phandle")
    # SM8250_CX=0. rpmhpd_power_on selects its own minimum nonzero AUX corner;
    # no required-opps, fixed voltage, or model parent-on override is added.
    value = handle + struct.pack(">I", 0)
    tool = shutil.which("fdtput")
    require(tool is not None, "fdtput (libfdt) is required")
    with tempfile.TemporaryDirectory() as tmp:
        candidate = Path(tmp) / "board.dtb"
        candidate.write_bytes(board)
        subprocess.run([tool, "-t", "x", str(candidate), GPUCC, "power-domains",
                        f"{int.from_bytes(handle, 'big'):x}", "0"],
                       check=True, timeout=30, capture_output=True)
        result = candidate.read_bytes()
    after, final_header = _parse_tree(result)
    require(before.keys() == after.keys(), "model DT node inventory changed")
    changes = {(path, name) for path in before
               for name in before[path].keys() | after[path].keys()
               if before[path].get(name) != after[path].get(name)}
    require(changes == {(GPUCC, "power-domains")} and after[GPUCC]["power-domains"] == value,
            "unexpected model DT property changes")
    require(all(header[key] == final_header[key] for key in
                ("version", "last_compatible_version", "boot_cpuid_phys", "memreserve")),
            "model DT header or reservations changed")
    report = {
        "schema": "tb371fc-model-gpucc-rpmh-parent-dtb-v1",
        "scope": "QEMU model only; not a qualified input contract",
        "source": {"bytes": len(board), "sha256": sha(board)},
        "candidate": {"bytes": len(result), "sha256": sha(result)},
        "semantic_property_changes": [{"path": GPUCC, "property": "power-domains",
                                      "before_hex": None, "after_hex": value.hex()}],
        "physical_boot_verified": False, "qemu_started": False,
    }
    output_dir.mkdir(mode=0o700)
    (output_dir / "board.dtb").write_bytes(result)
    (output_dir / "receipt.json").write_text(json.dumps(report, indent=2) + "\n")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model-dtb", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    try:
        require(args.model_dtb.is_file() and not args.model_dtb.is_symlink(),
                "expected regular model DT input")
        with args.model_dtb.open("rb") as stream:
            board = stream.read(2 * 1024 * 1024 + 1)
        require(len(board) <= 2 * 1024 * 1024, "model DT exceeds input limit")
        report = derive(board, args.output_dir)
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        parser.exit(1, f"model DT rejected: {error}\n")
    print(json.dumps(report["candidate"]))


if __name__ == "__main__":
    main()
