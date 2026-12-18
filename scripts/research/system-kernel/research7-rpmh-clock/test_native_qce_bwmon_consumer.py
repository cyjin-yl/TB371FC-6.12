#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Authored native23 input/serial contracts; no guest, module or AF_ALG is executed."""
import copy
import gzip
import json
import os
from pathlib import Path
import struct
import tempfile
import unittest
from unittest import mock

import mm8013_ktz_consumer as consumer
import test_cpufreq_bwmon_bundle as bwmon
import test_cpufreq_qce_hash_bundle as hash22
import test_usb_consumer as usb
import test_qce_native_hash_probe as af

SID = 0x592  # Explicit authored software-model input, not a hardware route measurement.


def dummy_elf():
    raw = bytearray(64)
    raw[:6] = b"\x7fELF\x02\x01"
    struct.pack_into("<HH", raw, 16, 2, 183)
    struct.pack_into("<Q", raw, 24, 0x400000)
    return bytes(raw)


def input_fixture(root, probe=None):
    """Existing format-only signed-cohort fixture; no CMS or kernel qualification."""
    record, pin = bwmon.fixture(root)
    usb_plan = consumer.usb_module_plan(record, native_qce_bwmon=True)
    plan = consumer.native_qbw_plan(record, usb_plan)
    return record, pin, usb_plan, plan, consumer.native_qbw_elf(dummy_elf() if probe is None else probe)


def serial_fixture(usb_plan, plan, pin, probe):
    rows = usb.serial_fixture(usb_plan, pin).replace(
        b"module_profile=usb21-v1", b"module_profile=usb-qce-hash-bwmon23-v1").decode("ascii").splitlines()
    def emit(kind, **values):
        rows.append(consumer.NATIVE_QBW_MARKER + "record=" + kind + " " +
                    " ".join(key + "=" + str(value) for key, value in values.items()))
    emit("configuration", manifest_sha256=pin, plan_sha256=plan["sha256"],
         probe_sha256=probe["sha256"], module_count=len(plan["modules"]))
    for index, row in enumerate(plan["modules"]):
        emit("module", index=index, name=row["name"], filename=row["filename"],
             sha256=row["identity"]["sha256"], open_rc=0, load_rc=0, close_rc=0)
    paths = ("1dc4000.dma-controller", "1dfa000.crypto", "9091000.pmu", "90b6400.pmu")
    for index, (role, node, driver, module, _, _) in enumerate(consumer.NATIVE_QBW_PROVIDERS):
        emit("provider", index=index, role=role, rc=1, owner_rc=1 if module else -2)
        for key, value in (
            ("path", "/sys/devices/platform/soc@0/" + paths[index]),
            ("node", "/sys/firmware/devicetree/base" + node),
            ("driver", "/sys/bus/platform/drivers/" + driver),
            ("module", "/sys/module/" + module if module else "builtin")):
            emit("identity", role=role, key=key, value=value)
    emit("window", started_ns=100, completed_ns=200, attempts=1)
    emit("spawn", pid=41)
    # The actual independent parser is reused. No copied success validator.
    rows.extend(af.encode(af.fixture()).decode("ascii").splitlines())
    emit("process", pid=41, wait_rc=41, status=0, exited=1, exit_code=0, signal=0, attempts=1)
    emit("result", module_count=len(plan["modules"]), providers=4)
    return ("\n".join(rows) + "\n").encode("ascii")


def config():
    return consumer.native_qbw_configuration(True, consumer.CPUFREQ_PROFILE,
        usb=True, ufs=True, model_inputs=True, sid=SID)


