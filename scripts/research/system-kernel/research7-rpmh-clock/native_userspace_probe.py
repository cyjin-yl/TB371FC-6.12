#!/usr/bin/python3
# SPDX-License-Identifier: GPL-2.0-only
"""Read-only, explicit native QEMU userspace verification; never relabels or powers off."""
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import subprocess
import time
import traceback

TOKEN = "tb371fc.native-verify=1"
RELEASE = "6.12.114-tb371fc-research7-rpmh-clock"
UNITS = ("multi-user.target", "graphical.target", "systemd-udevd.service",
         "dbus-broker.service", "NetworkManager.service",
         "systemd-logind.service", "serial-getty@ttyMSM0.service")

def require(ok, text):
    if not ok:
        raise RuntimeError(text)

def command(*args):
    return subprocess.run(args, text=True, capture_output=True,
                          check=True, timeout=15).stdout.strip()

def emit(kind, value):
    print(kind + " " + json.dumps(value, sort_keys=True), flush=True)

def units():
    raw = command("/usr/bin/systemctl", "show", "--no-pager",
                  "--property=Id,ActiveState,SubState,MainPID,Result", *UNITS)
    result = {}
    for block in raw.split("\n\n"):
        values = dict(line.split("=", 1) for line in block.splitlines() if "=" in line)
        if "Id" in values:
            result[values["Id"]] = values
    require(set(result) == set(UNITS), "unexpected systemd unit response")
    return result


def online_cpus(text):
    require(re.fullmatch(r"[0-9]+(?:-[0-9]+)?(?:,[0-9]+(?:-[0-9]+)?)*", text) is not None,
            "invalid online CPU list")
    cpus = []
    for part in text.split(","):
        limits = [int(value) for value in part.split("-")]
        first, last = limits[0], limits[-1]
        require(0 <= first <= last <= 7, "online CPU outside the eight-core board")
        cpus.extend(range(first, last + 1))
    require(cpus == list(range(8)), "not all eight CPUs are online")
    return cpus

def snapshot():
    cpus = online_cpus(Path("/sys/devices/system/cpu/online").read_text().strip())
    mounts = [line.split() for line in Path("/proc/self/mountinfo").read_text().splitlines()]
    root = next(row for row in mounts if row[4] == "/")
    dash = root.index("-")
    require(root[dash+1] == "ext4" and root[dash+2] == "/dev/sda",
            "root is not the native UFS ext4 disk")
    require("rw" in root[5].split(","), "root is not mounted read/write")
    transport = str(Path("/sys/dev/block/" + root[2]).resolve(strict=True))
    require("/1d84000.ufshc/" in transport and transport.endswith("/block/sda"),
            "root block device is not on the native UFS host")
    require(command("/usr/sbin/blkid", "-s", "LABEL", "-o", "value", "/dev/sda")
            == "tb371fc-r7-f45", "unexpected root label")
    exe = os.readlink("/proc/1/exe")
    require(exe == "/usr/lib/systemd/systemd", "unexpected PID1 executable")
    with Path(exe).open("rb") as stream:
        elf = stream.read(20)
    require(elf[:6] == b"\x7fELF\x02\x01" and int.from_bytes(elf[18:20], "little") == 183,
            "PID1 is not an AArch64 ELF")
    context = Path("/proc/1/attr/current").read_text().strip("\0\n")
    require(context.split(":")[2:3] == ["init_t"], "PID1 is not in init_t")
    enforce = Path("/sys/fs/selinux/enforce").read_text().strip()
    signature = Path("/sys/module/module/parameters/sig_enforce").read_text().strip()
    require(enforce == "1" and signature in ("Y", "1"), "runtime enforcement changed")
    observed = units()
    for name, value in observed.items():
        require(value["ActiveState"] == "active", "inactive required unit: " + name)
        if name.endswith(".service"):
            require(value["SubState"] == "running" and int(value["MainPID"]) > 1,
                    "required service is not running: " + name)
    failed = command("/usr/bin/systemctl", "--failed", "--no-legend", "--plain", "--no-pager")
    require(not failed, "failed units: " + failed)
    return {"online_cpus": cpus,
            "uptime_seconds": float(Path("/proc/uptime").read_text().split()[0]),
            "boot_id": Path("/proc/sys/kernel/random/boot_id").read_text().strip(),
            "pid1_executable": exe, "pid1_context": context,
            "root_source": root[dash+2], "root_type": root[dash+1],
            "root_device": root[2], "root_options": root[5],
            "root_transport": transport, "root_label": "tb371fc-r7-f45",
            "selinux_enforcing": True, "module_signature_enforcing": True,
            "units": observed, "failed_units": []}

