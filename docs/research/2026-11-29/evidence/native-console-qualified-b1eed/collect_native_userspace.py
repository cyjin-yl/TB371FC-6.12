#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Derive one native-console receipt from unchanged inputs and raw UART bytes.

This read-only collector never launches a guest or edits a launcher receipt.
It deliberately does not recover JSON split by interleaved kernel messages.
The closed input verifier is reused from the reviewed Linux source snapshot.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import importlib
import json
import math
import os
from pathlib import Path, PurePosixPath
import re
import stat
import sys
import uuid

sys.dont_write_bytecode = True
MIB = 1024 ** 2
SOURCE_COMMIT = "c3ea70c1796f91cd49eb04d02c7a6f66c3efbc2f"
PROFILE = "r7-native-console-v1"
RELEASE = "6.12.114-tb371fc-research7-rpmh-clock"
PREFIX = b"TB371FC_NATIVE_USERSPACE_"
UNITS = {"multi-user.target", "graphical.target", "systemd-udevd.service",
         "dbus-broker.service", "NetworkManager.service", "systemd-logind.service",
         "serial-getty@ttyMSM0.service"}
SOURCE_IDS = {
    "launch_second_stage.py": (46190, "371bdcc17fc8d78c99eedf750ca63e1e65ce72cb8454405b00a17e5f1094abe3"),
    "second_stage_layout.py": (18946, "6505fa8fcabd5ec4b251040e86d939b0b3068383429ef6600c10b233453a1194"),
    "second_stage_inputs.py": (10800, "60ba03d52a3582142fec0c44b7a1f99d2014d0208e64b4df394369a2f311134e"),
    "boot_formats.py": (17028, "b0936334329df6bab43fe47a5536c3cb4e279804163ffb880987530166c3d64e"),
    "native_dt.py": (27586, "d805f5f6be2ae96e2fb4555a7d7a380ea48f1ebb1a4918966ab75fc0c4828e9d"),
    "qualify_boot_bundle.py": (16900, "5cd0c3f649ace02c1d8f7166ebefb3c9710f7d3eb7bb9f2b034cab5122eb7210"),
    "derive_boot_candidate.py": (17700, "b77daada7463320e68f1a4b52679da0a03be97cf60167095002582fc250dbd1c"),
    "second_stage_firmware.py": (8534, "cb006fe7e2c84e07712242a0e5e38f1f468fec5fb4260495d588f6f5a590066b"),
    "second_stage_r7_inputs.py": (65722, "8af15d69965aa5405d1bb195f03ea08d8cff3453ee25e49c22026bbbd6e1e977"),
    "derive_second_stage_dtb.py": (8488, "b397f68b753e04d386e6deedeec63685477559fbc55c499cbf70eb9535cafec0"),
}
PROBE_IDS = {
    "scripts/research/system-kernel/research7-rpmh-clock/native_userspace_probe.py":
        (7925, "392e0d49ef9aec5d937f194c671f92b7085744827292d3c72cd59c17ef260e49"),
    "scripts/research/system-kernel/research7-rpmh-clock/native_userspace_probe.service":
        (430, "474b96da2c24a43ac4958224ffc2130e7cc03078083bef5ac38da1b1cad4aaed"),
}


def need(value, message):
    if not value:
        raise ValueError(message)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def identity(data):
    return {"bytes": len(data), "sha256": digest(data)}


def stripped(value):
    return {key: value[key] for key in ("bytes", "sha256")}


def unique_object(pairs):
    value = {}
    for key, item in pairs:
        need(key not in value, "duplicate JSON key: " + key)
        value[key] = item
    return value


def strict_json(raw):
    def invalid(value):
        raise ValueError("non-finite JSON constant: " + value)
    def number(value):
        parsed = float(value)
        need(math.isfinite(parsed), "non-finite JSON number")
        return parsed
    return json.loads(raw, object_pairs_hook=unique_object, parse_constant=invalid, parse_float=number)


def finite_number(value, label):
    need(type(value) in (int, float) and math.isfinite(value) and value >= 0,
         label + " must be a finite nonnegative number")
    return value


def read_file(path, maximum):
    """Bounded stable read; no symlink, FIFO, bytecode, mount, or guest action."""
    path = Path(path)
    flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC | os.O_NONBLOCK
    with os.fdopen(os.open(path, flags), "rb") as stream:
        before = os.fstat(stream.fileno())
        need(stat.S_ISREG(before.st_mode) and before.st_size <= maximum,
             "not a bounded ordinary file: " + str(path))
        raw = stream.read(maximum + 1)
        after = os.fstat(stream.fileno())
    keys = ("st_dev", "st_ino", "st_size", "st_mtime_ns", "st_ctime_ns")
    need(len(raw) == before.st_size and
         all(getattr(before, key) == getattr(after, key) for key in keys),
         "file changed during read: " + str(path))
    return raw


