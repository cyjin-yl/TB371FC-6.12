#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Owned MSM28 input fixtures; no CMS, depmod, module loader or guest is run."""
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
import test_cpufreq_bwmon_bundle as bwmon

PROFILE = "usb-qce-hash-bwmon-msm28-v1"
EXTRA = ("msm.ko", "mdt_loader.ko", "drm_exec.ko",
         "gpu-sched.ko", "drm_dp_aux_bus.ko")
CONFIG = {"CONFIG_DRM": "m", "CONFIG_DRM_MSM": "m",
          "CONFIG_DRM_MSM_MDSS": "y", "CONFIG_DRM_MSM_DPU": "y"}
ROW_FIELDS = ("filename", "name", "identity", "installed_identity",
              "installed_path", "depends", "vermagic", "signature")
FLAGS = ("native_binding_qualified", "native_pm_qualified",
         "native_display_qualified", "native_gpu_qualified",
         "native_icc_request_observed", "physical_or_guest_qualification")


def sync_selected_rows(record):
    rows = {row["filename"]: row for row in record["modules"]}
    record["qce_hash_inputs"]["qcrypto_module"] = {
        key: copy.deepcopy(rows["qcrypto.ko"][key])
        for key in ("filename", "name", "identity", "depends", "vermagic", "signature")}
    record["bwmon_inputs"]["bwmon_module"] = {
        key: copy.deepcopy(rows["icc-bwmon.ko"][key]) for key in ROW_FIELDS}
    if "msm_inputs" in record:
        record["msm_inputs"]["msm_module"] = {
            key: copy.deepcopy(rows["msm.ko"][key]) for key in ROW_FIELDS}


def fixture(root):
    """Extend the existing owned bytes; signatures are explicitly format-only."""
    record, _ = bwmon.fixture(root)
    lines = (root / "config").read_bytes().splitlines()
    prefixes = tuple(key.encode("ascii") + b"=" for key in CONFIG)
    disabled = {("# " + key + " is not set").encode("ascii") for key in CONFIG}
    config = b"\n".join(line for line in lines
                         if not line.startswith(prefixes) and line not in disabled) + b"\n"
    config += "".join(key + "=" + value + "\n" for key, value in CONFIG.items()).encode("ascii")
    bwmon.replace_config(root, record, config)
    paths = {
        "msm.ko": "kernel/drivers/gpu/drm/msm/msm.ko",
        "mdt_loader.ko": "kernel/drivers/soc/qcom/mdt_loader.ko",
        "drm_exec.ko": "kernel/drivers/gpu/drm/drm_exec.ko",
        "gpu-sched.ko": "kernel/drivers/gpu/drm/scheduler/gpu-sched.ko",
        "drm_dp_aux_bus.ko": "kernel/drivers/gpu/drm/display/drm_dp_aux_bus.ko",
    }
    vermagic = consumer.CPUFREQ_RELEASE + " SMP preempt mod_unload aarch64"
    for filename in EXTRA:
        name = filename[:-3].replace("-", "_")
        header = bytearray(64)
        header[:6] = b"\x7fELF\x02\x01"
        struct.pack_into("<HH", header, 16, 1, 183)
        payload = bytes(header) + b"vermagic=" + vermagic.encode("ascii") + b"\0" + name.encode("ascii")
        signature = b"AUTHORED-MSM28-FORMAT-ONLY-" + name.encode("ascii")
        data = payload + signature + bytes((0, 0, 2, 0, 0, 0, 0, 0))
        data += struct.pack(">I", len(signature)) + b"~Module signature appended~\n"
        hash22.replace_public(root, record, "modules/" + filename, data)
        record["modules"].append({
            "filename": filename, "name": name,
            "identity": usb.identity(data), "installed_identity": usb.identity(data),
            "installed_path": paths[filename], "depends": [], "vermagic": vermagic,
            "signature": {
                "sig_id": "PKCS#7", "hash": "sha512", "signer": "synthetic",
                "key_id": "fixture", "detached_bytes": len(signature),
                "detached_sha256": consumer.sha(signature),
                "verified_with_exact_generated_certificate": True,
            },
        })
    # An authored graph, not the historical installed-MSM report or new depmod.
    graph = {
        "drm_panel_orientation_quirks": [],
        "drm": ["drm_panel_orientation_quirks"],
        "drm_kms_helper": ["drm"],
        "drm_display_helper": ["drm_kms_helper"],
        "drm_dp_aux_bus": ["drm"],
        "drm_exec": ["drm"],
        "gpu_sched": ["drm"],
        "mdt_loader": [],
        "msm": ["mdt_loader", "gpu-sched", "drm_exec", "drm_dp_aux_bus",
                "drm_display_helper", "drm_kms_helper", "drm"],
    }
    for row in record["modules"]:
        if row["name"] in graph:
            row["depends"] = graph[row["name"]]
    cohort = [row["filename"] for row in record["modules"]]
    record["module_profile"] = PROFILE
    record["dependency_closure"].update(installed_count=28, selected_count=28)
    for key in ("qce_hash_inputs", "bwmon_inputs"):
        record[key].update(module_profile=PROFILE, requested_module_count=28,
                           requested_modules=cohort[:])
    builtin = (root / "modules.builtin").read_bytes()
    record["msm_inputs"] = {
        "schema": "tb371fc-msm-build-inputs-v1",
        "module_profile": PROFILE, "requested_module_count": 28,
        "requested_modules": cohort[:], "additional_modules": list(EXTRA),
        "configuration": {key: {
            "baseline": {"present": True, "value": value},
            "effective": {"present": True, "value": value},
            "requested_change": False} for key, value in CONFIG.items()},
        "baseline_config": copy.deepcopy(bwmon.BASELINE),
        "effective_config": {"bytes": len(config), "sha256": consumer.sha(config)},
        "modules_builtin": {"bytes": len(builtin), "sha256": consumer.sha(builtin)},
        "module_builtin_path": "drivers/gpu/drm/msm/msm.ko",
        "module_builtin_present": False, **dict.fromkeys(FLAGS, False),
    }
    sync_selected_rows(record)
    return record, hash22.save_record(root, record)


