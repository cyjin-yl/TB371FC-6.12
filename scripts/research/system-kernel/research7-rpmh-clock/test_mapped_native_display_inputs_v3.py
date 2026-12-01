#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Small copy fixtures; never claim a real media/kernel mapping from them."""
import copy
import importlib.util
import json
import os
from pathlib import Path
import stat
import tempfile
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("mapped_inputs_v3_tested", HERE / "map_native_display_inputs_v3.py")
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


class MappingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.retained = Path(tempfile.mkdtemp(prefix="tb371fc-mapped-v3-fixtures-"))
        print("Retained mapping fixtures:", cls.retained)

    def fixture(self):
        root = self.retained / self._testMethodName
        root.mkdir()
        source = root / "original"
        source.write_bytes(b"pinned source\n")
        target = root / "mapped/payload"
        target.parent.mkdir()
        target.write_bytes(source.read_bytes())
        target.chmod(0o600)
        expected = {"payload": {"origin_path": "/work/original-public/payload",
                    "target": "mapped/payload", "identity": m.identity(source), "mode": 0o600}}
        record = {"schema": m.SCHEMA, "profile": m.PROFILE, "target_root": str(m.ROOT),
            "complete": True, "passed": True, "historical_receipts_rewritten": False,
            "compatibility_symlinks_created": False, "kernel_container_mounts_modified": False,
            "private_key_read": False, "source_whitelist_sha256": m.WHITELIST_SHA,
            "container": m.plan_document()["container"], "payloads": {
                "payload": {"origin_path": expected["payload"]["origin_path"],
                    "target_path": str(m.ROOT / "mapped/payload"),
                    "source_kind": "ordinary-original", "observed_source_path": str(source),
                    "source_stat_before": m.ordinary(source), "source_stat_after": m.ordinary(source),
                    "target_stat_after_copy": m.ordinary(target), "copied_identity": m.identity(target)}}}
        return root, expected, record, target

    def rejected(self, mutate):
        root, expected, record, target = self.fixture()
        mutate(record, expected, target)
        with self.assertRaises((ValueError, FileNotFoundError)):
            m.validate_copy_rows(record, expected, root)

    def test_exact_independent_copy_fixture(self):
        root, expected, record, target = self.fixture()
        got = m.validate_copy_rows(record, expected, root)
        self.assertEqual(got["payload"]["identity"], m.identity(target))
        self.assertEqual(got["payload"]["path"], str(target))

    def test_original_generation_pins_unchanged(self):
        plan = m.payload_plan(m.manifest())
        self.assertEqual(len(plan), 374)
        self.assertEqual(plan["ancestor:root"]["identity"]["sha256"],
            "2332b3c0702c3c66fe01a4b5feb2fe31db2a3825e137697ae043b119c31b5a21")
        self.assertEqual(plan["dt:base"]["identity"], m.BASE_ID)
        self.assertEqual(plan["dt:runtime"]["identity"], m.DT_ID)
        self.assertNotEqual(m.BASE_ID, m.DT_ID)
        self.assertEqual(plan["bootstrap:receipt"]["origin_path"],
            "/work/continue-91bf-linux/early-suppliers-display01/build-result.json")
        self.assertEqual(len({x["target"] for x in plan.values()}), len(plan))

    def test_payload_mapping_is_not_execution_qualification(self):
        plan = m.plan_document()
        self.assertFalse(plan["media_build_ready"])
        self.assertFalse(plan["tool_execution_qualified"])
        self.assertFalse(plan["kernel_container_mounts_modified"])
        self.assertEqual(plan["container"]["kernel_input_binding_sha256"], m.KERNEL_BINDING_SHA)

    def test_old_schema_rejected(self):
        self.rejected(lambda r, e, p: r.update(schema="tb371fc-native-media-input-map-v2"))

    def test_incomplete_receipt_rejected(self):
        self.rejected(lambda r, e, p: r.update(complete=False))

    def test_rewritten_origin_rejected(self):
        self.rejected(lambda r, e, p: r["payloads"]["payload"].update(origin_path=str(m.ROOT / "mapped/payload")))

    def test_foreign_destination_rejected(self):
        self.rejected(lambda r, e, p: r["payloads"]["payload"].update(target_path="/work/mapped/payload"))

    def test_changed_original_pin_rejected(self):
        self.rejected(lambda r, e, p: r["payloads"]["payload"]["copied_identity"].update(sha256="0" * 64))

    def test_source_mutation_rejected(self):
        self.rejected(lambda r, e, p: r["payloads"]["payload"]["source_stat_after"].update(st_mtime_ns=0))

    def test_claimed_alias_rejected(self):
        def change(r, e, p):
            row = r["payloads"]["payload"]
            row["target_stat_after_copy"]["st_dev"] = row["source_stat_before"]["st_dev"]
            row["target_stat_after_copy"]["st_ino"] = row["source_stat_before"]["st_ino"]
        self.rejected(change)

    def test_current_hardlink_rejected(self):
        self.rejected(lambda r, e, p: os.link(p, p.parent / "extra-link"))

    def test_current_compatibility_symlink_rejected(self):
        root, expected, record, target = self.fixture()
        alias = root / "alias"
        alias.symlink_to(target.parent, target_is_directory=True)
        expected["payload"]["target"] = "alias/payload"
        record["payloads"]["payload"]["target_path"] = str(m.ROOT / "alias/payload")
        with self.assertRaisesRegex(ValueError, "traverses a link"):
            m.validate_copy_rows(record, expected, root)

    def test_payload_change_rejected(self):
        self.rejected(lambda r, e, p: p.write_bytes(b"changed source\n"))

    def test_mode_change_rejected(self):
        self.rejected(lambda r, e, p: p.chmod(0o644))

    def test_historical_receipt_rewrite_claim_rejected(self):
        self.rejected(lambda r, e, p: r.update(historical_receipts_rewritten=True))

    def test_foreign_container_rejected(self):
        self.rejected(lambda r, e, p: r["container"].update(id="0" * 64))

    def test_extra_copy_role_rejected(self):
        self.rejected(lambda r, e, p: r["payloads"].update(extra=copy.deepcopy(r["payloads"]["payload"])))

    def test_current_source_inode_cannot_replace_copy(self):
        root, expected, record, target = self.fixture()
        source = root / "original"
        source.chmod(0o600)
        record["payloads"]["payload"]["source_stat_before"] = m.ordinary(source)
        record["payloads"]["payload"]["source_stat_after"] = m.ordinary(source)
        retained = root / "retained-original-target"
        target.rename(retained)
        source.rename(target)
        self.assertEqual(m.identity(target), expected["payload"]["identity"])
        self.assertEqual(stat.S_IMODE(target.stat().st_mode), 0o600)
        self.assertEqual(target.stat().st_nlink, 1)
        with self.assertRaisesRegex(ValueError, "inode/stat"):
            m.validate_copy_rows(record, expected, root)
        self.assertTrue(retained.is_file())

    def test_growing_input_never_reads_beyond_budget(self):
        root, expected, record, target = self.fixture()
        size = target.stat().st_size
        real_read = m.os.read
        requests = []
        def grow(fd, count):
            requests.append(count)
            raw = real_read(fd, min(count, 1))
            if len(requests) == 1:
                with target.open("ab") as stream:
                    stream.write(b"unexpected growth" * 1000)
            return raw
        with patch.object(m, "payload_plan", return_value=expected), patch.object(m, "manifest", return_value={}):
            with patch.object(m, "candidates", return_value=[target]), patch.object(m.os, "read", side_effect=grow):
                report = m.probe_host(hash_budget=size)
        self.assertEqual(report["hashed_bytes"], size)
        self.assertEqual(len(requests), size)
        self.assertTrue(all(n <= size-i for i, n in enumerate(requests)))
        self.assertEqual(report["payloads"]["payload"]["candidates"][0]["status"], "not-qualified")
        self.assertFalse(report["all_payloads_verified"])

    def test_changed_input_reads_are_charged_on_failure(self):
        root, expected, record, target = self.fixture()
        size = target.stat().st_size
        real_read = m.os.read
        def change(fd, count):
            raw = real_read(fd, count)
            with target.open("r+b") as stream:
                stream.write(b"X")
            return raw
        with patch.object(m, "payload_plan", return_value=expected), patch.object(m, "manifest", return_value={}):
            with patch.object(m, "candidates", return_value=[target]), patch.object(m.os, "read", side_effect=change):
                report = m.probe_host(hash_budget=size)
        self.assertEqual(report["hashed_bytes"], size)
        self.assertEqual(report["payloads"]["payload"]["candidates"][0]["status"], "not-qualified")
        self.assertFalse(report["all_payloads_verified"])

    def test_unread_present_input_is_not_verified(self):
        root, expected, record, target = self.fixture()
        with patch.object(m, "payload_plan", return_value=expected), patch.object(m, "manifest", return_value={}):
            with patch.object(m, "candidates", return_value=[target]):
                report = m.probe_host(hash_budget=0)
        self.assertEqual(report["payloads"]["payload"]["candidates"][0]["status"], "present-identity-unread")
        self.assertFalse(report["payloads"]["payload"]["verified_available"])
        self.assertFalse(report["all_payloads_verified"])
        self.assertFalse(report["media_build_ready"])
        self.assertEqual(report["hashed_bytes"], 0)

    def test_missing_input_stays_blocking(self):
        root, expected, record, target = self.fixture()
        with patch.object(m, "payload_plan", return_value=expected), patch.object(m, "manifest", return_value={}):
            with patch.object(m, "candidates", return_value=[root / "missing"]):
                report = m.probe_host(hash_budget=100)
        self.assertEqual(report["missing_roles"], ["payload"])
        self.assertFalse(report["all_payloads_verified"])
        self.assertEqual(report["hashed_bytes"], 0)

    def test_exact_recovery_does_not_rewrite_origin(self):
        root, expected, record, target = self.fixture()
        record["payloads"]["payload"]["source_kind"] = "exact-byte-recovery"
        got = m.validate_copy_rows(record, expected, root)
        self.assertEqual(got["payload"]["identity"], expected["payload"]["identity"])
        self.assertNotEqual(record["payloads"]["payload"]["observed_source_path"],
                            record["payloads"]["payload"]["origin_path"])


if __name__ == "__main__":
    unittest.main()