def scan_records(serial):
    """Keep exact contiguous spans, including LF/CRLF; never join UART lines."""
    records = []
    for match in re.finditer(re.escape(PREFIX), serial):
        start = match.start()
        newline = serial.find(b"\n", match.end())
        end = newline + 1 if newline >= 0 else len(serial)
        raw = serial[start:end]
        row = {"serial_byte_start": start, "serial_byte_end": end,
               "original_span_sha256": digest(raw), "line_complete": newline >= 0}
        try:
            need(newline >= 0, "truncated record: missing terminating newline")
            need(len(raw) <= 16384, "record exceeds 16384 bytes")
            body = raw[:-1]
            if body.endswith(b"\r"):
                body = body[:-1]
            marker, payload = body.split(b" ", 1)
            row["kind"] = marker[len(PREFIX):].decode("ascii")
            need(row["kind"] in {"WAITING", "HEARTBEAT", "VERIFIED", "FAILED"},
                 "unknown native probe marker")
            row["record"] = strict_json(payload.decode("ascii"))
            need(type(row["record"]) is dict, "probe record must be a JSON object")
        except (ValueError, UnicodeDecodeError) as error:
            row["parse_error"] = str(error)
        records.append(row)
    return records


def validate_runtime(runtime):
    need(type(runtime) is dict and runtime.get("input_profile") == PROFILE,
         "wrong runtime manifest profile")
    for key, count in (("module_count", 80), ("firmware_file_count", 69)):
        need(type(runtime.get(key)) is int and runtime[key] == count, "runtime " + key + " differs")
    files = runtime.get("runtime_files")
    need(type(files) is dict, "runtime file inventory missing")
    for name, sha in files.items():
        path = PurePosixPath(name)
        need(type(name) is str and name == str(path) and not path.is_absolute()
             and ".." not in path.parts and type(sha) is str
             and re.fullmatch(r"[0-9a-f]{64}", sha), "invalid runtime file identity")
    modules = [name for name in files if name.startswith("usr/lib/modules/" + RELEASE + "/")
               and name.endswith(".ko")]
    firmware = [name for name in files if name.startswith("usr/lib/firmware/")]
    need(len(modules) == 80 and len(firmware) == 69, "runtime payload inventory count differs")
    need(files.get("usr/libexec/tb371fc-native-userspace.py") ==
         PROBE_IDS["scripts/research/system-kernel/research7-rpmh-clock/native_userspace_probe.py"][1]
         and files.get("usr/lib/systemd/system/tb371fc-native-userspace.service") ==
         PROBE_IDS["scripts/research/system-kernel/research7-rpmh-clock/native_userspace_probe.service"][1],
         "runtime does not bind the reviewed probe and unit")
    return len(files)


def validate_sequence(serial, records):
    need(b"TB371FC_NATIVE_USERSPACE_FAILED" not in serial, "guest emitted FAILED")
    need(records and not any("parse_error" in row for row in records),
         "invalid, truncated, or UART-interleaved native record; raw bytes retained without repair")
    need([row["kind"] for row in records] ==
         ["WAITING", "HEARTBEAT", "HEARTBEAT", "HEARTBEAT", "VERIFIED"],
         "expected exactly one WAITING, heartbeats 0/1/2, and one VERIFIED in order")
    need(records[0]["record"] == {"scope": "read-only native QEMU verification"},
         "WAITING payload differs from reviewed probe")


