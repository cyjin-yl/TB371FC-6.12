#!/usr/bin/env python3
"""Collect this frozen native run's guest proof without changing launcher receipts."""
from pathlib import Path
import gzip
import hashlib
import json
import re

if not __debug__:
    raise SystemExit("Acceptance checks require assertions; do not use -O or PYTHONOPTIMIZE.")

RUN = Path("/work/r7-native-psci-init-1248-20261129-12")
PROOF = Path("/work/r7-native-userspace-proof-1248-01")
UNITS = {"multi-user.target", "graphical.target", "systemd-udevd.service",
         "dbus-broker.service", "NetworkManager.service",
         "systemd-logind.service", "serial-getty@ttyMSM0.service"}

def identity(path):
    data = path.read_bytes()
    return {"path": str(path), "bytes": len(data),
            "sha256": hashlib.sha256(data).hexdigest()}

def save_new(path, data):
    if path.exists():
        assert path.read_bytes() == data, "existing evidence differs: " + str(path)
    else:
        with path.open("xb") as stream:
            stream.write(data)

def records(serial):
    # UART printk insertions can split a journal-forwarded JSON line. Remove
    # only timestamp-prefixed inserted messages, preserving the original bytes
    # and their exact source span/hash for each recovered record.
    pattern = re.compile(rb"TB371FC_NATIVE_USERSPACE_(HEARTBEAT|VERIFIED) ")
    result = []
    for match in pattern.finditer(serial):
        normalized = b""
        consumed = 0
        removed = []
        for line in serial[match.end():].splitlines(keepends=True):
            inserted = re.search(rb"\[\s*\d+\.\d+\]", line)
            if inserted:
                normalized += line[:inserted.start()]
                removed.append(line[inserted.start():].decode("latin1"))
            else:
                normalized += line.rstrip(b"\r\n")
            consumed += len(line)
            try:
                value, end = json.JSONDecoder().raw_decode(normalized.decode("ascii"))
            except (ValueError, UnicodeDecodeError):
                assert consumed < 16384, "proof record is not bounded valid JSON"
                continue
            assert not normalized[end:].strip()
            raw = serial[match.start():match.end() + consumed]
            result.append({"kind": match.group(1).decode(), "record": value,
                           "serial_byte_start": match.start(),
                           "serial_byte_end": match.end() + consumed,
                           "original_span_sha256": hashlib.sha256(raw).hexdigest(),
                           "removed_timestamp_messages": removed})
            break
        else:
            raise AssertionError("incomplete proof record")
    return result

