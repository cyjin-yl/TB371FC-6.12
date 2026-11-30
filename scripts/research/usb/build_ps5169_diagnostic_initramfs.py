#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Build a fresh diagnostic cpio from the R7 Image's exact signed modules."""
from pathlib import Path
import argparse
import gzip
import hashlib
import json
import stat
import subprocess

def identity(path):
    with path.open("rb") as f:
        digest = hashlib.file_digest(f, "sha256").hexdigest()
    return {"bytes": path.stat().st_size, "sha256": digest}

def record(name, mode, data, inode):
    encoded = name.encode() + b"\0"
    fields = (inode, mode, 0, 0, 1, 0, len(data), 0, 0, 0, 0, len(encoded), 0)
    header = b"070701" + b"".join(f"{value:08x}".encode() for value in fields)
    payload = header + encoded
    payload += b"\0" * (-len(payload) % 4)
    payload += data
    payload += b"\0" * (-len(data) % 4)
    return payload

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--kernel-work", type=Path, required=True)
    parser.add_argument("--ps-module", type=Path, required=True)
    parser.add_argument("--ps-signatures", type=Path, required=True)
    parser.add_argument("--ps-abi", type=Path, required=True)
    parser.add_argument("--dtb", type=Path, required=True)
    parser.add_argument("--init-source", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    build = json.loads((args.kernel_work / "build-result.json").read_text())
    assert build["passed"] and build["module_count"] == 84
    assert build["kernel_release"] == "6.12.114-tb371fc-research7-rpmh-clock"
    assert build["construction_profile"] == "r7-native-display-v1"
    signature = json.loads(args.ps_signatures.read_text())
    abi = json.loads(args.ps_abi.read_text())
    assert signature["passed"] and abi["passed"]
    assert len(signature["modules"]) == len(abi["modules"]) == 1
    module_id = identity(args.ps_module)
    assert all(signature["modules"][0][key] == value for key, value in module_id.items())
    assert all(abi["modules"][0][key] == value for key, value in module_id.items())
    assert signature["public_certificate"]["sha256"] == build["artifacts"]["signing-cert.der"]["sha256"]
    command = ["aarch64-linux-gnu-gcc", "-static", "-O2", "-Wall", "-Wextra",
               "-Werror", "-Wl,--build-id=none", "-o", str(args.out / "init"), str(args.init_source)]
    result = subprocess.run(command, capture_output=True, text=True, timeout=120)
    (args.out / "compile.log").write_text(result.stdout + result.stderr)
    result.check_returncode()
    payloads = {"init": (0o755, (args.out / "init").read_bytes())}
    assert payloads["init"][1][:6] == bytes.fromhex("7f454c460201")
    assert payloads["init"][1][18:20] == bytes.fromhex("b700")
    source_modules = {}
    for name, expected in build["modules"].items():
        path = args.kernel_work / name
        assert identity(path) == expected, str(path)
        assert name.startswith("modules/")
        member = name[len("modules/"):]
        payloads[member] = (0o600, path.read_bytes())
        source_modules[member] = expected
    member = "lib/modules/" + build["kernel_release"] + "/extra/ps5169.ko"
    payloads[member] = (0o600, args.ps_module.read_bytes())
    source_modules[member] = module_id
    assert len(source_modules) == 85
    directories = {".", "dev", "proc", "sys"}
    for name in payloads:
        directories.update(str(p) for p in Path(name).parents if str(p) != ".")
    blob = bytearray()
    inode = 1
    for name in sorted(directories, key=lambda name: (name.count("/"), name)):
        blob += record(name, stat.S_IFDIR | 0o755, b"", inode)
        inode += 1
    for name, (mode, raw) in sorted(payloads.items()):
        blob += record(name, stat.S_IFREG | mode, raw, inode)
        inode += 1
    blob += record("TRAILER!!!", 0, b"", inode)
    image = args.out / "ps5169-r7-diagnostic.cpio.gz"
    image.write_bytes(gzip.compress(blob, compresslevel=6, mtime=0))
    image_id = identity(args.kernel_work / "artifacts/Image")
    assert image_id == build["artifacts"]["Image"]
    receipt = {
        "passed": True, "scope": "fresh diagnostic initramfs; no Fedora root filesystem",
        "Image": {"path": str(args.kernel_work / "artifacts/Image"), **image_id},
        "dtb": {"path": str(args.dtb), **identity(args.dtb)},
        "initramfs": {"path": str(image), **identity(image)},
        "init_source": {"path": str(args.init_source), **identity(args.init_source)},
        "init": identity(args.out / "init"), "compile_command": command,
        "kernel_release": build["kernel_release"], "module_count": 85,
        "modules": source_modules, "source_build": identity(args.kernel_work / "build-result.json"),
        "signature_certificate": signature["public_certificate"],
        "old_initramfs_read": False, "host_filesystems_mounted": False,
        "guest_executed": False, "physical_device_used": False,
        "required_commandline": ["rdinit=/init", "module.sig_enforce=1"],
        "archive_entries": len(directories) + len(payloads),
    }
    (args.out / "media.json").write_text(json.dumps(receipt, indent=2) + "\n")
    print(json.dumps({key: receipt[key] for key in
                      ("passed", "scope", "Image", "dtb", "initramfs", "module_count")}), flush=True)

if __name__ == "__main__":
    main()