def validate_records(serial, records, runtime):
    validate_sequence(serial, records)
    expected_count = validate_runtime(runtime)
    heartbeats = [row["record"] for row in records[1:4]]
    verified = records[4]["record"]
    final_keys = {"schema", "scope", "samples", "stable_guest_seconds", "boot_id",
                  "runtime_files_verified", "module_files_verified", "firmware_files_verified",
                  "online_cpu_count", "physical_tablet_tested", "graphical_output_tested"}
    need(set(verified) == final_keys and
         verified["schema"] == "tb371fc-native-console-readonly-v1" and
         verified["scope"] == "native console QEMU profile with derived debug UART DT",
         "VERIFIED schema/scope differs")
    for key, count in (("samples", 3), ("runtime_files_verified", expected_count),
                       ("module_files_verified", 80), ("firmware_files_verified", 69),
                       ("online_cpu_count", 8)):
        need(type(verified[key]) is int and verified[key] == count, "VERIFIED " + key + " differs")
    need(verified["physical_tablet_tested"] is False and verified["graphical_output_tested"] is False,
         "probe qualification scope expanded")
    boot_id = verified["boot_id"]
    need(type(boot_id) is str and str(uuid.UUID(boot_id)) == boot_id, "invalid canonical boot ID")
    heartbeat_keys = {"sample", "online_cpus", "uptime_seconds", "boot_id", "pid1_executable",
                      "pid1_context", "root_source", "root_type", "root_device", "root_options",
                      "root_transport", "root_label", "selinux_enforcing", "module_signature_enforcing",
                      "units", "failed_units"}
    uptimes = []
    for index, value in enumerate(heartbeats):
        need(set(value) == heartbeat_keys, "HEARTBEAT schema differs")
        need(type(value["sample"]) is int and value["sample"] == index, "heartbeat index differs")
        need(value["boot_id"] == boot_id, "heartbeat boot ID differs")
        cpus = value["online_cpus"]
        need(type(cpus) is list and all(type(cpu) is int for cpu in cpus)
             and cpus == list(range(8)), "eight distinct online CPUs not observed")
        need(value["root_source"] == "/dev/sda" and value["root_type"] == "ext4"
             and value["root_label"] == "tb371fc-r7-f45", "UFS root identity differs")
        need(type(value["root_device"]) is str and re.fullmatch(r"[0-9]+:[0-9]+", value["root_device"]),
             "root major/minor missing")
        need(type(value["root_options"]) is str and "rw" in value["root_options"].split(",")
             and "ro" not in value["root_options"].split(","), "root is not read/write")
        transport = value["root_transport"]
        need(type(transport) is str and transport.startswith("/sys/devices/")
             and "/1d84000.ufshc/" in transport and transport.endswith("/block/sda"),
             "root is not on the UFS transport")
        need(value["pid1_executable"] == "/usr/lib/systemd/systemd"
             and type(value["pid1_context"]) is str
             and value["pid1_context"].split(":")[2:3] == ["init_t"], "PID 1 identity/context differs")
        need(value["selinux_enforcing"] is True and value["module_signature_enforcing"] is True,
             "runtime enforcement not observed")
        need(value["failed_units"] == [] and type(value["units"]) is dict
             and set(value["units"]) == UNITS, "required units missing or failed")
        for name, unit in value["units"].items():
            need(type(unit) is dict and unit.get("Id") == name
                 and unit.get("ActiveState") == "active", "unit is not active: " + name)
            need({"Id", "ActiveState", "SubState"} <= set(unit) <=
                 {"Id", "ActiveState", "SubState", "MainPID", "Result"}
                 and all(type(item) is str for item in unit.values()),
                 "unit property schema differs: " + name)
            if name.endswith(".service"):
                need(unit.get("SubState") == "running" and type(unit.get("MainPID")) is str
                     and re.fullmatch(r"[0-9]+", unit["MainPID"]) and int(unit["MainPID"]) > 1,
                     "service is not running: " + name)
        uptimes.append(finite_number(value["uptime_seconds"], "guest uptime"))
    deltas = [b - a for a, b in zip(uptimes, uptimes[1:])]
    stable = uptimes[-1] - uptimes[0]
    need(all(delta >= 29 for delta in deltas) and stable >= 59,
         "two 30-second guest waits were not observed (>=29 each and >=59 total required)")
    final_stable = finite_number(verified["stable_guest_seconds"], "VERIFIED elapsed time")
    need(abs(stable - final_stable) < .001, "VERIFIED elapsed time differs from heartbeats")
    return {"guest_proof": verified, "guest_uptime_samples_seconds": uptimes,
            "guest_interval_seconds": deltas, "stable_guest_seconds": stable}


