#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Authored input/namespace tests, never captured firmware or guest evidence.

The default public API runs the real same-N consumer packer. Positive firmware
I/O and append cases call private generic primitives with conspicuously synthetic
bytes and identities. The public fixed-identity API must reject those bytes.
No production identity table, firmware path, source gate or validator is patched.
Only an owned copy of public sources is selected for late-source mutation tests.
"""
import copy
import json
import os
from pathlib import Path
import shutil
import stat
import tempfile
import unittest
from unittest import mock

import mm8013_ktz_consumer as consumer
import native_venus_firmware_inputs as firmware
import test_native_venus_runtime as runtime


def authored_newc(entries):
    """Encode owned tuples; no historical archive or firmware file is opened."""
    output = bytearray()
    for name, fields, data in entries:
        fields = list(fields)
        fields[6], fields[11] = len(data), len(name.encode("ascii")) + 1
        output += b"070701" + b"".join(f"{value:08x}".encode("ascii") for value in fields)
        output += name.encode("ascii") + b"\0"
        output += b"\0" * (-len(output) % 4)
        output += data
        output += b"\0" * (-len(output) % 4)
    return bytes(output)


def entry(name, data=b"", mode=0o040755, inode=1):
    return name, [inode, mode, 0, 0, 1, 0, len(data), 0, 0, 0, 0, len(name) + 1, 0], data


def authored_skeleton():
    entries = [
        entry("lib", mode=0o040750, inode=1),
        entry("lib/modules", mode=0o040700, inode=2),
        entry("init", b"AUTHORED OLD PID1; NEVER EXECUTED\n", 0o100751, 3),
        entry("lib/firmware", inode=4),
        entry("lib/firmware/qcom", inode=5),
        entry("lib/firmware/qcom/vpu-1.0", inode=6),
        entry("lib/firmware/qcom/vpu-1.0/venus.mbn",
              b"SYNTHETIC UNRELATED OLD PATH; NOT STOCK FIRMWARE\n", 0o100600, 7),
    ]
    entries.extend(entry("lib/modules/" + name, b"AUTHORED OLD ABI " + name.encode(),
                         0o100640, 10 + index)
                   for index, name in enumerate(consumer.CPUFREQ_MODULES))
    entries.append(entry("TRAILER!!!", mode=0, inode=0))
    return authored_newc(entries)


def synthetic_inputs():
    payloads = {name: ("SYNTHETIC-FIRMWARE-TRANSPORT-FIXTURE:" + name + "\n").encode("ascii")
                for name, _, _, _ in firmware._FILES}
    policy = tuple((name, len(payloads[name]), consumer.sha(payloads[name]), target)
                   for name, _, _, target in firmware._FILES)
    return payloads, policy


class NativeVenusFirmwareInputTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.bundle = self.root / "authored-public-module-bundle"
        _, self.pin = runtime.make_bundle(self.bundle)
        self.summary, raw = consumer.read_cpufreq_bundle(self.bundle, self.pin, **runtime.fixture.OPTIONS)
        self.record = json.loads(raw["bundle.json"])
        self.plan = consumer.native_venus_root_plan(self.record, self.pin)
        self.init = runtime.native.dummy_elf()
        self.probe = runtime.native.dummy_elf()
        self.modules = {name: raw["modules/" + name]
                        for name in self.record["venus_core_inputs"]["selection"]["resolved_modules"]}
        self.original = authored_skeleton()
        self.args = (self.original, self.init, self.modules, self.probe,
                     self.record, self.plan, self.pin)
        self.base = consumer.replace_native_venus_payloads(*self.args)
        self.synthetic, self.policy = synthetic_inputs()

    def directory(self, name):
        path = self.root / name
        path.mkdir()
        for filename, raw in self.synthetic.items():
            (path / filename).write_bytes(raw)
        return path

    def owned_sources(self, name):
        root = self.root / name
        root.mkdir()
        for relative, _, _ in firmware._SOURCE_IDENTITIES:
            target = root / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes((firmware.REPO / relative).read_bytes())
        return root

    def test_fixed_contract_matches_both_public_records_and_current_dt_source(self):
        contract = firmware.native_venus_firmware_contract()
        self.assertEqual((contract["source_captured_venus_files"], contract["selected_loader_files"],
                          contract["total_bytes"]), (13, 11, 937888))
        self.assertEqual(sum(row["bytes"] for row in contract["files"]), 937888)
        self.assertFalse(contract["stock_unix_modes_observed"])
        self.assertFalse(contract["input_bytes_observed"])
        self.assertTrue(all(contract[key] is False for key in firmware._FALSE))
        sources = firmware._capture_sources()
        firmware._verify_sources(sources)
        bundle = json.loads((firmware.REPO / firmware._SOURCE_IDENTITIES[0][0]).read_bytes())
        staging = json.loads((firmware.REPO / firmware._SOURCE_IDENTITIES[1][0]).read_bytes())
        captured = {row["source_path"].rsplit("/", 1)[1]: row
                    for row in bundle["off_device_receipt"]["source_manifest"]["files"]
                    if row["group"] == "venus"}
        self.assertEqual(len(captured), 13)
        self.assertEqual(set(captured) - set(firmware._NAMES), {"venus.b00", "venus.b01"})
        for row in contract["files"]:
            observed = captured[row["source_basename"]]
            self.assertEqual((observed["size_bytes"], observed["sha256"]),
                             (row["bytes"], row["sha256"]))
            self.assertIs(observed["regular_file"], True)
            self.assertIs(observed["symlink"], False)
        for variant in ("canonical-elf", "canonical-mdt"):
            rows = [row for row in staging["build"]["staging_outputs"][variant]["manifest"]["files"]
                    if row["component"] == "venus"]
            self.assertEqual(len(rows), 11)
            for row in rows:
                name = row["source_path"].rsplit("/", 1)[1]
                wanted = next(item for item in contract["files"] if item["source_basename"] == name)
                self.assertEqual((row["size_bytes"], row["sha256"]),
                                 (wanted["bytes"], wanted["sha256"]))
                basename = row["destination"].rsplit("/", 1)[1]
                self.assertEqual(wanted["archive_path"], firmware.TARGET_DIRECTORY + "/" + basename)
        dt = (firmware.REPO / firmware._SOURCE_IDENTITIES[2][0]).read_text()
        self.assertIn('firmware-name = "qcom/sm8250/lenovo/tb371fc/venus.mbn";', dt)
        self.assertLess(len(json.dumps(contract).encode("ascii")), firmware.MAX_REPORT_BYTES)

    def test_default_off_is_the_real_consumer_archive_without_new_io_or_receipt(self):
        before_record, before_plan = copy.deepcopy(self.record), copy.deepcopy(self.plan)
        original_packer = consumer.replace_native_venus_payloads
        with mock.patch.object(firmware, "_capture_sources", side_effect=AssertionError("new source I/O")), \
                mock.patch.object(firmware, "_read_directory", side_effect=AssertionError("firmware I/O")), \
                mock.patch.object(consumer, "replace_native_venus_payloads", wraps=original_packer) as packer:
            actual, receipt = firmware.build_native_venus_firmware_archive(*self.args)
            self.assertEqual(actual, self.base)
            self.assertIsNone(receipt)
            self.assertIsNone(firmware.check_native_venus_firmware_archive(actual, *self.args))
            with self.assertRaisesRegex(ValueError, "unselected firmware receipt"):
                firmware.check_native_venus_firmware_archive(actual, *self.args, receipt={})
            self.assertEqual(packer.call_count, 3)
        self.assertEqual(self.record, before_record)
        self.assertEqual(self.plan, before_plan)
        self.assertEqual(len(self.modules), 32)
        self.assertEqual(len([path for path in self.bundle.rglob("*") if path.is_file()]), 39)

    def test_fixed_public_api_rejects_synthetic_bytes_and_non_n32_selection(self):
        directory = self.directory("not-real-stock-inputs")
        self.assertNotEqual(self.policy[0][2], firmware._FILES[0][2])
        with self.assertRaisesRegex(ValueError, "firmware input size differs"):
            firmware.build_native_venus_firmware_archive(*self.args, firmware_directory=directory)
        sized = self.root / "synthetic-zero-filled-recorded-sizes"
        sized.mkdir()
        for name, size, _, _ in firmware._FILES:
            (sized / name).write_bytes(b"\0" * size)
        with self.assertRaisesRegex(ValueError, "identity or named inode differs"):
            firmware.build_native_venus_firmware_archive(*self.args, firmware_directory=sized)
        with self.assertRaisesRegex(ValueError, "explicit Path"):
            firmware.build_native_venus_firmware_archive(*self.args, firmware_directory=False)
        other = self.root / "authored-n30-bundle"
        _, pin = runtime.make_bundle(other, helper_count=1)
        _, raw = consumer.read_cpufreq_bundle(other, pin, **runtime.fixture.OPTIONS)
        record = json.loads(raw["bundle.json"])
        plan = consumer.native_venus_root_plan(record, pin)
        modules = {name: raw["modules/" + name]
                   for name in record["venus_core_inputs"]["selection"]["resolved_modules"]}
        with self.assertRaisesRegex(ValueError, "unchanged admitted N32"), \
                mock.patch.object(firmware, "_fixed_inputs", side_effect=AssertionError("premature I/O")):
            firmware.build_native_venus_firmware_archive(
                self.original, self.init, modules, self.probe, record, plan, pin,
                firmware_directory=directory)

    def test_synthetic_directory_scan_reads_complete_inventory_twice_and_retains_named_files(self):
        directory = self.directory("synthetic-read")
        real_names = firmware._directory_names
        with mock.patch.object(firmware, "_directory_names", wraps=real_names) as scans:
            payloads, capture = firmware._read_directory(directory, self.policy)
            self.assertEqual(payloads, self.synthetic)
            self.assertEqual(set(capture["files"]), set(self.synthetic))
            self.assertEqual(scans.call_count, 2)
            firmware._verify_directory(directory, self.policy, payloads, capture)
            self.assertEqual(scans.call_count, 4)
        self.assertEqual(len({(row["stat"]["st_dev"], row["stat"]["st_ino"])
                              for row in capture["files"].values()}), 11)
        self.assertTrue(all(row["stat"]["st_nlink"] == 1 for row in capture["files"].values()))

    def test_synthetic_directory_rejects_missing_extra_types_links_and_parent_aliases(self):
        name = firmware._NAMES[0]
        cases = ("missing", "extra", "directory", "symlink", "hardlink", "fifo", "digest")
        for case in cases:
            with self.subTest(case=case):
                directory = self.directory("bad-" + case)
                leaf = directory / name
                if case == "missing":
                    leaf.unlink()
                elif case == "extra":
                    (directory / "venus.b00").write_bytes(b"SYNTHETIC EXTRA")
                elif case == "directory":
                    leaf.unlink(); leaf.mkdir()
                elif case == "symlink":
                    leaf.unlink(); leaf.symlink_to(directory / firmware._NAMES[1])
                elif case == "hardlink":
                    owned = self.root / "synthetic-external-link-target"
                    owned.write_bytes(self.synthetic[name])
                    leaf.unlink(); os.link(owned, leaf)
                elif case == "fifo":
                    leaf.unlink(); os.mkfifo(leaf)
                else:
                    raw = leaf.read_bytes()
                    leaf.write_bytes(b"X" + raw[1:])
                with self.assertRaises(ValueError):
                    firmware._read_directory(directory, self.policy)
        real = self.directory("real-synthetic-directory")
        alias = self.root / "symlink-root"
        alias.symlink_to(real, target_is_directory=True)
        with self.assertRaises(ValueError):
            firmware._read_directory(alias, self.policy)
        parent = self.root / "real-parent"
        parent.mkdir()
        nested = parent / "nested"
        nested.mkdir()
        for filename, raw in self.synthetic.items():
            (nested / filename).write_bytes(raw)
        alias_parent = self.root / "symlink-parent"
        alias_parent.symlink_to(parent, target_is_directory=True)
        for path in (alias_parent / "nested", parent / ".." / real.name):
            with self.subTest(path=path.name), self.assertRaises(ValueError):
                firmware._read_directory(path, self.policy)

    def test_synthetic_final_retention_rejects_bytes_inode_mode_inventory_and_root_replacement(self):
        name = firmware._NAMES[0]
        for case in ("bytes", "inode", "mode", "extra", "root"):
            with self.subTest(case=case):
                directory = self.directory("late-" + case)
                payloads, capture = firmware._read_directory(directory, self.policy)
                leaf = directory / name
                if case == "bytes":
                    leaf.write_bytes(b"X" + self.synthetic[name][1:])
                elif case == "inode":
                    replacement = self.root / "replacement-file"
                    replacement.write_bytes(self.synthetic[name])
                    os.replace(replacement, leaf)
                elif case == "mode":
                    leaf.chmod(stat.S_IMODE(leaf.stat().st_mode) ^ 0o020)
                elif case == "extra":
                    (directory / "extra").write_bytes(b"SYNTHETIC")
                else:
                    moved = self.root / "moved-original-root"
                    directory.rename(moved)
                    shutil.copytree(moved, directory)
                with self.assertRaises(ValueError):
                    firmware._verify_directory(directory, self.policy, payloads, capture)

    def test_synthetic_append_is_deterministic_and_preserves_every_old_tuple(self):
        first, directories = firmware._append_firmware_payloads(self.base, self.synthetic)
        second, same = firmware._append_firmware_payloads(self.base, dict(reversed(list(self.synthetic.items()))))
        self.assertEqual(first, second)
        self.assertEqual(directories, same)
        old = consumer.parse_newc(self.base)
        new = consumer.parse_newc(first)
        added_names = set(directories) | {
            firmware.TARGET_DIRECTORY + "/" + target for _, _, _, target in firmware._FILES}
        self.assertEqual([row for row in new if row[0] not in added_names], old)
        actual = {name: (fields[1], data) for name, fields, data in new}
        for name, _, _, target in firmware._FILES:
            self.assertEqual(actual[firmware.TARGET_DIRECTORY + "/" + target],
                             (0o100644, self.synthetic[name]))
        for name in directories:
            self.assertEqual(actual[name], (0o040755, b""))
        old_name = "lib/firmware/qcom/vpu-1.0/venus.mbn"
        self.assertEqual(actual[old_name], next((fields[1], data) for name, fields, data in old if name == old_name))
        self.assertEqual(len([name for name in actual if name.endswith(".ko")]), 32)
        self.assertEqual(firmware._check_expected_archive(first, self.base, self.synthetic)[0], first)

    def test_synthetic_append_rejects_existing_destinations_descendants_types_and_aliases(self):
        destination = firmware.TARGET_DIRECTORY + "/venus.mbn"
        additions = (
            (destination, self.synthetic["venus.mdt"], 0o100644),
            (destination + "/child", b"SYNTHETIC CHILD", 0o100644),
            ("./" + destination + "/child", b"SYNTHETIC ALIASED CHILD", 0o100644),
            ("./" + destination, b"SYNTHETIC ALIAS", 0o100644),
            (destination.replace("lib/firmware", "lib//firmware"), b"SYNTHETIC ALIAS", 0o100644),
            ("./lib", b"", 0o040755),
            ("lib//firmware", b"", 0o040755),
        )
        for extra in additions:
            with self.subTest(path=extra[0]):
                occupied = consumer.append_native_payload_entries(consumer.parse_newc(self.base), [extra])
                with self.assertRaises(ValueError):
                    firmware._append_firmware_payloads(occupied, self.synthetic)
        for mode, payload in ((0o100644, b"SYNTHETIC FILE"), (0o120777, b"other"),
                              (0o040755, b"INVALID DIRECTORY PAYLOAD")):
            with self.subTest(mode=mode):
                entries = consumer.parse_newc(self.base)
                entries = [(name, [*fields[:1], mode, *fields[2:]], payload)
                           if name == "lib" else (name, fields, data) for name, fields, data in entries]
                occupied = authored_newc(entries)
                with self.assertRaisesRegex(ValueError, "ancestor"):
                    firmware._append_firmware_payloads(occupied, self.synthetic)

    def test_synthetic_whole_reconstruction_rejects_other_leaf_mode_missing_and_extra_mutation(self):
        complete, _ = firmware._append_firmware_payloads(self.base, self.synthetic)
        entries = consumer.parse_newc(complete)
        destination = firmware.TARGET_DIRECTORY + "/venus.mbn"
        for case in ("firmware", "module", "init-mode", "missing", "extra"):
            with self.subTest(case=case):
                rows = copy.deepcopy(entries)
                if case == "extra":
                    changed = consumer.append_native_payload_entries(rows, [("unexpected", b"SYNTHETIC", 0o100644)])
                else:
                    edited = []
                    for name, fields, data in rows:
                        if case == "missing" and name == destination:
                            continue
                        if ((case == "firmware" and name == destination) or
                                (case == "module" and name == "lib/modules/" + consumer.CPUFREQ_MODULES[0])):
                            data = b"X" + data[1:]
                        if case == "init-mode" and name == "init":
                            fields[1] ^= 1
                        edited.append((name, fields, data))
                    changed = authored_newc(edited)
                with self.assertRaisesRegex(ValueError, "complete expected reconstruction"):
                    firmware._check_expected_archive(changed, self.base, self.synthetic)
        with self.assertRaisesRegex(ValueError, "default archive"):
            firmware.check_native_venus_firmware_archive(complete, *self.args)

    def test_private_synthetic_lifetime_rechecks_input_and_fixed_public_sources_after_body(self):
        for case in ("normal", "input", "source", "primary"):
            with self.subTest(case=case):
                directory = self.directory("lifetime-" + case)
                sources = self.owned_sources("sources-" + case)
                with mock.patch.object(firmware, "REPO", sources):
                    if case == "normal":
                        with firmware._retained_inputs(directory, self.policy) as (payloads, capture, observed):
                            self.assertEqual(payloads, self.synthetic)
                            self.assertEqual(len(capture["files"]), 11)
                            self.assertEqual(len(observed), 4)
                    else:
                        wanted = "authored earlier rejection" if case == "primary" else "final retention failed"
                        with self.assertRaisesRegex(ValueError, wanted) as caught:
                            with firmware._retained_inputs(directory, self.policy):
                                if case == "source":
                                    target = sources / firmware._SOURCE_IDENTITIES[0][0]
                                    target.write_bytes(target.read_bytes() + b"\n")
                                else:
                                    (directory / firmware._NAMES[0]).unlink()
                                if case == "primary":
                                    raise ValueError("authored earlier rejection")
                        if case == "primary":
                            self.assertIn("firmware input final retention failed",
                                          " ".join(getattr(caught.exception, "__notes__", ())))
        # This oversized object is a negative report-budget fixture, never a
        # successful captured-firmware receipt or a public-input admission.
        with self.assertRaisesRegex(ValueError, "exceeds 128 KiB"):
            firmware._receipt(self.base, self.base, [], self.record, self.plan, self.pin,
                              {"synthetic_padding": "X" * firmware.MAX_REPORT_BYTES}, {})


if __name__ == "__main__":
    unittest.main()