def dt_fixture():
    nodes = {"/": {}, "/soc@0": {}}
    for _, node, _, _, compatibles, (address, size) in consumer.NATIVE_QBW_PROVIDERS:
        nodes[node] = {"compatible": ("\0".join(compatibles) + "\0").encode("ascii"),
                       "reg": struct.pack(">4I", 0, address, 0, size)}
    smmu = "/soc@0/iommu@15000000"
    ph = struct.pack(">I", 100)
    nodes[smmu] = {"#iommu-cells": struct.pack(">I", 2), "phandle": ph}
    bam, qce = (row[1] for row in consumer.NATIVE_QBW_PROVIDERS[:2])
    streams = b"".join(ph + struct.pack(">II", value, mask) for value, mask in consumer.NATIVE_QBW_SIDS)
    nodes[bam].update(iommus=streams, phandle=struct.pack(">I", 101),
                      **{"qcom,controlled-remotely": b""})
    nodes[qce].update(iommus=streams, dmas=struct.pack(">4I", 101, 4, 101, 5),
                      **{"dma-names": b"rx\0tx\0"})
    return nodes, lambda raw: [x.decode("ascii") for x in raw.split(b"\0") if x]


class NativeQceBwmonTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.bundle = self.root / "bundle"
        self.bundle.mkdir()
        self.record, self.pin, self.usb, self.plan, self.probe = input_fixture(self.bundle)
        self.raw = serial_fixture(self.usb, self.plan, self.pin, self.probe)

    def parse(self, raw=None, plan=None):
        return consumer.validate_native_qbw_log(
            self.raw if raw is None else raw, self.plan if plan is None else plan,
            self.usb, self.pin, self.probe)

    def test_default_and_three_input_only_cohorts_remain_closed(self):
        self.assertIsNone(consumer.native_qbw_configuration(
            False, consumer.PROFILE, usb=False, ufs=False, model_inputs=False))
        for options in ({}, {"usb_reference": True}, {"qce_hash_inputs": True}):
            with self.subTest(options=options), self.assertRaises(ValueError):
                consumer.cpufreq_bundle_record(self.record, **options)
        with self.assertRaises(ValueError):
            consumer.usb_module_plan(self.record)
        self.assertEqual(len(consumer.cpufreq_bundle_record(self.record, bwmon_inputs=True)), 29)
        legacy_dir = self.root / "usb"; legacy_dir.mkdir()
        legacy, pin = usb.bundle_fixture(legacy_dir)
        plan = consumer.usb_module_plan(legacy)
        header = consumer.usb_module_header(plan, pin)
        self.assertNotIn(b"CONSUMER_USB_MODULE_PROFILE", header)
        self.assertTrue(header.startswith(b"/* Generated from the externally pinned same-build USB21"))

    def test_mode_requires_typed_flags_and_explicit_allowed_sid(self):
        self.assertEqual(config()["qce_smmu_sid"], SID)
        for values in (
            {"sid": None}, {"sid": True}, {"sid": -1}, {"sid": 0x8000}, {"sid": 0},
            {"enabled": 1}, {"usb": False}, {"ufs": False}, {"model_inputs": False},
            {"profile": consumer.PROFILE}):
            args = dict(enabled=True, profile=consumer.CPUFREQ_PROFILE, usb=True, ufs=True,
                        model_inputs=True, sid=SID)
            args.update(values)
            with self.subTest(values=values), self.assertRaises(ValueError):
                consumer.native_qbw_configuration(**args)
        with self.assertRaises(ValueError):
            consumer.native_qbw_configuration(False, consumer.PROFILE, usb=False, ufs=False,
                                              model_inputs=False, sid=SID)

    def test_build_run_mode_cannot_silently_downgrade_or_change_sid(self):
        record = {"native_qce_bwmon_configuration": config(), "native_qce_bwmon_plan": self.plan,
                  "native_qce_bwmon_header": {}, "native_qce_bwmon_probe": self.probe,
                  "native_qce_bwmon_sources": {}, "native_qce_bwmon_dt": {}}
        self.assertEqual(consumer.bind_native_qbw(
            True, consumer.CPUFREQ_PROFILE, record, usb=True, ufs=True, model_inputs=True, sid=SID), config())
        for enabled, sid, candidate in (
            (False, None, record), (True, 0x598, record),
            (True, SID, {k: v for k, v in record.items() if k != "native_qce_bwmon_probe"})):
            with self.subTest(enabled=enabled, sid=sid), self.assertRaises(ValueError):
                consumer.bind_native_qbw(enabled, consumer.CPUFREQ_PROFILE, candidate,
                                        usb=True, ufs=True, model_inputs=True, sid=sid)

    def test_actual_dependency_graph_is_segmented_after_usb_roots(self):
        names = [r["name"] for r in self.usb["modules"]]
        self.assertTrue(5 <= len(names) <= 21)
        self.assertEqual(self.plan["usb_module_count"], len(names))
        for row in self.plan["modules"]:
            self.assertEqual(row["dependency_mask"], sum(1 << names.index(dep) for dep in row["depends"]))
            self.assertLessEqual(set(row["depends"]), set(names))
            names.append(row["name"])
        self.assertIn("qcrypto", names)
        self.assertIn("icc_bwmon", names)
        self.assertNotIn("tb371fc_ktz8866", names)
        self.assertLessEqual(len(names), 23)

    def test_dependency_cycles_unknown_normalized_duplicates_and_ktz_preload_reject(self):
        for deps in (["qcrypto"], ["no_such_module"], ["aux_bridge", "aux-bridge"],
                     ["tb371fc_ktz8866"]):
            candidate = copy.deepcopy(self.record)
            next(r for r in candidate["modules"] if r["name"] == "qcrypto")["depends"] = deps
            with self.subTest(deps=deps), self.assertRaises(ValueError):
                usb_plan = consumer.usb_module_plan(candidate, native_qce_bwmon=True)
                consumer.native_qbw_plan(candidate, usb_plan)

    def test_header_recomputes_masks_and_keeps_no_arbitrary_c_tokens(self):
        header = consumer.native_qbw_header(self.plan, self.usb, self.pin, self.probe)
        self.assertIn(self.pin.encode(), header)
        self.assertIn(self.probe["sha256"].encode(), header)
        for key, value in (("qce_required_mask", 0), ("bwmon_required_mask", True)):
            candidate = copy.deepcopy(self.plan); candidate[key] = value
            candidate["sha256"] = consumer.sha(json.dumps(
                {k: v for k, v in candidate.items() if k != "sha256"},
                sort_keys=True, separators=(",", ":")).encode("ascii"))
            with self.subTest(key=key), self.assertRaises(ValueError):
                consumer.native_qbw_header(candidate, self.usb, self.pin, self.probe)
        for bad in (dict(self.probe, bytes=True), dict(self.probe, sha256='";inject'),
                    dict(self.probe, extra="field")):
            with self.assertRaises(ValueError):
                consumer.native_qbw_header(self.plan, self.usb, self.pin, bad)

    def test_archive_keeps23_modules_and_probe_in_original_initramfs(self):
        original = gzip.decompress((consumer.EVIDENCE / "round17-initramfs.cpio.gz").read_bytes())
        modules = {name: (self.bundle / "modules" / name).read_bytes() for name in consumer.BWMON_MODULES}
        raw = consumer.replace_native_qbw_payloads(original, b"authored-init", modules, dummy_elf())
        entries = consumer.parse_newc(raw)
        self.assertEqual(len([n for n, _, _ in entries if n.endswith(".ko")]), 23)
        probe = [(fields, data) for n, fields, data in entries if n == consumer.NATIVE_QBW_PROBE]
        self.assertEqual(len(probe), 1)
        self.assertEqual((probe[0][0][1], probe[0][1]), (0o100755, dummy_elf()))
        extra = {consumer.NATIVE_QBW_PROBE, "lib/modules/qcrypto.ko", "lib/modules/icc-bwmon.ko"}
        previous = consumer.parse_newc(consumer.replace_usb_cpufreq_payloads(
            original, b"authored-init", {n: modules[n] for n in consumer.USB_MODULES}))
        self.assertEqual([r for r in entries if r[0] not in extra], previous)
        modules.pop("qcrypto.ko")
        with self.assertRaises(ValueError):
            consumer.replace_native_qbw_payloads(original, b"x", modules, dummy_elf())

    def test_builtin_bam_and_both_modular_provider_inputs_are_required(self):
        _, raw = consumer.read_cpufreq_bundle(self.bundle, self.pin, bwmon_inputs=True)
        consumer.check_native_qbw_kernel(raw)
        for changed in (
            dict(raw, config=raw["config"].replace(b"CONFIG_QCOM_BAM_DMA=y", b"CONFIG_QCOM_BAM_DMA=m")),
            dict(raw, **{"modules.builtin": raw["modules.builtin"].replace(b"drivers/dma/qcom/bam_dma.ko", b"other.ko")})):
            with self.assertRaises(ValueError):
                consumer.check_native_qbw_kernel(changed)

    def test_dt_binds_four_enabled_nodes_dma_channels_and_streams(self):
        nodes, strings = dt_fixture()
        with mock.patch.object(consumer, "read_dtb", return_value=(nodes, strings)):
            result = consumer.check_native_qbw_dtb(Path("fixture"), SID)
        self.assertEqual(len(result["providers"]), 4)
        self.assertFalse(result["hardware_properties_modified"])
        for node, key, value in (
            (consumer.NATIVE_QBW_PROVIDERS[1][1], "dmas", struct.pack(">4I", 101, 5, 101, 4)),
            (consumer.NATIVE_QBW_PROVIDERS[0][1], "iommus", b""),
            (consumer.NATIVE_QBW_PROVIDERS[2][1], "status", b"disabled\0")):
            changed = copy.deepcopy(nodes); changed[node][key] = value
            with self.subTest(key=key), mock.patch.object(consumer, "read_dtb", return_value=(changed, strings)), \
                 self.assertRaises(ValueError):
                consumer.check_native_qbw_dtb(Path("fixture"), SID)

    def test_command_adds_only_three_machine_properties_with_explicit_sid(self):
        options = dict(profile=consumer.CPUFREQ_PROFILE, pdc_trace=Path("/private/trace"),
                       tsens_configuration={"provenance": "synthetic", "version_word": 0x20030000, "temperature_millicelsius": 25000,
                                            "boot_enable_mask": 0xffff},
                       ufs_disk=Path("/private/ufs"), usb_reference=True, usb_model_input=Path("/private/seed"))
        old = consumer.command(Path("/qemu"), Path("/inputs"), **options)
        new = consumer.command(Path("/qemu"), Path("/inputs"), **options,
                               native_qce_bwmon=True, native_qce_smmu_sid=SID)
        position = old.index("-machine") + 1
        self.assertEqual(new[:position], old[:position])
        self.assertEqual(new[position+1:], old[position+1:])
        self.assertEqual(new[position], old[position] +
                         ",qce-native-hash-reference=on,qce-sha256-reference-sid=1426,bwmon-control-plane=on")
        self.assertEqual(consumer.usb_model_input_descriptors((3, 4, 5, 6, 7, 8), 9), tuple(range(3, 10)))
        with self.assertRaises(ValueError):
            consumer.command(Path("/qemu"), Path("/inputs"), **options, native_qce_bwmon=True)

    def test_native_records_keep_probe_parent_worker_and_binding_distinct(self):
        result = self.parse()
        self.assertTrue(result["qce_checks_passed"])
        self.assertTrue(result["bwmon_checks_passed"])
        self.assertEqual(result["parent"]["pid"], 41)
        self.assertEqual(result["probe"]["worker"]["pid"], 42)
        self.assertEqual(result["probe"]["worker"]["parent_pid"], 41)
        self.assertFalse(result["probe"]["parent_process_exit_observed"])
        self.assertFalse(result["probe"]["external_manifest_linked"])
        self.assertFalse(result["dma_trace_observed"])
        self.assertFalse(result["bwmon_governor_loop_qualified"])

    def test_crlf_native_serial_preserves_raw_identity_and_rejects_other_controls(self):
        expected = self.parse()
        raw = self.raw.replace(b"\n", b"\r\n")
        result = self.parse(raw)
        for key in ("record_count", "modules", "providers", "window", "parent",
                    "qce_checks_passed", "bwmon_checks_passed"):
            self.assertEqual(result[key], expected[key])
        self.assertTrue(result["qce_checks_passed"])
        self.assertTrue(result["bwmon_checks_passed"])
        self.assertTrue(result["probe"]["verification_completed"])
        self.assertEqual(result["probe"]["records"], expected["probe"]["records"])
        self.assertEqual(result["probe"]["serial"],
                         {"bytes": len(raw), "sha256": consumer.sha(raw),
                          "line_count": raw.count(b"\n")})
        self.assertNotEqual(result["probe"]["serial"], expected["probe"]["serial"])
        row = (consumer.NATIVE_QBW_MARKER.encode() +
               b"record=window started_ns=100 completed_ns=200 attempts=1")
        source = row + b"\r\n"
        self.assertEqual(raw.count(source), 1)
        cases = [
            ("embedded-cr", row.replace(b"started_ns=", b"started_\rns=") + b"\r\n"),
            ("double-cr", row + b"\r\r\n"),
        ]
        cases.extend(
            (f"control-{value:02x}", row.replace(
                b"started_ns=", b"started_" + bytes((value,)) + b"ns=") + b"\r\n")
            for value in (0, 9, 11, 12, 27, 31, 127))
        for label, changed in cases:
            with self.subTest(label=label), self.assertRaisesRegex(ValueError, "malformed native record"):
                self.parse(raw.replace(source, changed, 1))

    def test_outer_wait_failure_does_not_fabricate_qce_success_or_suppress_bwmon(self):
        changed = self.raw.replace(
            b"record=process pid=41 wait_rc=41 status=0 exited=1 exit_code=0 signal=0 attempts=1",
            b"record=process pid=41 wait_rc=41 status=256 exited=1 exit_code=1 signal=0 attempts=1")
        result = self.parse(changed)
        self.assertFalse(result["qce_checks_passed"])
        self.assertTrue(result["bwmon_checks_passed"])
        with self.assertRaises(ValueError):
            self.parse(self.raw.replace(b"record=spawn pid=41", b"record=spawn pid=44"))
        with self.assertRaises(ValueError):
            self.parse(self.raw.replace(b"wait_rc=41 status=0", b"wait_rc=42 status=0"))

    def test_missing_bwmon_binding_preserves_independent_qce_vectors(self):
        changed = self.raw.replace(
            b"record=provider index=2 role=llcc_bwmon rc=1 owner_rc=1",
            b"record=provider index=2 role=llcc_bwmon rc=0 owner_rc=-125")
        result = self.parse(changed)
        self.assertTrue(result["qce_checks_passed"])
        self.assertFalse(result["bwmon_checks_passed"])
        with self.assertRaises(ValueError):
            self.parse(self.raw.replace(b"role=qce key=module value=/sys/module/qcrypto",
                                       b"role=qce key=module value=/sys/module/other"))

    def test_failed_native_dependency_or_duplicate_record_is_rejected(self):
        expected = self.plan["modules"][-1]
        needle = ("sha256=" + expected["identity"]["sha256"] + " open_rc=0 load_rc=0 close_rc=0").encode()
        changed = self.raw.replace(needle, needle.replace(b"load_rc=0", b"load_rc=-8"))
        with self.assertRaises(ValueError):
            self.parse(changed)  # Existing standalone spawn is inconsistent with failed qcrypto load.
        with self.assertRaises(ValueError):
            self.parse(self.raw + self.raw.splitlines()[-1] + b"\n")
        with self.assertRaises(ValueError):
            self.parse(self.raw.replace(self.pin.encode(), b"0"*64, 1))

    def test_current_named_input_inode_and_content_are_rechecked(self):
        source = self.root / "source"
        source.write_bytes(b"retained source\n")
        wanted = consumer.identity(source)
        capture = consumer.native_qbw_snapshot(source, wanted)
        self.assertEqual(consumer.native_qbw_snapshot(source, wanted), capture)
        replacement = self.root / "replacement"
        replacement.write_bytes(source.read_bytes())
        os.replace(replacement, source)
        self.assertNotEqual(consumer.native_qbw_snapshot(source, wanted), capture)
        source.write_bytes(b"changed\n")
        with self.assertRaises(ValueError):
            consumer.native_qbw_snapshot(source, wanted)

    def test_child_retention_preserves_total_l3_failure_and_late_rejection(self):
        _, bundle_raw = consumer.read_cpufreq_bundle(self.bundle, self.pin, bwmon_inputs=True)
        serial = self.root / "serial.log"; serial.write_bytes(self.raw)
        observations = {"serial": consumer.read_observation_snapshot(
            serial, consumer.PDC_TRACE_MAX_BYTES, "fixture serial")}
        capture = {}
        parser = consumer.HERE / "qce_native_hash_probe.py"
        capture[str(parser)] = consumer.native_qbw_snapshot(parser, consumer.identity(parser))
        for index in range(7):
            path = self.root / ("input" + str(index)); path.write_bytes(("input" + str(index)).encode())
            capture[str(path)] = consumer.native_qbw_snapshot(path, consumer.identity(path))
        def retain():
            record = {"error": "selected CPU transition lacks derived L3 request",
                      "guest_checks_completed": False}
            consumer.retain_native_qbw(record, observations, serial, True, self.plan, self.usb,
                self.pin, self.probe, self.bundle, bundle_raw, capture)
            return record
        result = retain()
        self.assertTrue(result["qce_native_hash"]["passed"])
        self.assertTrue(result["bwmon_native"]["passed"])
        self.assertFalse(result["guest_checks_completed"])
        self.assertEqual(result["error"], "selected CPU transition lacks derived L3 request")
        changed = self.root / "input6"; changed.write_bytes(b"changed")
        result = retain()
        self.assertFalse(result["qce_native_hash"]["passed"])
        self.assertFalse(result["bwmon_native"]["passed"])
        self.assertFalse(result["qce_native_hash"]["retained_inputs_verified"])
        self.assertEqual(result["error"], "selected CPU transition lacks derived L3 request")

    def test_source_or_serial_retention_failure_never_promotes_a_child(self):
        _, bundle_raw = consumer.read_cpufreq_bundle(self.bundle, self.pin, bwmon_inputs=True)
        serial = self.root / "serial.log"; serial.write_bytes(self.raw)
        observations = {"serial": consumer.read_observation_snapshot(
            serial, consumer.PDC_TRACE_MAX_BYTES, "fixture serial")}
        capture = {}
        parser = consumer.HERE / "qce_native_hash_probe.py"
        capture[str(parser)] = consumer.native_qbw_snapshot(parser, consumer.identity(parser))
        for index in range(7):
            path = self.root / ("retained" + str(index)); path.write_bytes(str(index).encode())
            capture[str(path)] = consumer.native_qbw_snapshot(path, consumer.identity(path))
        for verified, changed in ((False, False), (True, True)):
            serial.write_bytes(self.raw + (b"late\n" if changed else b""))
            record = {"guest_checks_completed": False}
            consumer.retain_native_qbw(record, observations, serial, verified, self.plan, self.usb,
                self.pin, self.probe, self.bundle, bundle_raw, capture)
            self.assertFalse(record["qce_native_hash"]["passed"])
            self.assertFalse(record["bwmon_native"]["passed"])
            self.assertFalse(record["guest_checks_completed"])


    def test_exec_failure_is_observed_without_borrowing_worker_success(self):
        lines = [line for line in self.raw.splitlines() if af.MARKER not in line]
        position = next(i for i, line in enumerate(lines) if b"record=spawn pid=41" in line)
        lines.insert(position, consumer.NATIVE_QBW_MARKER.encode() + b"record=exec_failure pid=41 rc=-2")
        raw = b"\n".join(lines) + b"\n"
        raw = raw.replace(
            b"record=process pid=41 wait_rc=41 status=0 exited=1 exit_code=0 signal=0 attempts=1",
            b"record=process pid=41 wait_rc=41 status=32512 exited=1 exit_code=127 signal=0 attempts=1")
        result = self.parse(raw)
        self.assertFalse(result["qce_checks_passed"])
        self.assertTrue(result["bwmon_checks_passed"])
        self.assertFalse(result["probe"]["verification_completed"])
        with self.assertRaises(ValueError):
            self.parse(raw.replace(b"exec_failure pid=41", b"exec_failure pid=42"))

    def test_reaped_success_rejects_zero_wait_attempts_while_unstarted_preserves_bwmon(self):
        with self.assertRaisesRegex(ValueError, "wait"):
            self.parse(self.raw.replace(
                b"record=process pid=41 wait_rc=41 status=0 exited=1 exit_code=0 signal=0 attempts=1",
                b"record=process pid=41 wait_rc=41 status=0 exited=1 exit_code=0 signal=0 attempts=0"))
        # Unstarted QCE (provider missing -> pid=-125, wait_rc=-125, attempts=0) keeps BWMON independent.
        unstarted_lines = [line for line in self.raw.splitlines() if af.MARKER not in line]
        unstarted = (b"\n".join(unstarted_lines) + b"\n")
        unstarted = unstarted.replace(
            b"record=provider index=1 role=qce rc=1 owner_rc=1",
            b"record=provider index=1 role=qce rc=0 owner_rc=-125")
        unstarted = unstarted.replace(b"record=spawn pid=41", b"record=spawn pid=-125")
        unstarted = unstarted.replace(
            b"record=process pid=41 wait_rc=41 status=0 exited=1 exit_code=0 signal=0 attempts=1",
            b"record=process pid=0 wait_rc=-125 status=0 exited=0 exit_code=0 signal=0 attempts=0")
        result = self.parse(unstarted)
        self.assertFalse(result["qce_checks_passed"])
        self.assertTrue(result["bwmon_checks_passed"])
        self.assertEqual(result["parent"]["attempts"], 0)

    def test_probe_records_must_fall_between_window_and_process_allowing_spawn_race(self):
        lines = self.raw.splitlines()
        probe_lines = [line for line in lines if af.MARKER in line]
        non_probe = [line for line in lines if af.MARKER not in line]
        self.assertEqual(len(probe_lines), 61)
        window_idx = next(i for i, line in enumerate(non_probe) if b"record=window " in line)
        spawn_idx = next(i for i, line in enumerate(non_probe) if b"record=spawn " in line)
        process_idx = next(i for i, line in enumerate(non_probe) if b"record=process " in line)
        # Moving the 61 probe records after process or before window must fail closed.
        after_process = non_probe[:process_idx + 1] + probe_lines + non_probe[process_idx + 1:]
        with self.assertRaisesRegex(ValueError, "outside the outer wait window"):
            self.parse(b"\n".join(after_process) + b"\n")
        before_window = non_probe[:window_idx] + probe_lines + non_probe[window_idx:]
        with self.assertRaisesRegex(ValueError, "outside the outer wait window"):
            self.parse(b"\n".join(before_window) + b"\n")
        # Legitimate clone/spawn race: child emits probe records after window before parent logs spawn.
        race = (non_probe[:spawn_idx] + probe_lines[:5] + [non_probe[spawn_idx]] +
                probe_lines[5:] + non_probe[spawn_idx + 1:])
        raced = self.parse(b"\n".join(race) + b"\n")
        self.assertTrue(raced["qce_checks_passed"])
        self.assertTrue(raced["bwmon_checks_passed"])


if __name__ == "__main__":
    unittest.main()
