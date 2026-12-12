#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Ordinary BWMON23 input fixtures, not CMS, depmod, module or guest tests."""
import contextlib
import copy
import io
import json
from pathlib import Path
from types import SimpleNamespace
import struct
import tempfile
import unittest
from unittest import mock

import mm8013_ktz_consumer as consumer
import test_cpufreq_consumer as cpu
import test_usb_consumer as usb
import test_cpufreq_qce_hash_bundle as hash22

PROFILE = "usb-qce-hash-bwmon23-v1"
SYMBOL = "CONFIG_QCOM_ICC_BWMON"
BASELINE = {
    "bytes": 297075,
    "sha256": "fc30ee636c97005378054176ddb2ea6aac7a2366338b50ed63684f53f28d3b30",
}
SOURCES = {
    "drivers/soc/qcom/Kconfig": {
        "bytes": 9776, "mode": "0644",
        "sha256": "e58dacc7ba0726a9f50cd63a3c8fe477cdec9910aef8337bb31ad84af34a3936"},
    "drivers/soc/qcom/Makefile": {
        "bytes": 1714, "mode": "0644",
        "sha256": "9968a6dc2f44fc62eb14432f7a4ef262c70fa784522c09bb8e8430c6fd7a5244"},
    "drivers/soc/qcom/icc-bwmon.c": {
        "bytes": 29794, "mode": "0644",
        "sha256": "407095c3eec735375e273c4f42cadab23cf5026a609a3efb86e66bd20e610488"},
}
ROW_FIELDS = ("filename", "name", "identity", "installed_identity",
              "installed_path", "depends", "vermagic", "signature")
NATIVE_FLAGS = ("native_binding_qualified", "native_mmio_observed",
                "native_traffic_accounted", "native_irq_observed",
                "native_icc_request_observed", "physical_or_guest_qualification")


def fixture(root):
    """Extend owned hash22 bytes; certificate/signature bytes are format-only."""
    record, _ = hash22.bundle_fixture(root)
    config = (root / "config").read_bytes() + b"CONFIG_QCOM_ICC_BWMON=m\n"
    hash22.replace_config(root, record, config)
    filename = "icc-bwmon.ko"
    vermagic = consumer.CPUFREQ_RELEASE + " SMP preempt mod_unload aarch64"
    header = bytearray(64)
    header[:6] = b"\x7fELF\x02\x01"
    struct.pack_into("<HH", header, 16, 1, 183)
    payload = bytes(header) + b"vermagic=" + vermagic.encode("ascii") + b"\0icc_bwmon"
    signature = b"AUTHORED-BWMON23-FORMAT-ONLY"
    data = payload + signature + bytes((0, 0, 2, 0, 0, 0, 0, 0))
    data += struct.pack(">I", len(signature)) + b"~Module signature appended~\n"
    hash22.replace_public(root, record, "modules/" + filename, data)
    row = {
        "filename": filename, "name": "icc_bwmon",
        "identity": usb.identity(data), "installed_identity": usb.identity(data),
        "installed_path": "kernel/drivers/soc/qcom/icc-bwmon.ko",
        "depends": [], "vermagic": vermagic,
        "signature": {
            "sig_id": "PKCS#7", "hash": "sha512", "signer": "synthetic",
            "key_id": "fixture", "detached_bytes": len(signature),
            "detached_sha256": consumer.sha(signature),
            "verified_with_exact_generated_certificate": True,
        },
    }
    record["modules"].append(row)
    cohort = [entry["filename"] for entry in record["modules"]]
    record["module_profile"] = PROFILE
    record["dependency_closure"].update(installed_count=23, selected_count=23)
    record["qce_hash_inputs"].update(
        module_profile=PROFILE, requested_module_count=23, requested_modules=cohort)
    record["config_dependency_sources"]["fixed_sources"].update(copy.deepcopy(SOURCES))
    builtin = (root / "modules.builtin").read_bytes()
    record["bwmon_inputs"] = {
        "schema": "tb371fc-bwmon-build-inputs-v1",
        "module_profile": PROFILE, "requested_module_count": 23,
        "requested_modules": cohort,
        "configuration": {SYMBOL: {
            "baseline": {"present": True, "value": "m"},
            "effective": {"present": True, "value": "m"}, "requested_change": False}},
        "baseline_config": copy.deepcopy(BASELINE),
        "effective_config": {"bytes": len(config), "sha256": consumer.sha(config)},
        "modules_builtin": {"bytes": len(builtin), "sha256": consumer.sha(builtin)},
        "module_builtin_path": "drivers/soc/qcom/icc-bwmon.ko",
        "module_builtin_present": False, "source_driver_name": "qcom-bwmon",
        "source_dependencies": copy.deepcopy(SOURCES),
        "bwmon_module": {key: copy.deepcopy(row[key]) for key in ROW_FIELDS},
        **dict.fromkeys(NATIVE_FLAGS, False),
    }
    return record, hash22.save_record(root, record)


