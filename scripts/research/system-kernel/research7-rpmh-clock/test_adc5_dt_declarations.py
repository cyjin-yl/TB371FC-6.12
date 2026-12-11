#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Synthetic declaration-delta rejection tests; no hardware/runtime evidence."""
import copy
import hashlib
import json
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest import mock

import adc5_dt_declarations as declarations


def binary_dtb(nodes, *, version=17, compatible=16, boot_cpu=0,
               reservations=((0x80000000, 0x1000),), duplicate_property=False):
    """Build a standard tiny FDT independently of the production decoder."""
    tree = {"props": {}, "children": {}}
    for path, props in nodes.items():
        node = tree
        for part in path.strip("/").split("/") if path != "/" else ():
            node = node["children"].setdefault(part, {"props": {}, "children": {}})
        node["props"] = props
    names = sorted({name for props in nodes.values() for name in props})
    strings, offsets = bytearray(), {}
    for name in names:
        offsets[name] = len(strings)
        strings.extend(name.encode("ascii") + b"\0")
    structure = bytearray()

    def aligned(raw):
        structure.extend(raw)
        structure.extend(b"\0" * (-len(structure) % 4))

    def emit(name, node):
        structure.extend(struct.pack(">I", 1))
        aligned(name.encode("ascii") + b"\0")
        props = list(sorted(node["props"].items()))
        if duplicate_property and name == "":
            props.append(props[0])
        for key, value in props:
            structure.extend(struct.pack(">3I", 3, len(value), offsets[key]))
            aligned(value)
        for child, subtree in sorted(node["children"].items()):
            emit(child, subtree)
        structure.extend(struct.pack(">I", 2))

    emit("", tree)
    structure.extend(struct.pack(">I", 9))
    reserve = b"".join(struct.pack(">2Q", *entry) for entry in (*reservations, (0, 0)))
    structure_offset = 40 + len(reserve)
    string_offset = structure_offset + len(structure)
    total = string_offset + len(strings)
    header = struct.pack(">10I", 0xD00DFEED, total, structure_offset, string_offset,
                         40, version, compatible, boot_cpu, len(strings), len(structure))
    return header + reserve + structure + strings