def validate_controller(launch, observations):
    need(launch.get("schema") == "tb371fc-second-stage-qmp-run-v1"
         and launch.get("status") == "simulated_layout_verified"
         and type(launch.get("exit_code")) is int and launch["exit_code"] == 0,
         "launcher did not complete successfully")
    for key in ("layout_gate_passed", "cont_issued", "inputs_unchanged_after", "rootfs_snapshot_mode"):
        need(launch.get(key) is True, "launcher condition missing: " + key)
    need(launch.get("input_profile") == PROFILE and launch.get("release") == RELEASE
         and launch.get("firmware_profile") == "linux-native-reference-v2"
         and type(launch.get("hyp_timer_ppi")) is int and launch["hyp_timer_ppi"] == 10
         and launch.get("psci_cpuidle_reference") is True, "launcher profile differs")
    need(launch.get("stop_reason") in {"observation_deadline", "diagnostic_stop_request"}
         and launch.get("controller_errors") == [] and launch.get("interrupted_signal") is None,
         "launcher did not finish its bounded observation normally")
    for key in ("userspace_verified", "boot_completed_verified", "physical_boot_verified"):
        need(launch.get(key) is False, "launcher qualification flag unexpectedly changed: " + key)
    cleanup = launch.get("cleanup", {})
    need(cleanup.get("quit_requested") is True and cleanup.get("child_reaped") is True
         and type(cleanup.get("qemu_returncode")) is int and cleanup["qemu_returncode"] == 0
         and cleanup.get("errors") == [] and cleanup.get("kill_sent") is False
         and cleanup.get("terminate_sent") is False, "owned QEMU cleanup was not clean")
    need(launch.get("runtime_observation") == observations and observations.get("fatal_detected") is False,
         "raw logs differ from controller observation or contain a fatal guest failure")
    for name in ("serial.log", "qemu-stdout.log", "qemu-stderr.log"):
        row = observations.get("logs", {}).get(name, {})
        need(row.get("present") is True and row.get("scan_complete") is True,
             "complete launcher log missing: " + name)


def verify_bindings(options, launch, receipt):
    source_root = options.source_root.resolve(strict=True)
    scripts = source_root / "scripts/research"
    source_ids = {}
    for name, (length, sha) in SOURCE_IDS.items():
        observed = identity(read_file(scripts / name, MIB))
        need(observed == {"bytes": length, "sha256": sha}, "reviewed source differs: " + name)
        source_ids[name] = observed
    need(launch.get("source_identities") == source_ids, "launcher source bindings differ")
    probe_sources = {}
    for name, (length, sha) in PROBE_IDS.items():
        observed = identity(read_file(source_root / name, MIB))
        need(observed == {"bytes": length, "sha256": sha}, "reviewed probe source differs: " + name)
        probe_sources[name] = observed
    receipt.update({"source_commit": SOURCE_COMMIT, "source_identities": source_ids,
                    "probe_source_identities": probe_sources})
    sys.path.insert(0, str(scripts))
    verifier = importlib.import_module("second_stage_r7_inputs")
    launcher = importlib.import_module("launch_second_stage")
    for name in SOURCE_IDS:
        module = sys.modules.get(name[:-3])
        if module is not None:
            need(Path(module.__file__).resolve() == (scripts / name).resolve(), "foreign imported source: " + name)
    observations = launcher.log_observations(options.run_dir)
    validate_controller(launch, observations)
    # Reuse the reviewed closed-contract verifier, including complete root hashing.
    inputs = verifier.verify_inputs(options.manifest, options.input_contract, options.input_contract_sha256)
    need(inputs["input_profile"] == PROFILE and launch["inputs"] == inputs["identities"],
         "actual launch payloads differ from reverified input contract")
    need(launch["evidence_bindings"] == inputs["evidence_bindings"]
         and launch["kernel_bundle_qualification"] == inputs["kernel_bundle_qualification"],
         "actual launch qualification chain differs from reverified inputs")
    receipt["input_identities"] = inputs["identities"]
    receipt["evidence_bindings"] = inputs["evidence_bindings"]
    manifest = strict_json(read_file(options.manifest, MIB))
    runtime_path = Path(manifest["construction_bundle"]) / "runtime.json"
    runtime_raw = read_file(runtime_path, 4 * MIB)
    runtime_id = {"path": str(runtime_path), **identity(runtime_raw)}
    need(stripped(runtime_id) == stripped(inputs["evidence_bindings"]["construction_files"]["runtime.json"]),
         "runtime manifest differs from construction binding")
    runtime = strict_json(runtime_raw)
    validate_runtime(runtime)
    receipt["runtime_manifest"] = runtime_id
    command = launch["command"]
    need(type(command) is list and command.count("-qmp") == 1, "launcher command lacks one QMP socket")
    qmp = command[command.index("-qmp") + 1]
    need(type(qmp) is str and qmp.startswith("unix:") and qmp.endswith(",server=on,wait=off"),
         "unexpected QMP transport")
    socket = launch.get("serial_console", {}).get("socket")
    expected_command = launcher.make_command(inputs, options.run_dir.resolve(),
        Path(qmp[5:-len(",server=on,wait=off")]), launch["firmware_profile"], launch["hyp_timer_ppi"],
        launch["pdc_reference_requested"], launch["psci_cpuidle_reference"], Path(socket) if socket else None)
    need(command == expected_command and strict_json(read_file(options.run_dir / "command.json", MIB)) == command,
         "actual command differs from reviewed launcher and bound inputs")
    layout = launch["layout"]
    need(type(layout.get("cpu_count")) is int and layout["cpu_count"] == 8
         and layout.get("complete_loaded_payloads_verified") is True
         and layout.get("validation", {}).get("status") == "simulated_layout_valid",
         "paused eight-CPU complete-payload gate missing")
    loaded_ids = {}
    for filename, layout_key, input_role in (("loaded-kernel.bin", "loaded_kernel", "kernel"),
                                            ("loaded-initrd.bin", "loaded_initrd", "initrd"),
                                            ("final.dtb", "final_dtb", None)):
        raw = read_file(options.run_dir / filename, 512 * MIB)
        observed = identity(raw)
        need(observed == layout[layout_key], "saved guest payload differs: " + filename)
        if input_role:
            need(observed == stripped(inputs["identities"][input_role]), "loaded guest payload differs from input")
        else:
            need(launcher.final_bootargs(raw) == inputs["bootargs"], "guest FDT bootargs differ from manifest")
        loaded_ids[filename] = observed
    verifier.verify_unchanged(inputs)
    need(launcher.selected_source_identities(inputs) == source_ids, "source changed during collection")
    for name, expected in probe_sources.items():
        need(identity(read_file(source_root / name, MIB)) == expected, "probe source changed during collection")
    need(launcher.log_observations(options.run_dir) == observations, "launcher logs changed during collection")
    receipt.update({"loaded_payload_identities": loaded_ids, "inputs_reverified": True,
                    "full_rootfs_bytes_rehashed": inputs["identities"]["rootfs"]["bytes"],
                    "cleanup": launch["cleanup"], "runtime_observation": observations})
    return runtime


