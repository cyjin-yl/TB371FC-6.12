#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Synthetic declaration-delta rejection tests; no hardware/runtime evidence."""
import argparse
import copy
import json
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile
import unittest
from unittest import mock

import adc5_dt_declarations as declarations


def make_fdt(nodes, *, reservations=(), boot_cpuid_phys=0, last_comp_version=16):
    strings = bytearray()
    string_offsets = {}

    def property_name(name):
        if name not in string_offsets:
            string_offsets[name] = len(strings)
            strings.extend(name.encode("ascii") + b"\0")
        return string_offsets[name]

    def word(value):
        return struct.pack(">I", value)

    def begin(name):
        raw = name.encode("ascii") + b"\0"
        return word(1) + raw + b"\0" * (-len(raw) % 4)

    tree = {}
    for path in sorted(nodes, key=lambda item: (0 if item == "/" else item.count("/"), item)):
        parts = [] if path == "/" else path.strip("/").split("/")
        node = tree
        for part in parts:
            node = node.setdefault(part, {})
        node[None] = nodes[path]

    block = bytearray()

    def emit(node, name):
        block.extend(begin(name))
        properties = node.get(None, {})
        items = properties.items() if isinstance(properties, dict) else properties
        for key, value in items:
            block.extend(word(3) + word(len(value)) + word(property_name(key)))
            block.extend(value)
            block.extend(b"\0" * (-len(value) % 4))
        for child_name, child in node.items():
            if child_name is not None:
                emit(child, child_name)
        block.extend(word(2))

    emit(tree, "")
    block.extend(word(9))

    reservation_block = b"".join(struct.pack(">2I", *entry) for entry in reservations)
    reservation_block += b"\0" * 16
    header = bytearray(40)
    reservation_offset = 40
    structure_offset = (reservation_offset + len(reservation_block) + 3) & ~3
    strings_offset = (structure_offset + len(block) + 3) & ~3
    total = strings_offset + len(strings)
    struct.pack_into(">10I", header, 0, 0xD00DFEED, total, structure_offset,
                     strings_offset, reservation_offset, 17, last_comp_version,
                     boot_cpuid_phys, len(strings), len(block))
    return (bytes(header) + reservation_block +
            b"\0" * (structure_offset - reservation_offset - len(reservation_block)) +
            bytes(block) + b"\0" * (strings_offset - structure_offset - len(block)) +
            bytes(strings))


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

    def test_binary_fdt_header_and_reservation_changes_are_rejected(self):
        before = declarations.read_fdt_snapshot(make_fdt(self.before, reservations=((0x1000, 0x2000),)))
        after = declarations.read_fdt_snapshot(make_fdt(
            self.after, reservations=((0x1000, 0x2000),), boot_cpuid_phys=0,
            last_comp_version=16))
        added = declarations.added_nodes()
        self.assertEqual(before["nodes"], {
            path: properties for path, properties in after["nodes"].items()
            if path not in added})
        for path, properties in self.before.items():
            self.assertEqual(before["nodes"][path], properties)
        for path, properties in self.after.items():
            self.assertEqual(after["nodes"][path], properties)
        self.assertTrue(declarations.check_fdt_contract(before, after)["declarations_only"])
        for field, overrides in (
            ("reservation_map", {"reservations": ((0x3000, 0x2000),)}),
            ("boot_cpuid_phys", {"boot_cpuid_phys": 1}),
            ("last_comp_version", {"last_comp_version": 15}),
        ):
            with self.subTest(field=field):
                kwargs = {"reservations": ((0x1000, 0x2000),),
                          "boot_cpuid_phys": 0, "last_comp_version": 16}
                kwargs.update(overrides)
                changed = declarations.read_fdt_snapshot(make_fdt(self.after, **kwargs))
                self.assertEqual(changed["nodes"], after["nodes"])
                with self.assertRaisesRegex(ValueError, f"FDT {field} changed"):
                    declarations.check_fdt_contract(before, changed)

    def test_duplicate_fdt_property_is_rejected_even_when_last_value_matches(self):
        path = declarations.adc_path(0) + "/channel@4c"
        expected = self.after[path]["reg"]
        nodes = copy.deepcopy(self.after)
        nodes[path] = [("reg", declarations.cells(0x4d)), ("reg", expected)]
        data = make_fdt(nodes)
        with tempfile.TemporaryDirectory() as directory:
            dtb = Path(directory) / "duplicate.dtb"
            dtb.write_bytes(data)
            with self.assertRaisesRegex(ValueError, "duplicate FDT property"):
                declarations.read_snapshot(dtb)

    def test_make_dependency_parser_handles_cpp_escapes(self):
        text = "target\\:name: /tmp/it's\\ file.o /tmp/cost$$5.o /tmp/a\\#b /tmp/back\\\\slash.o\n"
        self.assertEqual(declarations.parse_make_dependencies(text), [
            "/tmp/it's file.o", "/tmp/cost$5.o", "/tmp/a#b", "/tmp/back\\slash.o"])
        continued = "target: /tmp/first.o \\\n  /tmp/second.o\n"
        self.assertEqual(declarations.parse_make_dependencies(continued),
                         ["/tmp/first.o", "/tmp/second.o"])

    def test_real_cpp_dependency_path_round_trips_make_escapes(self):
        cpp = shutil.which("cpp")
        self.assertIsNotNone(cpp, "cpp is required for the dependency regression")
        with tempfile.TemporaryDirectory(prefix="pr85-deps-") as directory:
            source = Path(directory) / "it's $cash space#hash\\colon:name.c"
            source.write_text("int dependency_probe;\n")
            dependencies = Path(directory) / "source.d"
            output = Path(directory) / "source.o"
            subprocess.run([cpp, "-MD", "-MF", str(dependencies), "-MT", "target",
                            "-x", "c", str(source), "-o", str(output)], check=True,
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            parsed = declarations.parse_make_dependencies(dependencies.read_text())
            self.assertIn(str(source), parsed)

    def test_missing_tool_does_not_leave_an_unretryable_output_directory(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            output = root / "output"
            header = root / "include/dt-bindings/iio/qcom,spmi-vadc.h"
            header.parent.mkdir(parents=True)
            header.write_bytes(b"identity is mocked for this failure-path test")
            args = argparse.Namespace(baseline_dtb=root / "baseline.dtb",
                                      linux_source=root, output=output,
                                      cpp=root / "missing-cpp", dtc=root / "missing-dtc")
            real_identity = declarations.identity

            def identity(path):
                if Path(path) == header:
                    return {"sha256": declarations.ADC5_BINDING_HEADER_SHA256}
                return real_identity(path)

            with mock.patch.object(declarations, "read_snapshot",
                                   return_value=(self.before, {"bytes": 1, "sha256": "baseline"})), \
                    mock.patch.object(declarations, "identity", side_effect=identity):
                with self.assertRaises(FileNotFoundError):
                    declarations.build(args)
            self.assertFalse(output.exists())

    def test_failure_after_output_creation_writes_an_error_receipt(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            output = root / "output"
            header = root / "include/dt-bindings/iio/qcom,spmi-vadc.h"
            header.parent.mkdir(parents=True)
            header.write_bytes(b"identity is mocked for this failure-path test")
            cpp = root / "not-executable-cpp"
            dtc = root / "not-executable-dtc"
            cpp.write_bytes(b"not executable")
            dtc.write_bytes(b"not executable")
            args = argparse.Namespace(baseline_dtb=root / "baseline.dtb",
                                      linux_source=root, output=output, cpp=cpp, dtc=dtc)
            real_identity = declarations.identity

            def identity(path):
                if Path(path) == header:
                    return {"sha256": declarations.ADC5_BINDING_HEADER_SHA256}
                return real_identity(path)

            with mock.patch.object(declarations, "read_snapshot",
                                   return_value=(self.before, {"bytes": 1, "sha256": "baseline"})), \
                    mock.patch.object(declarations, "identity", side_effect=identity):
                with self.assertRaises(PermissionError):
                    declarations.build(args)
            receipt = json.loads((output / "build.json").read_text())
            self.assertFalse(receipt["build_completed"])
            self.assertIn("PermissionError", receipt["error"])

    def test_baseline_identity_is_checked_before_fdt_decode(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "different.dtb"
            path.write_bytes(b"unqualified baseline")
            with self.assertRaisesRegex(ValueError, "baseline DTB identity differs"):
                declarations.read_snapshot(path, baseline=True)


if __name__ == "__main__":
    unittest.main()