def replace_config(root, record, raw):
    bwmon.replace_config(root, record, raw)
    record["msm_inputs"]["effective_config"] = {
        "bytes": len(raw), "sha256": consumer.sha(raw)}


def replace_builtin(root, record, raw):
    bwmon.replace_builtin(root, record, raw)
    record["msm_inputs"]["modules_builtin"] = {
        "bytes": len(raw), "sha256": consumer.sha(raw)}


class MsmBundleInputTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.bundle = self.root / "bundle"
        self.bundle.mkdir()
        self.record, self.pin = fixture(self.bundle)

    def read(self, record=None):
        pin = self.pin if record is None else hash22.save_record(self.bundle, record)
        return consumer.read_cpufreq_bundle(self.bundle, pin, msm_inputs=True)

    def test_explicit28_selection_preserves_and_isolated_from_all_four_old_modes(self):
        for name, maker, options, count in (
                ("legacy", cpu.bundle_fixture, {}, 15),
                ("usb21", usb.bundle_fixture, {"usb_reference": True}, 21),
                ("hash22", hash22.bundle_fixture, {"qce_hash_inputs": True}, 22),
                ("bwmon23", bwmon.fixture, {"bwmon_inputs": True}, 23)):
            root = self.root / name
            root.mkdir()
            record, pin = maker(root)
            summary, _ = consumer.read_cpufreq_bundle(root, pin, **options)
            self.assertEqual(summary["new_signed_module_count"], count)
            self.assertNotIn("msm_inputs", summary)
            self.assertNotIn("msm_module_plan", summary)
            with self.subTest(old=name), self.assertRaises(ValueError):
                consumer.cpufreq_bundle_record(self.record, **options)
            with self.subTest(new=name), self.assertRaises(ValueError):
                consumer.cpufreq_bundle_record(record, msm_inputs=True)
        for selector in ("usb_reference", "qce_hash_inputs", "bwmon_inputs"):
            for value in (True, 0, 1, "true"):
                with self.subTest(selector=selector, value=value), self.assertRaises(ValueError):
                    consumer.cpufreq_bundle_record(self.record, msm_inputs=True, **{selector: value})
        for value in (0, 1, None, "true"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                consumer.cpufreq_bundle_record(self.record, msm_inputs=value)
        for native in (False, True):
            with self.subTest(native=native), self.assertRaises(ValueError):
                consumer.usb_module_plan(self.record, native_qce_bwmon=native)
        self.assertEqual(len(consumer.cpufreq_bundle_record(self.record, msm_inputs=True)), 34)

    def test_owned28_bytes_and35_leaves_do_not_claim_crypto_or_native_execution(self):
        with mock.patch.object(consumer.subprocess, "run") as run, \
             mock.patch.object(consumer.subprocess, "Popen") as popen, \
             mock.patch.object(consumer, "build") as build, \
             mock.patch.object(consumer, "run_guest") as guest:
            summary, raw = self.read()
            consumer.verify_cpufreq_bundle_retained(self.bundle, raw)
        for boundary in (run, popen, build, guest):
            boundary.assert_not_called()
        self.assertEqual((len(raw), len(summary["public_files"])), (35, 34))
        self.assertEqual(summary["new_signed_module_count"], 28)
        self.assertEqual(summary["module_profile"], PROFILE)
        for key in ("qce_hash_inputs", "bwmon_inputs", "msm_inputs"):
            self.assertEqual(summary[key]["requested_module_count"], 28)
            self.assertEqual(summary[key]["requested_modules"], [row["filename"] for row in self.record["modules"]])
        for key in ("consumer_cryptographic_reverification", "consumer_dependency_graph_reverification",
                    "consumer_qce_baseline_reverification", "consumer_bwmon_baseline_reverification",
                    "consumer_msm_baseline_reverification", "physical_or_guest_qualification"):
            self.assertIs(summary[key], False)
        for key in FLAGS:
            self.assertIs(summary["msm_inputs"][key], False)
        self.assertTrue(summary["consumer_msm_config_builtin_reverification"])
        self.assertTrue(summary["consumer_msm_declared_dependency_graph_checked"])
        self.assertNotIn("usb_module_plan", summary)

    def test_msm_plan_uses_actual_declared_graph_and_same_module_identities(self):
        summary, _ = self.read()
        plan = summary["msm_module_plan"]
        expected = ["drm_panel_orientation_quirks", "drm", "drm_kms_helper",
                    "drm_display_helper", "drm_dp_aux_bus", "drm_exec",
                    "gpu_sched", "mdt_loader", "msm"]
        self.assertEqual(plan["load_order"], expected)
        self.assertEqual(plan["selected_module_count"], len(expected))
        self.assertEqual(plan["roots"], ["msm.ko"])
        rows = {row["name"]: row for row in self.record["modules"]}
        seen = set()
        for row in plan["modules"]:
            self.assertEqual(row["identity"], rows[row["name"]]["identity"])
            self.assertEqual(row["filename"], rows[row["name"]]["filename"])
            self.assertLessEqual(set(row["depends"]), seen)
            seen.add(row["name"])
        unsigned = {key: value for key, value in plan.items() if key != "sha256"}
        self.assertEqual(plan["sha256"], consumer.sha(json.dumps(
            unsigned, sort_keys=True, separators=(",", ":")).encode("ascii")))
        self.assertIs(plan["modules_loaded"], False)
        self.assertIs(plan["consumer_modinfo_or_depmod_executed"], False)
        record = copy.deepcopy(self.record)
        msm = next(row for row in record["modules"] if row["name"] == "msm")
        msm["depends"].append("aux_bridge")
        sync_selected_rows(record)
        other, _ = self.read(record)
        self.assertEqual(other["msm_module_plan"]["selected_module_count"], 10)
        self.assertIn("aux_bridge", other["msm_module_plan"]["load_order"])
        self.assertNotEqual(plan["sha256"], other["msm_module_plan"]["sha256"])

    def test_inventory_missing_extra_reordered_or_mixed_profile_is_rejected(self):
        for kind in ("profile", "missing", "extra", "order", "count", "requested_order"):
            record = copy.deepcopy(self.record)
            if kind == "profile":
                record["module_profile"] = "usb-qce-hash-bwmon23-v1"
            elif kind == "missing":
                record["modules"].pop()
            elif kind == "extra":
                record["public_files"]["modules/extra.ko"] = copy.deepcopy(record["modules"][-1]["identity"])
            elif kind == "order":
                record["modules"][-2:] = reversed(record["modules"][-2:])
            elif kind == "count":
                record["dependency_closure"]["selected_count"] = 29
            else:
                record["msm_inputs"]["requested_modules"][-2:] = reversed(
                    record["msm_inputs"]["requested_modules"][-2:])
            with self.subTest(kind=kind), self.assertRaises(ValueError):
                self.read(record)
        with self.assertRaises(ValueError):
            consumer.read_cpufreq_bundle(self.bundle, "0" * 64, msm_inputs=True)

    def test_missing_extra_and_symlink_leaves_cannot_join_the_retained_input(self):
        path = self.bundle / "modules/msm.ko"
        original = path.read_bytes()
        path.unlink()
        with self.assertRaises(ValueError):
            self.read()
        path.write_bytes(original)
        path.chmod(0o644)
        extra = self.bundle / "unlisted.txt"
        extra.write_bytes(b"not a bundle leaf\n")
        with self.assertRaises(ValueError):
            self.read()
        extra.unlink()
        path.unlink()
        path.symlink_to(self.bundle / "modules/mdt_loader.ko")
        with self.assertRaises(ValueError):
            self.read()

    def test_declared_graph_rejects_unknown_duplicate_and_cycles_anywhere(self):
        for kind in ("unknown", "normalized_duplicate", "self_cycle", "unselected_cycle"):
            record = copy.deepcopy(self.record)
            rows = {row["name"]: row for row in record["modules"]}
            if kind == "unknown":
                rows["msm"]["depends"].append("not_in_this_cohort")
            elif kind == "normalized_duplicate":
                rows["msm"]["depends"].append("gpu_sched")
            elif kind == "self_cycle":
                rows["msm"]["depends"].append("msm")
            else:
                rows["ctn730_wlc"]["depends"] = ["gt9772"]
                rows["gt9772"]["depends"] = ["ctn730_wlc"]
            sync_selected_rows(record)
            with self.subTest(kind=kind), self.assertRaises(ValueError):
                self.read(record)

    def test_all_five_new_modules_use_existing_elf_signature_and_vermagic_gates(self):
        for filename in EXTRA:
            path = self.bundle / "modules" / filename
            original = path.read_bytes()
            changed = bytearray(original)
            changed[18:20] = b"\x3e\0"
            bad = (bytes(changed), original.replace(b"vermagic=", b"removed==", 1),
                   original.replace(b"AUTHORED-MSM28", b"CHANGED!-MSM28", 1), original[:-1])
            for index, raw in enumerate(bad):
                record = copy.deepcopy(self.record)
                hash22.replace_public(self.bundle, record, "modules/" + filename, raw)
                row = next(row for row in record["modules"] if row["filename"] == filename)
                row["identity"] = usb.identity(raw)
                row["installed_identity"] = usb.identity(raw)
                sync_selected_rows(record)
                with self.subTest(filename=filename, index=index), self.assertRaises(ValueError):
                    self.read(record)
            path.write_bytes(original)
            path.chmod(0o644)

    def test_four_config_values_must_be_explicit_unique_and_unchanged(self):
        original = (self.bundle / "config").read_bytes()
        for key, value in CONFIG.items():
            line = (key + "=" + value + "\n").encode("ascii")
            for replacement in (b"", ("# " + key + " is not set\n").encode("ascii"),
                                (key + "=" + ("y" if value == "m" else "m") + "\n").encode("ascii"),
                                line * 2):
                record = copy.deepcopy(self.record)
                replace_config(self.bundle, record, original.replace(line, replacement))
                with self.subTest(key=key, replacement=replacement), self.assertRaises(ValueError):
                    self.read(record)
            record = copy.deepcopy(self.record)
            replace_config(self.bundle, record, original)
            record["config_delta"][key] = {"from": value, "to": value}
            with self.subTest(delta=key), self.assertRaises(ValueError):
                self.read(record)

    def test_msm_builtin_aliases_and_wrong_installed_path_are_rejected(self):
        original = (self.bundle / "modules.builtin").read_bytes()
        for line in (b"drivers/gpu/drm/msm/msm.ko\n", b"kernel/drivers/gpu/drm/msm/msm.ko\n"):
            record = copy.deepcopy(self.record)
            replace_builtin(self.bundle, record, original + line)
            with self.subTest(line=line), self.assertRaisesRegex(ValueError, "not built-in"):
                self.read(record)
        record = copy.deepcopy(self.record)
        replace_builtin(self.bundle, record, original)
        row = next(row for row in record["modules"] if row["name"] == "msm")
        row["installed_path"] = "kernel/unrelated/msm.ko"
        sync_selected_rows(record)
        with self.assertRaisesRegex(ValueError, "installed path"):
            self.read(record)

    def test_all_three_child_receipts_must_match_outer28_and_no_native_claims(self):
        for child in ("qce_hash_inputs", "bwmon_inputs", "msm_inputs"):
            for key, value in (("requested_module_count", 23),
                               ("module_profile", "usb-qce-hash-bwmon23-v1"),
                               ("requested_modules", self.record[child]["requested_modules"][:-1])):
                record = copy.deepcopy(self.record)
                record[child][key] = value
                with self.subTest(child=child, key=key), self.assertRaises(ValueError):
                    self.read(record)
        for key in FLAGS:
            for value in (True, 0):
                record = copy.deepcopy(self.record)
                record["msm_inputs"][key] = value
                with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                    self.read(record)
        record = copy.deepcopy(self.record)
        del record["msm_inputs"]
        with self.assertRaises(ValueError):
            self.read(record)

    def test_msm_receipt_retained_bytes_baseline_and_eight_row_fields_crosslink(self):
        cases = []
        for key, value in (("baseline_config", {"bytes": 297075, "sha256": "0" * 64}),
                           ("effective_config", {"bytes": True, "sha256": "0" * 64}),
                           ("modules_builtin", {"bytes": 1, "sha256": "0" * 64}),
                           ("additional_modules", list(EXTRA[:-1])),
                           ("module_builtin_present", True)):
            record = copy.deepcopy(self.record)
            record["msm_inputs"][key] = value
            cases.append(record)
        for phase in ("baseline", "effective"):
            record = copy.deepcopy(self.record)
            record["msm_inputs"]["configuration"]["CONFIG_DRM_MSM"][phase] = {
                "present": False, "value": None}
            cases.append(record)
        for key in ROW_FIELDS:
            record = copy.deepcopy(self.record)
            record["msm_inputs"]["msm_module"][key] = None
            cases.append(record)
        record = copy.deepcopy(self.record)
        record["msm_inputs"]["configuration"]["CONFIG_DRM"]["requested_change"] = 0
        cases.append(record)
        for index, record in enumerate(cases):
            with self.subTest(index=index), self.assertRaises(ValueError):
                self.read(record)
        record = copy.deepcopy(self.record)
        row = next(row for row in record["modules"] if row["name"] == "msm")
        row["installed_identity"]["mode"] = "0600"
        sync_selected_rows(record)
        summary, _ = self.read(record)
        self.assertEqual(summary["msm_inputs"]["msm_module"]["installed_identity"]["mode"], "0600")
        self.assertEqual(summary["public_files"]["modules/msm.ko"]["mode"], "0644")

    def test_cli_emits_no_success_before_actual_final_retention(self):
        args = SimpleNamespace(icc_kernel_bundle=self.bundle, icc_bundle_sha256=self.pin)
        output = io.StringIO()
        with contextlib.redirect_stdout(output), \
             mock.patch.object(consumer, "build") as build, \
             mock.patch.object(consumer, "run_guest") as guest, \
             mock.patch.object(consumer.subprocess, "run") as run:
            consumer.inspect_msm_bundle(args)
        for boundary in (build, guest, run):
            boundary.assert_not_called()
        result = json.loads(output.getvalue())
        self.assertEqual(result["schema"], "tb371fc-msm-bundle-input-check-v1")
        self.assertIs(result["input_bytes_verified"], True)
        self.assertIs(result["retained_input_bytes_verified"], True)
        self.assertIs(result["modules_loaded"], False)
        self.assertIs(result["guest_started"], False)
        for key in FLAGS:
            self.assertIs(result[key], False)
        retained = consumer.verify_cpufreq_bundle_retained
        def changed(directory, raw):
            path = Path(directory) / "modules/msm.ko"
            path.write_bytes(path.read_bytes() + b"changed after the input snapshot")
            return retained(directory, raw)
        output = io.StringIO()
        with contextlib.redirect_stdout(output), \
             mock.patch.object(consumer, "verify_cpufreq_bundle_retained", side_effect=changed):
            with self.assertRaises(ValueError):
                consumer.inspect_msm_bundle(args)
        self.assertEqual(output.getvalue(), "")

    def test_new_cli_requires_external_pin_and_cannot_enable_build_or_run(self):
        argv = ["consumer", "check-msm-bundle", "--icc-kernel-bundle", str(self.bundle),
                "--icc-bundle-sha256", self.pin]
        output = io.StringIO()
        with mock.patch.object(consumer.sys, "argv", argv), contextlib.redirect_stdout(output):
            consumer.main()
        self.assertEqual(json.loads(output.getvalue())["bundle"]["new_signed_module_count"], 28)
        bad = (argv[:-2],
               ["consumer", "build", "--linux-source", "source", "--dtc", "dtc",
                "--output", "out", "--msm-inputs"],
               ["consumer", "run", "--qemu", "qemu", "--qemu-source", "source",
                "--artifacts", "inputs", "--output", "out", "--msm-inputs"])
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