def main():
    words = Path("/proc/cmdline").read_text().split()
    require(words.count(TOKEN) == 1, "explicit native verification opt-in is absent")
    require(not any(x.split("=", 1)[0].replace("-", "_") in ("cpuidle.off", "clk_ignore_unused") for x in words),
            "diagnostic idle/clock bypass remains")
    compatible = Path("/proc/device-tree/compatible").read_bytes().rstrip(b"\0").split(b"\0")
    require(b"lenovo,tb371fc" in compatible and b"qcom,sm8250" in compatible,
            "unexpected native board DT")
    require(platform.machine() == "aarch64" and platform.release() == RELEASE,
            "unexpected architecture or kernel")
    emit("TB371FC_NATIVE_USERSPACE_WAITING", {"scope": "read-only native QEMU verification"})
    deadline = time.monotonic() + 240
    while time.monotonic() < deadline:
        if all(x["ActiveState"] == "active" for x in units().values()):
            break
        time.sleep(2)
    else:
        raise RuntimeError("required units did not become active")
    record = json.loads(Path("/usr/share/tb371fc/runtime.json").read_text())
    require(type(record["module_count"]) is int and record["module_count"] == 80
            and type(record["firmware_file_count"]) is int and record["firmware_file_count"] == 69
            and record["input_profile"] == "r7-native-console-v1",
            "unexpected same-build module metadata")
    modules = [name for name in record["runtime_files"]
               if name.startswith("usr/lib/modules/" + RELEASE + "/") and name.endswith(".ko")]
    firmware = [name for name in record["runtime_files"] if name.startswith("usr/lib/firmware/")]
    require(len(modules) == 80 and len(firmware) == 69, "runtime payload inventory differs")
    for name, expected in record["runtime_files"].items():
        with (Path("/") / name).open("rb") as stream:
            actual = hashlib.file_digest(stream, "sha256").hexdigest()
        require(actual == expected, "runtime payload changed: " + name)
    samples = []
    for index in range(3):
        if index:
            time.sleep(30)
        current = snapshot()
        if samples:
            require(current["boot_id"] == samples[0]["boot_id"], "guest rebooted")
            require(current["uptime_seconds"] - samples[-1]["uptime_seconds"] >= 29,
                    "guest monotonic clock did not advance")
        samples.append(current)
        emit("TB371FC_NATIVE_USERSPACE_HEARTBEAT", {"sample": index, **current})
    require(samples[-1]["uptime_seconds"] - samples[0]["uptime_seconds"] >= 59,
            "guest stable sample window is too short")
    emit("TB371FC_NATIVE_USERSPACE_VERIFIED", {
        "schema": "tb371fc-native-console-readonly-v1",
        "scope": "native console QEMU profile with derived debug UART DT",
        "samples": 3, "stable_guest_seconds": samples[-1]["uptime_seconds"] - samples[0]["uptime_seconds"],
        "boot_id": samples[0]["boot_id"], "runtime_files_verified": len(record["runtime_files"]),
        "module_files_verified": record["module_count"],
        "firmware_files_verified": record["firmware_file_count"],
        "online_cpu_count": len(samples[-1]["online_cpus"]),
        "physical_tablet_tested": False, "graphical_output_tested": False})

if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        emit("TB371FC_NATIVE_USERSPACE_FAILED", {"error": str(exc)})
        traceback.print_exc()
        raise SystemExit(1)