def main():
    result_path = RUN / "board-run-01/result.json"
    serial_path = RUN / "board-run-01/serial.log"
    raw = serial_path.read_bytes()
    launch = json.loads(result_path.read_text())
    assert b"TB371FC_NATIVE_USERSPACE_FAILED" not in raw
    assert launch["exit_code"] == 0 and launch["inputs_unchanged_after"]
    assert launch["stop_reason"] == "diagnostic_stop_request"
    cleanup = launch["cleanup"]
    assert cleanup["child_reaped"] and cleanup["qemu_returncode"] == 0
    assert not cleanup["errors"] and not cleanup["kill_sent"] and not cleanup["terminate_sent"]
    assert not launch["runtime_observation"]["fatal_detected"]
    assert launch["rootfs_snapshot_mode"] is True
    parsed = records(raw)
    heartbeats = [x["record"] for x in parsed if x["kind"] == "HEARTBEAT"]
    final = [x["record"] for x in parsed if x["kind"] == "VERIFIED"]
    assert len(heartbeats) == 3 and [x["sample"] for x in heartbeats] == [0, 1, 2]
    assert len(final) == 1
    verified = final[0]
    assert verified["schema"] == "tb371fc-native-userspace-readonly-v1"
    assert verified["samples"] == 3
    assert verified["runtime_files_verified"] == 177 and verified["module_files_verified"] == 80
    assert verified["physical_tablet_tested"] is False and verified["graphical_output_tested"] is False
    for value in heartbeats:
        assert value["boot_id"] == verified["boot_id"]
        assert value["root_source"] == "/dev/sda" and value["root_type"] == "ext4"
        assert "rw" in value["root_options"].split(",")
        assert "/1d84000.ufshc/" in value["root_transport"]
        assert value["root_label"] == "tb371fc-r7-f45"
        assert value["pid1_executable"] == "/usr/lib/systemd/systemd"
        assert value["pid1_context"] == "system_u:system_r:init_t:s0"
        assert value["selinux_enforcing"] and value["module_signature_enforcing"]
        assert not value["failed_units"] and set(value["units"]) == UNITS
        for name, unit in value["units"].items():
            assert unit["ActiveState"] == "active"
            if name.endswith(".service"):
                assert unit["SubState"] == "running" and int(unit["MainPID"]) > 1
    uptimes = [x["uptime_seconds"] for x in heartbeats]
    assert all(b - a >= 29 for a, b in zip(uptimes, uptimes[1:]))
    stable = uptimes[-1] - uptimes[0]
    assert stable >= 60 and abs(stable - verified["stable_guest_seconds"]) < 0.001
    manifest = json.loads((RUN / "input-identities.json").read_text())
    words = manifest["bootargs"].split()
    assert words.count("tb371fc.native-verify=1") == 1
    assert "cpuidle.off=1" not in words and "clk_ignore_unused" not in words
    expected_qemu = "7b423554aaaaf0cd0503b067edbfd48be3bf32f87af42598fb85c7f7e658987c"
    assert manifest["identities"]["qemu"]["sha256"] == expected_qemu
    assert launch["inputs"]["qemu"]["sha256"] == expected_qemu
    assert launch["psci_cpuidle_reference"] is True
    psci = launch["layout"]["psci_cpuidle_reference_configuration"]
    assert psci["requested_enabled"] is True and psci["observed_enabled"] is True
    assert psci["checked_while_paused"] is True
    assert "psci-extended-state" not in " ".join(launch["command"])
    probe = identity(PROOF / "tb371fc-native-userspace.py")
    assert probe["sha256"] == "c77a5ac2099a9976639069253919a891e2594e806298638d8ccf33b2d803417d"
    packed = gzip.compress(raw, compresslevel=9, mtime=0)
    save_new(RUN / "serial.log.gz", packed)
    receipt = {
        "schema": "tb371fc-native-userspace-observation-v1",
        "status": "native-root-userspace-and-timed-responsiveness-verified",
        "native_userspace_verified": True,
        "scope": "Canonical coherent02 QEMU development profile with explicit derived debug UART DT",
        "physical_tablet_tested": False, "graphical_output_tested": False,
        "canonical_coherent_binary_revalidation": "verified",
        "guest_uptime_samples_seconds": uptimes,
        "stable_guest_seconds": round(stable, 2),
        "guest_proof": verified, "recovered_records": parsed,
        "normalization": "Remove only timestamp-prefixed UART insertions until one JSON value is complete; retain byte offsets, span hashes and removed messages. Raw serial is unchanged.",
        "input_manifest": identity(RUN / "input-identities.json"),
        "input_identities": manifest["identities"],
        "probe_source": probe, "probe_unit": identity(PROOF / "tb371fc-native-userspace.service"),
        "root_derivation": identity(PROOF / "result.json"),
        "runner": identity(RUN / "run.py"), "collector": identity(Path(__file__)),
        "launcher_result": identity(result_path),
        "serial": identity(serial_path), "serial_gzip": identity(RUN / "serial.log.gz"),
        "cleanup": cleanup, "inputs_unchanged_after": launch["inputs_unchanged_after"],
        "fatal_detected": launch["runtime_observation"]["fatal_detected"],
        "launcher_generic_qualification_flags_preserved": {
            "userspace_verified": launch["userspace_verified"],
            "boot_completed_verified": launch["boot_completed_verified"]}}
    data = (json.dumps(receipt, indent=2, sort_keys=True) + "\n").encode()
    save_new(RUN / "native-userspace-result.json", data)
    print(json.dumps({"result": identity(RUN / "native-userspace-result.json"),
                      "stable_guest_seconds": round(stable, 2),
                      "uptime_samples_seconds": uptimes,
                      "removed_uart_insertions_per_record":
                          [len(x["removed_timestamp_messages"]) for x in parsed],
                      "cleanup": cleanup}))

if __name__ == "__main__":
    main()
