#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Owned compile-header projections; no compiler, QEMU, firmware or module load.

The reused bundle fixture has authored signature-shaped bytes and dependency
metadata. Real public byte/config/IKCONFIG admission and the production generator
run. The probe is an authored AArch64 ELF-shaped byte string, not compiler output.
A separate CI step must compile the complete unchanged PID1 with the four headers.
"""
import copy
import hashlib
import json
from pathlib import Path
import re
import struct
import tempfile
from types import SimpleNamespace
import unittest
from unittest import mock

import mm8013_ktz_consumer as consumer
import test_cpufreq_venus_core_bundle as fixture


HEADER_NAMES = (
    "usb-module-plan.h", "native-qce-bwmon-plan.h",
    "native-mdss-plan.h", "native-venus-plan.h",
)
ROW_KEYS = ("name", "filename", "identity", "installed_path", "depends", "slot", "dependency_mask")
FALSE_FIELDS = (
    "consumer_payload_bytes_read", "probe_bytes_read", "compiler_executed",
    "modules_loaded", "runtime_wired", "native_probe_qualified",
    "firmware_loading_qualified", "pas9_qualified", "hfi_initialization_qualified",
    "physical_or_guest_qualification",
)


def canonical_sha(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"),
                                     ensure_ascii=True).encode("ascii")).hexdigest()


def defines(raw):
    result = {}
    for line in raw.decode("ascii").splitlines():
        if line.startswith("#define "):
            _, key, value = line.split(" ", 2)
            if key in result:
                raise ValueError("duplicate generated macro")
            result[key] = value
    return result


def initializer_rows(raw, direct_mask):
    """Read the actual C initializer grammar, independently of the view objects."""
    pattern = (r'\{"([A-Za-z0-9_.-]+)", "([A-Za-z0-9_.-]+)", "([0-9a-f]{64})"' +
               (r", ([0-9]+)UL" if direct_mask else "") + r"\},")
    rows = []
    for line in raw.decode("ascii").splitlines():
        text = line.strip().removesuffix(chr(92)).rstrip()
        if not text.startswith("{"):
            continue
        match = re.fullmatch(pattern, text)
        if match is None:
            raise ValueError("generated C initializer differs")
        values = match.groups()
        rows.append((*values[:3], int(values[3])) if direct_mask else values)
    return rows


class NativeVenusCompileHeaderTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.directory = self.root / "bundle"
        self.directory.mkdir()
        self.record, self.pin = fixture.fixture(self.directory, helper_count=3)
        self.summary, self.payload = consumer.read_cpufreq_bundle(
            self.directory, self.pin, **fixture.OPTIONS)
        self.plan = consumer.native_venus_root_plan(self.record, self.pin)
        probe = bytearray(64)
        probe[:7] = b"\x7fELF\x02\x01\x01"
        struct.pack_into("<HHI", probe, 16, 2, 183, 1)
        struct.pack_into("<Q", probe, 24, 0x400000)
        self.probe_bytes = bytes(probe) + b"AUTHORED-NOT-COMPILER-OUTPUT"
        self.probe = consumer.native_qbw_elf(self.probe_bytes)

    def generate(self, *, record=None, plan=None, pin=None, probe=None):
        return consumer.native_venus_compile_headers(
            self.record if record is None else record, self.plan if plan is None else plan,
            self.pin if pin is None else pin, self.probe if probe is None else probe)

    def union_graph(self, record=None):
        selection = (self.record if record is None else record)["venus_core_inputs"]["selection"]
        return {path: set(selection["modinfo_graph"][path]) | set(selection["depmod_graph"][path])
                for path in selection["selected_paths"]}

    def closure(self, root, graph):
        found, work = set(), [root]
        while work:
            node = work.pop()
            if node not in found:
                found.add(node)
                work.extend(graph[node])
        return found

    def assert_view(self, view, *, plan=None, pin=None):
        plan = self.plan if plan is None else plan
        self.assertEqual(view["module_profile"], fixture.PROFILE)
        self.assertEqual(view["selected_module_count"], plan["selected_module_count"])
        self.assertEqual(view["manifest_sha256"], self.pin if pin is None else pin)
        self.assertEqual(view["selection_sha256"], plan["selection_sha256"])
        self.assertEqual(view["native_venus_plan_sha256"], plan["sha256"])
        self.assertEqual(view["sha256"], canonical_sha({k: v for k, v in view.items() if k != "sha256"}))

    def test_four_headers_bind_real_n_and_distinct_ordered_views(self):
        generated = self.generate()
        self.assertEqual(self.summary["new_signed_module_count"], 32)  # authored fixture count
        self.assertEqual((len(self.summary["public_files"]), len(self.payload)), (38, 39))
        self.assertEqual(generated["selected_module_count"], 32)
        self.assertEqual(generated["module_profile"], fixture.PROFILE)
        self.assertEqual(set(generated["headers"]), set(HEADER_NAMES))
        self.assertEqual(set(generated["header_identities"]), set(HEADER_NAMES))
        for key in FALSE_FIELDS:
            self.assertIs(generated[key], False)
        views = generated["base_plans"]
        self.assertEqual(set(views), {"usb", "qbw", "mdss"})
        before = {}
        for segment in ("usb", "qbw", "mdss"):
            view = views[segment]
            self.assert_view(view)
            self.assertEqual(view["schema"], "tb371fc-native-venus-base-segment-v1")
            self.assertEqual(view["segment"], segment)
            self.assertEqual(view["preceding_plan_sha256"], before)
            self.assertEqual(view["modules"], [
                {key: row[key] for key in ROW_KEYS} for row in self.plan["base_segments"][segment]])
            before[segment] = view["sha256"]
        msm = generated["msm_root_plan"]
        self.assert_view(msm)
        self.assertEqual(msm["schema"], "tb371fc-native-venus-msm-root-view-v1")
        self.assertEqual(views["mdss"]["msm_root_plan_sha256"], msm["sha256"])
        identities = [view["sha256"] for view in views.values()] + [msm["sha256"], self.plan["sha256"]]
        self.assertEqual(len(set(identities)), 5)
        expected_plan_macros = (
            ("usb-module-plan.h", "CONSUMER_USB_PLAN_SHA", views["usb"]["sha256"]),
            ("native-qce-bwmon-plan.h", "CONSUMER_NATIVE_PLAN_SHA", views["qbw"]["sha256"]),
            ("native-mdss-plan.h", "CONSUMER_MDSS_PLAN_SHA", views["mdss"]["sha256"]),
            ("native-venus-plan.h", "CONSUMER_VENUS_PLAN_SHA", self.plan["sha256"]),
        )
        for name, macro, digest in expected_plan_macros:
            raw = generated["headers"][name]
            self.assertEqual(json.loads(defines(raw)[macro]), digest)
            self.assertEqual(generated["header_identities"][name],
                             {"bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()})
        for name, macro in zip(HEADER_NAMES, (
                "CONSUMER_USB_MANIFEST_SHA", "CONSUMER_NATIVE_MANIFEST_SHA",
                "CONSUMER_MDSS_MANIFEST_SHA", "CONSUMER_VENUS_MANIFEST_SHA")):
            self.assertEqual(json.loads(defines(generated["headers"][name])[macro]), self.pin)
        for segment, name, macro in (
                ("usb", HEADER_NAMES[0], "CONSUMER_USB_MODULE_COUNT"),
                ("qbw", HEADER_NAMES[1], "CONSUMER_NATIVE_MODULE_COUNT"),
                ("mdss", HEADER_NAMES[2], "CONSUMER_MDSS_MODULE_COUNT")):
            self.assertEqual(int(defines(generated["headers"][name])[macro]),
                             len(self.plan["base_segments"][segment]))
        qbw_macros = defines(generated["headers"][HEADER_NAMES[1]])
        for filename, macro in (("qcrypto.ko", "CONSUMER_NATIVE_QCE_MASK"),
                                ("icc-bwmon.ko", "CONSUMER_NATIVE_BWMON_MASK")):
            self.assertEqual(int(qbw_macros[macro].removesuffix("UL")),
                             views["qbw"]["required_masks"][filename])
        self.assertEqual(json.loads(qbw_macros["CONSUMER_NATIVE_PROBE_SHA"]), self.probe["sha256"])
        self.assertEqual(int(defines(generated["headers"][HEADER_NAMES[2]])[
            "CONSUMER_MDSS_REQUIRED_MASK"].removesuffix("UL")), msm["required_mask"])
        self.assertEqual(json.loads(defines(generated["headers"][HEADER_NAMES[0]])[
            "CONSUMER_USB_MODULE_PROFILE"]), fixture.PROFILE)
        self.assertEqual(json.loads(defines(generated["headers"][HEADER_NAMES[2]])[
            "CONSUMER_MDSS_ROOT_PLAN_SHA"]), msm["sha256"])
        for segment, filename, masked in (
                ("usb", HEADER_NAMES[0], False), ("qbw", HEADER_NAMES[1], True),
                ("mdss", HEADER_NAMES[2], True)):
            expected = [(row["name"], row["filename"], row["identity"]["sha256"]) +
                        ((row["dependency_mask"],) if masked else ())
                        for row in self.plan["base_segments"][segment]]
            self.assertEqual(initializer_rows(generated["headers"][filename], masked), expected)
        self.assertEqual(generated["headers"][HEADER_NAMES[3]],
                         consumer.native_venus_root_header(self.record, self.plan, self.pin))
        shared = next(row for row in self.plan["root_modules"] if row["filename"] == "mdt_loader.ko")
        self.assertGreaterEqual(shared["previous_index"], 0)
        actual = self.plan["previous_modules"][shared["previous_index"]]
        emitted = next(row for row in initializer_rows(generated["headers"][HEADER_NAMES[2]], True)
                       if row[0] == shared["name"])
        self.assertEqual(emitted, (actual["name"], actual["filename"],
                                   actual["identity"]["sha256"], actual["dependency_mask"]))
        consumer.verify_cpufreq_bundle_retained(self.directory, self.payload)

    def test_transitive_masks_and_msm_view_use_the_same_union_edges(self):
        record = copy.deepcopy(self.record)
        selection = record["venus_core_inputs"]["selection"]
        by_name = {row["name"]: row["installed_path"] for row in record["modules"]}
        selected = by_name["drm_display_helper"]
        extra = by_name["drm_panel_orientation_quirks"]
        self.assertNotIn(extra, selection["modinfo_graph"][selected])
        self.assertNotIn(extra, selection["depmod_graph"][selected])
        selection["depmod_graph"][selected].append(extra)
        graph = {path: sorted(set(selection["modinfo_graph"][path]) |
                              set(selection["depmod_graph"][path]))
                 for path in selection["selected_paths"]}
        selection["load_order"] = fixture.postorder(graph, selection["selected_paths"])
        dep_bytes = "".join(path + ": " + " ".join(selection["depmod_graph"][path]) + "\n"
                            for path in selection["selected_paths"]).encode("ascii")
        selection["modules_dep"] = fixture.usb.identity(dep_bytes)
        record["dependency_closure"]["modules_dep"] = copy.deepcopy(selection["modules_dep"])
        pin = fixture.hash22.save_record(self.directory, record)
        summary, raw = consumer.read_cpufreq_bundle(self.directory, pin, **fixture.OPTIONS)
        self.assertEqual(summary["new_signed_module_count"], 32)
        plan = consumer.native_venus_root_plan(record, pin)
        generated = self.generate(record=record, plan=plan, pin=pin)
        previous = plan["previous_modules"]
        slots = {row["installed_path"]: row["slot"] for row in previous}
        path_by_file = {row["filename"]: row["installed_path"] for row in previous}
        for segment, view in generated["base_plans"].items():
            self.assert_view(view, plan=plan, pin=pin)
            for row in view["modules"]:
                self.assertEqual(set(row["depends"]), set(graph[row["installed_path"]]))
                self.assertEqual(row["dependency_mask"],
                                 sum(1 << slots[p] for p in graph[row["installed_path"]]))
                self.assertLess(row["dependency_mask"], 1 << row["slot"])
            for root in view["roots"]:
                reachable = self.closure(path_by_file[root], graph)
                self.assertEqual(view["required_masks"][root], sum(1 << slots[p] for p in reachable))
        emitted = next(row for row in initializer_rows(generated["headers"][HEADER_NAMES[2]], True)
                       if row[0] == "drm_display_helper")
        self.assertNotEqual(emitted[3] & (1 << slots[extra]), 0)
        msm = generated["msm_root_plan"]
        wanted = self.closure(by_name["msm"], graph)
        self.assertEqual(msm["load_order"],
                         [r["installed_path"] for r in previous if r["installed_path"] in wanted])
        self.assertEqual(msm["required_mask"], sum(1 << slots[p] for p in wanted))
        self.assertEqual(generated["base_plans"]["mdss"]["required_masks"]["msm.ko"],
                         msm["required_mask"])
        consumer.verify_cpufreq_bundle_retained(self.directory, raw)

    def test_rehashed_stale_plan_and_typed_mutations_are_rejected(self):
        mutations = (
            lambda p: p.update(selected_module_count=True),
            lambda p: p.update(module_profile=consumer.MSM_MODULE_PROFILE),
            lambda p: p.update(manifest_sha256="0" * 64),
            lambda p: p.update(selection_sha256="1" * 64),
            lambda p: p["previous_modules"][0].update(slot=1),
            lambda p: p["previous_modules"][-1].update(dependency_mask=0),
            lambda p: p["base_segments"]["qbw"][0]["identity"].update(sha256="2" * 64),
            lambda p: p["root_modules"][-1].update(previous_index=0),
            lambda p: p["root_modules"][-1].update(dependency_mask=True),
        )
        for index, mutate in enumerate(mutations):
            with self.subTest(mutation=index):
                plan = copy.deepcopy(self.plan)
                mutate(plan)
                plan["sha256"] = canonical_sha({k: v for k, v in plan.items() if k != "sha256"})
                with self.assertRaises(ValueError):
                    self.generate(plan=plan)
        with self.assertRaises(ValueError):
            self.generate(pin="3" * 64)
        malformed = copy.deepcopy(self.record)
        malformed["venus_core_inputs"]["selection"]["resolved_module_count"] = True
        with self.assertRaises(ValueError):
            self.generate(record=malformed)

    def test_probe_identity_is_typed_bounded_and_only_a_caller_identity(self):
        invalid = (
            None, False, [], {"bytes": True, "sha256": self.probe["sha256"]},
            {"bytes": 63, "sha256": self.probe["sha256"]},
            {"bytes": 1024 * 1024 + 1, "sha256": self.probe["sha256"]},
            {"bytes": 64, "sha256": "A" * 64}, {"bytes": 64, "sha256": "z" * 64},
            {**self.probe, "compiled": True},
        )
        for value in invalid:
            with self.subTest(probe=value), self.assertRaises(ValueError):
                consumer.native_venus_compile_headers(self.record, self.plan, self.pin, value)
        original = self.generate()
        for size in (64, 1024 * 1024):
            other = {"bytes": size, "sha256": "4" * 64}
            actual = self.generate(probe=other)
            self.assertEqual(actual["probe_identity"], other)
            self.assertFalse(actual["probe_bytes_read"])
            self.assertFalse(actual["compiler_executed"])
            self.assertEqual(actual["base_plans"], original["base_plans"])
            self.assertEqual(actual["msm_root_plan"], original["msm_root_plan"])
            for name in HEADER_NAMES:
                if name == "native-qce-bwmon-plan.h":
                    self.assertNotEqual(actual["headers"][name], original["headers"][name])
                    self.assertEqual(json.loads(defines(actual["headers"][name])[
                        "CONSUMER_NATIVE_PROBE_SHA"]), other["sha256"])
                else:
                    self.assertEqual(actual["headers"][name], original["headers"][name])

    def test_dynamic_n_and_maximum_bounded_views_have_no_28_relabel(self):
        for helpers in (1, 35):
            with self.subTest(helpers=helpers):
                directory = self.root / ("bounded-%d" % helpers)
                directory.mkdir()
                record, pin = fixture.fixture(directory, helper_count=helpers, chain=False)
                summary, raw = consumer.read_cpufreq_bundle(directory, pin, **fixture.OPTIONS)
                plan = consumer.native_venus_root_plan(record, pin)
                actual = self.generate(record=record, plan=plan, pin=pin)
                count = 29 + helpers
                self.assertEqual((summary["new_signed_module_count"], len(raw)), (count, count + 7))
                self.assertEqual(actual["selected_module_count"], count)
                for view in [*actual["base_plans"].values(), actual["msm_root_plan"]]:
                    self.assert_view(view, plan=plan, pin=pin)
                self.assertLessEqual(len(plan["previous_modules"]), 28)
                self.assertLessEqual(len({r["slot"] for r in
                                          plan["previous_modules"] + plan["root_modules"]}), 64)
                report = {key: value for key, value in actual.items() if key != "headers"}
                report["native_venus_root_plan"] = plan
                encoded = json.dumps(report, sort_keys=True, separators=(",", ":"),
                                     ensure_ascii=True).encode("ascii")
                self.assertLessEqual(len(encoded), 128 * 1024)
                self.assertNotIn(consumer.MSM_MODULE_PROFILE.encode("ascii"),
                                 actual["headers"]["usb-module-plan.h"])
                consumer.verify_cpufreq_bundle_retained(directory, raw)

    def test_generation_is_pure_and_does_not_mutate_any_inputs(self):
        inputs = copy.deepcopy((self.record, self.plan, self.probe))
        with mock.patch.object(consumer.subprocess, "run") as run, \
             mock.patch.object(consumer.subprocess, "Popen") as popen, \
             mock.patch.object(consumer, "read_verified_bytes") as read:
            first = self.generate()
            second = self.generate()
        self.assertEqual(first, second)
        self.assertEqual((self.record, self.plan, self.probe), inputs)
        run.assert_not_called()
        popen.assert_not_called()
        read.assert_not_called()
        first["base_plans"]["usb"]["modules"][0]["identity"]["sha256"] = "5" * 64
        first["base_plans"]["usb"]["modules"][0]["depends"].append("authored-invalid")
        self.assertEqual((self.record, self.plan, self.probe), inputs)
        self.assertEqual(second, self.generate())

    def test_old_profile_generators_and_runtime_entry_guards_remain_closed(self):
        self.generate()
        with self.assertRaises(ValueError):
            consumer.usb_module_plan(self.record, native_qce_bwmon=True, native_mdss=True,
                                     l3_icc_memory_snapshot_inputs=True)
        with self.assertRaises(ValueError):
            consumer.msm_module_plan(self.record, l3_icc_memory_snapshot_inputs=True)
        with mock.patch.object(consumer.subprocess, "run") as run, \
             mock.patch.object(consumer.subprocess, "Popen") as popen:
            for entry in (consumer.build_cpufreq, consumer.build, consumer.run_guest):
                with self.subTest(entry=entry.__name__), self.assertRaises(ValueError):
                    entry(SimpleNamespace(venus_core_inputs=True))
        run.assert_not_called()
        popen.assert_not_called()


if __name__ == "__main__":
    unittest.main()