def replace_config(root, record, raw):
    hash22.replace_config(root, record, raw)
    record["bwmon_inputs"]["effective_config"] = {
        "bytes": len(raw), "sha256": consumer.sha(raw)}


def replace_builtin(root, record, raw):
    hash22.replace_public(root, record, "modules.builtin", raw)
    identity = {"bytes": len(raw), "sha256": consumer.sha(raw)}
    record["qce_hash_inputs"]["modules_builtin"] = copy.deepcopy(identity)
    record["bwmon_inputs"]["modules_builtin"] = copy.deepcopy(identity)


class BwmonBundleInputTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.bundle = self.root / "bundle"
        self.bundle.mkdir()
        self.record, self.pin = fixture(self.bundle)

    def read(self, record=None):
        pin = self.pin if record is None else hash22.save_record(self.bundle, record)
        return consumer.read_cpufreq_bundle(self.bundle, pin, bwmon_inputs=True)

    def test_explicit_selector_preserves_three_old_modes_and_rejects_23(self):
        for name, maker, options, count in (
                ("legacy", cpu.bundle_fixture, {}, 15),
                ("usb21", usb.bundle_fixture, {"usb_reference": True}, 21),
                ("hash22", hash22.bundle_fixture, {"qce_hash_inputs": True}, 22)):
            root = self.root / name
            root.mkdir()
            record, pin = maker(root)
            summary, _ = consumer.read_cpufreq_bundle(root, pin, **options)
            self.assertEqual(summary["new_signed_module_count"], count)
            self.assertNotIn("bwmon_inputs", summary)
            with self.subTest(old=name), self.assertRaises(ValueError):
                consumer.cpufreq_bundle_record(self.record, **options)
            with self.subTest(new=name), self.assertRaises(ValueError):
                consumer.cpufreq_bundle_record(record, bwmon_inputs=True)
        for options in ({"bwmon_inputs": 1}, {"bwmon_inputs": 0},
                        {"bwmon_inputs": "true"},
                        {"bwmon_inputs": True, "usb_reference": True},
                        {"bwmon_inputs": True, "usb_reference": 0},
                        {"bwmon_inputs": True, "qce_hash_inputs": True},
                        {"bwmon_inputs": True, "qce_hash_inputs": 0}):
            with self.subTest(options=options), self.assertRaises(ValueError):
                consumer.cpufreq_bundle_record(self.record, **options)
        with self.assertRaises(ValueError):
            consumer.usb_module_plan(self.record)
        self.assertEqual(len(consumer.cpufreq_bundle_record(
            self.record, bwmon_inputs=True)), 29)

    def test_complete23_bytes_are_retained_without_native_or_crypto_claims(self):
        with mock.patch.object(consumer.subprocess, "run") as run, \
             mock.patch.object(consumer.subprocess, "Popen") as popen, \
             mock.patch.object(consumer, "build") as build, \
             mock.patch.object(consumer, "run_guest") as guest:
            summary, raw = self.read()
            consumer.verify_cpufreq_bundle_retained(self.bundle, raw)
        for boundary in (run, popen, build, guest):
            boundary.assert_not_called()
        self.assertEqual((len(raw), len(summary["public_files"])), (30, 29))
        self.assertEqual(summary["new_signed_module_count"], 23)
        self.assertEqual(summary["module_profile"], PROFILE)
        self.assertEqual(summary["qce_hash_inputs"]["requested_module_count"], 23)
        self.assertEqual(summary["qce_hash_inputs"]["requested_modules"],
                         summary["bwmon_inputs"]["requested_modules"])
        self.assertTrue(summary["producer_signature_verification"])
        self.assertTrue(summary["producer_dependency_closure_verification"])
        self.assertTrue(summary["consumer_qce_config_builtin_reverification"])
        self.assertTrue(summary["consumer_bwmon_config_builtin_reverification"])
        for key in ("consumer_cryptographic_reverification",
                    "consumer_dependency_graph_reverification",
                    "consumer_qce_config_source_reverification",
                    "consumer_qce_baseline_reverification",
                    "consumer_bwmon_config_source_reverification",
                    "consumer_bwmon_baseline_reverification",
                    "physical_or_guest_qualification"):
            self.assertIs(summary[key], False)
        for key in NATIVE_FLAGS:
            self.assertIs(summary["bwmon_inputs"][key], False)
        self.assertEqual(summary["bwmon_inputs"]["baseline_config"], BASELINE)
        self.assertEqual(summary["producer_bwmon_config_dependency_sources"], SOURCES)
        self.assertNotIn("usb_module_plan", summary)

    def test_inventory_order_closure_and_external_pin_remain_exact(self):
        cases = []
        for kind in ("profile", "missing", "order", "dependency", "count", "leaf"):
            record = copy.deepcopy(self.record)
            if kind == "profile":
                record["module_profile"] = "usb-qce-hash22-v1"
            elif kind == "missing":
                record["modules"].pop()
            elif kind == "order":
                record["modules"][-2:] = reversed(record["modules"][-2:])
            elif kind == "dependency":
                record["modules"][-1]["depends"] = ["outside_module"]
            elif kind == "count":
                record["dependency_closure"]["selected_count"] = 24
            else:
                record["public_files"]["modules/extra.ko"] = copy.deepcopy(
                    record["modules"][-1]["identity"])
            cases.append((kind, record))
        for kind, record in cases:
            with self.subTest(kind=kind), self.assertRaises(ValueError):
                self.read(record)
        with self.assertRaises(ValueError):
            consumer.read_cpufreq_bundle(self.bundle, "0" * 64, bwmon_inputs=True)
        hash22.save_record(self.bundle, self.record)
        (self.bundle / "extra.txt").write_bytes(b"not a public leaf\n")
        with self.assertRaisesRegex(ValueError, "leaf whitelist"):
            self.read()

    def test_bwmon_bytes_use_existing_aarch64_signature_and_vermagic_gates(self):
        original = (self.bundle / "modules/icc-bwmon.ko").read_bytes()
        wrong_arch = bytearray(original)
        wrong_arch[18:20] = b"\x3e\0"
        bad = (
            bytes(wrong_arch),
            original.replace(b"vermagic=", b"removed==", 1),
            original.replace(b"AUTHORED-BWMON23", b"CHANGED!-BWMON23", 1),
            original[:-1],
        )
        for index, raw in enumerate(bad):
            record = copy.deepcopy(self.record)
            hash22.replace_public(self.bundle, record, "modules/icc-bwmon.ko", raw)
            row = record["modules"][-1]
            row["identity"] = usb.identity(raw)
            row["installed_identity"] = usb.identity(raw)
            record["bwmon_inputs"]["bwmon_module"] = {
                key: copy.deepcopy(row[key]) for key in ROW_FIELDS}
            with self.subTest(index=index), self.assertRaises(ValueError):
                self.read(record)

    def test_effective_config_requires_explicit_m_without_a_delta(self):
        original = (self.bundle / "config").read_bytes()
        for replacement in (b"", b"# CONFIG_QCOM_ICC_BWMON is not set\n",
                            b"CONFIG_QCOM_ICC_BWMON=n\n",
                            b"CONFIG_QCOM_ICC_BWMON=y\n",
                            b"CONFIG_QCOM_ICC_BWMON=m\n" * 2):
            record = copy.deepcopy(self.record)
            raw = original.replace(b"CONFIG_QCOM_ICC_BWMON=m\n", replacement)
            replace_config(self.bundle, record, raw)
            with self.subTest(replacement=replacement), self.assertRaises(ValueError):
                self.read(record)
        for change in ({"from": "m", "to": "m"}, {"from": "n", "to": "m"}):
            record = copy.deepcopy(self.record)
            replace_config(self.bundle, record, original)
            record["config_delta"][SYMBOL] = change
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.read(record)

    def test_bwmon_cannot_also_appear_in_actual_builtin_bytes(self):
        original = (self.bundle / "modules.builtin").read_bytes()
        for entry in (b"drivers/soc/qcom/icc-bwmon.ko\n",
                      b"kernel/drivers/soc/qcom/icc-bwmon.ko\n"):
            record = copy.deepcopy(self.record)
            replace_builtin(self.bundle, record, original + entry)
            with self.subTest(entry=entry), self.assertRaisesRegex(ValueError, "not built-in"):
                self.read(record)

    def test_qce_receipt_must_match_23_and_shared_hash_gates_still_apply(self):
        cases = []
        for key, value in (("module_profile", "usb-qce-hash22-v1"),
                           ("requested_module_count", 22),
                           ("requested_modules", self.record["qce_hash_inputs"]["requested_modules"][:-1]),
                           ("native_probe_qualified", True)):
            record = copy.deepcopy(self.record)
            record["qce_hash_inputs"][key] = value
            cases.append(record)
        for index, record in enumerate(cases):
            with self.subTest(index=index), self.assertRaises(ValueError):
                self.read(record)
        original = (self.bundle / "config").read_bytes()
        for raw in (original.replace(b"CONFIG_CRYPTO_USER_API_HASH=y\n",
                                     b"# CONFIG_CRYPTO_USER_API_HASH is not set\n"),
                    original + b"CONFIG_CRYPTO_DEV_QCE_SKCIPHER=y\n"):
            record = copy.deepcopy(self.record)
            replace_config(self.bundle, record, raw)
            with self.assertRaises(ValueError):
                self.read(record)
        record = copy.deepcopy(self.record)
        replace_config(self.bundle, record, original)
        builtin = (self.bundle / "modules.builtin").read_bytes()
        replace_builtin(self.bundle, record, builtin.replace(b"kernel/crypto/af_alg.ko\n", b""))
        with self.assertRaisesRegex(ValueError, "exactly once built-in"):
            self.read(record)

    def test_bwmon_claim_is_exact_and_does_not_promote_declared_baseline(self):
        cases = []
        for key, value in (("baseline_config", {"bytes": 297075, "sha256": "0" * 64}),
                           ("baseline_config", {"bytes": True, "sha256": BASELINE["sha256"]}),
                           ("requested_module_count", 22),
                           ("module_builtin_present", True),
                           ("source_driver_name", "invented"),
                           ("effective_config", {"bytes": 1, "sha256": "0" * 64})):
            record = copy.deepcopy(self.record)
            record["bwmon_inputs"][key] = value
            cases.append(record)
        for phase in ("baseline", "effective"):
            record = copy.deepcopy(self.record)
            record["bwmon_inputs"]["configuration"][SYMBOL][phase] = {"present": False, "value": None}
            cases.append(record)
        record = copy.deepcopy(self.record)
        record["bwmon_inputs"]["configuration"][SYMBOL]["requested_change"] = True
        cases.append(record)
        record = copy.deepcopy(self.record)
        record["bwmon_inputs"]["extra_claim"] = False
        cases.append(record)
        for key in NATIVE_FLAGS:
            for value in (True, 0):
                record = copy.deepcopy(self.record)
                record["bwmon_inputs"][key] = value
                cases.append(record)
        for index, record in enumerate(cases):
            with self.subTest(index=index), self.assertRaises(ValueError):
                self.read(record)

    def test_three_fixed_source_claims_match_both_locations(self):
        name = "drivers/soc/qcom/icc-bwmon.c"
        for kind in ("missing", "bytes", "sha", "mode", "nested", "extra"):
            record = copy.deepcopy(self.record)
            row = record["config_dependency_sources"]["fixed_sources"][name]
            if kind == "missing":
                del record["config_dependency_sources"]["fixed_sources"][name]
            elif kind == "bytes":
                row["bytes"] = True
            elif kind == "sha":
                row["sha256"] = "0" * 64
            elif kind == "mode":
                row["mode"] = "not-octal"
            elif kind == "nested":
                record["bwmon_inputs"]["source_dependencies"][name]["mode"] = "0600"
            else:
                record["bwmon_inputs"]["source_dependencies"]["unselected.c"] = copy.deepcopy(row)
            with self.subTest(kind=kind), self.assertRaises(ValueError):
                self.read(record)
        record = copy.deepcopy(self.record)
        record["config_dependency_sources"]["fixed_sources"][name]["mode"] = "0600"
        record["bwmon_inputs"]["source_dependencies"][name]["mode"] = "0600"
        summary, _ = self.read(record)
        self.assertIs(summary["consumer_bwmon_config_source_reverification"], False)

    def test_eight_bwmon_module_fields_crosslink_the_selected_signed_row(self):
        self.assertEqual(len(ROW_FIELDS), 8)
        for key in ROW_FIELDS:
            record = copy.deepcopy(self.record)
            record["bwmon_inputs"]["bwmon_module"][key] = None
            with self.subTest(key=key), self.assertRaises(ValueError):
                self.read(record)
        record = copy.deepcopy(self.record)
        row = record["modules"][-1]
        row["installed_identity"]["mode"] = "0600"
        record["bwmon_inputs"]["bwmon_module"] = {
            key: copy.deepcopy(row[key]) for key in ROW_FIELDS}
        summary, _ = self.read(record)
        self.assertEqual(summary["bwmon_inputs"]["bwmon_module"]["installed_identity"]["mode"], "0600")
        self.assertEqual(summary["public_files"]["modules/icc-bwmon.ko"]["mode"], "0644")

    def test_cli_prints_only_after_retention_and_never_builds_or_runs(self):
        args = SimpleNamespace(icc_kernel_bundle=self.bundle, icc_bundle_sha256=self.pin)
        output = io.StringIO()
        with contextlib.redirect_stdout(output), \
             mock.patch.object(consumer, "build") as build, \
             mock.patch.object(consumer, "run_guest") as guest:
            consumer.inspect_bwmon_bundle(args)
        build.assert_not_called()
        guest.assert_not_called()
        result = json.loads(output.getvalue())
        self.assertIs(result["input_bytes_verified"], True)
        self.assertIs(result["retained_input_bytes_verified"], True)
        self.assertIs(result["guest_started"], False)
        self.assertEqual(result["schema"], "tb371fc-bwmon-bundle-input-check-v1")
        for key in NATIVE_FLAGS:
            self.assertIs(result[key], False)
        retained = consumer.verify_cpufreq_bundle_retained

        def changed(directory, raw):
            path = Path(directory) / "modules/icc-bwmon.ko"
            path.write_bytes(path.read_bytes() + b"changed after first read")
            return retained(directory, raw)

        output = io.StringIO()
        with contextlib.redirect_stdout(output), \
             mock.patch.object(consumer, "verify_cpufreq_bundle_retained", side_effect=changed):
            with self.assertRaises(ValueError):
                consumer.inspect_bwmon_bundle(args)
        self.assertEqual(output.getvalue(), "")

    def test_new_cli_requires_external_pin_and_does_not_add_runtime_options(self):
        argv = ["consumer", "check-bwmon-bundle", "--icc-kernel-bundle", str(self.bundle),
                "--icc-bundle-sha256", self.pin]
        output = io.StringIO()
        with mock.patch.object(consumer.sys, "argv", argv), contextlib.redirect_stdout(output):
            consumer.main()
        self.assertEqual(json.loads(output.getvalue())["bundle"]["new_signed_module_count"], 23)
        bad = (
            argv[:-2],
            ["consumer", "build", "--linux-source", "source", "--dtc", "dtc",
             "--output", "out", "--bwmon-inputs"],
            ["consumer", "run", "--qemu", "qemu", "--qemu-source", "source",
             "--artifacts", "inputs", "--output", "out", "--bwmon-inputs"],
        )
        for command in bad:
            with self.subTest(command=command), \
                 mock.patch.object(consumer.sys, "argv", command), \
                 mock.patch.object(consumer, "build") as build, \
                 mock.patch.object(consumer, "run_guest") as guest, \
                 contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as error:
                consumer.main()
            self.assertEqual(error.exception.code, 2)
            build.assert_not_called()
            guest.assert_not_called()


if __name__ == "__main__":
    unittest.main(verbosity=2)
