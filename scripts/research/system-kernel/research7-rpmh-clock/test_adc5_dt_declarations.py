#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Synthetic declaration-delta rejection tests; no hardware/runtime evidence."""
import copy
from pathlib import Path
import tempfile
import unittest

import adc5_dt_declarations as declarations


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


if __name__ == "__main__":
    unittest.main()
