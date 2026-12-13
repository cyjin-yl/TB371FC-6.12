#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Owned Venus input fixtures. No CMS, modinfo, depmod, module load or guest.

The signed-module bytes have authored PKCS#7-shaped trailers, not genuine CMS.
Both dependency graphs and tool/source/retention claims are authored metadata.
Real production admission, public byte/ABI checks, CLI and retention are used.
"""
import contextlib
import copy
import io
import json
from pathlib import Path
import struct
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest import mock

import mm8013_ktz_consumer as consumer
import test_cpufreq_consumer as cpu
import test_usb_consumer as usb
import test_cpufreq_qce_hash_bundle as hash22
import test_cpufreq_bwmon_bundle as bwmon
import test_cpufreq_msm_bundle as msm
import test_l3_icc_memory_snapshot_inputs as memory

PROFILE = "usb-qce-hash-bwmon-msm-venus-core-v1"
ROOT = "kernel/drivers/media/platform/qcom/venus/venus-core.ko"
PRODUCER = "scripts/research/build/icc_kernel_bundle.py"
PRODUCER_ID = {"bytes": 146426,
               "sha256": "ea896d251f78f63d15c5d0b9bec797e2d27ebb03cd1fe419bfb5bc58263d091f",
               "mode": "0644"}
MEMORY_PATCH = "mainline-port/backports/linux-6.12/icc-bundle/0008-interconnect-snapshot-l3-init-floor.patch"
MEMORY_PATCH_ID = {"bytes": 7937,
                   "sha256": "2a1610734b905e5392bbc272d0490c87fb8f632869b708a41bad8e52eab09707",
                   "mode": "0644"}
SOURCES = {
    "drivers/media/platform/qcom/venus/Kconfig": {
        "bytes": 518, "sha256": "5071ad606f722c5ef50c1db799c6667366051dd261ec328fa119d74326eb862b",
        "mode": "0644"},
    "drivers/media/platform/qcom/venus/Makefile": {
        "bytes": 511, "sha256": "819838fb7a556484f31ae00a60abe922d9eabca0edbc62b7d647c9875c142b66",
        "mode": "0644"},
    "drivers/media/platform/qcom/venus/core.c": {
        "bytes": 25461, "sha256": "cf0dfba57615501ffd43e51367a6bc203402263b370fbc0ef9411b9701c69699",
        "mode": "0644"},
}
FALSE_FIELDS = (
    "module_load_executed", "native_probe_qualified", "firmware_loading_qualified",
    "pas9_qualified", "hfi_initialization_qualified", "video_session_qualified",
    "physical_or_guest_qualification",
)
OPTIONS = {"venus_core_inputs": True, "l3_icc_memory_snapshot_inputs": True}


def postorder(graph, roots):
    """Serialize a known acyclic authored fixture; this is not a validator."""
    order, emitted = [], set()
    for root in roots:
        stack = [(root, False)]
        while stack:
            node, after = stack.pop()
            if node in emitted:
                continue
            if after:
                emitted.add(node)
                order.append(node)
            else:
                stack.append((node, True))
                stack.extend((child, False) for child in reversed(graph[node]))
    return order


def signed_row(root, record, path, depends):
    filename = Path(path).name
    name = filename[:-3].replace("-", "_")
    vermagic = consumer.CPUFREQ_RELEASE + " SMP preempt mod_unload aarch64"
    header = bytearray(64)
    header[:6] = b"\x7fELF\x02\x01"
    struct.pack_into("<HH", header, 16, 1, 183)
    payload = bytes(header) + b"vermagic=" + vermagic.encode("ascii") + b"\0" + name.encode("ascii")
    signature = b"AUTHORED-VENUS-FORMAT-ONLY-" + name.encode("ascii")
    data = payload + signature + bytes((0, 0, 2, 0, 0, 0, 0, 0))
    data += struct.pack(">I", len(signature)) + b"~Module signature appended~\n"
    hash22.replace_public(root, record, "modules/" + filename, data)
    ident = usb.identity(data)
    return {
        "filename": filename, "name": name, "identity": ident,
        "installed_identity": dict(ident), "installed_path": path, "depends": list(depends),
        "vermagic": vermagic, "signature": {
            "sig_id": "PKCS#7", "hash": "sha512", "signer": "AUTHORED-NOT-CMS",
            "key_id": "fixture", "detached_bytes": len(signature),
            "detached_sha256": consumer.sha(signature),
            "verified_with_exact_generated_certificate": True},
    }


def sync_discovery(record):
    """Keep fixture claims aligned after deliberate authored metadata changes."""
    receipt = record["venus_core_inputs"]
    selected = receipt["selection"]
    nodes = {}
    for row in record["modules"]:
        fields = {"name": (row["name"] + "\n").encode("ascii"),
                  "depends": (",".join(row["depends"]) + "\n").encode("ascii")}
        nodes[row["installed_path"]] = {
            "identity": copy.deepcopy(row["installed_identity"]), "name": row["name"],
            "depends": list(row["depends"]),
            "metadata_fields": {key: {"bytes": len(raw), "sha256": consumer.sha(raw)}
                                for key, raw in fields.items()}}
    selected["discovery_modules"] = nodes
    selected["module_read_bytes"] = sum(row["identity"]["bytes"] for row in nodes.values())
    receipt["final_installed_retention"]["module_bytes_read"] = selected["module_read_bytes"]
    receipt["venus_core_module"] = copy.deepcopy(next(
        row for row in record["modules"] if row["installed_path"] == ROOT))
    msm.sync_selected_rows(record)


def fixture(root, helper_count=1, chain=False):
    """The chosen counts are fixture cases, never predictions of producer N."""
    record, _ = msm.fixture(root)
    config = (root / "config").read_bytes()
    wanted = {**memory.CONFIG, "CONFIG_VIDEO_QCOM_VENUS": "m"}
    prefixes = tuple((key + "=").encode("ascii") for key in wanted)
    disabled = {("# " + key + " is not set").encode("ascii") for key in wanted}
    config = b"\n".join(line for line in config.splitlines()
                         if not line.startswith(prefixes) and line not in disabled) + b"\n"
    config += "".join("# " + key + " is not set\n" if value == "n" else key + "=" + value + "\n"
                      for key, value in wanted.items()).encode("ascii")
    msm.replace_config(root, record, config)
    memory.select_memory(record, config)
    record["producer"]["files"][PRODUCER] = dict(PRODUCER_ID)
    record["producer"]["files"][MEMORY_PATCH] = dict(MEMORY_PATCH_ID)
    helpers = ["kernel/drivers/media/authored/venus-ref-%02d.ko" % index
               for index in range(helper_count)]
    root_deps = [Path(path).stem.replace("-", "_") for path in (helpers[:1] if chain else helpers)]
    root_deps.append("mdt_loader")
    additions = {ROOT: root_deps}
    for index, path in enumerate(helpers):
        additions[path] = ([Path(helpers[index + 1]).stem.replace("-", "_")]
                           if chain and index + 1 < len(helpers) else ["v4l2_cci"])
    record["modules"].extend(signed_row(root, record, path, additions[path]) for path in sorted(additions))
    names = [row["filename"] for row in record["modules"]]
    paths = [row["installed_path"] for row in record["modules"]]
    by_name = {row["name"]: row["installed_path"] for row in record["modules"]}
    info = {row["installed_path"]: [by_name[name.replace("-", "_")] for name in row["depends"]]
            for row in record["modules"]}
    dep = copy.deepcopy(info)
    # This redundant direct edge is absent from modinfo. Both root closures agree.
    dep[ROOT].append(by_name["v4l2_cci"])
    union = {path: sorted(set(info[path]) | set(dep[path])) for path in paths}
    dep_text = "".join(path + ": " + " ".join(dep[path]) + "\n" for path in paths).encode("ascii")
    dep_identity = usb.identity(dep_text)
    record["module_profile"] = PROFILE
    record["dependency_closure"].update(
        installed_count=len(names), selected_count=len(names), modules_dep=dep_identity)
    for key in ("qce_hash_inputs", "bwmon_inputs", "msm_inputs"):
        record[key].update(module_profile=PROFILE, requested_module_count=len(names),
                           requested_modules=names[:])
    selected = {
        "schema": "tb371fc-venus-core-module-selection-v1", "module_profile": PROFILE,
        "base_module_profile": msm.PROFILE, "base_modules": list(consumer.MSM_MODULES),
        "requested_root": ROOT, "resolved_module_count": len(names), "resolved_modules": names[:],
        "selected_paths": paths, "installed_dep_rows": len(paths), "modules_dep": dep_identity,
        "modinfo_tool": {"bytes": 27, "sha256": consumer.sha(b"authored unread modinfo tool"), "mode": "0755"},
        "discovery_modules": {}, "modinfo_graph": info, "depmod_graph": dep,
        "root_modinfo_reachable": sorted(postorder(info, [ROOT])),
        "root_depmod_reachable": sorted(postorder(dep, [ROOT])),
        "load_order": postorder(union, paths),
        "load_order_scope": "all selected modules; union of modinfo and modules.dep",
        "direct_edges_required_equal": False, "metadata_command_count": 2 * len(paths),
        "module_read_bytes": 0, "discovery_inputs_retained": True,
    }
    builtin = (root / "modules.builtin").read_bytes()
    record["config_dependency_sources"]["fixed_sources"].update(copy.deepcopy(SOURCES))
    record["venus_core_inputs"] = {
        "schema": "tb371fc-venus-core-build-inputs-v1", "module_profile": PROFILE,
        "requested_root": ROOT, "requested_module_count": len(names), "requested_modules": names[:],
        "additional_modules": names[28:],
        "configuration": {"CONFIG_VIDEO_QCOM_VENUS": {
            "baseline": {"present": True, "value": "m"},
            "effective": {"present": True, "value": "m"}, "requested_change": False}},
        "baseline_config": copy.deepcopy(bwmon.BASELINE),
        "effective_config": {"bytes": len(config), "sha256": consumer.sha(config)},
        "modules_builtin": {"bytes": len(builtin), "sha256": consumer.sha(builtin)},
        "module_builtin_path": ROOT.removeprefix("kernel/"), "module_builtin_present": False,
        "dependency_sources": copy.deepcopy(SOURCES), "venus_core_module": {},
        "selection": selected, "external_firmware_input_added": False,
        "final_installed_retention": {"files": len(names) + 1, "module_bytes_read": 0,
                                     "installed_inputs_retained": True, "modinfo_executable_retained": True},
        **dict.fromkeys(FALSE_FIELDS, False),
    }
    sync_discovery(record)
    return record, hash22.save_record(root, record)


class VenusCoreBundleInputTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.bundle = self.root / "bundle"
        self.bundle.mkdir()
        self.record, self.pin = fixture(self.bundle)

    def read(self, record=None):
        pin = self.pin if record is None else hash22.save_record(self.bundle, record)
        return consumer.read_cpufreq_bundle(self.bundle, pin, **OPTIONS)

    def admission(self, record):
        return consumer.cpufreq_bundle_record(record, **OPTIONS)

    def test_default_and_explicit_false_preserve_old_profiles_and_reject_venus_metadata(self):
        for label, maker, options in (
                ("legacy", cpu.bundle_fixture, {}), ("usb", usb.bundle_fixture, {"usb_reference": True}),
                ("hash", hash22.bundle_fixture, {"qce_hash_inputs": True}),
                ("bwmon", bwmon.fixture, {"bwmon_inputs": True}), ("msm", msm.fixture, {"msm_inputs": True})):
            path = self.root / label
            path.mkdir()
            record, pin = maker(path)
            with self.subTest(label=label), mock.patch.object(
                    consumer, "venus_core_bundle_selection", side_effect=AssertionError("not selected")):
                before = consumer.read_cpufreq_bundle(path, pin, **options)
                after = consumer.read_cpufreq_bundle(path, pin, **options, venus_core_inputs=False)
            self.assertEqual(before, after)
            self.assertNotIn("venus_core_inputs", before[0])
            record["venus_core_inputs"] = None
            with self.assertRaises(ValueError):
                consumer.cpufreq_bundle_record(record, **options)
        path = self.root / "memory-msm"
        path.mkdir()
        record, _ = msm.fixture(path)
        prefixes = tuple((key + "=").encode("ascii") for key in memory.CONFIG)
        disabled = {("# " + key + " is not set").encode("ascii") for key in memory.CONFIG}
        config = b"\n".join(line for line in (path / "config").read_bytes().splitlines()
                              if not line.startswith(prefixes) and line not in disabled) + b"\n"
        config += b"CONFIG_DEBUG_FS=y\nCONFIG_DEBUG_FS_ALLOW_ALL=y\n"
        config += b"# CONFIG_DEBUG_FS_DISALLOW_MOUNT is not set\n# CONFIG_DEBUG_FS_ALLOW_NONE is not set\n"
        msm.replace_config(path, record, config)
        memory.select_memory(record, config)
        pin = hash22.save_record(path, record)
        options = {"msm_inputs": True, "l3_icc_memory_snapshot_inputs": True}
        self.assertEqual(consumer.read_cpufreq_bundle(path, pin, **options),
                         consumer.read_cpufreq_bundle(path, pin, **options, venus_core_inputs=False))

    def test_selector_is_strict_exclusive_and_never_inferred_from_manifest(self):
        for value in (False, 0, 1, None, "true", [], {}):
            with self.subTest(value=value), self.assertRaises(ValueError):
                consumer.cpufreq_bundle_record(self.record, venus_core_inputs=value,
                                               l3_icc_memory_snapshot_inputs=True)
        for options in ({}, {"l3_icc_memory_snapshot_inputs": False},
                        {"l3_icc_memory_snapshot_inputs": True, "l3_icc_diagnostic_inputs": True},
                        *({"l3_icc_memory_snapshot_inputs": True, key: True} for key in
                          ("usb_reference", "qce_hash_inputs", "bwmon_inputs", "msm_inputs"))):
            with self.subTest(options=options), self.assertRaises(ValueError):
                consumer.cpufreq_bundle_record(self.record, venus_core_inputs=True, **options)
        for options in ({}, {"usb_reference": True}, {"qce_hash_inputs": True},
                        {"bwmon_inputs": True}, {"msm_inputs": True}):
            with self.subTest(old=options), self.assertRaises(ValueError):
                consumer.cpufreq_bundle_record(self.record, **options)
        for value in (0, 1, None, "true"):
            with self.assertRaises(ValueError):
                consumer.read_cpufreq_bundle(None, None, venus_core_inputs=value)

    def test_real_bytes_dynamic_counts_two_graphs_and_plan_are_input_only(self):
        for helpers in (1, 2, 35):
            path = self.root / ("dynamic-%d" % helpers)
            path.mkdir()
            record, pin = fixture(path, helper_count=helpers)
            with mock.patch.object(consumer.subprocess, "run") as run, \
                 mock.patch.object(consumer.subprocess, "Popen") as popen, \
                 mock.patch.object(consumer, "build") as build, \
                 mock.patch.object(consumer, "run_guest") as guest:
                summary, raw = consumer.read_cpufreq_bundle(path, pin, **OPTIONS)
                consumer.verify_cpufreq_bundle_retained(path, raw)
            for boundary in (run, popen, build, guest):
                boundary.assert_not_called()
            count = 29 + helpers
            self.assertEqual((summary["new_signed_module_count"], len(summary["public_files"]), len(raw)),
                             (count, count + 6, count + 7))
            selection = record["venus_core_inputs"]["selection"]
            self.assertNotEqual(selection["modinfo_graph"][ROOT], selection["depmod_graph"][ROOT])
            self.assertEqual(selection["root_modinfo_reachable"], selection["root_depmod_reachable"])
            for key in ("qce_hash_inputs", "bwmon_inputs", "msm_inputs"):
                self.assertEqual(summary[key]["module_profile"], PROFILE)
                self.assertEqual(summary[key]["requested_module_count"], count)
            self.assertEqual(summary["l3_icc_memory_snapshot_inputs"]["producer_source_declarations"][PRODUCER],
                             PRODUCER_ID)
            self.assertTrue(summary["l3_icc_memory_snapshot_inputs"]["consumer_image_ikconfig_reverified"])
            for key in ("msm_module_plan", "usb_module_plan", "native_qce_bwmon_plan", "native_mdss_plan"):
                self.assertNotIn(key, summary)
            plan = summary["venus_core_declared_module_plan"]
            self.assertEqual(plan["selected_module_count"], count)
            self.assertEqual(plan["manifest_sha256"], pin)
            rows = {row["filename"]: row for row in record["modules"]}
            seen = set()
            for row in plan["modules"]:
                self.assertEqual(row["identity"], rows[row["filename"]]["identity"])
                self.assertLessEqual(set(row["depends"]), seen)
                seen.add(row["filename"])
            self.assertEqual(seen, set(selection["resolved_modules"]))
            for key in FALSE_FIELDS:
                self.assertIs(summary["venus_core_inputs"][key], False)
            self.assertFalse(plan["modules_loaded"])
            self.assertFalse(summary["consumer_cryptographic_reverification"])
            self.assertFalse(summary["consumer_dependency_graph_reverification"])
            self.assertTrue(summary["venus_core_inputs"]["consumer_declared_graph_consistency_checked"])

    def test_exact_fields_types_sources_subreceipts_and_final_retention(self):
        changes = (
            (("venus_core_inputs", "extra"), False),
            (("venus_core_inputs", "requested_module_count"), True),
            (("venus_core_inputs", "external_firmware_input_added"), 0),
            (("venus_core_inputs", "final_installed_retention", "files"), True),
            (("venus_core_inputs", "final_installed_retention", "module_bytes_read"), 0),
            (("venus_core_inputs", "final_installed_retention", "installed_inputs_retained"), 1),
            (("venus_core_inputs", "final_installed_retention", "modinfo_executable_retained"), False),
            (("venus_core_inputs", "selection", "extra"), 0),
            (("venus_core_inputs", "selection", "resolved_module_count"), True),
            (("venus_core_inputs", "selection", "metadata_command_count"), 0),
            (("venus_core_inputs", "selection", "installed_dep_rows"), True),
            (("venus_core_inputs", "selection", "direct_edges_required_equal"), 0),
            (("venus_core_inputs", "selection", "modinfo_tool", "bytes"), True),
            (("venus_core_inputs", "selection", "modules_dep", "extra"), False),
            (("producer", "files", PRODUCER, "sha256"), "0" * 64),
            (("producer", "files", PRODUCER, "bytes"), 118640),
            (("venus_core_inputs", "baseline_config", "sha256"), "0" * 64),
            (("venus_core_inputs", "venus_core_module", "name"), "other"),
        )
        for keys, value in changes:
            record = copy.deepcopy(self.record)
            at = record
            for key in keys[:-1]:
                at = at[key]
            at[keys[-1]] = value
            with self.subTest(keys=keys), self.assertRaises(ValueError):
                self.admission(record)
        for key in ("qce_hash_inputs", "bwmon_inputs", "msm_inputs"):
            for field, value in (("requested_module_count", 28), ("requested_module_count", True),
                                 ("requested_modules", list(consumer.MSM_MODULES)), ("module_profile", msm.PROFILE)):
                record = copy.deepcopy(self.record)
                record[key][field] = value
                with self.subTest(key=key, field=field), self.assertRaises(ValueError):
                    self.admission(record)
        for path in SOURCES:
            for place in (("venus_core_inputs", "dependency_sources"),
                          ("config_dependency_sources", "fixed_sources")):
                record = copy.deepcopy(self.record)
                record[place[0]][place[1]][path]["sha256"] = "f" * 64
                with self.subTest(path=path, place=place), self.assertRaises(ValueError):
                    self.admission(record)

    def test_unknown_duplicate_unreachable_paths_and_graph_budgets_reject(self):
        for kind in ("unknown", "duplicate", "reachable", "extra-node", "path", "mode",
                     "normalized-duplicate", "edges", "node-count", "field-size"):
            record = copy.deepcopy(self.record)
            selected = record["venus_core_inputs"]["selection"]
            if kind == "unknown":
                selected["depmod_graph"][ROOT].append("kernel/unknown.ko")
            elif kind == "duplicate":
                selected["depmod_graph"][ROOT].append(selected["depmod_graph"][ROOT][0])
            elif kind == "reachable":
                selected["root_depmod_reachable"].pop()
            elif kind == "extra-node":
                selected["modinfo_graph"]["kernel/extra.ko"] = []
            elif kind == "path":
                selected["selected_paths"][-1] = "kernel/../drivers/venus-core.ko"
            elif kind == "mode":
                selected["discovery_modules"][ROOT]["identity"]["mode"] = "644"
            elif kind == "normalized-duplicate":
                selected["resolved_modules"][-1] = "v4l2_cci.ko"
            elif kind == "edges":
                paths = selected["selected_paths"]
                selected["depmod_graph"] = {path: paths[index + 1:] for index, path in enumerate(paths)}
                selected["modinfo_graph"] = copy.deepcopy(selected["depmod_graph"])
            elif kind == "node-count":
                selected["resolved_modules"] = list(consumer.MSM_MODULES) + ["extra-%d.ko" % n for n in range(37)]
            else:
                selected["discovery_modules"][ROOT]["metadata_fields"]["name"]["bytes"] = 4097
            with self.subTest(kind=kind), self.assertRaises(ValueError):
                self.admission(record)
        path = self.root / "deep"
        path.mkdir()
        record, _ = fixture(path, helper_count=32, chain=True)
        with self.assertRaisesRegex(ValueError, "depth"):
            self.admission(record)

    def test_cycle_only_in_union_and_cycle_outside_venus_root_are_rejected(self):
        path = self.root / "union"
        path.mkdir()
        record, _ = fixture(path, helper_count=2)
        selected = record["venus_core_inputs"]["selection"]
        rows = {row["name"]: row for row in record["modules"]}
        first, second = (rows["venus_ref_%02d" % n]["installed_path"] for n in (0, 1))
        v4l2, mdt = rows["v4l2_cci"]["installed_path"], rows["mdt_loader"]["installed_path"]
        selected["modinfo_graph"].update({ROOT: [first, mdt], first: [second, v4l2], second: []})
        selected["depmod_graph"].update({ROOT: [second, mdt], second: [first], first: [v4l2]})
        by_path = {row["installed_path"]: row for row in record["modules"]}
        for module, edges in selected["modinfo_graph"].items():
            by_path[module]["depends"] = [by_path[edge]["name"] for edge in edges]
        selected["root_modinfo_reachable"] = sorted(postorder(selected["modinfo_graph"], [ROOT]))
        selected["root_depmod_reachable"] = sorted(postorder(selected["depmod_graph"], [ROOT]))
        self.assertEqual(selected["root_modinfo_reachable"], selected["root_depmod_reachable"])
        sync_discovery(record)
        with self.assertRaisesRegex(ValueError, "cycle"):
            self.admission(record)
        record = copy.deepcopy(self.record)
        selected = record["venus_core_inputs"]["selection"]
        unused = next(path for path in selected["selected_paths"]
                      if path not in selected["root_modinfo_reachable"])
        selected["depmod_graph"][unused].append(unused)
        with self.assertRaisesRegex(ValueError, "cycle"):
            self.admission(record)

    def test_public_config_builtin_abi_and_signed_trailer_checks_are_real(self):
        for kind in ("config", "builtin", "architecture", "signature", "certificate"):
            path = self.root / kind
            path.mkdir()
            record, _ = fixture(path)
            if kind == "config":
                config = (path / "config").read_bytes().replace(
                    b"CONFIG_VIDEO_QCOM_VENUS=m\n", b"CONFIG_VIDEO_QCOM_VENUS=y\n")
                msm.replace_config(path, record, config)
                record["l3_memory_snapshot"]["config"] = {"bytes": len(config), "sha256": consumer.sha(config)}
                record["venus_core_inputs"]["effective_config"] = record["l3_memory_snapshot"]["config"].copy()
            elif kind == "builtin":
                builtin = (path / "modules.builtin").read_bytes() + ROOT.encode("ascii") + b"\n"
                msm.replace_builtin(path, record, builtin)
                record["venus_core_inputs"]["modules_builtin"] = {"bytes": len(builtin), "sha256": consumer.sha(builtin)}
            elif kind in ("architecture", "signature"):
                target = path / "modules/venus-core.ko"
                data = bytearray(target.read_bytes())
                if kind == "architecture":
                    struct.pack_into("<H", data, 18, 62)
                else:
                    data[-len(b"~Module signature appended~\n") - 13] ^= 1
                hash22.replace_public(path, record, "modules/venus-core.ko", bytes(data))
                row = next(row for row in record["modules"] if row["installed_path"] == ROOT)
                row["identity"] = copy.deepcopy(record["public_files"]["modules/venus-core.ko"])
                row["installed_identity"] = copy.deepcopy(row["identity"])
                sync_discovery(record)
            else:
                certificate = (path / "signing-certificate.der").read_bytes() + b"x"
                hash22.replace_public(path, record, "signing-certificate.der", certificate)
                record["generated_certificate"] = usb.identity(certificate)
            pin = hash22.save_record(path, record)
            with self.subTest(kind=kind), self.assertRaises(ValueError):
                consumer.read_cpufreq_bundle(path, pin, **OPTIONS)

    def test_runtime_plans_headers_and_entrypoints_remain_closed(self):
        for function, args, kwargs in (
                (consumer.msm_module_plan, (self.record,), {"l3_icc_memory_snapshot_inputs": True}),
                (consumer.usb_module_plan, (self.record,), {"native_qce_bwmon": True, "native_mdss": True,
                                                          "l3_icc_memory_snapshot_inputs": True}),
                (consumer.native_qbw_plan, (self.record, {}), {"native_mdss": True,
                                                              "l3_icc_memory_snapshot_inputs": True}),
                (consumer.native_mdss_plan, (self.record, {}, {}), {"l3_icc_memory_snapshot_inputs": True})):
            with self.subTest(function=function.__name__), self.assertRaises(ValueError):
                function(*args, **kwargs)
        path = self.root / "old-runtime-headers"
        path.mkdir()
        record, pin = msm.fixture(path)
        usb_plan = consumer.usb_module_plan(record, native_qce_bwmon=True, native_mdss=True)
        native_plan = consumer.native_qbw_plan(record, usb_plan, native_mdss=True)
        whole = consumer.msm_module_plan(record)
        mdss_plan = consumer.native_mdss_plan(record, usb_plan, native_plan)
        probe = {"bytes": 128, "sha256": "e" * 64}  # Header input only; no executable is run.
        consumer.usb_module_header(usb_plan, pin, native_qce_bwmon=True, native_mdss=True)
        consumer.native_qbw_header(native_plan, usb_plan, pin, probe, native_mdss=True)
        consumer.native_mdss_header(mdss_plan, whole, usb_plan, native_plan, pin, probe)
        for label, original in (("usb", usb_plan), ("native", native_plan), ("whole", whole), ("mdss", mdss_plan)):
            changed = copy.deepcopy(original)
            changed["module_profile"] = PROFILE
            changed["sha256"] = consumer.sha(json.dumps(
                {key: value for key, value in changed.items() if key != "sha256"},
                sort_keys=True, separators=(",", ":")).encode("ascii"))
            with self.subTest(header=label), self.assertRaises(ValueError):
                if label == "usb":
                    consumer.usb_module_header(changed, pin, native_qce_bwmon=True, native_mdss=True)
                elif label == "native":
                    consumer.native_qbw_header(changed, usb_plan, pin, probe, native_mdss=True)
                else:
                    consumer.native_mdss_header(
                        changed if label == "mdss" else mdss_plan,
                        changed if label == "whole" else whole, usb_plan, native_plan, pin, probe)
        for function in (consumer.build, consumer.build_cpufreq, consumer.run_guest):
            with self.subTest(function=function.__name__), self.assertRaisesRegex(ValueError, "input-only"):
                function(SimpleNamespace(venus_core_inputs=True))

    def test_cli_real_entry_retention_and_bounded_output_without_execution(self):
        path = self.root / "cli-max-nodes"
        path.mkdir()
        _, pin = fixture(path, helper_count=35)
        argv = ["consumer", "check-venus-core-bundle", "--l3-icc-memory-snapshot-inputs",
                "--icc-kernel-bundle", str(path), "--icc-bundle-sha256", pin]
        output = io.StringIO()
        with mock.patch.object(sys, "argv", argv), contextlib.redirect_stdout(output), \
             mock.patch.object(consumer.subprocess, "run") as run, \
             mock.patch.object(consumer.subprocess, "Popen") as popen:
            consumer.main()
        run.assert_not_called()
        popen.assert_not_called()
        encoded = output.getvalue().encode("ascii")
        self.assertLessEqual(len(encoded), 128 * 1024)
        report = json.loads(encoded)
        self.assertTrue(report["input_bytes_verified"])
        self.assertTrue(report["retained_input_bytes_verified"])
        self.assertFalse(report["guest_started"])
        self.assertFalse(report["modules_loaded"])
        self.assertEqual(report["bundle"]["manifest"]["sha256"], pin)
        self.assertEqual(report["bundle"]["new_signed_module_count"], 64)
        retained = consumer.verify_cpufreq_bundle_retained
        for maximum in (1,):
            output = io.StringIO()
            with mock.patch.object(sys, "argv", argv), contextlib.redirect_stdout(output), \
                 contextlib.redirect_stderr(io.StringIO()), \
                 mock.patch.object(consumer, "VENUS_CORE_INPUT_REPORT_MAX_BYTES", maximum), \
                 mock.patch.object(consumer, "verify_cpufreq_bundle_retained", wraps=retained) as final:
                with self.assertRaises(SystemExit) as failure:
                    consumer.main()
                self.assertEqual(failure.exception.code, 1)
                final.assert_called_once()
            self.assertEqual(output.getvalue(), "")
        with mock.patch.object(sys, "argv", [x for x in argv if x != "--l3-icc-memory-snapshot-inputs"]), \
             contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            consumer.main()

    def test_late_retention_bytes_replacement_paths_and_duplicate_manifest(self):
        for kind in ("bytes", "replacement", "symlink", "extra"):
            path = self.root / ("late-" + kind)
            path.mkdir()
            _, pin = fixture(path)
            args = SimpleNamespace(icc_kernel_bundle=path, icc_bundle_sha256=pin,
                                   l3_icc_memory_snapshot_inputs=True)
            real = consumer.verify_cpufreq_bundle_retained
            def change_then_retain(directory, raw):
                target = path / "modules/venus-core.ko"
                if kind == "bytes":
                    target.write_bytes(target.read_bytes() + b"x")
                elif kind == "replacement":
                    previous = target.stat().st_ino
                    replacement = target.with_name("owned-replacement")
                    replacement.write_bytes(target.read_bytes() + b"x")
                    replacement.chmod(0o644)
                    replacement.replace(target)
                    self.assertNotEqual(target.stat().st_ino, previous)
                elif kind == "symlink":
                    alternate = path.parent / "owned-other"
                    alternate.write_bytes(target.read_bytes())
                    target.unlink()
                    target.symlink_to(alternate)
                else:
                    (path / "extra").write_bytes(b"x")
                return real(directory, raw)
            output = io.StringIO()
            with self.subTest(kind=kind), contextlib.redirect_stdout(output), \
                 mock.patch.object(consumer, "verify_cpufreq_bundle_retained", side_effect=change_then_retain):
                with self.assertRaises((ValueError, OSError)):
                    consumer.inspect_venus_core_bundle(args)
            self.assertEqual(output.getvalue(), "")
        original = (self.bundle / "bundle.json").read_bytes()
        duplicate = b'{"module_profile":"' + PROFILE.encode("ascii") + b'",' + original.lstrip()[1:]
        (self.bundle / "bundle.json").write_bytes(duplicate)
        with self.assertRaisesRegex(ValueError, "duplicate JSON"):
            consumer.read_cpufreq_bundle(self.bundle, consumer.sha(duplicate), **OPTIONS)
        with self.assertRaisesRegex(ValueError, "external artifact pin"):
            consumer.read_cpufreq_bundle(self.bundle, self.pin, **OPTIONS)
        # Existing cross-open retention promises bytes/mode/leaf-set, not inode continuity.
        path = self.root / "same-bytes"
        path.mkdir()
        _, pin = fixture(path)
        _, raw = consumer.read_cpufreq_bundle(path, pin, **OPTIONS)
        target = path / "modules/venus-core.ko"
        previous = target.stat().st_ino
        replacement = target.with_name("owned-replacement")
        replacement.write_bytes(target.read_bytes())
        replacement.chmod(0o644)
        replacement.replace(target)
        self.assertNotEqual(target.stat().st_ino, previous)
        consumer.verify_cpufreq_bundle_retained(path, raw)


# The following fixture is a new, explicitly synthetic tracing producer case.
# The ten original Venus methods and their default fixture remain unchanged.
TRACE_FIELD = "l3_icc_trace_events_inputs"
TRACE_RECIPE = "scripts/research/build/icc_kernel_bundle.json"
TRACE_PRODUCER = {
    PRODUCER: {"bytes": 166391,
               "sha256": "0efa8ea573d8576a30d5149a5a6f858ef25df5081d7ac28f6dde23ac627ff2f7",
               "mode": "0644"},
    TRACE_RECIPE: {"bytes": 56517,
                   "sha256": "c269ebf12d4ff4a28258212770270e1124a0f109bad655bcbef76b730716181a",
                   "mode": "0644"},
    MEMORY_PATCH: dict(MEMORY_PATCH_ID),
}


def trace_replace_config(root, record, raw):
    """Update genuine owned public bytes and old receipts, not the expected closure."""
    msm.replace_config(root, record, raw)
    memory.select_memory(record, raw)
    record["producer"]["files"].update(copy.deepcopy(TRACE_PRODUCER))
    identity = {"bytes": len(raw), "sha256": consumer.sha(raw)}
    record["venus_core_inputs"]["effective_config"] = identity
    if TRACE_FIELD in record:
        record[TRACE_FIELD]["effective_config"] = dict(identity)


def trace_fixture(root, *, visible=False):
    """A fixed-name N32, synthetic config/Image and authored dependency receipts."""
    record, _ = fixture(root, helper_count=3)
    rename = dict(zip(
        ("kernel/drivers/media/authored/venus-ref-%02d.ko" % n for n in range(3)),
        ("kernel/drivers/media/common/videobuf2/videobuf2-common.ko",
         "kernel/drivers/media/common/videobuf2/videobuf2-v4l2.ko",
         "kernel/drivers/media/v4l2-core/v4l2-mem2mem.ko")))
    name_map = {Path(old).stem.replace("-", "_"): Path(new).stem.replace("-", "_")
                for old, new in rename.items()}
    rewritten = []
    for row in record["modules"]:
        old, new = row["installed_path"], rename.get(row["installed_path"], row["installed_path"])
        deps = [name_map.get(name, name) for name in row["depends"]]
        if old != new:
            public = "modules/" + row["filename"]
            (root / public).unlink()
            record["public_files"].pop(public)
        rewritten.append(signed_row(root, record, new, deps)
                         if old != new or deps != row["depends"] else row)
    rewritten = rewritten[:28] + sorted(rewritten[28:], key=lambda row: row["installed_path"])
    record["modules"] = rewritten
    names = [row["filename"] for row in rewritten]
    paths = [row["installed_path"] for row in rewritten]
    selected = record["venus_core_inputs"]["selection"]
    for key in ("modinfo_graph", "depmod_graph"):
        selected[key] = {rename.get(path, path): [rename.get(dep, dep) for dep in deps]
                         for path, deps in selected[key].items()}
    info, dep = selected["modinfo_graph"], selected["depmod_graph"]
    union = {path: sorted(set(info[path]) | set(dep[path])) for path in paths}
    dep_bytes = "".join(path + ": " + " ".join(dep[path]) + "\n" for path in paths).encode("ascii")
    dep_identity = usb.identity(dep_bytes)
    selected.update(resolved_modules=names[:], selected_paths=paths, modules_dep=dep_identity,
                    root_modinfo_reachable=sorted(postorder(info, [ROOT])),
                    root_depmod_reachable=sorted(postorder(dep, [ROOT])),
                    load_order=postorder(union, paths))
    record["dependency_closure"]["modules_dep"] = dep_identity
    record["venus_core_inputs"].update(requested_modules=names[:], additional_modules=names[28:])
    for key in ("qce_hash_inputs", "bwmon_inputs", "msm_inputs"):
        record[key]["requested_modules"] = names[:]
    sync_discovery(record)

    policy = consumer.L3_ICC_TRACE_EVENTS_POLICY
    catalog = (set(policy["enabled"]) | set(policy["disabled"]) |
               set(policy["conditional_disabled"]) | set(policy["unchanged_absent"]))
    # These two authored contexts exercise the source-reviewed prompt branches.
    # They are not inferred from a real private baseline or from the AFTER bytes.
    context = dict.fromkeys(policy["conditional_context"], None)
    context.update(CONFIG_SYSFS="y", CONFIG_BLOCK="y", CONFIG_NET="y",
                   CONFIG_INET="y", CONFIG_DEBUG_KERNEL="y", CONFIG_FORTIFY_SOURCE="y")
    conditional_n = {"CONFIG_BLK_DEV_IO_TRACE", "CONFIG_DEBUG_PAGE_REF", "CONFIG_NET_DROP_MONITOR"}
    if visible:
        context = dict.fromkeys(policy["conditional_context"], "y")
        context.update(dict.fromkeys(policy["module_context"], "m"))
        context.update(CONFIG_FORTIFY_SOURCE="n", CONFIG_KUNIT="n",
                       CONFIG_KASAN="n", CONFIG_KCSAN="n", CONFIG_KFENCE="n", CONFIG_KMSAN="n")
        conditional_n = set(policy["conditional_disabled"])
    before = {**dict.fromkeys(catalog, None), **policy["baseline_configuration"],
              **policy["baseline_context"], **context}
    effective = {**before, **dict.fromkeys(policy["enabled"], "y"),
                 **dict.fromkeys(policy["disabled"], "n")}
    effective.update({name: "n" if name in conditional_n else None
                      for name in policy["conditional_disabled"]})
    effective["CONFIG_INTERCONNECT_QCOM_OSM_L3"] = "y"
    effective.update(dict.fromkeys(policy["unchanged_absent"], None))
    request = {
        "CONFIG_FTRACE": {"from": "n", "to": "y"},
        "CONFIG_ENABLE_DEFAULT_TRACERS": {"from": None, "to": "y"},
        "CONFIG_UPROBE_EVENTS": {"from": None, "to": "n"},
    }
    if visible:
        request["CONFIG_IWLWIFI_DEVICE_TRACING"] = {"from": None, "to": "n"}
    delta = {name: {"from": before[name], "to": effective[name]}
             for name in catalog if before[name] != effective[name]}
    prefix = tuple((name + "=").encode("ascii") for name in effective)
    unset = {("# " + name + " is not set").encode("ascii") for name in effective}
    config = b"\n".join(line for line in (root / "config").read_bytes().splitlines()
                        if not line.startswith(prefix) and line not in unset) + b"\n"
    config += "".join("# " + name + " is not set\n" if value == "n" else
                      name + "=" + value + "\n"
                      for name, value in sorted(effective.items()) if value is not None).encode("ascii")
    trace_replace_config(root, record, config)
    for name in effective:
        record["config_delta"].pop(name, None)
    record["config_delta"].update(
        {name: {"from": before[name], "to": value}
         for name, value in effective.items() if before[name] != value})
    deps = {name: {"bytes": row["bytes"], "sha256": row["sha256"], "mode": "0644"}
            for name, row in policy["dependency_sources"].items()}
    record["config_dependency_sources"]["fixed_sources"].update(copy.deepcopy(deps))
    record["trace_events_profile"] = "icc-l3-trace-events-v1"
    pairs = lambda values: {name: {"present": value is not None, "value": value}
                            for name, value in values.items()}
    record[TRACE_FIELD] = {
        "schema": "tb371fc-icc-trace-events-build-inputs-v1",
        "trace_events_profile": "icc-l3-trace-events-v1",
        "diagnostic_profile": "icc-l3-floor-memory-snapshot-v1",
        "required_module_profile": PROFILE, "required_module_count": 32,
        "profile_identity": {"bytes": 15605,
                             "sha256": "eb4fc280c1d047619e381a244377ab0d2a9c06176ac5e99579744a6a37905f60"},
        "baseline_config": copy.deepcopy(bwmon.BASELINE),
        "baseline_configuration": pairs(before), "expected_configuration": pairs(effective),
        "requested_changes": request, "expected_trace_delta": delta, "dependency_sources": deps,
        "base_source_operations": 43, "total_source_operations": 44,
        "function_instrumentation_requested": False, "tracefs_registration_verified": False,
        "interconnect_events_available_verified": False, "physical_or_guest_qualification": False,
        "requested_config": {"bytes": len(b"authored unread requested config"),
                             "sha256": consumer.sha(b"authored unread requested config")},
        "effective_config": {"bytes": len(config), "sha256": consumer.sha(config)},
        "effective_configuration": pairs(effective), "effective_trace_delta": copy.deepcopy(delta),
        "configuration_closure_verified": True,
    }
    return record, hash22.save_record(root, record)


class TraceEventsBundleInputTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)

    def case(self, name, *, visible=False):
        root = self.root / name
        root.mkdir()
        record, pin = trace_fixture(root, visible=visible)
        return root, record, pin

    def test_trace_complete_source_groups_and_real_two_stage_config(self):
        canonical = (json.dumps(consumer.L3_ICC_TRACE_EVENTS_POLICY,
                                indent=2, sort_keys=True) + "\n").encode("ascii")
        self.assertEqual((len(canonical), consumer.sha(canonical)), (
            15605, "eb4fc280c1d047619e381a244377ab0d2a9c06176ac5e99579744a6a37905f60"))
        for visible in (False, True):
            root, record, pin = self.case("visible-" + str(visible), visible=visible)
            with mock.patch.object(consumer.subprocess, "run") as run, \
                 mock.patch.object(consumer.subprocess, "Popen") as popen, \
                 mock.patch.object(consumer, "run_guest") as guest, \
                 mock.patch.object(consumer, "build") as build:
                metadata = consumer.check_l3_icc_trace_events_inputs(record, venus_core_inputs=True)
                read = consumer.read_observation_snapshot
                with mock.patch.object(consumer, "read_observation_snapshot", wraps=read) as reads:
                    summary, raw = consumer.read_cpufreq_bundle(root, pin, **OPTIONS)
                consumer.verify_cpufreq_bundle_retained(root, raw)
            for boundary in (run, popen, guest, build):
                boundary.assert_not_called()
            self.assertFalse(metadata["consumer_effective_config_reverified"])
            trace = summary[TRACE_FIELD]
            self.assertEqual(trace["producer_inputs"], record[TRACE_FIELD])
            self.assertTrue(trace["consumer_effective_config_reverified"])
            self.assertTrue(trace["consumer_image_ikconfig_reverified"])
            for key in ("consumer_baseline_config_reverified", "consumer_requested_config_reverified",
                        "consumer_dependency_source_bytes_reverified"):
                self.assertIs(trace[key], False)
            self.assertEqual(len(record[TRACE_FIELD]["dependency_sources"]), 34)
            self.assertEqual(len(record[TRACE_FIELD]["requested_changes"]), 4 if visible else 3)
            self.assertEqual((summary["new_signed_module_count"], len(raw)), (32, 39))
            counts = {name: sum(Path(call.args[0]).name == name for call in reads.call_args_list)
                      for name in ("Image", "config", "bundle.json")}
            self.assertEqual(counts, {"Image": 1, "config": 1, "bundle.json": 1})
            for name in ("function_instrumentation_requested", "tracefs_registration_verified",
                         "interconnect_events_available_verified", "physical_or_guest_qualification"):
                self.assertIs(trace["producer_inputs"][name], False)
            self.assertEqual(set(summary["l3_icc_memory_snapshot_inputs"]),
                             set(consumer.check_l3_icc_memory_snapshot_inputs(
                                 record, raw, venus_core_inputs=True)))
        old_path = self.root / "old"
        old_path.mkdir()
        old_record, old_pin = fixture(old_path)
        old_summary, _ = consumer.read_cpufreq_bundle(old_path, old_pin, **OPTIONS)
        self.assertNotIn(TRACE_FIELD, old_summary)
        self.assertEqual(old_summary["l3_icc_memory_snapshot_inputs"]["producer_source_declarations"][PRODUCER],
                         PRODUCER_ID)
        self.assertIsNone(consumer.check_l3_icc_trace_events_inputs(old_record, venus_core_inputs=True))

    def test_trace_metadata_rejects_hybrids_orphans_before_payload_reads(self):
        root, base, _ = self.case("metadata")
        old_path = self.root / "old"
        old_path.mkdir()
        old, _ = fixture(old_path)
        cases = []
        for name in (PRODUCER, TRACE_RECIPE):
            changed = copy.deepcopy(base)
            changed["producer"]["files"][name] = copy.deepcopy(old["producer"]["files"][name])
            cases.append(("hybrid-" + name, changed))
        for key in ("trace_events_profile", TRACE_FIELD):
            changed = copy.deepcopy(base)
            changed.pop(key)
            cases.append(("missing-" + key, changed))
            changed = copy.deepcopy(old)
            changed[key] = copy.deepcopy(base[key])
            cases.append(("orphan-" + key, changed))
        changed = copy.deepcopy(base)
        changed["modules"][28]["filename"] = "arbitrary-helper.ko"
        cases.append(("wrong-n32-set", changed))
        for label, record in cases:
            pin = hash22.save_record(root, record)
            real = consumer.read_observation_snapshot
            def only_manifest(path, maximum, description):
                self.assertEqual(Path(path).name, "bundle.json", "metadata rejection read a payload")
                return real(path, maximum, description)
            with self.subTest(label=label), mock.patch.object(
                    consumer, "read_observation_snapshot", side_effect=only_manifest):
                with self.assertRaises(ValueError):
                    consumer.read_cpufreq_bundle(root, pin, **OPTIONS)
        for key in ("trace_events_profile", TRACE_FIELD):
            legacy_path = self.root / ("legacy-" + key)
            legacy_path.mkdir()
            record, _ = msm.fixture(legacy_path)
            record[key] = copy.deepcopy(base[key])
            with self.assertRaisesRegex(ValueError, "trace declarations"):
                consumer.cpufreq_bundle_record(record, msm_inputs=True)

    def test_trace_exact_typed_before_sources_and_delta(self):
        _, base, _ = self.case("typed", visible=True)
        changes = (
            ((TRACE_FIELD, "schema"), "tb371fc-icc-trace-events-source-inputs-v1"),
            ((TRACE_FIELD, "required_module_count"), True),
            ((TRACE_FIELD, "base_source_operations"), 43.0),
            ((TRACE_FIELD, "configuration_closure_verified"), 1),
            ((TRACE_FIELD, "physical_or_guest_qualification"), 0),
            ((TRACE_FIELD, "baseline_config", "bytes"), True),
            ((TRACE_FIELD, "requested_config", "bytes"), True),
            ((TRACE_FIELD, "profile_identity", "sha256"), "0" * 64),
            ((TRACE_FIELD, "baseline_configuration", "CONFIG_SYSFS", "present"), 1),
            ((TRACE_FIELD, "baseline_configuration", "CONFIG_SYSFS", "value"), "m"),
            ((TRACE_FIELD, "baseline_configuration", "CONFIG_FTRACE", "value"), "y"),
            ((TRACE_FIELD, "baseline_configuration", "CONFIG_TRACING"), {"present": True, "value": "n"}),
            ((TRACE_FIELD, "expected_configuration", "CONFIG_TRACING", "value"), "n"),
            ((TRACE_FIELD, "effective_trace_delta", "CONFIG_FTRACE", "to"), "n"),
            (("config_delta", "CONFIG_FTRACE", "to"), "n"),
            (("config_delta", "CONFIG_SYSFS"), {"from": None, "to": "y"}),
            ((TRACE_FIELD, "extra"), False),
        )
        for keys, value in changes:
            record = copy.deepcopy(base)
            at = record
            for key in keys[:-1]:
                at = at[key]
            at[keys[-1]] = value
            with self.subTest(keys=keys), self.assertRaises(ValueError):
                consumer.cpufreq_bundle_record(record, **OPTIONS)
        record = copy.deepcopy(base)
        record[TRACE_FIELD]["requested_changes"].pop("CONFIG_IWLWIFI_DEVICE_TRACING")
        with self.assertRaisesRegex(ValueError, "trace exact"):
            consumer.cpufreq_bundle_record(record, **OPTIONS)
        record = copy.deepcopy(base)
        for key, value in (("CONFIG_KUNIT", "m"), ("CONFIG_KASAN", "y")):
            record[TRACE_FIELD]["baseline_configuration"][key] = {"present": True, "value": value}
        with self.assertRaisesRegex(ValueError, "KUnit/sanitizer"):
            consumer.cpufreq_bundle_record(record, **OPTIONS)
        for path in base[TRACE_FIELD]["dependency_sources"]:
            for place in ((TRACE_FIELD, "dependency_sources"),
                          ("config_dependency_sources", "fixed_sources")):
                record = copy.deepcopy(base)
                record[place[0]][place[1]][path]["sha256"] = "f" * 64
                with self.subTest(path=path, place=place), self.assertRaises(ValueError):
                    consumer.cpufreq_bundle_record(record, **OPTIONS)
        record = copy.deepcopy(base)
        record[TRACE_FIELD]["dependency_sources"]["extra"] = copy.deepcopy(
            next(iter(record[TRACE_FIELD]["dependency_sources"].values())))
        with self.assertRaisesRegex(ValueError, "trace exact"):
            consumer.cpufreq_bundle_record(record, **OPTIONS)

    def test_trace_actual_config_and_same_image_are_both_required(self):
        for label, name, value in (("enabled", "CONFIG_TRACING", "n"),
                                   ("absent", "CONFIG_DYNAMIC_FTRACE", "n"),
                                   ("visible", "CONFIG_PROFILE_ALL_BRANCHES", "n"),
                                   ("disabled", "CONFIG_FUNCTION_TRACER", "y"),
                                   ("duplicate", "CONFIG_TRACING", "y"),
                                   ("image", None, None)):
            root, record, _ = self.case(label)
            original = (root / "config").read_bytes()
            image = (root / "Image").read_bytes()
            if label == "image":
                changed = original + b"# AUTHORED different embedded config\n"
            else:
                lines = original.splitlines()
                if label != "duplicate":
                    lines = [line for line in lines if not line.startswith((name + "=").encode("ascii"))
                             and line != ("# " + name + " is not set").encode("ascii")]
                lines.append(("# " + name + " is not set" if value == "n" else
                              name + "=" + value).encode("ascii"))
                changed = b"\n".join(lines) + b"\n"
            trace_replace_config(root, record, changed)
            if label == "image":
                hash22.replace_public(root, record, "Image", image)
            consumer.cpufreq_bundle_record(record, **OPTIONS)
            pin = hash22.save_record(root, record)
            message = "Image/config binding" if label == "image" else (
                "duplicate kernel configuration" if label == "duplicate" else "trace actual config value/absence")
            with self.subTest(label=label), self.assertRaisesRegex(ValueError, message):
                consumer.read_cpufreq_bundle(root, pin, **OPTIONS)

    def test_trace_cli_retention_and_actual_encoded_budget(self):
        root, record, pin = self.case("cli", visible=True)
        argv = ["consumer", "check-venus-core-bundle", "--l3-icc-memory-snapshot-inputs",
                "--icc-kernel-bundle", str(root), "--icc-bundle-sha256", pin]
        out = io.StringIO()
        with mock.patch.object(sys, "argv", argv), contextlib.redirect_stdout(out), \
             mock.patch.object(consumer.subprocess, "run") as run, \
             mock.patch.object(consumer.subprocess, "Popen") as popen:
            consumer.main()
        run.assert_not_called()
        popen.assert_not_called()
        encoded = out.getvalue().encode("ascii")
        self.assertLessEqual(len(encoded), 128 * 1024)
        report = json.loads(encoded)
        self.assertTrue(report["retained_input_bytes_verified"])
        self.assertEqual(report["bundle"][TRACE_FIELD]["producer_inputs"], record[TRACE_FIELD])
        for key in ("guest_started", "modules_loaded", "native_probe_qualified",
                    "firmware_loading_qualified", "pas9_qualified", "hfi_initialization_qualified"):
            self.assertIs(report[key], False)
        retained = consumer.verify_cpufreq_bundle_retained
        out = io.StringIO()
        with mock.patch.object(sys, "argv", argv), contextlib.redirect_stdout(out), \
             contextlib.redirect_stderr(io.StringIO()), \
             mock.patch.object(consumer, "VENUS_CORE_INPUT_REPORT_MAX_BYTES", 1), \
             mock.patch.object(consumer, "verify_cpufreq_bundle_retained", wraps=retained) as final:
            with self.assertRaises(SystemExit) as failure:
                consumer.main()
            self.assertEqual(failure.exception.code, 1)
            final.assert_called_once()
        self.assertEqual(out.getvalue(), "")
        args = SimpleNamespace(icc_kernel_bundle=root, icc_bundle_sha256=pin,
                               l3_icc_memory_snapshot_inputs=True)
        def late_change(directory, raw):
            target = root / "config"
            target.write_bytes(target.read_bytes() + b"# AUTHORED late mutation\n")
            return retained(directory, raw)
        out = io.StringIO()
        with contextlib.redirect_stdout(out), mock.patch.object(
                consumer, "verify_cpufreq_bundle_retained", side_effect=late_change):
            with self.assertRaises(ValueError):
                consumer.inspect_venus_core_bundle(args)
        self.assertEqual(out.getvalue(), "")


if __name__ == "__main__":
    unittest.main(verbosity=2)