def collect(options):
    receipt = {"schema": "tb371fc-native-console-observation-v1", "status": "failed",
               "native_userspace_verified": False, "inputs_reverified": False,
               "scope": "Read-only native QEMU console profile with derived debug UART DT",
               "physical_tablet_tested": False, "graphical_output_tested": False,
               "launcher_receipt_modified": False,
               "normalization": "None. Parse only contiguous raw single-line JSON; retain LF/CRLF spans.",
               "collector": {"path": str(Path(__file__).resolve()),
                             **identity(read_file(Path(__file__), MIB))}}
    try:
        raw = read_file(options.run_dir / "serial.log", 32 * MIB)
        receipt["serial"] = {"path": str(options.run_dir / "serial.log"), **identity(raw)}
        records = scan_records(raw)
        receipt["records"] = records
        launch_raw = read_file(options.run_dir / "result.json", 16 * MIB)
        receipt["launcher_result"] = {"path": str(options.run_dir / "result.json"), **identity(launch_raw)}
        launch = strict_json(launch_raw)
        receipt["launcher_generic_qualification_flags_preserved"] = {
            key: launch.get(key) for key in ("userspace_verified", "boot_completed_verified", "physical_boot_verified")}
        validate_sequence(raw, records)
        runtime = verify_bindings(options, launch, receipt)
        receipt.update(validate_records(raw, records, runtime))
        need(read_file(options.run_dir / "serial.log", 32 * MIB) == raw
             and read_file(options.run_dir / "result.json", 16 * MIB) == launch_raw,
             "serial or controller receipt changed during collection")
        receipt.update({"status": "native-root-userspace-and-timed-responsiveness-verified",
                        "native_userspace_verified": True})
    except (OSError, ValueError, KeyError, TypeError, IndexError, ImportError) as error:
        receipt["error"] = type(error).__name__ + ": " + str(error)
    receipt["completed_utc"] = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
    with options.out.open("x", encoding="utf-8") as stream:
        json.dump(receipt, stream, indent=2, sort_keys=True, allow_nan=False)
        stream.write("\n")
    return receipt


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-root", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--input-contract", type=Path, required=True)
    parser.add_argument("--input-contract-sha256", required=True)
    parser.add_argument("--run-dir", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True,
                        help="new derived receipt; existing files are never overwritten")
    options = parser.parse_args(argv)
    result = collect(options)
    print(json.dumps({"receipt": str(options.out), "status": result["status"],
                      "native_userspace_verified": result["native_userspace_verified"],
                      "error": result.get("error")}))
    return 0 if result["native_userspace_verified"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