class DeclarationContractTests(unittest.TestCase):
    def setUp(self):
        self.before = {"/": {"model": b"unchanged board\0"},
                       "/chosen": {"unchanged-reference": b"unchanged\0"},
                       "/other-device": {"phandle": declarations.cells(7)}}
        for sid, channels in declarations.OLD_CHANNELS.items():
            parent = declarations.adc_path(sid)
            self.before[parent] = {"reg": declarations.cells(0x3100),
                                   "interrupts": declarations.cells(sid, 0x31, 0, 1),
                                   "#address-cells": declarations.cells(1),
                                   "#size-cells": declarations.cells(0)}
            for channel in channels:
                self.before[f"{parent}/channel@{channel:x}"] = {"reg": declarations.cells(channel)}
        self.after = copy.deepcopy(self.before)
        self.after.update(declarations.added_nodes())

    def test_exact_additions_are_only_static_qualification(self):
        result = declarations.check_nodes(self.before, self.after)
        self.assertEqual(result["channel_counts_by_sid"], {0: 8, 2: 13, 4: 7})
        self.assertEqual(len(result["added_nodes"]), 11)
        self.assertFalse(result["runtime_qualified"])
        self.assertFalse(result["runtime_profile_added"])
        self.assertTrue(result["runtime_helper_must_reject_this_dtb"])

    def test_missing_extra_or_wrong_sid_node_is_rejected(self):
        path = declarations.adc_path(0) + "/channel@83"
        for mutation in ("missing", "extra", "wrong-sid"):
            with self.subTest(mutation=mutation):
                nodes = copy.deepcopy(self.after)
                if mutation == "missing":
                    del nodes[path]
                elif mutation == "extra":
                    nodes[declarations.adc_path(0) + "/channel@82"] = {"reg": declarations.cells(0x82)}
                else:
                    nodes[declarations.adc_path(4) + "/channel@85"] = nodes.pop(path)
                with self.assertRaises(ValueError):
                    declarations.check_nodes(self.before, nodes)

    def test_required_new_property_mutation_is_rejected(self):
        path = declarations.adc_path(2) + "/channel@4b"
        for key, value in (("reg", declarations.cells(0x4a)), ("label", b"battery\0"),
                           ("qcom,pre-scaling", declarations.cells(1, 3)),
                           ("qcom,hw-settle-time", declarations.cells(100)),
                           ("qcom,ratiometric", declarations.cells(1))):
            with self.subTest(key=key):
                nodes = copy.deepcopy(self.after)
                nodes[path][key] = value
                with self.assertRaisesRegex(ValueError, "properties differ"):
                    declarations.check_nodes(self.before, nodes)

    def test_property_absence_is_part_of_contract(self):
        path = declarations.adc_path(0) + "/channel@83"
        for key, value in (("qcom,hw-settle-time", declarations.cells(0)),
                           ("qcom,decimation", declarations.cells(840)),
                           ("qcom,avg-samples", declarations.cells(1)),
                           ("qcom,ratiometric", b""), ("phandle", declarations.cells(99))):
            with self.subTest(key=key):
                nodes = copy.deepcopy(self.after)
                nodes[path][key] = value
                with self.assertRaisesRegex(ValueError, "properties differ"):
                    declarations.check_nodes(self.before, nodes)
        nodes = copy.deepcopy(self.after)
        del nodes[declarations.adc_path(2) + "/channel@4e"]["qcom,ratiometric"]
        with self.assertRaisesRegex(ValueError, "properties differ"):
            declarations.check_nodes(self.before, nodes)

    def test_old_channel_default_normalization_is_rejected(self):
        nodes = copy.deepcopy(self.after)
        nodes[declarations.adc_path(0) + "/channel@4c"]["qcom,pre-scaling"] = declarations.cells(1, 1)
        with self.assertRaisesRegex(ValueError, "existing DT properties changed"):
            declarations.check_nodes(self.before, nodes)

    def test_controller_irq_cells_and_unrelated_properties_are_unchanged(self):
        parent = declarations.adc_path(2)
        for path, key, value in ((parent, "reg", declarations.cells(0x3700)),
                                  (parent, "interrupts", declarations.cells(2, 0x31, 1, 1)),
                                  (parent, "#address-cells", declarations.cells(2)),
                                  (parent, "qcom,calibration", declarations.cells(123)),
                                  ("/", "model", b"new board\0"),
                                  ("/other-device", "phandle", declarations.cells(8))):
            with self.subTest(path=path, key=key):
                nodes = copy.deepcopy(self.after)
                nodes[path][key] = value
                with self.assertRaisesRegex(ValueError, "existing DT properties changed"):
                    declarations.check_nodes(self.before, nodes)

    def test_unrelated_deleted_or_nested_new_node_is_rejected(self):
        for nested in (False, True):
            nodes = copy.deepcopy(self.after)
            if nested:
                nodes[declarations.adc_path(0) + "/channel@83/extra"] = {}
            else:
                del nodes["/other-device"]
            with self.assertRaisesRegex(ValueError, "node inventory delta"):
                declarations.check_nodes(self.before, nodes)

    def test_baseline_identity_is_checked_before_fdt_decode(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "different.dtb"
            path.write_bytes(b"unqualified baseline")
            with self.assertRaisesRegex(ValueError, "baseline DTB identity differs"):
                declarations.read_snapshot(path, baseline=True)

    def test_binary_fdt_preserves_header_and_reservations(self):
        with tempfile.TemporaryDirectory() as directory:
            before, after = Path(directory) / "before.dtb", Path(directory) / "after.dtb"
            before.write_bytes(binary_dtb(self.before))
            after.write_bytes(binary_dtb(self.after))
            with mock.patch.multiple(declarations, BASE_DTB_BYTES=before.stat().st_size,
                                     BASE_DTB_SHA256=declarations.identity(before)["sha256"]):
                result = declarations.check_files(before, after)
            self.assertTrue(result["semantic_header_and_reservations_unchanged"])
            self.assertEqual(result["fdt_metadata"], {
                "version": 17, "last_comp_version": 16, "boot_cpuid_phys": 0,
                "memory_reservations": [{"address": 0x80000000, "size": 0x1000}]})
            self.assertFalse(result["runtime_qualified"])

    def test_binary_fdt_semantic_fields_are_part_of_static_contract(self):
        changes = ({"version": 18}, {"compatible": 15}, {"boot_cpu": 1},
                   {"reservations": ((0x80000000, 0x2000),)}, {"reservations": ()})
        with tempfile.TemporaryDirectory() as directory:
            before, after = Path(directory) / "before.dtb", Path(directory) / "after.dtb"
            before.write_bytes(binary_dtb(self.before))
            with mock.patch.multiple(declarations, BASE_DTB_BYTES=before.stat().st_size,
                                     BASE_DTB_SHA256=declarations.identity(before)["sha256"]):
                for change in changes:
                    with self.subTest(change=change):
                        after.write_bytes(binary_dtb(self.after, **change))
                        with self.assertRaisesRegex(ValueError, "semantic header or reservations"):
                            declarations.check_files(before, after)

    def test_binary_fdt_property_names_must_be_unique(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "duplicate.dtb"
            path.write_bytes(binary_dtb(self.after, duplicate_property=True))
            with self.assertRaisesRegex(ValueError, "duplicate FDT property"):
                declarations.read_snapshot(path)

    def test_binary_fdt_reservations_must_be_bounded_and_terminated(self):
        raw = bytearray(binary_dtb(self.before))
        struct.pack_into(">2Q", raw, 56, 0x90000000, 0x1000)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "unterminated.dtb"
            path.write_bytes(raw)
            with self.assertRaisesRegex(ValueError, "reservation"):
                declarations.read_snapshot(path)

    def test_missing_tools_leave_a_failed_build_receipt(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            before = root / "before.dtb"
            before.write_bytes(binary_dtb(self.before))
            source = root / "linux"
            header = source / "include/dt-bindings/iio/qcom,spmi-vadc.h"
            header.parent.mkdir(parents=True)
            header.write_bytes(b"synthetic fixed header\n")
            with mock.patch.multiple(declarations, BASE_DTB_BYTES=before.stat().st_size,
                                     BASE_DTB_SHA256=declarations.identity(before)["sha256"],
                                     ADC5_BINDING_HEADER_SHA256=hashlib.sha256(header.read_bytes()).hexdigest()):
                for missing in ("cpp", "dtc"):
                    with self.subTest(tool=missing):
                        output = root / (missing + "-output")
                        args = SimpleNamespace(baseline_dtb=before, linux_source=source, output=output,
                                               cpp=str(root / "absent-cpp") if missing == "cpp" else sys.executable,
                                               dtc=root / "absent-dtc")
                        with self.assertRaises(FileNotFoundError):
                            declarations.build(args)
                        result = json.loads((output / "build.json").read_text())
                        self.assertFalse(result["build_completed"])
                        self.assertFalse(result["guest_started"])
                        self.assertEqual(result["commands"], [])
                        self.assertIn("FileNotFoundError", result["error"])


class CppDependencyTests(unittest.TestCase):
    def test_fixed_make_rule_preserves_literal_path_characters(self):
        rule = (declarations.DEPENDENCY_TARGET + ": quote's.h money$$.h space\\ name.h \\\n"
                " hash\\#name.h back\\name.h\n")
        self.assertEqual(declarations.cpp_dependencies(rule),
                         ["quote's.h", "money$.h", "space name.h", "hash#name.h", "back\\name.h"])

    def test_unexpected_make_syntax_is_rejected_without_evaluation(self):
        for rule in ("other: input.h\n", declarations.DEPENDENCY_TARGET + ":\n",
                     declarations.DEPENDENCY_TARGET + ": $(VARIABLE)\n",
                     declarations.DEPENDENCY_TARGET + ": input.h\nother: other.h\n",
                     declarations.DEPENDENCY_TARGET + ": input.h # comment\n"):
            with self.subTest(rule=rule), self.assertRaises(ValueError):
                declarations.cpp_dependencies(rule)

    @unittest.skipUnless(shutil.which("cpp"), "a real CPP is required for dependency serialization")
    def test_actual_cpp_dependency_paths_round_trip(self):
        names = ("quote's.h", "money$.h", "space name.h", "hash#name.h",
                 "back\\name.h", "back\\ space.h", "back\\#name.h", "tab\tname.h",
                 "trailing-space.h ", "trailing-tab.h\t", "trailing-unicode.h\u00a0")
        with tempfile.TemporaryDirectory(prefix="adc5-dependencies-") as directory:
            root = Path(directory)
            source, depfile = root / "input.dts", root / "declarations.d"
            source.write_text("ADC5_DECLARATION\n")
            for name in names:
                with self.subTest(name=name):
                    header = root / name
                    header.write_text("/* dependency only */\n")
                    subprocess.run([shutil.which("cpp"), "-nostdinc", "-undef", "-x", "assembler-with-cpp",
                                    "-MD", "-MF", str(depfile), "-MT", declarations.DEPENDENCY_TARGET,
                                    "-include", str(header), str(source), "-o", str(root / "output.pp")],
                                   check=True, capture_output=True, timeout=10)
                    self.assertEqual(declarations.cpp_dependencies(depfile.read_text()),
                                     [str(source), str(header)])


if __name__ == "__main__":
    unittest.main()
