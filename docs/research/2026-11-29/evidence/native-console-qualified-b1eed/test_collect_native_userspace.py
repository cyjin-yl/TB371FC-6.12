#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Synthetic parser/binding rejection fixtures; these are never guest passes."""
import argparse
import copy
import hashlib
import json
from pathlib import Path
import tempfile
import unittest

import collect_native_userspace as collector


def runtime_manifest():
    files = {f"usr/lib/modules/{collector.RELEASE}/kernel/fixture-{n}.ko": "a" * 64
             for n in range(80)}
    files.update({f"usr/lib/firmware/fixture-{n}.bin": "b" * 64 for n in range(69)})
    for name, relative in (("native_userspace_probe.py", "usr/libexec/tb371fc-native-userspace.py"),
                           ("native_userspace_probe.service", "usr/lib/systemd/system/tb371fc-native-userspace.service")):
        files[relative] = collector.PROBE_IDS[
            "scripts/research/system-kernel/research7-rpmh-clock/" + name][1]
    files["usr/share/tb371fc/fixture-extra"] = "c" * 64
    return {"input_profile": collector.PROFILE, "module_count": 80,
            "firmware_file_count": 69, "runtime_files": files}


def proof_values():
    boot_id = "98b852b4-3939-4683-bb2e-f0f01515a227"
    units = {}
    for name in collector.UNITS:
        units[name] = {"Id": name, "ActiveState": "active",
                       "SubState": "running" if name.endswith(".service") else "active"}
        if name.endswith(".service"):
            units[name].update({"MainPID": "201", "Result": "success"})
    base = {"boot_id": boot_id, "online_cpus": list(range(8)),
            "pid1_executable": "/usr/lib/systemd/systemd", "pid1_context": "system_u:system_r:init_t:s0",
            "root_source": "/dev/sda", "root_type": "ext4", "root_device": "8:0",
            "root_options": "rw,relatime", "root_transport": "/sys/devices/platform/soc@0/1d84000.ufshc/host0/target0:0:0/0:0:0:0/block/sda",
            "root_label": "tb371fc-r7-f45", "selinux_enforcing": True,
            "module_signature_enforcing": True, "units": units, "failed_units": []}
    rows = [("WAITING", {"scope": "read-only native QEMU verification"})]
    for index, uptime in enumerate((101.25, 131.25, 161.25)):
        rows.append(("HEARTBEAT", {**copy.deepcopy(base), "sample": index, "uptime_seconds": uptime}))
    rows.append(("VERIFIED", {"schema": "tb371fc-native-console-readonly-v1",
        "scope": "native console QEMU profile with derived debug UART DT", "samples": 3,
        "stable_guest_seconds": 60.0, "boot_id": boot_id,
        "runtime_files_verified": len(runtime_manifest()["runtime_files"]),
        "module_files_verified": 80, "firmware_files_verified": 69,
        "online_cpu_count": 8, "physical_tablet_tested": False, "graphical_output_tested": False}))
    return rows


def serial_log(rows=None, ending=b"\n"):
    result = b"[    0.0] synthetic fixture only" + ending
    for kind, value in rows if rows is not None else proof_values():
        result += b"tb371fc-native-userspace[999]: " + collector.PREFIX + kind.encode() + b" "
        result += json.dumps(value, sort_keys=True).encode() + ending
    result += b"[  162.0] unrelated kernel message after proof" + ending
    return result


def checked(serial, runtime=None):
    return collector.validate_records(serial, collector.scan_records(serial), runtime or runtime_manifest())


def controller_fixture():
    observations = {"fatal_detected": False, "userspace_verified": False,
                    "boot_completed_verified": False, "logs": {
        name: {"present": True, "scan_complete": True}
        for name in ("serial.log", "qemu-stdout.log", "qemu-stderr.log")}}
    launch = {"schema": "tb371fc-second-stage-qmp-run-v1", "status": "simulated_layout_verified",
        "exit_code": 0, "layout_gate_passed": True, "cont_issued": True,
        "inputs_unchanged_after": True, "rootfs_snapshot_mode": True,
        "input_profile": collector.PROFILE, "release": collector.RELEASE,
        "firmware_profile": "linux-native-reference-v2", "hyp_timer_ppi": 10,
        "psci_cpuidle_reference": True, "stop_reason": "observation_deadline",
        "controller_errors": [], "interrupted_signal": None,
        "userspace_verified": False, "boot_completed_verified": False, "physical_boot_verified": False,
        "runtime_observation": copy.deepcopy(observations),
        "cleanup": {"quit_requested": True, "child_reaped": True, "qemu_returncode": 0,
                    "errors": [], "kill_sent": False, "terminate_sent": False}}
    return launch, observations


