#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Prepare a pinned HWEN source delta in a new directory; never edit the input.

The output contains two replacement source files and one new DT entry point.
It is not a complete kernel, a module build, an initramfs, or a media receipt.
"""
from __future__ import annotations
import argparse
import datetime
import hashlib
import json
from pathlib import Path
import stat
import subprocess

REPO = Path(__file__).resolve().parents[3]
BACKPORT = "mainline-port/backports/linux-6.12/"
PATCH = BACKPORT + "0024-backlight-tb371fc-own-shared-hwen.patch"
DTS_NAME = "sm8250-lenovo-tb371fc-display-hwen-test-6.12.dts"
DTS = BACKPORT + DTS_NAME
PATCH_SHA = "139207c80713231965c90ac7238aa38f3b670e60d05e94641c297056ee87b13f"
DTS_SHA = "a713934b7ba75861b7bac6a262a5d1d623eb10bae6e16627d10b52e7ed4ea8a2"
BASE_INPUTS = {'drivers/video/backlight/tb371fc-ktz8866.c': {'bytes': 5311, 'sha256': '5e52309b0c1d6b836273efd1161bf862683dbf6b8b58b3095d04a360f9faab59'}, 'drivers/video/backlight/Kconfig': {'bytes': 14531, 'sha256': '3923e7bb7be44bef64c1eb5241101cf4d7b1dd95710e5c5ee6ea7e59a72df5d6'}, 'arch/arm64/boot/dts/qcom/sm8250-lenovo-tb371fc.dts': {'bytes': 22573, 'sha256': '288e8278b90770b16461073d32706c741abed79d6a45e4c33a3c1191c9b1e178'}, 'arch/arm64/boot/dts/qcom/sm8250-lenovo-tb371fc-display-test.dts': {'bytes': 2426, 'sha256': 'cbb4a34fb144d01f2df5804049b6de1fc58cd3fdb0417cec04ee44b01a5b0cef'}, 'arch/arm64/boot/dts/qcom/sm8250-lenovo-tb371fc-display-test-6.12.dts': {'bytes': 1587, 'sha256': '8cac3ffe34d6eaf3ee43ea1c63b4395fd6a38325ccb5f289283da3e234bfe1f7'}, 'arch/arm64/boot/dts/qcom/sm8250-lenovo-tb371fc-display-input-test-6.12.dts': {'bytes': 1177, 'sha256': '9c90d87b527dd52b7195190328effaea321dd5ec717f983dcf2dd9c58876f758'}}
OUTPUTS = {'drivers/video/backlight/Kconfig': {'bytes': 14544, 'sha256': 'c293ee45e23f5d117f457d06d2b99a60772202fbc1d71c98105ec150ecec7f4c'}, 'drivers/video/backlight/tb371fc-ktz8866.c': {'bytes': 6172, 'sha256': 'eb387c8b967669f086dbbb6efb2b1395d3d71d4e9a10629dcb4854def70bab99'}}

def identity(path):
    before = path.lstat()
    if not stat.S_ISREG(before.st_mode) or path.resolve(strict=True) != path:
        raise ValueError("canonical ordinary input required: " + str(path))
    data = path.read_bytes()
    after = path.lstat()
    fields = ("st_dev", "st_ino", "st_mode", "st_size", "st_mtime_ns", "st_ctime_ns")
    if any(getattr(before, k) != getattr(after, k) for k in fields):
        raise ValueError("input changed while reading: " + str(path))
    return {"bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}, data

def prepare(repo, source, output):
    repo, source = repo.absolute(), source.absolute()
    output = output.absolute()
    if source.resolve(strict=True) != source or not source.is_dir():
        raise ValueError("canonical source directory required")
    if (output.exists() or output.is_symlink() or
            output.is_relative_to(source) or source.is_relative_to(output)):
        raise ValueError("output must be new and separate from the input")
    if output.parent.resolve(strict=True) != output.parent:
        raise ValueError("canonical existing output parent required")
    inputs, payloads = {}, {}
    for rel, expected in BASE_INPUTS.items():
        actual, data = identity(source / rel)
        if actual != expected:
            raise ValueError("unsupported source identity: " + rel)
        inputs[rel] = actual
        payloads[rel] = data
    for rel, expected in ((PATCH, PATCH_SHA), (DTS, DTS_SHA)):
        actual, data = identity(repo / rel)
        if actual["sha256"] != expected:
            raise ValueError("reviewed delta identity differs: " + rel)
        payloads[rel] = data
    output.mkdir()
    staged = output / "source-delta"
    staged.mkdir()
    for rel in OUTPUTS:
        target = staged / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(payloads[rel])
    patch_copy = output / "reviewed.patch"
    patch_copy.write_bytes(payloads[PATCH])
    with (output / "patch.log").open("x") as log:
        subprocess.run(["patch", "--batch", "--fuzz=0", "--no-backup-if-mismatch",
                        "-p1", "-i", str(patch_copy)],
                       cwd=staged, stdout=log, stderr=subprocess.STDOUT,
                       check=True, timeout=30)
    for rel, expected in OUTPUTS.items():
        if identity(staged / rel)[0] != expected:
            raise ValueError("patched source identity differs: " + rel)
    dt = staged / "arch/arm64/boot/dts/qcom" / DTS_NAME
    dt.parent.mkdir(parents=True, exist_ok=True)
    dt.write_bytes(payloads[DTS])
    after = {rel: identity(source / rel)[0] for rel in BASE_INPUTS}
    if after != inputs:
        raise ValueError("input source changed")
    record = {
        "schema": "tb371fc-backlight-hwen-source-delta-v1",
        "finished_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "source": str(source), "source_delta": str(staged),
        "input_files": inputs, "input_files_unchanged": True,
        "patch": {"path": PATCH, "sha256": PATCH_SHA},
        "dt_entrypoint": {"path": str(dt.relative_to(staged)), **identity(dt)[0]},
        "replacement_files": OUTPUTS,
        "full_kernel_tree_identity_claimed": False,
        "kernel_or_modules_built": False, "media_constructed": False,
        "guest_started": False, "physical_hardware_tested": False,
    }
    (output / "prepare-result.json").write_text(json.dumps(record, indent=2) + "\n")
    return record

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--repo", type=Path, default=REPO)
    p.add_argument("--kernel-source", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    a = p.parse_args()
    print(json.dumps(prepare(a.repo, a.kernel_source, a.output), indent=2))

if __name__ == "__main__":
    main()