class CollectorFixtures(unittest.TestCase):
    def test_valid_records_retain_contiguous_byte_spans(self):
        for ending in (b"\n", b"\r\n"):
            raw = serial_log(ending=ending)
            rows = collector.scan_records(raw)
            result = checked(raw)
            self.assertEqual(result["stable_guest_seconds"], 60)
            self.assertEqual(result["guest_interval_seconds"], [30, 30])
            self.assertEqual(len(rows), 5)
            for row in rows:
                span = raw[row["serial_byte_start"]:row["serial_byte_end"]]
                self.assertTrue(span.startswith(collector.PREFIX))
                self.assertTrue(span.endswith(ending))
                self.assertEqual(hashlib.sha256(span).hexdigest(), row["original_span_sha256"])
                self.assertNotIn("parse_error", row)

    def test_runtime_count_comes_from_manifest(self):
        raw = serial_log()
        self.assertNotEqual(len(runtime_manifest()["runtime_files"]), 177)
        checked(raw)
        changed = runtime_manifest()
        changed["runtime_files"]["usr/share/tb371fc/another-fixture"] = "d" * 64
        with self.assertRaisesRegex(ValueError, "runtime_files_verified"):
            checked(raw, changed)
        changed = runtime_manifest()
        changed["runtime_files"]["usr/libexec/tb371fc-native-userspace.py"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "reviewed probe"):
            checked(raw, changed)

    def test_truncated_record_rejected(self):
        raw = serial_log()
        last = raw.index(collector.PREFIX + b"VERIFIED")
        for partial in (raw[:last + 50], raw[:raw.index(b"\n", last)]):
            with self.assertRaisesRegex(ValueError, "truncated"):
                checked(partial)
            self.assertFalse(collector.scan_records(partial)[-1]["line_complete"])

    def test_duplicate_missing_or_reordered_records_rejected(self):
        for index in (0, 1, 4):
            rows = proof_values()
            rows.insert(index, copy.deepcopy(rows[index]))
            with self.assertRaisesRegex(ValueError, "exactly one"):
                checked(serial_log(rows))
        rows = proof_values()
        del rows[0]
        with self.assertRaisesRegex(ValueError, "exactly one"):
            checked(serial_log(rows))
        rows = proof_values()
        rows[1], rows[2] = rows[2], rows[1]
        with self.assertRaisesRegex(ValueError, "index"):
            checked(serial_log(rows))

    def test_failure_marker_anywhere_rejected(self):
        for extra in (b'TB371FC_NATIVE_USERSPACE_FAILED {"error":"fixture failure"}\n',
                      b"unrelated line mentions TB371FC_NATIVE_USERSPACE_FAILED\n"):
            with self.assertRaisesRegex(ValueError, "FAILED"):
                checked(serial_log() + extra)

    def test_uart_interleaving_is_never_repaired(self):
        raw = serial_log()
        pivot = raw.index(b'"pid1_executable"') + 10
        for insertion in (b"[  123.5] kernel: interrupt\n", b"\n", b"\r\n"):
            contaminated = raw[:pivot] + insertion + raw[pivot:]
            with self.assertRaisesRegex(ValueError, "interleaved"):
                checked(contaminated)
            rows = collector.scan_records(contaminated)
            self.assertIn("parse_error", rows[1])
            self.assertNotIn("removed_timestamp_messages", rows[1])

    def test_schema_duplicates_types_and_nonfinite_rejected(self):
        raw = serial_log()
        for before, after in ((b'"samples": 3', b'"samples": 3, "samples": 3'),
                              (b'"stable_guest_seconds": 60.0', b'"stable_guest_seconds": NaN'),
                              (b'"stable_guest_seconds": 60.0', b'"stable_guest_seconds": 1e999')):
            with self.assertRaises(ValueError):
                checked(raw.replace(before, after))
        for role, field, value in ((4, "samples", True), (1, "sample", False),
                                   (1, "online_cpus", [False, 1, 2, 3, 4, 5, 6, 7]),
                                   (4, "schema", "tb371fc-native-userspace-readonly-v1")):
            rows = proof_values()
            rows[role][1][field] = value
            with self.assertRaises(ValueError):
                checked(serial_log(rows))

    def test_boot_cpu_ufs_and_enforcement_rejections(self):
        for field, value in (("boot_id", "5ea14258-f732-4668-b690-6383fdfc6445"),
                             ("online_cpus", list(range(7))),
                             ("root_transport", "/sys/devices/platform/virtio/block/sda"),
                             ("root_source", "/dev/vda"), ("root_options", "ro,relatime"),
                             ("selinux_enforcing", False), ("module_signature_enforcing", 1),
                             ("pid1_context", "system_u:system_r:kernel_t:s0")):
            rows = proof_values()
            rows[2][1][field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                checked(serial_log(rows))
        rows = proof_values()
        rows[2][1]["units"]["NetworkManager.service"]["MainPID"] = "0"
        with self.assertRaisesRegex(ValueError, "not running"):
            checked(serial_log(rows))

    def test_two_intervals_and_total_are_independently_checked(self):
        for times in ((100, 128, 160), (100, 129, 158), (100, 130, 159)):
            rows = proof_values()
            for index, uptime in enumerate(times):
                rows[index + 1][1]["uptime_seconds"] = uptime
            rows[4][1]["stable_guest_seconds"] = times[-1] - times[0]
            if times == (100, 130, 159):
                checked(serial_log(rows))
            else:
                with self.assertRaisesRegex(ValueError, "waits"):
                    checked(serial_log(rows))
        rows = proof_values()
        rows[4][1]["stable_guest_seconds"] = 61
        with self.assertRaisesRegex(ValueError, "elapsed time differs"):
            checked(serial_log(rows))

    def test_controller_cleanup_failure_and_flags_are_rejected(self):
        launch, observations = controller_fixture()
        collector.validate_controller(launch, observations)
        for key, value in (("kill_sent", True), ("child_reaped", False), ("qemu_returncode", 1)):
            changed = copy.deepcopy(launch)
            changed["cleanup"][key] = value
            with self.assertRaisesRegex(ValueError, "cleanup"):
                collector.validate_controller(changed, observations)
        for key, value in (("userspace_verified", True), ("inputs_unchanged_after", False)):
            changed = copy.deepcopy(launch)
            changed[key] = value
            with self.assertRaises(ValueError):
                collector.validate_controller(changed, observations)
        changed = copy.deepcopy(observations)
        changed["logs"]["serial.log"]["scan_complete"] = False
        launch["runtime_observation"] = changed
        with self.assertRaisesRegex(ValueError, "complete launcher log"):
            collector.validate_controller(launch, changed)

    def test_unbound_fixture_cannot_emit_guest_pass_or_modify_launcher(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            raw = serial_log()
            launch, unused = controller_fixture()
            launch_raw = json.dumps(launch).encode()
            (root / "serial.log").write_bytes(raw)
            (root / "result.json").write_bytes(launch_raw)
            options = argparse.Namespace(run_dir=root, out=root / "derived.json", source_root=root,
                manifest=root / "missing-manifest.json", input_contract=root / "missing-contract.json",
                input_contract_sha256="0" * 64)
            receipt = collector.collect(options)
            self.assertFalse(receipt["native_userspace_verified"])
            self.assertFalse(receipt["inputs_reverified"])
            self.assertEqual(receipt["status"], "failed")
            self.assertEqual(receipt["serial"]["sha256"], hashlib.sha256(raw).hexdigest())
            self.assertEqual((root / "serial.log").read_bytes(), raw)
            self.assertEqual((root / "result.json").read_bytes(), launch_raw)
            previous = options.out.read_bytes()
            with self.assertRaises(FileExistsError):
                collector.collect(options)
            self.assertEqual(options.out.read_bytes(), previous)


if __name__ == "__main__":
    unittest.main()
