#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Host contract tests only. No kernel build, QEMU, device, or network access."""
import copy
from contextlib import redirect_stdout
import gzip
import io
import json
import os
from pathlib import Path
import struct
import subprocess
import sys
import tarfile
import tempfile
import unittest
from unittest.mock import patch

import icc_kernel_bundle as bundle

# Independent record of the olddefconfig baseline/effective pair observed in
# GitHub Actions run 48854721768 attempt 2 (head bd88be714c2411320515f57d06320546d9e8c5a3,
# checkout c7ad10c4), transcribed from the diagnostics artifact 16562782463
# tb371fc-icc-diagnostics-48854721768-2 (build/diagnostics/effective.config and
# build/diagnostics/config-delta.json). Values are literals from that real record,
# not generated from the recipe under test. "n" entries correspond to
# "# CONFIG_X is not set" lines in the recorded config; symbols absent from the
# recorded effective config are omitted. This is the gate-relevant subset of the
# recorded ~11k-line configs; the rule snapshots below are transcribed from
# scripts/research/build/icc_kernel_bundle.json at the same recorded state.
RECORDED_BASELINE = {'CONFIG_ARM64': 'y',
 'CONFIG_AS_VERSION': '24400',
 'CONFIG_CC_CAN_LINK': 'y',
 'CONFIG_CC_CAN_LINK_STATIC': 'y',
 'CONFIG_CC_VERSION_TEXT': '"aarch64-linux-gnu-gcc (Debian 14.2.0-19) 14.2.0"',
 'CONFIG_DEBUG_INFO': 'y',
 'CONFIG_DEBUG_INFO_COMPRESSED_NONE': 'y',
 'CONFIG_DEBUG_INFO_COMPRESSED_ZLIB': 'n',
 'CONFIG_DEBUG_INFO_COMPRESSED_ZSTD': 'n',
 'CONFIG_INTERCONNECT_QCOM_OSM_L3': 'm',
 'CONFIG_LD_VERSION': '24400',
 'CONFIG_LOCALVERSION': '"-tb371fc-round17"',
 'CONFIG_LOCALVERSION_AUTO': 'n',
 'CONFIG_MODULES': 'y',
 'CONFIG_MODULE_COMPRESS': 'n',
 'CONFIG_MODULE_FORCE_LOAD': 'n',
 'CONFIG_MODULE_SIG': 'y',
 'CONFIG_MODULE_SIG_ALL': 'y',
 'CONFIG_MODULE_SIG_FORCE': 'y',
 'CONFIG_MODULE_SIG_HASH': '"sha512"',
 'CONFIG_MODULE_SIG_KEY': '"certs/signing_key.pem"',
 'CONFIG_MODULE_SIG_KEY_TYPE_RSA': 'y',
 'CONFIG_MODULE_SIG_SHA512': 'y',
 'CONFIG_MODVERSIONS': 'n',
 'CONFIG_PAHOLE_VERSION': '0',
 'CONFIG_PHY_QCOM_QMP': 'm',
 'CONFIG_PHY_QCOM_QMP_COMBO': 'm',
 'CONFIG_PHY_QCOM_QMP_PCIE': 'm',
 'CONFIG_PHY_QCOM_QMP_PCIE_8996': 'm',
 'CONFIG_PHY_QCOM_QMP_UFS': 'm',
 'CONFIG_PHY_QCOM_QMP_USB': 'm',
 'CONFIG_PHY_QCOM_QMP_USB_LEGACY': 'n',
 'CONFIG_RELR': 'y',
 'CONFIG_RUSTC_LLVM_VERSION': '0',
 'CONFIG_RUSTC_VERSION': '0',
 'CONFIG_SAMPLES': 'n',
 'CONFIG_SYSTEM_TRUSTED_KEYS': '""',
 'CONFIG_TOOLS_SUPPORT_RELR': 'y'}

RECORDED_EFFECTIVE = {'CONFIG_ARM64': 'y',
 'CONFIG_AS_VERSION': '24400',
 'CONFIG_CC_VERSION_TEXT': '"aarch64-linux-gcc (GCC) 14.2.0"',
 'CONFIG_DEBUG_INFO': 'y',
 'CONFIG_DEBUG_INFO_COMPRESSED_NONE': 'y',
 'CONFIG_DEBUG_INFO_COMPRESSED_ZLIB': 'n',
 'CONFIG_DEBUG_INFO_COMPRESSED_ZSTD': 'n',
 'CONFIG_INTERCONNECT_QCOM_OSM_L3': 'y',
 'CONFIG_LD_VERSION': '24400',
 'CONFIG_LOCALVERSION': '"-tb371fc-icc1"',
 'CONFIG_LOCALVERSION_AUTO': 'n',
 'CONFIG_MODULES': 'y',
 'CONFIG_MODULE_COMPRESS': 'n',
 'CONFIG_MODULE_FORCE_LOAD': 'n',
 'CONFIG_MODULE_SIG': 'y',
 'CONFIG_MODULE_SIG_ALL': 'y',
 'CONFIG_MODULE_SIG_FORCE': 'y',
 'CONFIG_MODULE_SIG_HASH': '"sha512"',
 'CONFIG_MODULE_SIG_KEY': '"certs/signing_key.pem"',
 'CONFIG_MODULE_SIG_KEY_TYPE_RSA': 'y',
 'CONFIG_MODULE_SIG_SHA512': 'y',
 'CONFIG_MODVERSIONS': 'n',
 'CONFIG_PAHOLE_HAS_LANG_EXCLUDE': 'y',
 'CONFIG_PAHOLE_HAS_SPLIT_BTF': 'y',
 'CONFIG_PAHOLE_VERSION': '125',
 'CONFIG_PHY_QCOM_QMP': 'y',
 'CONFIG_PHY_QCOM_QMP_COMBO': 'm',
 'CONFIG_PHY_QCOM_QMP_PCIE': 'm',
 'CONFIG_PHY_QCOM_QMP_PCIE_8996': 'm',
 'CONFIG_PHY_QCOM_QMP_UFS': 'y',
 'CONFIG_PHY_QCOM_QMP_USB': 'm',
 'CONFIG_PHY_QCOM_QMP_USB_LEGACY': 'n',
 'CONFIG_RELR': 'y',
 'CONFIG_RUSTC_HAS_SUSPICIOUS_RUNTIME_SYMBOL_DEFINITIONS': 'y',
 'CONFIG_RUSTC_HAS_UNNECESSARY_TRANSMUTES': 'y',
 'CONFIG_RUSTC_LLVM_VERSION': '230105',
 'CONFIG_RUSTC_VERSION': '110001',
 'CONFIG_SAMPLES': 'n',
 'CONFIG_SYSTEM_TRUSTED_KEYS': '""',
 'CONFIG_TB371FC_EARLY_FB_MARKER': 'n',
 'CONFIG_TB371FC_LATE_FB_MARKER': 'n',
 'CONFIG_TB371FC_POST_MMU_RESET_CHECKPOINT': 'n',
 'CONFIG_TOOLS_SUPPORT_RELR': 'y'}

RECORDED_DELTA = {'CONFIG_CC_CAN_LINK': {'from': 'y', 'to': None},
 'CONFIG_CC_CAN_LINK_STATIC': {'from': 'y', 'to': None},
 'CONFIG_CC_VERSION_TEXT': {'from': '"aarch64-linux-gnu-gcc (Debian 14.2.0-19) 14.2.0"',
                            'to': '"aarch64-linux-gcc (GCC) 14.2.0"'},
 'CONFIG_INTERCONNECT_QCOM_OSM_L3': {'from': 'm', 'to': 'y'},
 'CONFIG_LOCALVERSION': {'from': '"-tb371fc-round17"', 'to': '"-tb371fc-icc1"'},
 'CONFIG_PAHOLE_HAS_LANG_EXCLUDE': {'from': None, 'to': 'y'},
 'CONFIG_PAHOLE_HAS_SPLIT_BTF': {'from': None, 'to': 'y'},
 'CONFIG_PAHOLE_VERSION': {'from': '0', 'to': '125'},
 'CONFIG_PHY_QCOM_QMP': {'from': 'm', 'to': 'y'},
 'CONFIG_PHY_QCOM_QMP_UFS': {'from': 'm', 'to': 'y'},
 'CONFIG_RUSTC_HAS_SUSPICIOUS_RUNTIME_SYMBOL_DEFINITIONS': {'from': None, 'to': 'y'},
 'CONFIG_RUSTC_HAS_UNNECESSARY_TRANSMUTES': {'from': None, 'to': 'y'},
 'CONFIG_RUSTC_LLVM_VERSION': {'from': '0', 'to': '230105'},
 'CONFIG_RUSTC_VERSION': {'from': '0', 'to': '110001'},
 'CONFIG_TB371FC_EARLY_FB_MARKER': {'from': None, 'to': 'n'},
 'CONFIG_TB371FC_LATE_FB_MARKER': {'from': None, 'to': 'n'},
 'CONFIG_TB371FC_POST_MMU_RESET_CHECKPOINT': {'from': None, 'to': 'n'}}

RECORDED_GUARDED_CHANGES = {'CONFIG_CC_CAN_LINK': {'from': 'y', 'guard': 'disabled_userspace', 'to': None},
 'CONFIG_CC_CAN_LINK_STATIC': {'from': 'y', 'guard': 'disabled_userspace', 'to': None},
 'CONFIG_DEBUG_INFO_COMPRESSED_ZSTD': {'from': 'n',
                                       'guard': 'unselected_zstd',
                                       'to': None},
 'CONFIG_PAHOLE_HAS_LANG_EXCLUDE': {'from': None, 'guard': 'disabled_btf', 'to': 'y'},
 'CONFIG_PAHOLE_HAS_SPLIT_BTF': {'from': None, 'guard': 'disabled_btf', 'to': 'y'},
 'CONFIG_PAHOLE_VERSION': {'from': '0', 'guard': 'disabled_btf', 'to': '125'},
 'CONFIG_RUSTC_HAS_SUSPICIOUS_RUNTIME_SYMBOL_DEFINITIONS': {'from': None,
                                                            'guard': 'disabled_rust',
                                                            'to': 'y'},
 'CONFIG_RUSTC_HAS_UNNECESSARY_TRANSMUTES': {'from': None,
                                             'guard': 'disabled_rust',
                                             'to': 'y'},
 'CONFIG_RUSTC_LLVM_VERSION': {'from': '0', 'guard': 'disabled_rust', 'to': '230105'},
 'CONFIG_RUSTC_VERSION': {'from': '0', 'guard': 'disabled_rust', 'to': '110001'},
 'CONFIG_TB371FC_EARLY_FB_MARKER': {'from': None,
                                    'guard': 'disabled_new_marker',
                                    'to': 'n'},
 'CONFIG_TB371FC_LATE_FB_MARKER': {'from': None,
                                   'guard': 'disabled_new_marker',
                                   'to': 'n'},
 'CONFIG_TB371FC_POST_MMU_RESET_CHECKPOINT': {'from': None,
                                              'guard': 'disabled_new_marker',
                                              'to': 'n'}}

RECORDED_REQUIRED_CHANGES = {'CONFIG_INTERCONNECT_QCOM_OSM_L3': {'from': 'm', 'to': 'y'},
 'CONFIG_LOCALVERSION': {'from': '"-tb371fc-round17"', 'to': '"-tb371fc-icc1"'},
 'CONFIG_PHY_QCOM_QMP': {'from': 'm', 'to': 'y'},
 'CONFIG_PHY_QCOM_QMP_UFS': {'from': 'm', 'to': 'y'}}


class BundleContractTests(unittest.TestCase):
    def setUp(self):
        self.recipe = bundle.load_recipe()

    def config(self, changed=False):
        values = dict(self.recipe["config"]["invariants"])
        values.update({"CONFIG_CC_VERSION_TEXT": '"gcc 14.2.0"',
                       "CONFIG_AS_VERSION": "24300",
                       "CONFIG_LD_VERSION": "24300", "CONFIG_EXAMPLE": "y"})
        for key, value in self.recipe["config"]["required_changes"].items():
            values[key] = value["to" if changed else "from"]
        return ("\n".join(key + "=" + value for key, value in sorted(values.items())) +
                "\n").encode()

    @staticmethod
    def encode_config(values):
        return ("\n".join(name + "=" + value for name, value in sorted(values.items())) +
                "\n").encode()

    def guarded_configs(self, guards=None):
        before = bundle.parse_config(self.config())
        before.update({"CONFIG_ARM64": "y", "CONFIG_SAMPLES": "n",
                       "CONFIG_SAMPLE_CONNECTOR": "n", "CONFIG_UAPI_HEADER_TEST": "n",
                       "CONFIG_RUST": "n", "CONFIG_DEBUG_INFO_BTF": "n",
                       "CONFIG_DEBUG_INFO_BTF_MODULES": "n", "CONFIG_DEBUG_INFO": "y",
                       "CONFIG_DEBUG_INFO_COMPRESSED_NONE": "y",
                       "CONFIG_DEBUG_INFO_COMPRESSED_ZLIB": "n"})
        for name, rule in self.recipe["config"]["guarded_changes"].items():
            if rule["from"] is not None:
                before[name] = rule["from"]
        after = dict(before)
        for name, change in self.recipe["config"]["required_changes"].items():
            after[name] = change["to"]
        for name, rule in self.recipe["config"]["guarded_changes"].items():
            if guards is None or rule["guard"] in guards:
                if rule["to"] is None:
                    after.pop(name, None)
                else:
                    after[name] = rule["to"]
        return before, after

    def accept_configs(self, before, after):
        return bundle.qualify_config(self.encode_config(before),
                                     self.encode_config(after), self.recipe)

    def test_observed_guarded_deltas_with_restored_relr(self):
        before, after = self.guarded_configs()
        delta = self.accept_configs(before, after)
        self.assertEqual(len(delta), 17)  # four requested plus thirteen guarded
        self.assertNotIn("CONFIG_RELR", delta)
        self.assertNotIn("CONFIG_TOOLS_SUPPORT_RELR", delta)
        self.assertEqual(self.recipe["config"]["toolchain_metadata_only"],
                         ["CONFIG_CC_VERSION_TEXT", "CONFIG_AS_VERSION", "CONFIG_LD_VERSION"])

    def test_ufs_phy_requested_config_preserves_other_qmp_children(self):
        before = bundle.parse_config(self.config())
        siblings = ("CONFIG_PHY_QCOM_QMP_COMBO", "CONFIG_PHY_QCOM_QMP_PCIE",
                    "CONFIG_PHY_QCOM_QMP_PCIE_8996", "CONFIG_PHY_QCOM_QMP_USB")
        before.update({name: "m" for name in siblings})
        baseline = self.encode_config(before)
        requested = bundle.requested_config(baseline, self.recipe)
        actual = bundle.parse_config(requested)
        for name in ("CONFIG_PHY_QCOM_QMP", "CONFIG_PHY_QCOM_QMP_UFS"):
            self.assertEqual(before[name], "m")
            self.assertEqual(actual[name], "y")
        for name in siblings:
            self.assertEqual(actual[name], "m")
        self.assertEqual(bundle.qualify_config(baseline, requested, self.recipe),
                         self.recipe["config"]["required_changes"])
        for name in siblings:
            changed = dict(actual)
            changed[name] = "y"
            with self.subTest(sibling=name), self.assertRaises(bundle.ContractError):
                bundle.qualify_config(baseline, self.encode_config(changed), self.recipe)

    def test_ufs_phy_config_rejects_missing_baseline_and_effective_rollback(self):
        before = bundle.parse_config(self.config())
        after = bundle.parse_config(self.config(changed=True))
        for name in ("CONFIG_PHY_QCOM_QMP", "CONFIG_PHY_QCOM_QMP_UFS"):
            for value in (None, "n", "y"):
                changed = dict(before)
                if value is None:
                    changed.pop(name)
                else:
                    changed[name] = value
                with self.subTest(stage="baseline", name=name, value=value):
                    with self.assertRaises(bundle.ContractError):
                        bundle.requested_config(self.encode_config(changed), self.recipe)
            for value in (None, "n", "m"):
                changed = dict(after)
                if value is None:
                    changed.pop(name)
                else:
                    changed[name] = value
                with self.subTest(stage="effective", name=name, value=value):
                    with self.assertRaises(bundle.ContractError):
                        self.accept_configs(before, changed)

    def test_ufs_phy_builtin_requires_the_real_child_entry(self):
        configured = self.config(changed=True)
        for prefix in ("", "kernel/"):
            entry = prefix + "drivers/phy/qualcomm/phy-qcom-qmp-ufs.ko"
            builtin = ("drivers/interconnect/qcom/icc-osm-l3.ko\n" + entry + "\n").encode()
            with self.subTest(prefix=prefix):
                observed = bundle.qualify_ufs_phy_builtin(configured, builtin)
                self.assertEqual(observed["configuration"],
                                 {"CONFIG_PHY_QCOM_QMP": "y", "CONFIG_PHY_QCOM_QMP_UFS": "y"})
                self.assertEqual(observed["builtin_entry"], entry)
                self.assertEqual(observed["modules_builtin"],
                                 {"bytes": len(builtin), "sha256": bundle.digest(builtin)})
                self.assertIs(observed["physical_or_guest_qualification"], False)

    def test_ufs_phy_builtin_rejects_config_or_inventory_disagreement(self):
        configured = self.config(changed=True)
        entry = b"drivers/phy/qualcomm/phy-qcom-qmp-ufs.ko\n"
        for builtin in (b"", b"drivers/interconnect/qcom/icc-osm-l3.ko\n",
                        entry + entry, entry + b"kernel/" + entry):
            with self.subTest(builtin=builtin), self.assertRaises(bundle.ContractError):
                bundle.qualify_ufs_phy_builtin(configured, builtin)
        for name in ("CONFIG_PHY_QCOM_QMP", "CONFIG_PHY_QCOM_QMP_UFS"):
            for value in (None, "n", "m"):
                changed = bundle.parse_config(configured)
                if value is None:
                    changed.pop(name)
                else:
                    changed[name] = value
                with self.subTest(name=name, value=value), self.assertRaises(bundle.ContractError):
                    bundle.qualify_ufs_phy_builtin(self.encode_config(changed), entry)

    def test_independently_recorded_olddefconfig_pair_is_accepted(self):
        """Review defect 3: the positive case is an independently recorded
        olddefconfig baseline/result, not generated from the recipe under test."""
        delta = bundle.qualify_config(self.encode_config(RECORDED_BASELINE),
                                      self.encode_config(RECORDED_EFFECTIVE),
                                      self.recipe)
        self.assertEqual(delta, RECORDED_DELTA)

    def test_recorded_transitions_pin_recipe_rules(self):
        """Any drift of the recipe transitions must update the independent
        record; the record never follows the recipe under test."""
        self.assertEqual(self.recipe["config"]["guarded_changes"],
                         RECORDED_GUARDED_CHANGES)
        self.assertEqual(self.recipe["config"]["required_changes"],
                         RECORDED_REQUIRED_CHANGES)

    def test_recorded_pair_rejects_relaxed_recipe_transition(self):
        """A relaxed guarded transition (review example: RUSTC_VERSION.to
        110001 -> 120000) must fail against the recorded pair, where the
        self-generated fixture silently followed the relaxed recipe."""
        for case in ("rust-version-relaxed", "pahole-version-relaxed",
                     "rust-rule-removed"):
            recipe = copy.deepcopy(self.recipe)
            if case == "rust-version-relaxed":
                recipe["config"]["guarded_changes"]["CONFIG_RUSTC_VERSION"]["to"] = "120000"
            elif case == "pahole-version-relaxed":
                recipe["config"]["guarded_changes"]["CONFIG_PAHOLE_VERSION"]["to"] = "126"
            else:
                del recipe["config"]["guarded_changes"][
                    "CONFIG_RUSTC_HAS_UNNECESSARY_TRANSMUTES"]
            with self.subTest(case=case), self.assertRaises(bundle.ContractError):
                bundle.qualify_config(self.encode_config(RECORDED_BASELINE),
                                      self.encode_config(RECORDED_EFFECTIVE),
                                      recipe)

    def test_module_compression_requires_explicit_disabled_in_both_configs(self):
        before = bundle.parse_config(self.config())
        after = bundle.parse_config(self.config(changed=True))
        self.assertEqual(self.recipe["config"]["invariants"]["CONFIG_MODULE_COMPRESS"], "n")
        self.assertNotIn("CONFIG_MODULE_COMPRESS_NONE", self.recipe["config"]["invariants"])
        disabled = b"# CONFIG_MODULE_COMPRESS is not set"
        before_data = self.encode_config(before).replace(b"CONFIG_MODULE_COMPRESS=n", disabled)
        after_data = self.encode_config(after).replace(b"CONFIG_MODULE_COMPRESS=n", disabled)
        self.assertEqual(bundle.qualify_config(before_data, after_data, self.recipe),
                         self.recipe["config"]["required_changes"])
        observed = bundle.config_guard_values(before_data, after_data)["options"]
        self.assertEqual(observed["CONFIG_MODULE_COMPRESS"], {"before": "n", "after": "n"})
        for name in ("ALL", "GZIP", "XZ", "ZSTD", "NONE"):
            self.assertEqual(observed["CONFIG_MODULE_COMPRESS_" + name],
                             {"before": None, "after": None})
        for left, right in ((None, None), (None, "n"), ("n", None),
                            ("y", "y"), ("y", "n"), ("n", "y")):
            a, b = dict(before), dict(after)
            for values, value in ((a, left), (b, right)):
                if value is None:
                    values.pop("CONFIG_MODULE_COMPRESS")
                else:
                    values["CONFIG_MODULE_COMPRESS"] = value
            with self.subTest(before=left, after=right), self.assertRaises(bundle.ContractError):
                self.accept_configs(a, b)

    def test_cc_link_loss_rejects_enabled_samples_and_uapi_headers(self):
        for name in ("CONFIG_SAMPLES", "CONFIG_UAPI_HEADER_TEST",
                     "CONFIG_SAMPLE_CONNECTOR", "CONFIG_SAMPLE_HIDRAW"):
            with self.subTest(name=name):
                before, after = self.guarded_configs({"disabled_userspace"})
                before[name] = after[name] = "y"
                with self.assertRaises(bundle.ContractError):
                    self.accept_configs(before, after)

    def test_cc_link_loss_needs_explicit_samples_disabled(self):
        before, after = self.guarded_configs({"disabled_userspace"})
        before.pop("CONFIG_SAMPLES")
        after.pop("CONFIG_SAMPLES")
        with self.assertRaises(bundle.ContractError):
            self.accept_configs(before, after)

    def test_guarded_changes_reject_other_architecture(self):
        before, after = self.guarded_configs({"disabled_userspace"})
        before["CONFIG_ARM64"] = after["CONFIG_ARM64"] = "n"
        with self.assertRaises(bundle.ContractError):
            self.accept_configs(before, after)

    def test_disabled_consumer_cannot_change_representation_silently(self):
        before, after = self.guarded_configs({"disabled_userspace"})
        after.pop("CONFIG_UAPI_HEADER_TEST")
        with self.assertRaises(bundle.ContractError):
            self.accept_configs(before, after)

    def test_cc_probe_other_transition_is_not_generic_metadata(self):
        before, after = self.guarded_configs({"disabled_userspace"})
        after["CONFIG_CC_CAN_LINK"] = "n"
        with self.assertRaises(bundle.ContractError):
            self.accept_configs(before, after)

    def test_rust_probe_changes_reject_enabled_rust_or_partial_family(self):
        before, after = self.guarded_configs({"disabled_rust"})
        for case in ("enabled", "partial", "different-version"):
            a, b = dict(before), dict(after)
            if case == "enabled":
                a["CONFIG_RUST"] = b["CONFIG_RUST"] = "y"
            elif case == "partial":
                b["CONFIG_RUSTC_LLVM_VERSION"] = a["CONFIG_RUSTC_LLVM_VERSION"]
            else:
                b["CONFIG_RUSTC_VERSION"] = "110002"
            with self.subTest(case=case), self.assertRaises(bundle.ContractError):
                self.accept_configs(a, b)

    def test_pahole_probe_changes_reject_enabled_btf(self):
        for name in ("CONFIG_DEBUG_INFO_BTF", "CONFIG_DEBUG_INFO_BTF_MODULES"):
            before, after = self.guarded_configs({"disabled_btf"})
            before[name] = after[name] = "y"
            with self.subTest(name=name), self.assertRaises(bundle.ContractError):
                self.accept_configs(before, after)

    def test_pahole_probe_changes_reject_partial_or_new_version(self):
        before, after = self.guarded_configs({"disabled_btf"})
        for case in ("partial", "different-version"):
            b = dict(after)
            if case == "partial":
                b.pop("CONFIG_PAHOLE_HAS_SPLIT_BTF")
            else:
                b["CONFIG_PAHOLE_VERSION"] = "126"
            with self.subTest(case=case), self.assertRaises(bundle.ContractError):
                self.accept_configs(before, b)

    def test_zstd_absence_requires_same_known_selected_choice(self):
        for case in ("none", "zlib", "unknown", "changed", "debug-off"):
            before, after = self.guarded_configs({"unselected_zstd"})
            if case == "zlib":
                before["CONFIG_DEBUG_INFO_COMPRESSED_NONE"] = after["CONFIG_DEBUG_INFO_COMPRESSED_NONE"] = "n"
                before["CONFIG_DEBUG_INFO_COMPRESSED_ZLIB"] = after["CONFIG_DEBUG_INFO_COMPRESSED_ZLIB"] = "y"
            elif case == "unknown":
                before.pop("CONFIG_DEBUG_INFO_COMPRESSED_NONE")
                after.pop("CONFIG_DEBUG_INFO_COMPRESSED_NONE")
            elif case == "changed":
                after["CONFIG_DEBUG_INFO_COMPRESSED_NONE"] = "n"
                after["CONFIG_DEBUG_INFO_COMPRESSED_ZLIB"] = "y"
            elif case == "debug-off":
                before["CONFIG_DEBUG_INFO"] = after["CONFIG_DEBUG_INFO"] = "n"
            with self.subTest(case=case):
                if case in ("none", "zlib"):
                    self.accept_configs(before, after)
                else:
                    with self.assertRaises(bundle.ContractError):
                        self.accept_configs(before, after)

    def test_new_marker_rules_never_enable_marker_or_generalize_absence(self):
        before, after = self.guarded_configs({"disabled_new_marker"})
        after["CONFIG_TB371FC_EARLY_FB_MARKER"] = "y"
        with self.assertRaises(bundle.ContractError):
            self.accept_configs(before, after)
        before, after = self.guarded_configs({"disabled_new_marker"})
        after["CONFIG_UNRELATED_DISABLED"] = "n"
        with self.assertRaises(bundle.ContractError):
            self.accept_configs(before, after)

    def test_relr_loss_remains_hard_failure_even_with_valid_other_guards(self):
        for name in ("CONFIG_RELR", "CONFIG_TOOLS_SUPPORT_RELR"):
            before, after = self.guarded_configs()
            after.pop(name)
            with self.subTest(name=name), self.assertRaises(bundle.ContractError):
                self.accept_configs(before, after)
        before, after = self.guarded_configs()
        before["CONFIG_RELR"] = after["CONFIG_RELR"] = "n"
        with self.assertRaises(bundle.ContractError):
            self.accept_configs(before, after)

    def test_guard_diagnostics_are_finite_and_do_not_print_config_strings(self):
        before, after = self.guarded_configs()
        after["CONFIG_RUST"] = '"unrelated private-path-like text"'
        after["CONFIG_UNRELATED_TEXT"] = '"not a permitted diagnostic field"'
        result = bundle.config_guard_values(self.encode_config(before), self.encode_config(after))
        self.assertEqual(set(result["options"]), set(bundle.CONFIG_GUARD_KEYS))
        self.assertEqual(result["options"]["CONFIG_RUST"]["after"],
                         "<unexpected-option-value>")
        self.assertNotIn("unrelated private-path-like text", json.dumps(result))
        self.assertTrue(result["diagnostic_only"])
        self.assertEqual(result["options"]["CONFIG_CC_CAN_LINK"]["after"], None)

    def config_source_fixture(self, root):
        data = b"config CC_CAN_LINK\nconfig CC_CAN_LINK_STATIC\n"
        path = root / "init/Kconfig"
        path.parent.mkdir()
        path.write_bytes(data)
        recipe = copy.deepcopy(self.recipe)
        recipe["config"]["dependency_sources"] = {"init/Kconfig": {
            "bytes": len(data), "sha256": bundle.digest(data)}}
        recipe["config"]["cc_link_references"] = {"init/Kconfig": [
            {"line": 1, "symbol": "CC_CAN_LINK"},
            {"line": 2, "symbol": "CC_CAN_LINK_STATIC"}]}
        return recipe

    def test_source_reference_scan_excludes_distinct_longer_symbol(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            recipe = self.config_source_fixture(root)
            (root / "other").write_bytes(b"CC_CAN_LINK_STATIC_NO_RUNTIME_DEPS\n")
            value = bundle.qualify_config_sources(root, bundle.inventory(root), recipe)
            self.assertEqual(value["cc_link_references"], recipe["config"]["cc_link_references"])
            self.assertEqual(value["scanned_regular_files"], 2)

    def test_source_reference_scan_rejects_new_consumer_and_changed_source(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            recipe = self.config_source_fixture(root)
            (root / "new").write_bytes(b"obj-$(CONFIG_CC_CAN_LINK) += example.o\n")
            with self.assertRaises(bundle.ContractError):
                bundle.qualify_config_sources(root, bundle.inventory(root), recipe)
            (root / "new").unlink()
            inventory = bundle.inventory(root)
            (root / "init/Kconfig").write_bytes(b"different source\n")
            with self.assertRaises(bundle.ContractError):
                bundle.qualify_config_sources(root, inventory, recipe)

    def test_binutils_source_and_full_tool_set_are_explicit(self):
        self.assertEqual(self.recipe["binutils"]["sha256"],
                         "ce2017e059d63e67ddb9240e9d4ec49c2893605035cd60e92ad53177f4377237")
        self.assertEqual(self.recipe["binutils"]["version"], "2.44")
        self.assertEqual(self.recipe["toolchain"]["gcc_version"], "14.2.0")
        self.assertEqual(self.recipe["toolchain"]["sha256"],
                         "53deb48c660f1453ca79fa224d44de1145c8c5377d90040934af063d1b726b29")

    def fake_binutils_build(self, root, wrong_subprogram=False, wrong_cc1=False,
                           include_in_tooldir=False, include_fixed_in_tooldir=False):
        """Ordinary fake host files/commands; no compiler or configure is executed."""
        recipe = copy.deepcopy(self.recipe)
        original_root = root / "toolchain"
        bindir = original_root / "bin"
        bindir.mkdir(parents=True)
        compiler = bindir / "aarch64-linux-gcc"
        cc1 = bindir / "cc1"
        old_as = bindir / "as"
        for path, data in ((compiler, b"fixed GCC fixture"), (cc1, b"fixed cc1 fixture"),
                           (old_as, b"old assembler fixture")):
            path.write_bytes(data)
        alternate_cc1 = bindir / "cc1-alternate"
        if wrong_cc1:
            alternate_cc1.write_bytes(cc1.read_bytes())
        archive = root / "binutils.tar.xz"
        with tarfile.open(archive, "w:xz") as tar:
            data = b"public configure fixture\n"
            info = tarfile.TarInfo("binutils-2.44/configure")
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
        recipe["binutils"]["sha256"] = bundle.identity(archive)["sha256"]
        (root / "diagnostics").mkdir()
        original = {"tools": {"gcc": bundle.identity(compiler)}}
        class FakeCommands:
            def __init__(self):
                self.calls = []
            def run(self, argv, cwd=None, preview_stderr=False):
                argv = [str(arg) for arg in argv]
                self.calls.append(argv)
                install = root / "binutils/install"
                if argv[-1] == "-print-prog-name=cc1":
                    path = (alternate_cc1 if wrong_cc1 and any(arg.startswith("-B") for arg in argv)
                            else cc1)
                    return (str(path) + "\n").encode()
                if argv[0] == "make" and argv[1] == "install-binutils":
                    (install / "bin").mkdir()
                    tooldir = install / "aarch64-linux/bin"
                    tooldir.mkdir(parents=True)
                    if include_in_tooldir:
                        (tooldir / "include").mkdir()
                    if include_fixed_in_tooldir:
                        (tooldir / "include-fixed").mkdir()
                    for suffix in ("as", "ld", "ar", "nm", "objcopy", "objdump", "readelf", "strip"):
                        path = install / "bin" / ("aarch64-linux-" + suffix)
                        path.write_bytes(("new " + suffix).encode())
                        if suffix in ("as", "ld"):
                            os.link(path, tooldir / suffix)
                if argv[-1] == "--version":
                    return b"GNU binutils fixture 2.44\n"
                if argv[-1].startswith("-print-prog-name="):
                    suffix = argv[-1].split("=", 1)[1]
                    path = (old_as if wrong_subprogram and suffix == "as"
                            else install / "aarch64-linux/bin" / suffix)
                    return (str(path) + "\n").encode()
                return b""
        commands = FakeCommands()
        variables, record = bundle.build_binutils(
            recipe, archive, root, commands, str(compiler)[:-3], original)
        return variables, record, commands, archive

    @staticmethod
    def retention_commands(cc1_path):
        """Fake commands for verify_toolchain_retained; answers cc1 with a fixed path."""
        class RetentionCommands:
            def __init__(self):
                self.calls = []

            def run(self, argv, cwd=None, preview_stderr=False):
                argv = [str(arg) for arg in argv]
                self.calls.append(argv)
                if argv[-1] == "-print-prog-name=cc1":
                    return (str(cc1_path) + "\n").encode()
                return b""
        return RetentionCommands()

    def test_actual_gcc_subprogram_selection_and_kbuild_overrides(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            variables, record, commands, archive = self.fake_binutils_build(root)
            self.assertEqual({value.split("=", 1)[0] for value in variables},
                             {"CC", "LD", "AR", "NM", "OBJCOPY", "OBJDUMP", "READELF", "STRIP"})
            self.assertIn("-B" + str(root / "binutils/install/aarch64-linux/bin") + "/",
                          variables[0])
            self.assertEqual(set(record["gcc_resolved_subprograms"]), {"as", "ld"})
            for suffix in ("as", "ld"):
                self.assertEqual(record["gcc_resolved_subprograms"][suffix]["sha256"],
                                 record["selected_tools"][suffix]["sha256"])
            self.assertIn(["make", "-j2", "all-binutils", "all-gas", "all-ld"], commands.calls)
            self.assertEqual(bundle.identity(archive), record["archive"])

    def test_gcc_prefix_keeps_original_cc1_and_excludes_include_entry(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            _, record, commands, archive = self.fake_binutils_build(root)
            self.assertIn([*record["cc_argv"], "-print-prog-name=cc1"], commands.calls)
            for key in ("resolved", "bytes", "sha256", "mode"):
                self.assertEqual(record["gcc_resolved_cc1"][key], record["cc1_unchanged"][key])
            include = root / "binutils/install/aarch64-linux/bin/include"
            include_fixed = root / "binutils/install/aarch64-linux/bin/include-fixed"
            prefix = root / "binutils/install/aarch64-linux/bin"
            self.assertEqual(record["gcc_prefix"], str(prefix))
            self.assertEqual(record["gcc_prefix_include"], {"path": str(include), "absent": True})
            self.assertEqual(record["gcc_prefix_include_fixed"],
                             {"path": str(include_fixed), "absent": True})
            original_archive = root / "gcc.tar.xz"
            original_archive.write_bytes(b"fixed GCC archive fixture")
            original = {"archive": bundle.identity(original_archive)}
            retention = self.retention_commands(record["gcc_resolved_cc1"]["path"])
            bundle.verify_toolchain_retained(original, record, root, original_archive, archive,
                                             retention)
            self.assertIn([*record["cc_argv"], "-print-prog-name=cc1"], retention.calls)
            include.mkdir()
            with self.assertRaisesRegex(bundle.ContractError, "include entry at final retention"):
                bundle.verify_toolchain_retained(original, record, root, original_archive, archive,
                                                 self.retention_commands(record["gcc_resolved_cc1"]["path"]))
            include.rmdir()
            include_fixed.mkdir()
            with self.assertRaisesRegex(bundle.ContractError,
                                        "include-fixed entry at final retention"):
                bundle.verify_toolchain_retained(original, record, root, original_archive, archive,
                                                 self.retention_commands(record["gcc_resolved_cc1"]["path"]))
        for options, message in (({"wrong_cc1": True}, "different cc1 path"),
                                 ({"include_in_tooldir": True}, "prefix contains an include entry"),
                                 ({"include_fixed_in_tooldir": True},
                                  "prefix contains an include-fixed entry")):
            with self.subTest(options=options), tempfile.TemporaryDirectory() as directory:
                with self.assertRaisesRegex(bundle.ContractError, message):
                    self.fake_binutils_build(Path(directory), **options)

    def test_gcc_prefix_cc1_planted_at_retention_is_rejected(self):
        for make_symlink in (False, True):
            name = "symlink" if make_symlink else "regular file"
            with self.subTest(name=name), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                _, record, _, archive = self.fake_binutils_build(root)
                original_archive = root / "gcc.tar.xz"
                original_archive.write_bytes(b"fixed GCC archive fixture")
                original = {"archive": bundle.identity(original_archive)}
                retention = self.retention_commands(record["gcc_resolved_cc1"]["path"])
                bundle.verify_toolchain_retained(original, record, root, original_archive, archive,
                                                 retention)
                planted = root / "binutils/install/aarch64-linux/bin/cc1"
                if make_symlink:
                    planted.symlink_to(record["gcc_resolved_cc1"]["path"])
                else:
                    planted.write_bytes(b"planted cc1")
                with self.assertRaisesRegex(bundle.ContractError,
                                            "prefix contains a cc1 entry at final retention"):
                    bundle.verify_toolchain_retained(original, record, root, original_archive,
                                                     archive, retention)

    def test_gcc_prefix_cc1_reresolution_must_match_recorded_identity(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            _, record, _, archive = self.fake_binutils_build(root)
            original_archive = root / "gcc.tar.xz"
            original_archive.write_bytes(b"fixed GCC archive fixture")
            original = {"archive": bundle.identity(original_archive)}
            same = self.retention_commands(record["gcc_resolved_cc1"]["path"])
            bundle.verify_toolchain_retained(original, record, root, original_archive, archive, same)
            # Simulate -print-prog-name=cc1 resolving to a different cc1 at retention
            # while every recorded tool path keeps its original bytes.
            alternate = Path(record["gcc_resolved_cc1"]["path"]).parent / "cc1-reresolved"
            alternate.write_bytes(b"different cc1 bytes at retention")
            replaced = self.retention_commands(alternate)
            with self.assertRaisesRegex(bundle.ContractError,
                                        "cc1 resolution changed at final retention"):
                bundle.verify_toolchain_retained(original, record, root, original_archive, archive,
                                                 replaced)

    def test_installed_binutils_does_not_qualify_old_gcc_assembler_selection(self):
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaises(bundle.ContractError):
                self.fake_binutils_build(Path(directory), wrong_subprogram=True)

    def test_retained_binutils_tool_change_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            _, record, _, archive = self.fake_binutils_build(root)
            original_archive = root / "gcc.tar.xz"
            original_archive.write_bytes(b"fixed GCC archive fixture")
            original = {"archive": bundle.identity(original_archive)}
            retention = self.retention_commands(record["gcc_resolved_cc1"]["path"])
            bundle.verify_toolchain_retained(original, record, root, original_archive, archive,
                                             retention)
            Path(record["selected_tools"]["nm"]["path"]).write_bytes(b"different tool bytes")
            with self.assertRaises(bundle.ContractError):
                bundle.verify_toolchain_retained(original, record, root, original_archive, archive,
                                                 self.retention_commands(record["gcc_resolved_cc1"]["path"]))

    def test_binutils_failure_preview_is_audited_and_keeps_signature_build_private(self):
        data = b"normal binutils build error\n"
        argv = ["make", "-j2", "all-binutils", "all-gas", "all-ld"]
        result = bundle.command_failure_summary(
            self.failure_record(data, argv), data, preview_stderr=True)
        self.assertEqual(result["stderr_utf8_prefix"], data.decode())
        argv = ["/tmp/fixed/source/binutils-2.44/configure", "--target=aarch64-linux"]
        result = bundle.command_failure_summary(
            self.failure_record(data, argv), data, preview_stderr=True)
        self.assertEqual(result["stderr_utf8_prefix"], data.decode())
        argv = ["make", "Image", "modules"]
        result = bundle.command_failure_summary(
            self.failure_record(data, argv), data, preview_stderr=True)
        self.assertNotIn("stderr_utf8_prefix", result)

    def test_effective_config_must_match_the_selected_compiler_and_binutils(self):
        values = {"CONFIG_CC_IS_GCC": "y", "CONFIG_GCC_VERSION": "140200",
                  "CONFIG_AS_VERSION": "24400", "CONFIG_LD_VERSION": "24400"}
        self.assertEqual(bundle.qualify_selected_tool_config(self.encode_config(values)), values)
        for name, wrong in (("CONFIG_CC_IS_GCC", "n"), ("CONFIG_GCC_VERSION", "130200"),
                            ("CONFIG_AS_VERSION", "24200"), ("CONFIG_LD_VERSION", "24200")):
            changed = dict(values)
            changed[name] = wrong
            with self.subTest(name=name), self.assertRaises(bundle.ContractError):
                bundle.qualify_selected_tool_config(self.encode_config(changed))

    @staticmethod
    def small_patch():
        return (b"diff --git a/old/file.c b/old/file.c\n"
                b"--- a/old/file.c\n+++ b/old/file.c\n"
                b"@@ -1 +1 @@\n-old\n+new\n")

    def preflight(self, root):
        prepared = root / "prepared"
        prepared.mkdir()
        source = prepared / "linux-6.12.114"
        source.mkdir()
        (source / "Makefile").write_bytes(b"VERSION = 6\n")
        producer = {"commit": "candidate", "tree": "candidate-tree",
                    "files": {"recipe": "bound"}, "tracked_status": ""}
        inventory = bundle.inventory(source, {"Makefile"})
        value = {"schema": "tb371fc-icc-prepared-source-v1",
                 "mode": "patch-targets-only", "qualified_source": True,
                 "source_commit": bundle.BASE, "producer": producer,
                 "operations": [{"completed": True} for _ in range(43)],
                 "target_inventory": inventory,
                 "target_inventory_sha256": bundle.digest(bundle.json_bytes(inventory))}
        receipt = prepared / "prepared-source.json"
        bundle.write_json(receipt, value)
        return receipt, producer, value

    def test_early_page_table_pool_recipe_uses_the_scoped_opt_in_patch(self):
        op = self.recipe["operations"][16]
        self.assertEqual((op["sequence"], op["op"], op["header_map"], op["exclude"]),
                         (17, "patch", {}, []))
        self.assertEqual(op["input"]["kind"], "recipe")
        self.assertEqual(op["input"]["path"],
                         "mainline-port/backports/linux-6.12/icc-bundle/"
                         "0004-arm64-tb371fc-page-table-pool-opt-in.patch")
        self.assertIn(op["input"]["path"], bundle.SOURCE_FILES)
        data = bundle.regular_bytes(bundle.REPO / op["input"]["path"])
        bundle.check_bytes(data, op["input"], "page-table opt-in patch")
        self.assertEqual(bundle.patch_paths(data), ["arch/arm64/mm/mmu.c"])

    def test_early_page_table_pool_actual_c_selection_and_limits(self):
        # Compile the new-image text of the actual allocator hunk. This checks
        # production C with ordinary host memblock/FDT stubs, not a Python copy
        # of its decision. No kernel, old failure, guest or device is executed.
        op = self.recipe["operations"][16]
        data = bundle.regular_bytes(bundle.REPO / op["input"]["path"])
        bundle.check_bytes(data, op["input"], "page-table opt-in patch")
        blocks = []
        for line in data.decode().splitlines():
            if line.startswith("@@ "):
                blocks.append([])
            elif blocks and line.startswith((" ", "+")):
                blocks[-1].append(line[1:])
        self.assertEqual(len(blocks), 2)
        production = "\n".join(blocks[1]) + "\n"
        self.assertTrue(production.startswith("#define TB371FC_EARLY_PGTABLE_POOL_PAGES 256\n"))
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "allocator.c"
            executable = Path(directory) / "allocator"
            source.write_text(r"""
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <setjmp.h>
typedef unsigned char u8;
typedef unsigned long phys_addr_t;
#define __init
#define __initdata
#define __aligned(n) __attribute__((aligned(n)))
#define PAGE_SIZE 4096UL
#define EINVAL 22
#define MEMBLOCK_ALLOC_NOLEAKTRACE 0x7fffffffUL
#define __pa_symbol(p) ((phys_addr_t)(uintptr_t)(p))
#define early_param(name, function) static const char *registered_parameter = name
static void *initial_boot_params = (void *)1;
static bool fixture_compatible = true;
static unsigned memblock_calls, compatible_calls;
static phys_addr_t memblock_result = 0x80000000UL;
static jmp_buf panic_target;
static bool expect_panic;
static const char *panic_message;
static void panic(const char *message) __attribute__((noreturn));
static void panic(const char *message)
{
	panic_message = message;
	if (!expect_panic) {
		fputs(message, stderr);
		exit(70);
	}
	longjmp(panic_target, 1);
}
static phys_addr_t memblock_phys_alloc_range(phys_addr_t size,
		phys_addr_t alignment, phys_addr_t minimum, phys_addr_t maximum)
{
	if (size != PAGE_SIZE || alignment != PAGE_SIZE || minimum != 0 ||
	    maximum != MEMBLOCK_ALLOC_NOLEAKTRACE) exit(71);
	memblock_calls++;
	return memblock_result;
}
static unsigned long of_get_flat_dt_root(void) { return 0; }
static int of_flat_dt_is_compatible(unsigned long root, const char *compatible)
{
	if (root != 0 || strcmp(compatible, "lenovo,tb371fc")) exit(72);
	compatible_calls++;
	return fixture_compatible;
}
""" + production + r"""

#define CHECK(condition) do { if (!(condition)) { \
	fprintf(stderr, "control-flow check failed at line %d\n", __LINE__); return 1; \
} } while (0)
int main(void)
{
	CHECK(!strcmp(registered_parameter, "tb371fc.early_pgtable_pool"));
	CHECK(!tb371fc_early_pgtable_pool_enabled);
	CHECK(early_pgtable_alloc(12) == memblock_result);
	CHECK(memblock_calls == 1 && compatible_calls == 0);
	CHECK(tb371fc_early_pgtable_pool_used == 0);
	CHECK(tb371fc_early_pgtable_pool_setup("1") == 0);
	CHECK(early_pgtable_alloc(12) == __pa_symbol(tb371fc_early_pgtable_pool));
	CHECK(tb371fc_early_pgtable_pool_used == 1 && memblock_calls == 1);
	CHECK(tb371fc_early_pgtable_pool_setup("0") == 0);
	CHECK(early_pgtable_alloc(12) == memblock_result);
	CHECK(tb371fc_early_pgtable_pool_used == 1 && memblock_calls == 2);
	CHECK(tb371fc_early_pgtable_pool_setup("1") == 0);
	fixture_compatible = false;
	CHECK(early_pgtable_alloc(12) == memblock_result);
	CHECK(tb371fc_early_pgtable_pool_used == 1 && memblock_calls == 3);
	fixture_compatible = true;
	initial_boot_params = NULL;
	CHECK(early_pgtable_alloc(12) == memblock_result);
	CHECK(tb371fc_early_pgtable_pool_used == 1 && memblock_calls == 4);
	initial_boot_params = (void *)1;
	char *invalid[] = {NULL, "", "true", "01", "2", "-1", "1x"};
	for (unsigned i = 0; i < sizeof(invalid) / sizeof(invalid[0]); i++) {
		CHECK(tb371fc_early_pgtable_pool_setup("1") == 0);
		CHECK(tb371fc_early_pgtable_pool_setup(invalid[i]) == -EINVAL);
		CHECK(!tb371fc_early_pgtable_pool_enabled);
		CHECK(early_pgtable_alloc(12) == memblock_result);
		CHECK(tb371fc_early_pgtable_pool_used == 1);
	}
	CHECK(tb371fc_early_pgtable_pool_setup("1") == 0);
	unsigned prior_memblock_calls = memblock_calls;
	CHECK(early_pgtable_alloc(12) ==
	      __pa_symbol(tb371fc_early_pgtable_pool + PAGE_SIZE));
	CHECK(tb371fc_early_pgtable_pool_used == 2);
	for (unsigned i = 2; i < 256; i++)
		CHECK(early_pgtable_alloc(12) ==
		      __pa_symbol(tb371fc_early_pgtable_pool + i * PAGE_SIZE));
	CHECK(tb371fc_early_pgtable_pool_used == 256);
	expect_panic = true;
	if (setjmp(panic_target) == 0) {
		early_pgtable_alloc(12);
		return 2;
	}
	expect_panic = false;
	CHECK(!strcmp(panic_message, "TB371FC embedded early page-table pool exhausted\n"));
	CHECK(tb371fc_early_pgtable_pool_used == 256 && memblock_calls == prior_memblock_calls);
	CHECK(tb371fc_early_pgtable_pool_setup("0") == 0);
	memblock_result = 0;
	expect_panic = true;
	if (setjmp(panic_target) == 0) {
		early_pgtable_alloc(12);
		return 3;
	}
	expect_panic = false;
	CHECK(!strcmp(panic_message, "Failed to allocate page table page\n"));
	CHECK(tb371fc_early_pgtable_pool_used == 256);
	return 0;
}
""")
            compiled = subprocess.run(
                ["cc", "-std=c11", "-O2", "-Wall", "-Wextra", "-Werror",
                 "-Wno-unused-parameter", str(source), "-o", str(executable)],
                capture_output=True, text=True, timeout=30, check=False)
            self.assertEqual(compiled.returncode, 0, compiled.stderr[:4096])
            result = subprocess.run([str(executable)], capture_output=True, text=True,
                                    timeout=5, check=False)
            self.assertEqual(result.returncode, 0, result.stderr[:4096])

    def test_ktz_default_brightness_step43_changes_128_to_1200_only(self):
        ops = self.recipe["operations"]
        self.assertEqual(len(ops), 43)
        op = ops[42]
        self.assertEqual((op["sequence"], op["op"], op["header_map"], op["exclude"]),
                         (43, "patch", {}, []))
        self.assertEqual(op["input"]["kind"], "recipe")
        self.assertEqual(op["input"]["path"],
                         "mainline-port/backports/linux-6.12/icc-bundle/"
                         "0006-backlight-tb371fc-align-software-default.patch")
        self.assertIn(op["input"]["path"], bundle.SOURCE_FILES)
        target = "drivers/video/backlight/tb371fc-ktz8866.c"
        self.assertEqual(op["target_identity"], {
            "target": target,
            "before": {"bytes": 6172, "sha256":
                       "eb387c8b967669f086dbbb6efb2b1395d3d71d4e9a10629dcb4854def70bab99"},
            "after": {"bytes": 6173, "sha256":
                      "20b3a90ee19504081ce618300417e8aaecc297b9adc1a78686f9c12abd20f35c"}})
        data = bundle.regular_bytes(bundle.REPO / op["input"]["path"])
        bundle.check_bytes(data, op["input"], "KTZ default brightness patch")
        self.assertEqual(bundle.patch_paths(data), [target])
        self.assertEqual(bundle.patch_edit_lines(data), [
            (target, b"-#define TB371FC_KTZ8866_DEFAULT_BRIGHTNESS 128\n"),
            (target, b"+#define TB371FC_KTZ8866_DEFAULT_BRIGHTNESS 1200\n")])

    def test_uart_report_patch_preserves_all_41_inputs_and_binds_target(self):
        ops = self.recipe["operations"]
        self.assertEqual(len(ops), 43)
        self.assertEqual(bundle.digest(bundle.json_bytes(ops[:41])),
                         "87a5d89357ff94d4eec90d27c8fd5458eff3e277d83315cd29ac31e034b09ebd")
        op = ops[41]
        self.assertEqual((op["sequence"], op["op"], op["header_map"], op["exclude"]),
                         (42, "patch", {}, []))
        self.assertEqual(op["input"]["kind"], "recipe")
        self.assertEqual(op["input"]["path"],
                         "mainline-port/backports/linux-6.12/icc-bundle/"
                         "0005-serial-core-report-after-power-up.patch")
        self.assertIn(op["input"]["path"], bundle.SOURCE_FILES)
        target = "drivers/tty/serial/serial_core.c"
        self.assertEqual(op["target_identity"], {
            "target": target,
            "before": {"bytes": 95593, "sha256":
                       "abd402df05bd971601c8ad9169fa1cc38aa76df49615d6cb15e05a0e06e430e6"},
            "after": {"bytes": 95593, "sha256":
                      "91cde15d1d209a04d651d5d25c66c952407b12412b304df1a04ca897cd93cf33"},
            "upstream": {"repository": "gregkh/linux", "ref": "v6.12.114",
                         "git_blob_sha": "230df69c9f932f7b3c017982937b6c4c92290709"}})
        data = bundle.regular_bytes(bundle.REPO / op["input"]["path"])
        bundle.check_bytes(data, op["input"], "serial report ordering patch")
        self.assertEqual(bundle.patch_paths(data), [target])
        self.assertEqual(bundle.patch_edit_lines(data), [
            (target, b"-\t\tuart_report_port(drv, port);\n"), (target, b"-\n"),
            (target, b"+\t\tuart_report_port(drv, port);\n"), (target, b"+\n")])

    def test_uart_report_actual_patched_c_power_lock_and_off_balance(self):
        # Compile only the new-image function reconstructed from the real hunk.
        # The fixed old-image digest is a provenance check, never an old run.
        # Stub PM/locks check call ordering; they do not emulate printk flushing,
        # the GENI resources, failure callbacks, clock voting or a guest.
        op = self.recipe["operations"][41]
        data = bundle.regular_bytes(bundle.REPO / op["input"]["path"])
        bundle.check_bytes(data, op["input"], "serial report ordering patch")
        blocks = []
        for line in data.splitlines(keepends=True):
            if line.startswith(b"@@ "):
                blocks.append([])
            elif blocks and line[:1] in (b" ", b"+", b"-"):
                blocks[-1].append(line)
        self.assertEqual(len(blocks), 1)
        before = b"".join(line[1:] for line in blocks[0] if line[:1] in (b" ", b"-"))
        after = b"".join(line[1:] for line in blocks[0] if line[:1] in (b" ", b"+"))
        self.assertEqual(bundle.digest(before),
                         "92e8fa7cd451242a6f0666c232982e7419a60bedf7df4b207ba3d448c0f1c29f")
        self.assertEqual(bundle.digest(after),
                         "4aa52b60a99bd19fae98e91a66fd89911e7b3bd412f9c4c9e4bf7ac5fa6863d4")
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "uart-report.c"
            executable = Path(directory) / "uart-report"
            source.write_text(r"""
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
/* Symbolic fixture values, not a kernel ABI or device-register model. */
#define UPF_AUTO_IRQ 1u
#define UPF_BOOT_AUTOCONF 2u
#define UPF_FIXED_TYPE 4u
#define UART_CONFIG_IRQ 1u
#define UART_CONFIG_TYPE 2u
#define PORT_UNKNOWN 0u
#define UART_PM_STATE_ON 0
#define UART_PM_STATE_OFF 3
#define TIOCM_DTR 2u
#define SER_RS485_ENABLED 1u
#define STUB_CHECK(condition) do { if (!(condition)) { \
	fprintf(stderr, "stub ordering failed at line %d\n", __LINE__); exit(71); \
} } while (0)
struct console { bool registered; };
struct uart_port;
struct uart_ops {
	void (*config_port)(struct uart_port *, unsigned int);
	void (*set_mctrl)(struct uart_port *, unsigned int);
};
struct uart_port {
	unsigned long iobase, mapbase;
	void *membase;
	unsigned int flags, type, mctrl;
	struct { unsigned int flags; } rs485;
	struct console *cons;
	const struct uart_ops *ops;
	bool fixture_console;
};
struct uart_driver { int unused; };
struct uart_state { int pm; };
static struct uart_driver fixture_driver;
static struct uart_state fixture_state;
static struct uart_port fixture_port;
static struct console fixture_console;
static unsigned int console_depth, irq_depth, report_calls, on_calls, off_calls;
static char events[64];
static unsigned int event_count;
static void event(char value)
{
	STUB_CHECK(event_count + 1 < sizeof(events));
	events[event_count++] = value;
	events[event_count] = '\0';
}
static bool uart_console(struct uart_port *port) { return port->fixture_console; }
static void console_lock(void)
{
	STUB_CHECK(console_depth == 0);
	console_depth = 1;
	event('L');
}
static void console_unlock(void)
{
	STUB_CHECK(console_depth == 1);
	console_depth = 0;
	event('U');
}
static void config_port(struct uart_port *port, unsigned int flags)
{
	STUB_CHECK(port == &fixture_port);
	STUB_CHECK(console_depth == (port->fixture_console ? 1u : 0u));
	STUB_CHECK(flags == UART_CONFIG_IRQ);
	port->type = 1;
	event('A');
}
static void uart_change_pm(struct uart_state *state, int mode)
{
	STUB_CHECK(state == &fixture_state && irq_depth == 0);
	state->pm = mode;
	if (mode == UART_PM_STATE_ON) { on_calls++; event('P'); }
	else { STUB_CHECK(mode == UART_PM_STATE_OFF); off_calls++; event('p'); }
}
static void uart_port_lock_irqsave(struct uart_port *port, unsigned long *flags)
{
	STUB_CHECK(port == &fixture_port && irq_depth == 0);
	irq_depth = 1;
	*flags = 9;
	event('I');
}
static void set_mctrl(struct uart_port *port, unsigned int value)
{
	STUB_CHECK(port == &fixture_port && value == TIOCM_DTR);
	STUB_CHECK(fixture_state.pm == UART_PM_STATE_ON && irq_depth == 1);
	event('M');
}
static void uart_port_unlock_irqrestore(struct uart_port *port, unsigned long flags)
{
	STUB_CHECK(port == &fixture_port && flags == 9 && irq_depth == 1);
	irq_depth = 0;
	event('i');
}
static void uart_rs485_config(struct uart_port *port)
{
	STUB_CHECK(port == &fixture_port && irq_depth == 0);
	STUB_CHECK(fixture_state.pm == UART_PM_STATE_ON);
	event('B');
}
static void uart_report_port(struct uart_driver *drv, struct uart_port *port)
{
	STUB_CHECK(drv == &fixture_driver && port == &fixture_port);
	STUB_CHECK(fixture_state.pm == UART_PM_STATE_ON);
	STUB_CHECK(console_depth == 0 && irq_depth == 0);
	report_calls++;
	event('R');
}
static bool console_is_registered(struct console *con) { return con->registered; }
static void register_console(struct console *con)
{
	STUB_CHECK(con == &fixture_console && !con->registered && report_calls == 1);
	STUB_CHECK(fixture_state.pm == UART_PM_STATE_ON && console_depth == 0);
	con->registered = true;
	event('C');
}
static const struct uart_ops fixture_ops = {
	.config_port = config_port, .set_mctrl = set_mctrl
};
static void reset_fixture(bool is_console, bool registered)
{
	memset(&fixture_port, 0, sizeof(fixture_port));
	fixture_port.mapbase = 1;
	fixture_port.type = 1;
	fixture_port.flags = UPF_AUTO_IRQ | UPF_BOOT_AUTOCONF | UPF_FIXED_TYPE;
	fixture_port.mctrl = TIOCM_DTR | 0x100;
	fixture_port.fixture_console = is_console;
	fixture_port.cons = is_console ? &fixture_console : NULL;
	fixture_port.ops = &fixture_ops;
	fixture_console.registered = registered;
	fixture_state.pm = UART_PM_STATE_OFF;
	console_depth = irq_depth = report_calls = on_calls = off_calls = 0;
	event_count = 0;
	events[0] = '\0';
}
""" + after.decode("utf-8") + r"""
#define CHECK(condition) do { if (!(condition)) { \
	fprintf(stderr, "case failed at line %d: %s\n", __LINE__, events); return 1; \
} } while (0)
int main(void)
{
	reset_fixture(true, false);
	uart_configure_port(&fixture_driver, &fixture_state, &fixture_port);
	CHECK(!strcmp(events, "LAULPIMiBURC"));
	CHECK(report_calls == 1 && on_calls == 1 && off_calls == 0);
	CHECK(fixture_state.pm == UART_PM_STATE_ON && fixture_console.registered);
	CHECK(console_depth == 0 && irq_depth == 0 && fixture_port.mctrl == TIOCM_DTR);

	reset_fixture(false, false);
	uart_configure_port(&fixture_driver, &fixture_state, &fixture_port);
	CHECK(!strcmp(events, "APIMiBRp"));
	CHECK(report_calls == 1 && on_calls == 1 && off_calls == 1);
	CHECK(fixture_state.pm == UART_PM_STATE_OFF && console_depth == 0 && irq_depth == 0);

	reset_fixture(true, true);
	fixture_port.rs485.flags = SER_RS485_ENABLED;
	uart_configure_port(&fixture_driver, &fixture_state, &fixture_port);
	CHECK(!strcmp(events, "LAULPIiBUR"));
	CHECK(report_calls == 1 && on_calls == 1 && off_calls == 0);

	reset_fixture(false, false);
	fixture_port.flags = 0;
	fixture_port.type = PORT_UNKNOWN;
	uart_configure_port(&fixture_driver, &fixture_state, &fixture_port);
	CHECK(events[0] == '\0' && report_calls == 0 && on_calls == 0 && off_calls == 0);

	reset_fixture(true, false);
	fixture_port.mapbase = 0;
	uart_configure_port(&fixture_driver, &fixture_state, &fixture_port);
	CHECK(events[0] == '\0' && report_calls == 0 && on_calls == 0 && off_calls == 0);
	return 0;
}
""")
            compiled = subprocess.run(
                ["cc", "-std=c11", "-O2", "-Wall", "-Wextra", "-Werror",
                 "-Wno-unused-parameter", str(source), "-o", str(executable)],
                capture_output=True, text=True, timeout=30, check=False)
            self.assertEqual(compiled.returncode, 0, compiled.stderr[:4096])
            result = subprocess.run([str(executable)], capture_output=True, text=True,
                                    timeout=5, check=False)
            self.assertEqual(result.returncode, 0, result.stderr[:4096])

    def test_fixed_base_order_and_three_explicit_mappings(self):
        self.assertEqual(self.recipe["source_commit"], bundle.BASE)
        ops = self.recipe["operations"]
        self.assertEqual([op["sequence"] for op in ops], list(range(1, 44)))
        self.assertEqual(sum(op["op"] == "copy" for op in ops), 10)
        self.assertEqual([op["sequence"] for op in ops if op.get("header_map")],
                         [24, 25, 26])
        self.assertEqual(ops[24]["header_map"], {
            "mainline-port/backports/linux-6.12/panel-novatek-nt36523.c":
            "drivers/gpu/drm/panel/panel-novatek-nt36523.c"})
        self.assertEqual(ops[7]["exclude"], ["sound/soc/codecs/Makefile"])
        self.assertEqual(ops[26]["input"]["path"],
            "mainline-port/patches/round11/0001-asoc-tfa98xx-linux-6.12-compat.patch")

    def test_context_backport_allows_only_context_changes(self):
        original = self.small_patch()
        derived = original.replace(b"@@ -1 +1 @@\n",
                                   b"@@ -2,2 +2,2 @@\n context\n")
        bundle.require_context_backport(derived, original)

    def test_context_backport_rejects_changed_edits_or_paths(self):
        original = self.small_patch()
        variants = (original.replace(b"+new\n", b"+different\n"),
                    original.replace(b"-old\n", b"-different\n"),
                    original.replace(b"old/file.c", b"other/file.c"))
        for derived in variants:
            with self.subTest(derived=derived), self.assertRaises(bundle.ContractError):
                bundle.require_context_backport(derived, original)

    def test_r12_context_backport_preserves_fixed_edits(self):
        op = self.recipe["operations"][28]
        self.assertEqual(op["sequence"], 29)
        self.assertEqual(op["context_backport_of"]["sha256"],
                         "a075b79368ba8489d4ecfacfc3849d73d444efde2162d81619e9d7c5e10c9fa1")
        data = bundle.regular_bytes(bundle.REPO / op["input"]["path"])
        bundle.check_bytes(data, op["input"], "R12 context derivative")
        expected = {
            "drivers/misc/Kconfig":
                (12, "2be89ad80a6e097c0e24cf6cd1d6ed3c4500a35bdda8dd227d1571ef9192e265"),
            "drivers/misc/Makefile":
                (1, "b6f318bc8d8b747598f6fee4abb9789bad83cd5de602b08924729cd8dc771e2d"),
            "drivers/misc/ctn730-wlc.c":
                (273, "bad2dd4866edfcb586a6a73e965bba2069279e76ebe464fa91544af5fc44d819"),
        }
        self.assertEqual(bundle.patch_paths(data), list(expected))
        edits = bundle.patch_edit_lines(data)
        self.assertTrue(all(line.startswith(b"+") for _, line in edits))
        for name, (count, checksum) in expected.items():
            lines = [line for path, line in edits if path == name]
            self.assertEqual(len(lines), count)
            self.assertEqual(bundle.digest(b"".join(lines)), checksum)

    def test_fixed_protocol_header_is_explicit_final_copy(self):
        op = self.recipe["operations"][40]
        self.assertEqual((op["sequence"], op["op"], op["target"]),
                         (41, "copy", "drivers/misc/tb371fc-ctn730-proto.h"))
        self.assertEqual(op["input"], {
            "path": "mainline-port/drivers/misc/tb371fc-ctn730-proto.h",
            "kind": "git",
            "git_blob_sha": "5021a3f0624521ce50da0149efbc8b49890028f6",
            "bytes": 9037,
            "sha256": "d0a2d9f7ae47defa44566eba75eb5d6f98d75f423868d77328f5d61e6d7cb973",
        })

    def test_missing_final_header_operation_rejected_at_build_admission(self):
        with tempfile.TemporaryDirectory() as directory:
            path, producer, value = self.preflight(Path(directory))
            value["operations"].pop(40)
            bundle.write_json(path, value)
            with self.assertRaises(bundle.ContractError):
                bundle.qualified_preflight(path, producer)

    def test_r14_remaining_hunk_and_upstream_coverage_are_explicit(self):
        op = self.recipe["operations"][38]
        self.assertEqual(op["sequence"], 39)
        self.assertNotIn("context_backport_of", op)
        coverage = op["upstream_coverage"]
        self.assertEqual(coverage["target"], "drivers/gpu/drm/panel/Kconfig")
        self.assertEqual(coverage["original"]["sha256"],
                         "bf2494508449c3afc8ae014f86b446e00aa67ff2fc51e8a3b2b9eb03338a6f8b")
        self.assertEqual(coverage["before"], {
            "bytes": 31759,
            "sha256": "49daab2a6bf5b553b9d8d9a3d48e81cb0473d8153ba4033903a182b4474b4bca"})
        self.assertEqual(coverage["after"], {
            "bytes": 31816,
            "sha256": "25ae68e0997715712b920938d063bc051ff18543db22b8799cc257e5f81d7a0a"})
        self.assertEqual(coverage["already_present_configs"], [
            "DRM_PANEL_LG_SW43408", "DRM_PANEL_RAYDIUM_RM692E5",
            "DRM_PANEL_SAMSUNG_ATNA33XC20", "DRM_PANEL_EDP",
            "DRM_PANEL_VISIONOX_R66451"])
        self.assertEqual(coverage["remaining_config"], "DRM_PANEL_NOVATEK_NT36523")
        data = bundle.regular_bytes(bundle.REPO / op["input"]["path"])
        bundle.check_bytes(data, op["input"], "remaining R14 hunk")
        self.assertEqual(bundle.patch_paths(data), [coverage["target"]])
        self.assertEqual(bundle.patch_edit_lines(data), [
            (coverage["target"], b"+\tselect DRM_DISPLAY_HELPER\n"),
            (coverage["target"], b"+\tselect DRM_DISPLAY_DP_HELPER\n")])

    def test_upstream_coverage_requires_actual_before_and_after_bytes(self):
        before, after = b"fixed before\n", b"fixed before\nonly added lines\n"
        coverage = {"target": "Kconfig",
                    "before": {"bytes": len(before), "sha256": bundle.digest(before)},
                    "after": {"bytes": len(after), "sha256": bundle.digest(after)}}
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            path = root / "Kconfig"
            for phase, data in (("before", before), ("after", after)):
                path.write_bytes(data)
                actual = bundle.upstream_coverage_identity(root, coverage, phase)
                self.assertEqual(actual["bytes"], len(data))
                self.assertEqual(actual["sha256"], bundle.digest(data))
                with self.assertRaises(bundle.ContractError):
                    bundle.upstream_coverage_identity(
                        root, coverage, "after" if phase == "before" else "before")
                path.write_bytes(data + b"unrelated change\n")
                with self.assertRaises(bundle.ContractError):
                    bundle.upstream_coverage_identity(root, coverage, phase)

    @staticmethod
    def failure_record(stderr, argv):
        return {"number": 1, "exit_code": 1, "argv": argv,
                "stdout": {"name": "001.stdout", "bytes": 0,
                           "sha256": bundle.digest(b""), "mode": "0644"},
                "stderr": {"name": "001.stderr", "bytes": len(stderr),
                           "sha256": bundle.digest(stderr), "mode": "0644"}}

    def test_failure_stderr_preview_is_bounded_and_keeps_full_identity(self):
        data = b"plain source error\n" + b"x" * bundle.FAILURE_STDERR_LIMIT
        record = self.failure_record(data, ["git", "apply", "--check", "fixed.patch"])
        result = bundle.command_failure_summary(record, data, preview_stderr=True)
        self.assertTrue(result["diagnostic_only"])
        self.assertEqual(result["exit_code"], 1)
        self.assertEqual(result["stderr"], record["stderr"])
        self.assertEqual(result["stderr_prefix_bytes"], bundle.FAILURE_STDERR_LIMIT)
        self.assertEqual(result["stderr_prefix_sha256"],
                         bundle.digest(data[:bundle.FAILURE_STDERR_LIMIT]))
        self.assertTrue(result["stderr_truncated"])
        self.assertEqual(result["stderr_utf8_prefix"].encode(),
                         data[:bundle.FAILURE_STDERR_LIMIT])
        short = b"configuration error\n"
        visible = bundle.command_failure_summary(
            self.failure_record(short, ["make", "olddefconfig"]),
            short, preview_stderr=True)
        self.assertEqual(visible["stderr_utf8_prefix"], short.decode())
        self.assertFalse(visible["stderr_truncated"])

    def test_crypto_build_install_and_unknown_output_stay_metadata_only(self):
        data = b"diagnostic content withheld\n"
        for argv in (["openssl", "cms"], ["make", "Image", "modules"],
                     ["make", "modules_install"], ["make", "modules", "olddefconfig"],
                     ["make", "certs/signing_key.pem", "olddefconfig"], ["unknown-tool"]):
            with self.subTest(argv=argv):
                result = bundle.command_failure_summary(
                    self.failure_record(data, argv), data, preview_stderr=True)
                self.assertEqual(result["stderr_preview_policy"], "metadata-only")
                self.assertNotIn("stderr_utf8_prefix", result)
        result = bundle.command_failure_summary(
            self.failure_record(data, ["git", "apply"]), data)
        self.assertNotIn("stderr_utf8_prefix", result)
        envelope = b"PRIVATE KEY envelope marker only; no key data\n"
        result = bundle.command_failure_summary(
            self.failure_record(envelope, ["git", "apply"]),
            envelope, preview_stderr=True)
        self.assertNotIn("stderr_utf8_prefix", result)

    def test_failure_preview_and_preview_error_keep_original_nonzero_exit(self):
        def fail(argv, **kwargs):
            kwargs["stdout"].write(b"retained stdout\n")
            kwargs["stderr"].write(b"plain apply failure\n")
            return bundle.subprocess.CompletedProcess(argv, 1)
        for preview_error in (False, True):
            with self.subTest(preview_error=preview_error), tempfile.TemporaryDirectory() as directory:
                commands = bundle.Commands(Path(directory) / "commands", {})
                output = io.StringIO()
                original_read = bundle.regular_bytes
                stderr_reads = 0
                def read(path, *args, **kwargs):
                    nonlocal stderr_reads
                    if Path(path).name == "001.stderr":
                        stderr_reads += 1
                        if preview_error and stderr_reads == 2:
                            raise OSError("ordinary diagnostic read failure")
                    return original_read(path, *args, **kwargs)
                with patch.object(bundle.subprocess, "run", side_effect=fail), \
                        patch.object(bundle, "regular_bytes", side_effect=read), \
                        redirect_stdout(output):
                    with self.assertRaisesRegex(bundle.ContractError, "command 1 failed"):
                        commands.run(["git", "apply", "--check", "example.patch"],
                                     preview_stderr=True)
                lines = [line for line in output.getvalue().splitlines()
                         if line.startswith("ICC_COMMAND_FAILURE_V1 ")]
                self.assertEqual(len(lines), 1)
                result = json.loads(lines[0].split(" ", 1)[1])
                self.assertTrue(result["diagnostic_only"])
                self.assertEqual(result["exit_code"], 1)
                if preview_error:
                    self.assertEqual(result["stderr_preview_error_type"], "OSError")
                    self.assertNotIn("stderr_utf8_prefix", result)
                else:
                    self.assertEqual(result["stderr_utf8_prefix"], "plain apply failure\n")
                self.assertEqual(commands.records[0]["exit_code"], 1)
                self.assertEqual((commands.directory / "001.stdout").read_bytes(),
                                 b"retained stdout\n")

    def test_successful_command_stdout_api_is_unchanged(self):
        def succeed(argv, **kwargs):
            kwargs["stdout"].write(b"fixed version\n")
            return bundle.subprocess.CompletedProcess(argv, 0)
        with tempfile.TemporaryDirectory() as directory, \
                patch.object(bundle.subprocess, "run", side_effect=succeed), \
                redirect_stdout(io.StringIO()):
            commands = bundle.Commands(Path(directory) / "commands", {})
            self.assertEqual(commands.run(["version-tool"]), b"fixed version\n")

    def test_header_mapping_changes_exactly_file_headers(self):
        original = self.small_patch()
        result = bundle.remap_patch(original, {"old/file.c": "new/file.c"})
        self.assertEqual(result, original.replace(b"old/file.c", b"new/file.c"))
        self.assertEqual(result.split(b"@@", 1)[1], original.split(b"@@", 1)[1])

    def test_header_like_deleted_hunk_bytes_are_preserved(self):
        original = self.small_patch() + b"--- a/old/file.c\n+++ b/old/file.c\n"
        result = bundle.remap_patch(original, {"old/file.c": "new/file.c"})
        self.assertEqual(result.split(b"@@", 1)[1], original.split(b"@@", 1)[1])

    def test_unused_mapping_rejected(self):
        with self.assertRaises(bundle.ContractError):
            bundle.remap_patch(self.small_patch(), {"missing.c": "new.c"})

    def test_incomplete_file_headers_rejected(self):
        data = self.small_patch().replace(b"--- a/old/file.c\n", b"")
        with self.assertRaises(bundle.ContractError):
            bundle.remap_patch(data, {"old/file.c": "new/file.c"})

    def test_renamed_patch_not_silently_accepted(self):
        with self.assertRaises(bundle.ContractError):
            bundle.patch_paths(b"diff --git a/first.c b/second.c\n")

    def test_relative_paths_are_canonical(self):
        self.assertEqual(bundle.safe_relative("drivers/example.c"), "drivers/example.c")
        for name in ("../example.c", "/example.c", "a/../b", "a//b", "a\\b"):
            with self.subTest(name=name), self.assertRaises(bundle.ContractError):
                bundle.safe_relative(name)

    def test_embedded_config_exact_payload(self):
        data = b"CONFIG_EXAMPLE=y\n"
        image = b"prefixIKCFG_ST" + gzip.compress(data) + b"IKCFG_EDsuffix"
        self.assertEqual(bundle.extract_ikconfig(image), data)

    def test_multiple_config_envelopes_rejected(self):
        part = b"IKCFG_ST" + gzip.compress(b"CONFIG_EXAMPLE=y\n") + b"IKCFG_ED"
        with self.assertRaises(bundle.ContractError):
            bundle.extract_ikconfig(part + part)

    def test_duplicate_config_symbol_rejected(self):
        with self.assertRaises(bundle.ContractError):
            bundle.parse_config(b"CONFIG_EXAMPLE=y\n# CONFIG_EXAMPLE is not set\n")

    def test_only_requested_config_changes(self):
        before = self.config()
        after = bundle.requested_config(before, self.recipe)
        self.assertEqual(after, self.config(True))
        self.assertEqual(bundle.qualify_config(before, after, self.recipe),
                         self.recipe["config"]["required_changes"])

    def test_recorded_tool_metadata_changes_allowed(self):
        after = self.config(True).replace(b'"gcc 14.2.0"', b'"gcc 14.2.0 (fixed archive)"')
        delta = bundle.qualify_config(self.config(), after, self.recipe)
        self.assertIn("CONFIG_CC_VERSION_TEXT", delta)

    def test_other_olddefconfig_changes_rejected(self):
        after = self.config(True).replace(b"CONFIG_EXAMPLE=y", b"CONFIG_EXAMPLE=n")
        with self.assertRaises(bundle.ContractError):
            bundle.qualify_config(self.config(), after, self.recipe)

    def test_force_signature_invariant_is_preserved(self):
        after = self.config(True).replace(b"CONFIG_MODULE_SIG_FORCE=y",
                                         b"CONFIG_MODULE_SIG_FORCE=n")
        with self.assertRaises(bundle.ContractError):
            bundle.qualify_config(self.config(), after, self.recipe)

    def test_changed_baseline_cannot_be_requested(self):
        before = self.config().replace(b"CONFIG_INTERCONNECT_QCOM_OSM_L3=m",
                                       b"CONFIG_INTERCONNECT_QCOM_OSM_L3=n")
        with self.assertRaises(bundle.ContractError):
            bundle.requested_config(before, self.recipe)

    def test_raw_input_identity_mismatch_rejected(self):
        with self.assertRaises(bundle.ContractError):
            bundle.check_bytes(b"changed", {"bytes": 3, "sha256": bundle.digest(b"old")},
                               "fixed input")

    def test_regular_file_no_follow(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "regular").write_bytes(b"data")
            (root / "link").symlink_to("regular")
            self.assertEqual(bundle.regular_bytes(root / "regular"), b"data")
            with self.assertRaises(OSError):
                bundle.regular_bytes(root / "link")

    def test_regular_file_bound(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "data"
            path.write_bytes(b"12345")
            with self.assertRaises(bundle.ContractError):
                bundle.regular_bytes(path, 4)

    def test_partial_source_extraction_is_only_requested_files(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            archive = root / "source.tar.xz"
            with tarfile.open(archive, "w:xz") as tar:
                for name in ("Makefile", "drivers/example.c", "unrelated.txt"):
                    data = name.encode()
                    entry = tarfile.TarInfo("linux-6.12.114/" + name)
                    entry.size = len(data)
                    entry.mode = 0o644
                    tar.addfile(entry, io.BytesIO(data))
            target = root / "extract"
            target.mkdir()
            source = bundle.extract_sources(archive, target, {"Makefile"}, False)
            self.assertTrue((source / "Makefile").is_file())
            self.assertFalse((source / "drivers/example.c").exists())
            self.assertFalse((source / "unrelated.txt").exists())

    @staticmethod
    def module_envelope(payload=b"sample ELF payload", signature=b"sample DER"):
        return (payload + signature + bytes((0, 0, 2, 0, 0, 0, 0, 0)) +
                struct.pack(">I", len(signature)) + bundle.SIG_MAGIC)

    def test_signature_envelope_split_is_not_crypto_verification(self):
        self.assertEqual(bundle.module_signature(self.module_envelope()),
                         (b"sample ELF payload", b"sample DER"))

    def test_unsigned_module_rejected(self):
        with self.assertRaises(bundle.ContractError):
            bundle.module_signature(b"sample ELF payload")

    def test_wrong_signature_container_rejected(self):
        data = self.module_envelope()
        offset = len(data) - len(bundle.SIG_MAGIC) - 12
        data = data[:offset + 2] + b"\x01" + data[offset + 3:]
        with self.assertRaises(bundle.ContractError):
            bundle.module_signature(data)

    def test_invalid_signature_length_rejected(self):
        data = self.module_envelope()
        offset = len(data) - len(bundle.SIG_MAGIC) - 4
        data = data[:offset] + struct.pack(">I", len(data)) + data[offset + 4:]
        with self.assertRaises(bundle.ContractError):
            bundle.module_signature(data)

    def test_arm64_module_header(self):
        data = bytearray(64)
        data[:6] = b"\x7fELF\x02\x01"
        struct.pack_into("<HH", data, 16, 1, 183)
        bundle.require_arm64_module(bytes(data))
        struct.pack_into("<H", data, 18, 62)
        with self.assertRaises(bundle.ContractError):
            bundle.require_arm64_module(bytes(data))

    @staticmethod
    def dependencies():
        return [{"filename": "one.ko", "name": "one",
                 "installed_path": "kernel/one.ko", "depends": ["two_mod"]},
                {"filename": "two-mod.ko", "name": "two_mod",
                 "installed_path": "kernel/two-mod.ko", "depends": []}]

    def test_dependency_closure_uses_both_modinfo_and_depmod(self):
        bundle.check_dependency_closure(self.dependencies(),
            "kernel/one.ko: kernel/two-mod.ko\nkernel/two-mod.ko:\n")

    def test_external_modinfo_dependency_rejected(self):
        records = self.dependencies()
        records[0]["depends"].append("outside")
        with self.assertRaises(bundle.ContractError):
            bundle.check_dependency_closure(records,
                "kernel/one.ko: kernel/two-mod.ko\nkernel/two-mod.ko:\n")

    def test_external_depmod_dependency_rejected(self):
        with self.assertRaises(bundle.ContractError):
            bundle.check_dependency_closure(self.dependencies(),
                "kernel/one.ko: kernel/outside.ko\nkernel/two-mod.ko:\n")

    def test_missing_depmod_selected_row_rejected(self):
        with self.assertRaises(bundle.ContractError):
            bundle.check_dependency_closure(self.dependencies(), "kernel/one.ko:\n")

    def test_historical_filenames_not_a_new_module_qualification(self):
        names = self.recipe["required_modules"]
        data = ("filename\tbytes\tsha256\tsig_marker\n" +
                "".join(name + "\t1\t" + "0" * 64 + "\ttrue\n" for name in names)).encode()
        self.assertEqual(set(bundle.historical_modules(data, names)), set(names))
        with self.assertRaises(bundle.ContractError):
            bundle.historical_modules(data.replace(b"aux-bridge.ko", b"other.ko"), names)

    def usb_module_fixture(self, root, module_profile, *, missing=None, outside=None):
        # Owned byte fixtures exercise selection/metadata control flow only.
        # The command stub is not OpenSSL verification or a kernel/module run.
        names = bundle.module_filenames(self.recipe, module_profile)
        installed = root / "installed"
        module_root = installed / "lib/modules" / self.recipe["config"]["new_release"]
        (module_root / "kernel").mkdir(parents=True)
        public, scratch = root / "public", root / "signatures"
        public.mkdir()
        certificate = root / "certificate.pem"
        certificate.write_bytes(b"owned certificate argument fixture\n")
        payload = bytearray(64)
        payload[:6] = b"\x7fELF\x02\x01"
        struct.pack_into("<HH", payload, 16, 1, 183)
        for name in names:
            if name != missing:
                (module_root / "kernel" / name).write_bytes(
                    self.module_envelope(bytes(payload) + name.encode(), b"authored DER"))
        # An installed extra is never selected to satisfy a missing member or
        # an undeclared dependency. Real Kbuild installs more than this cohort.
        (module_root / "kernel/outside-module.ko").write_bytes(b"not selected")
        dependencies = []
        for name in names:
            deps = "kernel/tcpm.ko" if name == "qcom_pmic_tcpm.ko" else ""
            if outside == "depmod" and name == "tcpm.ko":
                deps = "kernel/outside-module.ko"
            dependencies.append("kernel/" + name + ": " + deps + "\n")
        (module_root / "modules.dep").write_text("".join(dependencies) +
                                                 "kernel/outside-module.ko:\n")
        history = ("filename\tbytes\tsha256\tsig_marker\n" +
                   "".join(name + "\t1\t" + "0" * 64 + "\ttrue\n"
                           for name in self.recipe["required_modules"])).encode()
        release = self.recipe["config"]["new_release"]

        class FixtureCommands:
            def __init__(self):
                self.calls = []

            def run(self, argv):
                self.calls.append([str(item) for item in argv])
                if argv[:3] == ["openssl", "cms", "-verify"]:
                    return b""
                if argv[:2] == ["modinfo", "-F"]:
                    field, name = argv[2], Path(argv[3]).name
                    depends = "tcpm" if name == "qcom_pmic_tcpm.ko" else ""
                    if outside == "modinfo" and name == "tcpm.ko":
                        depends = "outside_module"
                    values = {"name": name[:-3].replace("-", "_"),
                              "vermagic": release + " SMP preempt mod_unload aarch64",
                              "depends": depends, "sig_id": "PKCS#7",
                              "sig_hashalgo": "sha512", "signer": "authored",
                              "sig_key": "authored"}
                    return (values[field] + "\n").encode()
                raise AssertionError("unexpected fixture command")

        return {"installed": installed, "module_root": module_root, "public": public,
                "scratch": scratch, "certificate": certificate,
                "history": history, "commands": FixtureCommands(), "names": names}

    def test_default_and_usb21_module_selection_is_explicit(self):
        before = copy.deepcopy(self.recipe)
        legacy = list(self.recipe["required_modules"])
        additional = ["aux-hpd-bridge.ko", "phy-qcom-qmp-combo.ko",
                      "phy-qcom-snps-femto-v2.ko", "qcom_pmic_tcpm.ko",
                      "qcom_usb_vbus-regulator.ko", "tcpm.ko"]
        self.assertEqual(bundle.module_filenames(self.recipe), legacy)
        self.assertEqual(bundle.module_filenames(self.recipe, "usb21-v1"), legacy + additional)
        self.assertEqual(len(legacy + additional), 21)
        self.assertEqual(self.recipe, before)
        self.assertNotIn("module_profile", self.recipe)
        for profile in ("", "usb21-v2", "default15", 0, False, True, []):
            with self.subTest(profile=profile), self.assertRaisesRegex(
                    bundle.ContractError, "unknown module profile"):
                bundle.module_filenames(self.recipe, profile)

    def test_recipe_cannot_change_or_profile_the_historical_15(self):
        changes = (
            {"required_modules": self.recipe["required_modules"][:-1]},
            {"required_modules": ["other.ko", *self.recipe["required_modules"][1:]]},
            {"required_modules": list(reversed(self.recipe["required_modules"]))},
            {"required_modules": self.recipe["required_modules"] + ["tcpm.ko"]},
            {"module_profile": "usb21-v1"},
            {"module_profile": "unknown"},
        )
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "recipe.json"
            for change in changes:
                with self.subTest(change=change):
                    bundle.write_json(path, {**self.recipe, **change})
                    with self.assertRaisesRegex(bundle.ContractError, "historical 15"):
                        bundle.load_recipe(path)

    def test_selected_15_or_21_files_all_reach_signature_and_metadata_checks(self):
        for profile, count in ((None, 15), ("usb21-v1", 21)):
            with self.subTest(profile=profile), tempfile.TemporaryDirectory() as directory:
                f = self.usb_module_fixture(Path(directory), profile)
                with patch.object(bundle, "input_bytes", return_value=f["history"]) as old:
                    records, closure = bundle.qualify_modules(
                        self.recipe, f["installed"], f["public"], f["scratch"],
                        f["commands"], f["certificate"], module_profile=profile)
                old.assert_called_once_with(self.recipe["baseline"]["module_tsv"], self.recipe)
                self.assertEqual([row["filename"] for row in records], f["names"])
                self.assertEqual(closure["selected_count"], count)
                self.assertTrue(closure["modinfo_and_depmod_closure"])
                self.assertEqual(set(bundle.inventory(f["public"])),
                                 {"modules/" + name for name in f["names"]})
                verification = [call for call in f["commands"].calls if call[:3] ==
                                ["openssl", "cms", "-verify"]]
                metadata = [call for call in f["commands"].calls if call[:2] == ["modinfo", "-F"]]
                self.assertEqual(len(verification), count)
                self.assertEqual(len(metadata), count * 7)
                for call in verification:
                    self.assertEqual(call[call.index("-certfile") + 1], str(f["certificate"]))
                    self.assertIn("-nointern", call)
                for row in records:
                    self.assertEqual(row["signature"]["hash"], "sha512")
                    self.assertEqual(row["identity"]["sha256"],
                                     row["installed_identity"]["sha256"])
                self.assertNotIn("outside-module.ko", [row["filename"] for row in records])

    def test_usb21_missing_member_and_22nd_dependency_fail(self):
        cases = (("missing", "tcpm.ko", None, "21 modules missing"),
                 ("modinfo", None, "modinfo", "modinfo dependency outside selected set"),
                 ("depmod", None, "depmod", "depmod dependency outside selected set"))
        for name, missing, outside, message in cases:
            with self.subTest(case=name), tempfile.TemporaryDirectory() as directory:
                f = self.usb_module_fixture(Path(directory), "usb21-v1",
                                            missing=missing, outside=outside)
                with patch.object(bundle, "input_bytes", return_value=f["history"]):
                    with self.assertRaisesRegex(bundle.ContractError, message):
                        bundle.qualify_modules(
                            self.recipe, f["installed"], f["public"], f["scratch"],
                            f["commands"], f["certificate"], module_profile="usb21-v1")
                if missing:
                    self.assertEqual(f["commands"].calls, [])

    def test_usb_additions_are_not_historical_and_old_bytes_still_fail(self):
        for added in ("aux-hpd-bridge.ko", "phy-qcom-qmp-combo.ko",
                      "phy-qcom-snps-femto-v2.ko", "qcom_pmic_tcpm.ko",
                      "qcom_usb_vbus-regulator.ko", "tcpm.ko", None):
            with self.subTest(added=added), tempfile.TemporaryDirectory() as directory:
                f = self.usb_module_fixture(Path(directory), "usb21-v1")
                if added is None:
                    data = (f["module_root"] / "kernel/aux-bridge.ko").read_bytes()
                    history = f["history"].replace(b"0" * 64, bundle.digest(data).encode(), 1)
                    message = "old module reused: aux-bridge.ko"
                else:
                    history = f["history"].replace(b"aux-bridge.ko", added.encode(), 1)
                    message = "historical module filename set"
                with patch.object(bundle, "input_bytes", return_value=history):
                    with self.assertRaisesRegex(bundle.ContractError, message):
                        bundle.qualify_modules(
                            self.recipe, f["installed"], f["public"], f["scratch"],
                            f["commands"], f["certificate"], module_profile="usb21-v1")
                self.assertEqual(f["commands"].calls, [])

    def test_build_receipt_profile_is_explicit_without_early_qualification(self):
        for profile in (None, "usb21-v1"):
            with self.subTest(profile=profile), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                output = root / "build"
                producer = {"tracked_status": "", "commit": "authored", "tree": "authored"}
                prior = {"target_inventory_sha256": "authored"}
                with patch.object(bundle, "source_identity", return_value=producer), \
                     patch.object(bundle, "qualified_preflight", return_value=(prior, {})), \
                     patch.object(bundle, "prepare", side_effect=bundle.ContractError(
                         "authored stop before compilation")), \
                     patch.object(bundle.Commands, "run", side_effect=AssertionError(
                         "this fixture must not launch a command")):
                    with self.assertRaisesRegex(bundle.ContractError, "authored stop"):
                        bundle.build(self.recipe, root / "kernel", root / "toolchain",
                                     root / "binutils", root / "preflight", output, 2,
                                     module_profile=profile)
                record = json.loads((output / "diagnostics/build-receipt.json").read_bytes())
                self.assertIs(record["qualified_bundle"], False)
                self.assertIs(record["physical_or_guest_qualification"], False)
                self.assertFalse((output / "public").exists())
                if profile is None:
                    self.assertNotIn("module_profile", record)
                else:
                    self.assertEqual(record["module_profile"], "usb21-v1")

    def test_usb_module_cli_is_default_off(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            paths = {name: root / name for name in ("kernel", "toolchain", "binutils", "preflight")}
            for path in paths.values():
                path.write_bytes(b"owned CLI input fixture\n")
            for enabled in (False, True):
                with self.subTest(enabled=enabled):
                    argv = ["build", "--kernel-archive", str(paths["kernel"]),
                            "--toolchain-archive", str(paths["toolchain"]),
                            "--binutils-archive", str(paths["binutils"]),
                            "--source-check-receipt", str(paths["preflight"]),
                            "--output", str(root / ("usb-build" if enabled else "default-build"))]
                    if enabled:
                        argv.append("--usb-modules")
                    with patch.object(bundle, "build") as build:
                        self.assertEqual(bundle.main(argv), 0)
                    self.assertEqual(build.call_count, 1)
                    self.assertEqual(build.call_args.kwargs,
                                     {"module_profile": "usb21-v1" if enabled else None})

    def test_unrecorded_build_flags_not_in_child_environment(self):
        with patch.dict(os.environ, {"KCFLAGS": "-DEXAMPLE", "MAKEFLAGS": "-k",
                                     "KBUILD_MODPOST_WARN": "1",
                                     "LD_LIBRARY_PATH": "/unrecorded"}):
            env = bundle.clean_environment(self.recipe)
        for name in ("KCFLAGS", "MAKEFLAGS", "KBUILD_MODPOST_WARN", "LD_LIBRARY_PATH"):
            self.assertNotIn(name, env)

    def test_source_only_preflight_requires_retained_exact_targets(self):
        with tempfile.TemporaryDirectory() as directory:
            path, producer, value = self.preflight(Path(directory))
            actual, _ = bundle.qualified_preflight(path, producer)
            self.assertEqual(actual, value)

    def test_different_producer_preflight_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            path, producer, _ = self.preflight(Path(directory))
            producer = {**producer, "commit": "other-candidate"}
            with self.assertRaises(bundle.ContractError):
                bundle.qualified_preflight(path, producer)

    def test_incomplete_source_operation_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            path, producer, value = self.preflight(Path(directory))
            value["operations"][-1]["completed"] = False
            bundle.write_json(path, value)
            with self.assertRaises(bundle.ContractError):
                bundle.qualified_preflight(path, producer)

    def test_failed_or_full_preflight_is_not_partial_success(self):
        for change in ({"qualified_source": False}, {"mode": "full"}):
            with self.subTest(change=change), tempfile.TemporaryDirectory() as directory:
                path, producer, value = self.preflight(Path(directory))
                value.update(change)
                bundle.write_json(path, value)
                with self.assertRaises(bundle.ContractError):
                    bundle.qualified_preflight(path, producer)

    def test_changed_source_target_rejected_at_build_admission(self):
        with tempfile.TemporaryDirectory() as directory:
            path, producer, _ = self.preflight(Path(directory))
            (path.parent / "linux-6.12.114/Makefile").write_bytes(b"changed\n")
            with self.assertRaises(bundle.ContractError):
                bundle.qualified_preflight(path, producer)

    def test_missing_source_target_rejected_at_build_admission(self):
        with tempfile.TemporaryDirectory() as directory:
            path, producer, _ = self.preflight(Path(directory))
            (path.parent / "linux-6.12.114/Makefile").unlink()
            with self.assertRaises(bundle.ContractError):
                bundle.qualified_preflight(path, producer)


    def qce_hash_config_fixture(self, user_api=None, sw_value="512"):
        # Authored expected configuration states: this does not run Kconfig,
        # compile a kernel/module or qualify the fixed production inputs.
        before = bundle.parse_config(self.config())
        profile = self.recipe["qce_hash_profile"]
        before.update(profile["unchanged"])
        for name, change in profile["requested_changes"].items():
            before[name] = change["from"]
        for name, change in profile["hidden_removals"].items():
            before[name] = change["from"]
        before["CONFIG_CRYPTO_DEV_QCE_SW_MAX_LEN"] = sw_value
        if user_api is not None:
            before["CONFIG_CRYPTO_USER_API"] = user_api
        baseline = self.qce_canonical_config(before)
        request_recipe = bundle.qce_hash_recipe(self.recipe)
        validation = bundle.qce_hash_validation_recipe(request_recipe, baseline)
        after = dict(before)
        for name, change in validation["config"]["required_changes"].items():
            if change["to"] is None:
                after.pop(name, None)
            else:
                after[name] = change["to"]
        return baseline, self.qce_canonical_config(after), request_recipe, validation

    @staticmethod
    def qce_canonical_config(values):
        return "".join(("# " + name + " is not set" if value == "n"
                        else name + "=" + value) + "\n"
                       for name, value in sorted(values.items())).encode()

    def test_requested_config_disabled_source_is_exact_and_unique(self):
        recipe = copy.deepcopy(self.recipe)
        name = "CONFIG_AUTHORED_OPT_IN"
        recipe["config"]["required_changes"][name] = {"from": "n", "to": "y"}
        old = self.config() + b"# CONFIG_AUTHORED_OPT_IN is not set\n"
        requested = bundle.requested_config(old, recipe)
        self.assertEqual(requested, self.config(True) + b"CONFIG_AUTHORED_OPT_IN=y\n")
        invalid = (
            self.config(), old + b"# CONFIG_AUTHORED_OPT_IN is not set\n",
            old + b"CONFIG_AUTHORED_OPT_IN=y\n",
            self.config() + b"CONFIG_AUTHORED_OPT_IN=n\n",
            self.config() + b"CONFIG_AUTHORED_OPT_IN=m\n",
            old[:-1],
        )
        for data in invalid:
            with self.subTest(data=data[-65:]), self.assertRaises(bundle.ContractError):
                bundle.requested_config(data, recipe)
        self.assertEqual(bundle.requested_config(self.config(), self.recipe), self.config(True))

    def test_qce_hash_profile_preserves_old_recipe_and_selected_inventories(self):
        before = copy.deepcopy(self.recipe)
        request = bundle.qce_hash_recipe(self.recipe)
        old15 = bundle.module_filenames(self.recipe)
        usb21 = bundle.module_filenames(self.recipe, "usb21-v1")
        selected = bundle.module_filenames(self.recipe, bundle.QCE_HASH_MODULE_PROFILE)
        self.assertEqual(selected, usb21 + ["qcrypto.ko"])
        self.assertEqual(len(selected), 22)
        self.assertEqual(old15, self.recipe["required_modules"])
        self.assertEqual(len(usb21), 21)
        self.assertEqual(request["operations"], before["operations"])
        self.assertEqual(request["config"]["guarded_changes"], before["config"]["guarded_changes"])
        self.assertEqual(request["config"]["invariants"], before["config"]["invariants"])
        self.assertEqual(len(request["config"]["dependency_sources"]), 25)
        self.assertEqual(len(self.recipe["config"]["dependency_sources"]), 12)
        for key, value in before["config"]["required_changes"].items():
            self.assertEqual(request["config"]["required_changes"][key], value)
        self.assertEqual(self.recipe, before)
        changed = copy.deepcopy(self.recipe)
        changed["qce_hash_profile"]["additional_modules"].append("unlisted.ko")
        with self.assertRaises(bundle.ContractError):
            bundle.module_filenames(changed, bundle.QCE_HASH_MODULE_PROFILE)

    def test_qce_hash_exact_requested_and_derived_configurations(self):
        for user_api in (None, "n", "m", "y"):
            with self.subTest(user_api=user_api):
                baseline, configured, requested, validation = self.qce_hash_config_fixture(
                    user_api, "777")
                requested_bytes = bundle.requested_config(baseline, requested)
                wanted = bundle.parse_config(requested_bytes)
                self.assertEqual(wanted["CONFIG_CRYPTO_DEV_QCE_ENABLE_ALL"], "n")
                self.assertEqual(wanted["CONFIG_CRYPTO_DEV_QCE_ENABLE_SHA"], "y")
                self.assertEqual(wanted["CONFIG_CRYPTO_USER_API_HASH"], "y")
                # Requested bytes have not pretended to execute olddefconfig.
                self.assertEqual(wanted["CONFIG_CRYPTO_DEV_QCE_SW_MAX_LEN"], "777")
                delta = bundle.qualify_config(baseline, configured, validation)
                self.assertEqual(delta, validation["config"]["required_changes"])
                self.assertEqual(delta["CONFIG_CRYPTO_DEV_QCE_SW_MAX_LEN"],
                                 {"from": "777", "to": None})
                for name in ("CONFIG_CRYPTO_DEV_QCE_SKCIPHER", "CONFIG_CRYPTO_DEV_QCE_AEAD"):
                    self.assertEqual(delta[name], {"from": "y", "to": None})
                    self.assertNotIn(name, bundle.parse_config(configured))
                if user_api == "y":
                    self.assertNotIn("CONFIG_CRYPTO_USER_API", delta)
                else:
                    self.assertEqual(delta["CONFIG_CRYPTO_USER_API"],
                                     {"from": user_api, "to": "y"})
                with self.assertRaises(bundle.ContractError):
                    bundle.qualify_config(baseline, configured, self.recipe)


    def test_qce_hash_af_alg_visibility_uses_only_fixed_defaults(self):
        obsolete = "CONFIG_CRYPTO_USER_API_ENABLE_OBSOLETE"
        children = ("CONFIG_CRYPTO_ANUBIS", "CONFIG_CRYPTO_KHAZAD",
                    "CONFIG_CRYPTO_SEED", "CONFIG_CRYPTO_TEA", "CONFIG_CRYPTO_ARC4")
        baseline, configured, requested, validation = self.qce_hash_config_fixture()
        delta = bundle.qualify_config(baseline, configured, validation)
        self.assertEqual(delta[obsolete], {"from": None, "to": "y"})
        for name in children:
            self.assertEqual(delta[name], {"from": None, "to": "n"})
        for old in ("n", "y"):
            before = bundle.parse_config(baseline)
            after = bundle.parse_config(configured)
            before[obsolete] = after[obsolete] = old
            for name in children:
                if old == "n":
                    before.pop(name, None)
                    after.pop(name, None)
                else:
                    before[name] = after[name] = "n"
            raw_before = self.qce_canonical_config(before)
            actual_recipe = bundle.qce_hash_validation_recipe(requested, raw_before)
            actual = bundle.qualify_config(raw_before, self.qce_canonical_config(after),
                                           actual_recipe)
            for name in (obsolete, *children):
                self.assertNotIn(name, actual)
        # The baseline remains unknown until read; invalid types/default drift
        # and extra enabled implementations are not admitted by this branch.
        before = bundle.parse_config(baseline)
        before[obsolete] = "m"
        with self.assertRaises(bundle.ContractError):
            bundle.qce_hash_validation_recipe(requested, self.qce_canonical_config(before))
        for name, value in ((obsolete, "n"), *[(name, "m") for name in children]):
            after = bundle.parse_config(configured)
            after[name] = value
            with self.subTest(name=name), self.assertRaises(bundle.ContractError):
                bundle.qualify_config(baseline, self.qce_canonical_config(after), validation)

    def test_qce_hash_baseline_unknown_values_are_not_defaulted(self):
        baseline, _, requested, _ = self.qce_hash_config_fixture()
        original = bundle.parse_config(baseline)
        mutations = (
            ("CONFIG_CRYPTO_DEV_QCE_SW_MAX_LEN", None),
            ("CONFIG_CRYPTO_DEV_QCE_SW_MAX_LEN", "unknown"),
            ("CONFIG_CRYPTO_DEV_QCE_SW_MAX_LEN", "2147483648"),
            ("CONFIG_CRYPTO_USER_API", "unexpected"),
            ("CONFIG_CRYPTO_DEV_QCE", "y"),
            ("CONFIG_CRYPTO_MANAGER_DISABLE_TESTS", "n"),
            ("CONFIG_QCOM_BAM_DMA", "m"),
        )
        for name, value in mutations:
            changed = dict(original)
            if value is None:
                changed.pop(name, None)
            else:
                changed[name] = value
            with self.subTest(name=name, value=value), self.assertRaises(bundle.ContractError):
                bundle.qce_hash_validation_recipe(requested, self.qce_canonical_config(changed))

    def test_qce_hash_effective_drift_or_explicit_hidden_n_is_rejected(self):
        baseline, configured, _, validation = self.qce_hash_config_fixture("m")
        original = bundle.parse_config(configured)
        mutations = (
            ("CONFIG_CRYPTO_USER_API", "m"),
            ("CONFIG_CRYPTO_USER_API_HASH", "m"),
            ("CONFIG_CRYPTO_DEV_QCE_ENABLE_ALL", "y"),
            ("CONFIG_CRYPTO_DEV_QCE_ENABLE_SHA", "n"),
            ("CONFIG_CRYPTO_DEV_QCE_SKCIPHER", "n"),
            ("CONFIG_CRYPTO_DEV_QCE_AEAD", "n"),
            ("CONFIG_CRYPTO_DEV_QCE_SW_MAX_LEN", "512"),
            ("CONFIG_CRYPTO_MANAGER_DISABLE_TESTS", "n"),
            ("CONFIG_QCOM_BAM_DMA", "m"),
            ("CONFIG_EXAMPLE", "n"),
        )
        for name, value in mutations:
            changed = dict(original)
            changed[name] = value
            with self.subTest(name=name, value=value), self.assertRaises(bundle.ContractError):
                bundle.qualify_config(baseline, self.qce_canonical_config(changed), validation)


    def test_qce_hash_builtin_inventory_is_exact_and_not_a_native_pass(self):
        _, configured, _, _ = self.qce_hash_config_fixture()
        paths = self.recipe["qce_hash_profile"]["builtin_objects"]
        for prefix in ("", "kernel/"):
            builtin = "".join(prefix + name + "\n" for name in paths).encode()
            with self.subTest(prefix=prefix):
                result = bundle.qualify_qce_hash_builtin(configured, builtin, self.recipe)
                self.assertEqual(result["requested_modules"][-1], "qcrypto.ko")
                self.assertEqual(result["requested_module_count"], 22)
                self.assertEqual(result["builtin_entries"],
                                 {name: prefix + name for name in paths})
                self.assertEqual(result["modules_builtin"],
                                 {"bytes": len(builtin), "sha256": bundle.digest(builtin)})
                self.assertEqual(result["source_driver_names"],
                                 ["sha256-qce", "hmac-sha256-qce"])
                for name in ("runtime_self_tests_enabled", "self_tests_executed",
                             "native_probe_qualified", "native_requests_executed",
                             "physical_or_guest_qualification"):
                    self.assertIs(result[name], False)
                self.assertNotIn("qcrypto_module", result)
        good = "".join(name + "\n" for name in paths).encode()
        invalid = [good.replace((name + "\n").encode(), b"") for name in paths]
        invalid += [good + b"crypto/algif_hash.ko\n",
                    good + b"kernel/crypto/algif_hash.ko\n",
                    good + b"drivers/crypto/qce/qcrypto.ko\n"]
        for builtin in invalid:
            with self.subTest(builtin=builtin), self.assertRaises(bundle.ContractError):
                bundle.qualify_qce_hash_builtin(configured, builtin, self.recipe)
        values = bundle.parse_config(configured)
        for name in ("CONFIG_CRYPTO_USER_API_HASH", "CONFIG_CRYPTO_USER_API",
                     "CONFIG_QCOM_BAM_DMA", "CONFIG_CRYPTO_DEV_QCE"):
            changed = dict(values)
            changed[name] = "n"
            with self.subTest(name=name), self.assertRaises(bundle.ContractError):
                bundle.qualify_qce_hash_builtin(
                    self.qce_canonical_config(changed), good, self.recipe)

    def test_qce_hash_source_contract_reads_each_actual_assembled_file(self):
        # Authored source bytes exercise the real identity/inventory scanner.
        # They are not Kconfig output or the fixed upstream source contents.
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            recipe = self.config_source_fixture(root)
            for name, rule in recipe["qce_hash_profile"]["dependency_sources"].items():
                data = ("owned source contract fixture for " + name + "\n").encode()
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(data)
                rule.update({"bytes": len(data), "sha256": bundle.digest(data)})
            request = bundle.qce_hash_recipe(recipe)
            inventory = bundle.inventory(root)
            result = bundle.qualify_config_sources(root, inventory, request)
            self.assertEqual(set(result["fixed_sources"]),
                             set(request["config"]["dependency_sources"]))
            self.assertEqual(len(result["fixed_sources"]), 14)
            (root / "crypto/algif_hash.c").write_bytes(b"changed after the source contract\n")
            with self.assertRaisesRegex(bundle.ContractError, "fixed config dependency"):
                bundle.qualify_config_sources(root, inventory, request)


    def test_qce_hash_selected_22_reach_existing_signature_and_metadata_gates(self):
        # The inherited command stub proves control flow, not OpenSSL validity.
        with tempfile.TemporaryDirectory() as directory:
            f = self.usb_module_fixture(Path(directory), bundle.QCE_HASH_MODULE_PROFILE)
            with patch.object(bundle, "input_bytes", return_value=f["history"]) as old:
                records, closure = bundle.qualify_modules(
                    self.recipe, f["installed"], f["public"], f["scratch"],
                    f["commands"], f["certificate"], module_profile=bundle.QCE_HASH_MODULE_PROFILE)
            old.assert_called_once_with(self.recipe["baseline"]["module_tsv"], self.recipe)
            self.assertEqual([row["filename"] for row in records], f["names"])
            self.assertEqual(len(records), 22)
            self.assertEqual(closure["selected_count"], 22)
            self.assertIs(closure["modinfo_and_depmod_closure"], True)
            self.assertEqual(set(bundle.inventory(f["public"])),
                             {"modules/" + name for name in f["names"]})
            calls = f["commands"].calls
            self.assertEqual(sum(call[:3] == ["openssl", "cms", "-verify"] for call in calls), 22)
            self.assertEqual(sum(call[:2] == ["modinfo", "-F"] for call in calls), 22 * 7)
            for call in calls:
                if call[:3] == ["openssl", "cms", "-verify"]:
                    self.assertEqual(call[call.index("-certfile") + 1], str(f["certificate"]))
                    self.assertIn("-nointern", call)
            qcrypto = [row for row in records if row["filename"] == "qcrypto.ko"]
            self.assertEqual(len(qcrypto), 1)
            self.assertEqual(qcrypto[0]["name"], "qcrypto")
            self.assertNotIn("qcrypto.ko", bundle.historical_modules(
                f["history"], self.recipe["required_modules"]))
            self.assertEqual(qcrypto[0]["identity"]["sha256"],
                             qcrypto[0]["installed_identity"]["sha256"])

    def test_qce_hash_missing_qcrypto_or_external_dependency_rejects(self):
        for case in ("missing", "modinfo", "depmod"):
            with self.subTest(case=case), tempfile.TemporaryDirectory() as directory:
                f = self.usb_module_fixture(Path(directory), bundle.QCE_HASH_MODULE_PROFILE,
                                            missing="qcrypto.ko" if case == "missing" else None)
                original = f["commands"].run
                if case == "modinfo":
                    def run(argv):
                        if argv[:3] == ["modinfo", "-F", "depends"] and Path(argv[3]).name == "qcrypto.ko":
                            return b"outside_module\n"
                        return original(argv)
                    f["commands"].run = run
                elif case == "depmod":
                    path = f["module_root"] / "modules.dep"
                    data = path.read_text()
                    self.assertEqual(data.count("kernel/qcrypto.ko: \n"), 1)
                    path.write_text(data.replace("kernel/qcrypto.ko: \n",
                                                 "kernel/qcrypto.ko: kernel/outside-module.ko\n"))
                message = ("22 modules missing" if case == "missing" else
                           "modinfo dependency outside selected set" if case == "modinfo" else
                           "depmod dependency outside selected set")
                with patch.object(bundle, "input_bytes", return_value=f["history"]):
                    with self.assertRaisesRegex(bundle.ContractError, message):
                        bundle.qualify_modules(
                            self.recipe, f["installed"], f["public"], f["scratch"],
                            f["commands"], f["certificate"],
                            module_profile=bundle.QCE_HASH_MODULE_PROFILE)
                if case == "missing":
                    self.assertEqual(f["commands"].calls, [])


    def test_qce_hash_aborted_build_never_publishes_qualified_inputs(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            output = root / "build"
            producer = {"tracked_status": "", "commit": "authored", "tree": "authored"}
            prior = {"target_inventory_sha256": "authored"}
            with patch.object(bundle, "source_identity", return_value=producer), \
                 patch.object(bundle, "qualified_preflight", return_value=(prior, {})), \
                 patch.object(bundle, "prepare", side_effect=bundle.ContractError(
                     "authored stop before compilation")), \
                 patch.object(bundle.Commands, "run", side_effect=AssertionError(
                     "this fixture must not launch a command")):
                with self.assertRaisesRegex(bundle.ContractError, "authored stop"):
                    bundle.build(self.recipe, root / "kernel", root / "toolchain",
                                 root / "binutils", root / "preflight", output, 2,
                                 module_profile=bundle.QCE_HASH_MODULE_PROFILE)
            record = json.loads((output / "diagnostics/build-receipt.json").read_bytes())
            self.assertIs(record["qualified_bundle"], False)
            self.assertIs(record["physical_or_guest_qualification"], False)
            self.assertEqual(record["module_profile"], bundle.QCE_HASH_MODULE_PROFILE)
            self.assertNotIn("qce_hash_inputs", record)
            self.assertFalse((output / "public").exists())

    def test_qce_hash_cli_is_explicit_and_excludes_the_other_profile_flag(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            paths = {name: root / name for name in ("kernel", "toolchain", "binutils", "preflight")}
            for path in paths.values():
                path.write_bytes(b"owned CLI input fixture\n")
            argv = ["build", "--kernel-archive", str(paths["kernel"]),
                    "--toolchain-archive", str(paths["toolchain"]),
                    "--binutils-archive", str(paths["binutils"]),
                    "--source-check-receipt", str(paths["preflight"]),
                    "--output", str(root / "qce-build"), "--qce-hash-modules"]
            with patch.object(bundle, "build") as build:
                self.assertEqual(bundle.main(argv), 0)
            self.assertEqual(build.call_count, 1)
            self.assertEqual(build.call_args.kwargs,
                             {"module_profile": bundle.QCE_HASH_MODULE_PROFILE})
            with patch.object(bundle, "build") as build, \
                 patch("sys.stderr", new=io.StringIO()), self.assertRaises(SystemExit) as stop:
                bundle.main(argv + ["--usb-modules"])
            self.assertEqual(stop.exception.code, 2)
            build.assert_not_called()



class BwmonModuleProfileTests(unittest.TestCase):
    def setUp(self):
        # Reuse ordinary fixtures without inheriting/rerunning the old methods.
        self.fixtures = BundleContractTests("test_default_and_usb21_module_selection_is_explicit")
        self.fixtures.setUp()
        self.recipe = self.fixtures.recipe

    def configs(self):
        before, after, _, _ = self.fixtures.qce_hash_config_fixture()
        before = bundle.parse_config(before)
        after = bundle.parse_config(after)
        before["CONFIG_QCOM_ICC_BWMON"] = after["CONFIG_QCOM_ICC_BWMON"] = "m"
        return (self.fixtures.qce_canonical_config(before),
                self.fixtures.qce_canonical_config(after))

    def test_four_explicit_profiles_preserve_old_order_and_add_only_bwmon(self):
        original = copy.deepcopy(self.recipe)
        legacy = bundle.module_filenames(self.recipe)
        usb = bundle.module_filenames(self.recipe, bundle.USB_MODULE_PROFILE)
        qce = bundle.module_filenames(self.recipe, bundle.QCE_HASH_MODULE_PROFILE)
        new = bundle.module_filenames(self.recipe, bundle.BWMON_MODULE_PROFILE)
        self.assertEqual((len(legacy), len(usb), len(qce), len(new)), (15, 21, 22, 23))
        self.assertEqual(usb[:15], legacy)
        self.assertEqual(qce, usb + ["qcrypto.ko"])
        self.assertEqual(new, qce + ["icc-bwmon.ko"])
        self.assertEqual(self.recipe, original)
        self.assertNotIn("module_profile", self.recipe)
        for profile in ("usb-qce-hash-bwmon24-v1", "bwmon23", True, 23):
            with self.subTest(profile=profile), self.assertRaises(bundle.ContractError):
                bundle.module_filenames(self.recipe, profile)

    def test_bwmon_recipe_adds_sources_and_invariant_without_config_requests(self):
        before = copy.deepcopy(self.recipe)
        old = bundle.qce_hash_recipe(self.recipe)
        new = bundle.bwmon_recipe(self.recipe)
        self.assertEqual(new["operations"], old["operations"])
        self.assertEqual(len(new["operations"]), 43)
        self.assertEqual(new["required_modules"], old["required_modules"])
        self.assertEqual(new["config"]["required_changes"], old["config"]["required_changes"])
        self.assertEqual(new["config"]["invariants"],
                         {**old["config"]["invariants"], "CONFIG_QCOM_ICC_BWMON": "m"})
        self.assertEqual(set(new["config"]["dependency_sources"]) -
                         set(old["config"]["dependency_sources"]), {
                             "drivers/soc/qcom/Kconfig", "drivers/soc/qcom/Makefile",
                             "drivers/soc/qcom/icc-bwmon.c"})
        baseline, configured = self.configs()
        self.assertEqual(bundle.requested_config(baseline, new),
                         bundle.requested_config(baseline, old))
        validated = bundle.qce_hash_validation_recipe(new, baseline)
        delta = bundle.qualify_config(baseline, configured, validated)
        self.assertNotIn("CONFIG_QCOM_ICC_BWMON", delta)
        self.assertEqual(self.recipe, before)
        for key, value in (("additional_modules", ["icc-bwmon.ko", "another.ko"]),
                           ("configuration_invariants", {"CONFIG_QCOM_ICC_BWMON": "y"}),
                           ("module_builtin_path", "drivers/soc/qcom/other.ko"),
                           ("driver_name", "invented-bwmon")):
            changed = copy.deepcopy(self.recipe)
            changed["bwmon_profile"][key] = value
            with self.subTest(key=key), self.assertRaises(bundle.ContractError):
                bundle.bwmon_recipe(changed)

    def test_bwmon_inputs_require_explicit_m_and_no_builtin_entry(self):
        before, after = self.configs()
        builtin = b"kernel/drivers/interconnect/qcom/icc-osm-l3.ko\n"
        result = bundle.qualify_bwmon_inputs(before, after, builtin, self.recipe)
        self.assertEqual(result["module_profile"], bundle.BWMON_MODULE_PROFILE)
        self.assertEqual(result["requested_module_count"], 23)
        self.assertEqual(result["requested_modules"][-1], "icc-bwmon.ko")
        self.assertEqual(result["configuration"]["CONFIG_QCOM_ICC_BWMON"], {
            "baseline": {"present": True, "value": "m"},
            "effective": {"present": True, "value": "m"}, "requested_change": False})
        self.assertEqual(result["baseline_config"],
                         {"bytes": len(before), "sha256": bundle.digest(before)})
        self.assertEqual(result["effective_config"],
                         {"bytes": len(after), "sha256": bundle.digest(after)})
        self.assertEqual(result["modules_builtin"],
                         {"bytes": len(builtin), "sha256": bundle.digest(builtin)})
        self.assertNotIn("bwmon_module", result)
        for name in ("module_builtin_present", "native_binding_qualified",
                     "native_mmio_observed", "native_traffic_accounted",
                     "native_irq_observed", "native_icc_request_observed",
                     "physical_or_guest_qualification"):
            self.assertIs(result[name], False)
        for raw in (b"", b"# CONFIG_QCOM_ICC_BWMON is not set\n",
                    b"CONFIG_QCOM_ICC_BWMON=y\n", b"CONFIG_QCOM_ICC_BWMON=m\n" * 2):
            with self.subTest(raw=raw), self.assertRaises(bundle.ContractError):
                bundle.qualify_bwmon_inputs(raw, after, builtin, self.recipe)
            with self.subTest(effective=raw), self.assertRaises(bundle.ContractError):
                bundle.qualify_bwmon_inputs(before, raw, builtin, self.recipe)
        for entry in (b"drivers/soc/qcom/icc-bwmon.ko\n",
                      b"kernel/drivers/soc/qcom/icc-bwmon.ko\n"):
            with self.subTest(entry=entry), self.assertRaises(bundle.ContractError):
                bundle.qualify_bwmon_inputs(before, after, builtin + entry, self.recipe)

    def test_qce_receipt_matches_its_explicit_outer_cohort_and_old22_is_unchanged(self):
        _, configured = self.configs()
        builtin = "".join(path + "\n" for path in
                          self.recipe["qce_hash_profile"]["builtin_objects"]).encode()
        old = bundle.qualify_qce_hash_builtin(configured, builtin, self.recipe)
        explicit = bundle.qualify_qce_hash_builtin(
            configured, builtin, self.recipe, module_profile=bundle.QCE_HASH_MODULE_PROFILE)
        self.assertEqual(bundle.json_bytes(old), bundle.json_bytes(explicit))
        self.assertEqual(old["module_profile"], "usb-qce-hash22-v1")
        self.assertEqual(old["requested_module_count"], 22)
        new = bundle.qualify_qce_hash_builtin(
            configured, builtin, self.recipe, module_profile=bundle.BWMON_MODULE_PROFILE)
        self.assertEqual(new["module_profile"], "usb-qce-hash-bwmon23-v1")
        self.assertEqual(new["requested_module_count"], 23)
        self.assertEqual(new["requested_modules"], old["requested_modules"] + ["icc-bwmon.ko"])
        old_rest = {key: value for key, value in old.items()
                    if key not in ("module_profile", "requested_module_count", "requested_modules")}
        new_rest = {key: value for key, value in new.items()
                    if key not in ("module_profile", "requested_module_count", "requested_modules")}
        self.assertEqual(bundle.json_bytes(old_rest), bundle.json_bytes(new_rest))
        for value in (None, "usb21-v1", "unknown", True):
            with self.subTest(profile=value), self.assertRaises(bundle.ContractError):
                bundle.qualify_qce_hash_builtin(configured, builtin, self.recipe, module_profile=value)

    def test_bwmon_source_contract_reads_the_three_actual_fixture_files(self):
        # Authored bytes exercise the scanner, not upstream or Kconfig output.
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            recipe = self.fixtures.config_source_fixture(root)
            for profile in ("qce_hash_profile", "bwmon_profile"):
                for name, rule in recipe[profile]["dependency_sources"].items():
                    raw = ("owned production source fixture " + name + "\n").encode()
                    path = root / name
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_bytes(raw)
                    rule.update(bytes=len(raw), sha256=bundle.digest(raw))
            configured = bundle.bwmon_recipe(recipe)
            inventory = bundle.inventory(root)
            actual = bundle.qualify_config_sources(root, inventory, configured)
            self.assertEqual(set(actual["fixed_sources"]),
                             set(configured["config"]["dependency_sources"]))
            self.assertEqual(len(actual["fixed_sources"]), 17)  # one old fixture + 13 QCE + three BWMON
            for name in recipe["bwmon_profile"]["dependency_sources"]:
                path = root / name
                original = path.read_bytes()
                path.write_bytes(original + b"changed\n")
                with self.subTest(path=name), self.assertRaisesRegex(
                        bundle.ContractError, "fixed config dependency"):
                    bundle.qualify_config_sources(root, inventory, configured)
                path.write_bytes(original)

    def test_selected23_all_use_existing_cms_vermagic_and_closure_gates(self):
        with tempfile.TemporaryDirectory() as directory:
            f = self.fixtures.usb_module_fixture(Path(directory), bundle.BWMON_MODULE_PROFILE)
            with patch.object(bundle, "input_bytes", return_value=f["history"]) as history:
                records, closure = bundle.qualify_modules(
                    self.recipe, f["installed"], f["public"], f["scratch"],
                    f["commands"], f["certificate"], module_profile=bundle.BWMON_MODULE_PROFILE)
            history.assert_called_once_with(self.recipe["baseline"]["module_tsv"], self.recipe)
            self.assertEqual([row["filename"] for row in records], f["names"])
            self.assertEqual(closure["selected_count"], 23)
            self.assertIs(closure["modinfo_and_depmod_closure"], True)
            self.assertEqual(set(bundle.inventory(f["public"])),
                             {"modules/" + name for name in f["names"]})
            cms = [call for call in f["commands"].calls if call[:3] == ["openssl", "cms", "-verify"]]
            info = [call for call in f["commands"].calls if call[:2] == ["modinfo", "-F"]]
            self.assertEqual((len(cms), len(info)), (23, 23 * 7))
            for call in cms:
                self.assertEqual(call[call.index("-certfile") + 1], str(f["certificate"]))
                self.assertIn("-nointern", call)
            row = records[-1]
            self.assertEqual((row["filename"], row["name"]), ("icc-bwmon.ko", "icc_bwmon"))
            self.assertEqual(row["identity"]["sha256"], row["installed_identity"]["sha256"])
            self.assertEqual(row["signature"]["hash"], "sha512")
            self.assertNotIn("icc-bwmon.ko",
                             bundle.historical_modules(f["history"], self.recipe["required_modules"]))

    def test_missing_bwmon_or_24th_dependency_or_false_history_is_rejected(self):
        for case in ("missing", "modinfo", "depmod", "history"):
            with self.subTest(case=case), tempfile.TemporaryDirectory() as directory:
                f = self.fixtures.usb_module_fixture(
                    Path(directory), bundle.BWMON_MODULE_PROFILE,
                    missing="icc-bwmon.ko" if case == "missing" else None)
                history = f["history"]
                original = f["commands"].run
                if case == "modinfo":
                    def run(argv):
                        if argv[:3] == ["modinfo", "-F", "depends"] and Path(argv[3]).name == "icc-bwmon.ko":
                            return b"outside_module\n"
                        return original(argv)
                    f["commands"].run = run
                elif case == "depmod":
                    path = f["module_root"] / "modules.dep"
                    raw = path.read_text()
                    self.assertEqual(raw.count("kernel/icc-bwmon.ko: \n"), 1)
                    path.write_text(raw.replace("kernel/icc-bwmon.ko: \n",
                                                "kernel/icc-bwmon.ko: kernel/outside-module.ko\n"))
                elif case == "history":
                    history = history.replace(b"aux-bridge.ko", b"icc-bwmon.ko", 1)
                message = {"missing": "23 modules missing",
                           "modinfo": "modinfo dependency outside selected set",
                           "depmod": "depmod dependency outside selected set",
                           "history": "historical module filename set"}[case]
                with patch.object(bundle, "input_bytes", return_value=history):
                    with self.assertRaisesRegex(bundle.ContractError, message):
                        bundle.qualify_modules(
                            self.recipe, f["installed"], f["public"], f["scratch"],
                            f["commands"], f["certificate"], module_profile=bundle.BWMON_MODULE_PROFILE)
                if case in ("missing", "history"):
                    self.assertEqual(f["commands"].calls, [])

    def test_aborted23_build_never_publishes_native_or_bundle_success(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            output = root / "build"
            producer = {"tracked_status": "", "commit": "authored", "tree": "authored"}
            prior = {"target_inventory_sha256": "authored"}
            with patch.object(bundle, "source_identity", return_value=producer), \
                 patch.object(bundle, "qualified_preflight", return_value=(prior, {})), \
                 patch.object(bundle, "prepare", side_effect=bundle.ContractError("authored pre-build stop")), \
                 patch.object(bundle.Commands, "run", side_effect=AssertionError("no command may run")):
                with self.assertRaisesRegex(bundle.ContractError, "authored pre-build stop"):
                    bundle.build(self.recipe, root / "kernel", root / "toolchain",
                                 root / "binutils", root / "preflight", output, 2,
                                 module_profile=bundle.BWMON_MODULE_PROFILE)
            record = json.loads((output / "diagnostics/build-receipt.json").read_bytes())
            self.assertEqual(record["module_profile"], bundle.BWMON_MODULE_PROFILE)
            self.assertIs(record["qualified_bundle"], False)
            self.assertIs(record["physical_or_guest_qualification"], False)
            self.assertNotIn("bwmon_inputs", record)
            self.assertNotIn("qce_hash_inputs", record)
            self.assertFalse((output / "public").exists())

    def test_bwmon_cli_is_explicit_and_all_three_flags_are_mutually_exclusive(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            paths = {name: root / name for name in ("kernel", "toolchain", "binutils", "preflight")}
            for path in paths.values():
                path.write_bytes(b"owned CLI input fixture\n")
            argv = ["build", "--kernel-archive", str(paths["kernel"]),
                    "--toolchain-archive", str(paths["toolchain"]),
                    "--binutils-archive", str(paths["binutils"]),
                    "--source-check-receipt", str(paths["preflight"]),
                    "--output", str(root / "build")]
            for option, profile in ((None, None), ("--usb-modules", bundle.USB_MODULE_PROFILE),
                                    ("--qce-hash-modules", bundle.QCE_HASH_MODULE_PROFILE),
                                    ("--qce-hash-bwmon-modules", bundle.BWMON_MODULE_PROFILE)):
                with self.subTest(option=option), patch.object(bundle, "build") as build:
                    self.assertEqual(bundle.main(argv + ([option] if option else [])), 0)
                    self.assertEqual(build.call_args.kwargs, {"module_profile": profile})
            for other in ("--usb-modules", "--qce-hash-modules"):
                with self.subTest(other=other), patch.object(bundle, "build") as build, \
                     patch("sys.stderr", new=io.StringIO()), self.assertRaises(SystemExit) as error:
                    bundle.main(argv + ["--qce-hash-bwmon-modules", other])
                self.assertEqual(error.exception.code, 2)
                build.assert_not_called()



class MsmInstalledDiagnosticTests(unittest.TestCase):
    """Authored installed-file fixtures; mocked CMS is control flow, not crypto proof."""

    ROOT = "kernel/drivers/gpu/drm/msm/msm.ko"
    HELPER = "kernel/drivers/gpu/drm/helper-part.ko"
    DRM = "kernel/drivers/gpu/drm/drm.ko"

    @staticmethod
    def signed_fixture(name):
        payload = bytearray(b"\x7fELF\x02\x01" + b"\0" * 58)
        struct.pack_into("<HH", payload, 16, 1, 183)
        payload.extend(b"NOT_PUBLIC_MODULE_BYTES:" + name.encode())
        signature = b"AUTHORED_PKCS7_FIXTURE"
        trailer = bytes((0, 0, 2, 0, 0, 0, 0, 0)) + struct.pack(">I", len(signature))
        return bytes(payload) + signature + trailer + bundle.SIG_MAGIC

    def fixture(self, root, profile=bundle.QCE_HASH_MODULE_PROFILE):
        root = root.resolve()
        recipe = bundle.load_recipe()
        release = recipe["config"]["new_release"]
        installed = root / "installed/lib/modules" / release
        installed.mkdir(parents=True)
        (root / "diagnostics").mkdir()
        (root / "out/certs").mkdir(parents=True)
        public = root / "public"
        public.mkdir()
        (public / "modules").mkdir()
        certificate = b"AUTHORED_CERTIFICATE_" + b"C" * 300
        (root / "out/certs/signing_key.x509").write_bytes(certificate)
        (root / "out/certs/signing_key.x509").chmod(0o600)
        config = (b"CONFIG_DRM=m\nCONFIG_DRM_MSM=m\nCONFIG_DRM_MSM_MDSS=y\n"
                  b"CONFIG_DRM_MSM_DPU=y\n")
        for name, data in {"Image": b"authored-image:" + certificate + b":end",
                           "config": config, "signing-certificate.der": certificate,
                           "Module.symvers": b"authored symbols\n",
                           "modules.builtin": b"kernel/authored-builtin.ko\n",
                           "modules.order": b"authored order\n"}.items():
            (public / name).write_bytes(data)
            (public / name).chmod(0o644)
        paths = (self.ROOT, self.HELPER, self.DRM)
        depends = {"msm.ko": "helper-part", "helper-part.ko": "drm", "drm.ko": ""}
        info = {}
        for relative in paths:
            path = installed / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(self.signed_fixture(path.name))
            info[path.name] = {"name": path.stem.replace("-", "_"),
                "vermagic": release + " SMP preempt mod_unload aarch64",
                "depends": depends[path.name], "sig_id": "PKCS#7", "sig_hashalgo": "sha512",
                "signer": "Authored control flow", "sig_key": "AA:BB"}
        (installed / "modules.dep").write_text(
            self.ROOT + ": " + self.HELPER + " " + self.DRM + "\n" +
            self.HELPER + ": " + self.DRM + "\n" + self.DRM + ":\n" +
            "kernel/unrelated/not-read.ko: kernel/unrelated/not-opened.ko\n")
        rows = []
        for name in bundle.module_filenames(recipe, profile):
            target = public / "modules" / name
            target.write_bytes((installed / self.DRM).read_bytes() if name == "drm.ko"
                               else b"authored old selected payload:" + name.encode())
            target.chmod(0o644)
            path = self.DRM if name == "drm.ko" else "kernel/unused/" + name
            rows.append({"filename": name, "installed_path": path,
                         "installed_identity": bundle.identity(installed / path)
                         if name == "drm.ko" else bundle.identity(target)})
        producer = {"commit": "a" * 40, "tree": "b" * 40,
                    "tracked_status": "", "files": {"fixture": "not actual source qualification"}}
        tool_records = {}
        for name in ("modinfo", "openssl"):
            path = root / "tools" / name
            path.parent.mkdir(exist_ok=True)
            path.write_bytes(b"AUTHORED_TOOL_NOT_EXECUTED:" + name.encode())
            path.chmod(0o755)
            tool_records["host_" + name] = {"path": str(path), **bundle.identity(path)}
        record = {"schema": "tb371fc-icc-kernel-bundle-v1", "qualified_bundle": True,
            "private_key_removed": True, "producer": producer, "kernel_release": release,
            "key_policy": {"new_default_kbuild_key": True,
                "public_certificate_in_Image_once": True, "private_key_uploaded": False},
            "modules": rows, "public_files": bundle.inventory(public),
            "generated_certificate": bundle.identity(root / "out/certs/signing_key.x509"),
            "dependency_closure": {"modules_dep": bundle.identity(installed / "modules.dep")},
            "toolchain": {"tools": tool_records}}
        if profile is not None:
            record["module_profile"] = profile
        f = {"root": root, "installed": installed, "public": public, "recipe": recipe,
             "producer": producer, "record": record, "certificate": certificate, "info": info,
             "calls": [], "on_cms": None}

        def command(argv, env, deadline, state, kind, stdout_limit):
            # This mocks tool boundaries only inside an explicitly authored fixture.
            argv = [str(value) for value in argv]
            f["calls"].append((kind, argv))
            state["count"] += 1
            data = b""
            if kind == "certificate-pem":
                self.assertEqual(Path(argv[argv.index("-in") + 1]).read_bytes(), certificate)
                Path(argv[argv.index("-out") + 1]).write_bytes(b"AUTHORED_PUBLIC_PEM\n")
            elif kind.startswith("modinfo-"):
                filename = Path(argv[-1]).name
                self.assertEqual(Path(argv[-1]).read_bytes(), (installed /
                    next(path for path in (self.ROOT, self.HELPER, self.DRM)
                         if Path(path).name == filename)).read_bytes())
                data = (f["info"][filename][kind.removeprefix("modinfo-")] + "\n").encode()
            elif kind == "cms-verify":
                self.assertEqual(argv[1:6], ["cms", "-verify", "-binary", "-inform", "DER"])
                self.assertIn("-nointern", argv)
                self.assertIn("-noverify", argv)
                self.assertEqual(argv[-2:], ["-out", "/dev/null"])
                self.assertEqual(Path(argv[argv.index("-certfile") + 1]).read_bytes(),
                                 b"AUTHORED_PUBLIC_PEM\n")
                self.assertEqual(Path(argv[argv.index("-in") + 1]).read_bytes(),
                                 b"AUTHORED_PKCS7_FIXTURE")
                self.assertIn(b"NOT_PUBLIC_MODULE_BYTES:",
                              Path(argv[argv.index("-content") + 1]).read_bytes())
                if f["on_cms"] is not None:
                    f["on_cms"](f, argv)
            else:
                self.fail("unexpected command in diagnostic")
            bundle.require(len(data) <= stdout_limit, "msm.command_output")
            state["last"] = {"kind": kind, "exit_code": 0, "started": True,
                             "outputs_complete": True}
            return data
        f["command"] = command
        self.reseal(f)
        return f

    @staticmethod
    def reseal(f):
        f["record"]["dependency_closure"]["modules_dep"] = bundle.identity(
            f["installed"] / "modules.dep")
        data = bundle.json_bytes(f["record"])
        (f["public"] / "bundle.json").write_bytes(data)
        (f["root"] / "diagnostics/build-receipt.json").write_bytes(data)

    def inspect(self, f, source=None):
        before = {p.relative_to(f["public"]).as_posix(): p.read_bytes()
                  for p in f["public"].rglob("*") if p.is_file()}
        old_receipt = (f["root"] / "diagnostics/build-receipt.json").read_bytes()
        stdout = io.StringIO()
        with patch.object(bundle, "source_identity", side_effect=source or
                          (lambda: f["producer"])), \
             patch.object(bundle, "load_recipe", return_value=f["recipe"]), \
             patch.object(bundle, "msm_command", side_effect=f["command"]), redirect_stdout(stdout):
            result = bundle.inspect_msm_installed(f["root"])
        after = {p.relative_to(f["public"]).as_posix(): p.read_bytes()
                 for p in f["public"].rglob("*") if p.is_file()}
        self.assertEqual(before, after)
        self.assertEqual(old_receipt, (f["root"] / "diagnostics/build-receipt.json").read_bytes())
        self.assertEqual(list(f["root"].glob("icc-msm-private-*")), [])
        data = (f["root"] / bundle.MSM_REPORT).read_bytes()
        self.assertNotIn(b"NOT_PUBLIC_MODULE_BYTES", data)
        self.assertNotIn(b"AUTHORED_PKCS7_FIXTURE", data)
        self.assertNotIn(str(f["root"]).encode(), data)
        return result, json.loads(data), stdout.getvalue()

    def test_real_file_graphs_can_have_different_edges_and_the_same_closure(self):
        with tempfile.TemporaryDirectory() as directory:
            f = self.fixture(Path(directory))
            result, report, stdout = self.inspect(f)
            self.assertEqual(result, 0)
            self.assertIs(report["diagnostic_complete"], True)
            self.assertIs(report["closure_sets_equal"], True)
            self.assertIs(report["direct_edges_required_equal"], False)
            self.assertEqual(report["modinfo_graph"][self.ROOT], [self.HELPER])
            self.assertEqual(report["depmod_graph"][self.ROOT], [self.HELPER, self.DRM])
            self.assertEqual(report["load_order"], [self.DRM, self.HELPER, self.ROOT])
            self.assertEqual(report["modinfo_reachable"], report["depmod_reachable"])
            self.assertEqual(len(report["modules"]), 3)
            self.assertEqual(report["command_count"], 25)
            self.assertEqual(report["module_read_bytes"], 2 * sum(
                (f["installed"] / path).stat().st_size for path in
                (self.ROOT, self.HELPER, self.DRM)))
            self.assertEqual(sum(row["already_in_public_cohort"] for row in report["modules"]), 1)
            self.assertIs(report["temporary_materials_removed"], True)
            self.assertIs(report["public_cohort_modified"], False)
            self.assertIs(report["native_probe_executed"], False)
            self.assertNotIn("unrelated/not-read", json.dumps(report["modules"]))
            self.assertEqual(stdout.count("ICC_MSM_INSTALLED_DIAGNOSTIC_V1 "), 1)
            # Signatures in this fixture were stubbed; this is not a CMS qualification test.

    def test_modinfo_multicall_alias_executes_with_resolved_tool_identity(self):
        # Real authored child dispatches by argv[0]; OpenSSL remains a CMS stub.
        with tempfile.TemporaryDirectory() as directory:
            f = self.fixture(Path(directory))
            alias = Path(f["record"]["toolchain"]["tools"]["host_modinfo"]["path"])
            target = alias.with_name("authored-kmod")
            target.write_text(
                "#!" + sys.executable + "\n"
                "from pathlib import Path\n"
                "import sys\n"
                "if Path(sys.argv[0]).name != 'modinfo':\n"
                "    raise SystemExit(31)\n"
                "if len(sys.argv) != 4 or sys.argv[1] != '-F':\n"
                "    raise SystemExit(32)\n"
                "fields = " + repr(f["info"]) + "\n"
                "print(fields[Path(sys.argv[3]).name][sys.argv[2]])\n",
                encoding="utf-8")
            target.chmod(0o755)
            alias.unlink()
            alias.symlink_to(target.name)
            tool_identity = bundle.identity(target)
            f["record"]["toolchain"]["tools"]["host_modinfo"] = {
                "path": str(alias), **tool_identity}
            self.reseal(f)
            actual_command = bundle.msm_command
            fixture_command = f["command"]
            observed = []

            def command(argv, env, deadline, state, kind, stdout_limit):
                if not kind.startswith("modinfo-"):
                    return fixture_command(argv, env, deadline, state, kind, stdout_limit)
                value = actual_command(argv, env, deadline, state, kind, stdout_limit)
                observed.append((kind, dict(state["last"])))
                return value

            f["command"] = command
            result, report, _ = self.inspect(f)
            self.assertEqual(result, 0)
            self.assertIs(report["diagnostic_complete"], True)
            self.assertEqual(report["tools"]["modinfo"], tool_identity)
            self.assertEqual(report["command_count"], 25)
            self.assertEqual(len(report["modules"]), 3)
            self.assertEqual(len(observed), 21)
            self.assertEqual([kind for kind, _ in observed],
                             ["modinfo-" + field for _ in range(3)
                              for field in bundle.MSM_FIELDS])
            for _, last in observed:
                self.assertIs(last["started"], True)
                self.assertIs(last["outputs_complete"], True)
                self.assertEqual(last["exit_code"], 0)
                self.assertEqual(last["stderr"], {"bytes": 0, "sha256": bundle.digest(b"")})
            self.assertTrue(alias.is_symlink())
            self.assertEqual(alias.resolve(), target)
            self.assertEqual(bundle.identity(target), tool_identity)
            self.assertIs(report["public_cohort_modified"], False)
            self.assertIs(report["native_probe_executed"], False)
            # Successful mocked CMS calls are not cryptographic qualification.

    def test_inspection_does_not_expand_any_existing_public_cohort(self):
        for profile, count in ((None, 15), (bundle.USB_MODULE_PROFILE, 21),
                               (bundle.QCE_HASH_MODULE_PROFILE, 22),
                               (bundle.BWMON_MODULE_PROFILE, 23)):
            with self.subTest(profile=profile), tempfile.TemporaryDirectory() as directory:
                f = self.fixture(Path(directory), profile)
                result, report, _ = self.inspect(f)
                self.assertEqual(result, 0)
                self.assertEqual(report["binding"]["public_module_count"], count)
                self.assertEqual(len(f["record"]["modules"]), count)
                self.assertEqual(len(f["record"]["public_files"]), count + 6)

    def test_missing_ambiguous_and_cyclic_dependencies_do_not_become_builtin(self):
        for case in ("missing-root", "missing-name", "ambiguous", "cycle", "different-closure"):
            with self.subTest(case=case), tempfile.TemporaryDirectory() as directory:
                f = self.fixture(Path(directory))
                path = f["installed"] / "modules.dep"
                if case == "missing-root":
                    (f["installed"] / self.ROOT).unlink()
                elif case == "missing-name":
                    f["info"]["msm.ko"]["depends"] = "unresolved"
                    (f["public"] / "modules.builtin").write_text("kernel/unresolved.ko\n")
                    f["record"]["public_files"]["modules.builtin"] = bundle.identity(
                        f["public"] / "modules.builtin")
                elif case == "ambiguous":
                    path.write_text(path.read_text() + "kernel/elsewhere/helper-part.ko:\n")
                elif case == "cycle":
                    f["info"]["helper-part.ko"]["depends"] = "msm"
                    path.write_text(path.read_text().replace(
                        self.HELPER + ": " + self.DRM, self.HELPER + ": " + self.ROOT))
                else:
                    f["info"]["msm.ko"]["depends"] = ""
                self.reseal(f)
                result, report, _ = self.inspect(f)
                self.assertEqual(result, 1)
                self.assertIs(report["diagnostic_complete"], False)
                self.assertNotIn("load_order", report)
                self.assertIs(report["temporary_materials_removed"], True)

    def test_leaf_and_directory_symlinks_and_noncanonical_dep_paths_fail(self):
        for case in ("leaf", "directory", "escape"):
            with self.subTest(case=case), tempfile.TemporaryDirectory() as directory:
                f = self.fixture(Path(directory))
                root_module = f["installed"] / self.ROOT
                if case == "leaf":
                    target = f["root"] / "external.ko"
                    target.write_bytes(root_module.read_bytes())
                    root_module.unlink()
                    root_module.symlink_to(target)
                elif case == "directory":
                    directory_path = root_module.parent
                    saved = directory_path.with_name("saved-msm")
                    directory_path.rename(saved)
                    directory_path.symlink_to(saved, target_is_directory=True)
                else:
                    path = f["installed"] / "modules.dep"
                    path.write_text(path.read_text().replace(self.HELPER, "../outside.ko"))
                self.reseal(f)
                result, report, _ = self.inspect(f)
                self.assertEqual(result, 1)
                self.assertIs(report["diagnostic_complete"], False)

    def test_graph_file_and_read_budgets_are_real_rejection_points(self):
        for key, value in (("nodes", 1), ("edges", 1), ("depth", 1),
                           ("module_bytes", 8), ("module_read_bytes", 8),
                           ("dep_rows", 1), ("dep_bytes", 8),
                           ("node_metadata_bytes", 1)):
            with self.subTest(limit=key), tempfile.TemporaryDirectory() as directory:
                f = self.fixture(Path(directory))
                with patch.dict(bundle.MSM_LIMITS, {key: value}):
                    result, report, _ = self.inspect(f)
                self.assertEqual(result, 1)
                self.assertIs(report["diagnostic_complete"], False)
                if key == "module_read_bytes":
                    self.assertLessEqual(report["module_read_bytes"], value)

    def test_changed_installed_input_tool_and_private_key_fail_retention(self):
        for case in ("module", "dep", "tool", "private-key", "source"):
            with self.subTest(case=case), tempfile.TemporaryDirectory() as directory:
                f = self.fixture(Path(directory))
                changed = []
                def alter(f, argv):
                    if changed or case == "source":
                        return
                    changed.append(True)
                    if case == "module":
                        path = f["installed"] / self.ROOT
                        path.write_bytes(path.read_bytes() + b"changed-after-metadata")
                    elif case == "dep":
                        path = f["installed"] / "modules.dep"
                        path.write_bytes(path.read_bytes() + b"kernel/added.ko:\n")
                    elif case == "tool":
                        path = Path(f["record"]["toolchain"]["tools"]["host_openssl"]["path"])
                        path.write_bytes(b"changed tool")
                    else:
                        (f["root"] / "out/certs/signing_key.pem").write_bytes(b"PRIVATE_NOT_OUTPUT")
                f["on_cms"] = alter
                source = iter((f["producer"], {**f["producer"], "tree": "c" * 40}))
                result, report, stdout = self.inspect(
                    f, source=(lambda: next(source)) if case == "source" else None)
                self.assertEqual(result, 1)
                self.assertIs(report["diagnostic_complete"], False)
                self.assertEqual(report["error"]["stage"], "retention")
                self.assertNotIn("PRIVATE_NOT_OUTPUT", stdout + json.dumps(report))

    def test_build_binding_and_cms_failure_never_rewrite_qualified_bundle(self):
        for case in ("unqualified", "certificate", "dep-identity", "cms"):
            with self.subTest(case=case), tempfile.TemporaryDirectory() as directory:
                f = self.fixture(Path(directory))
                if case == "unqualified":
                    f["record"]["qualified_bundle"] = False
                elif case == "certificate":
                    f["record"]["generated_certificate"]["sha256"] = "0" * 64
                elif case == "cms":
                    def fail(f, argv):
                        raise bundle.ContractError("msm.command_failed")
                    f["on_cms"] = fail
                self.reseal(f)
                if case == "dep-identity":
                    path = f["installed"] / "modules.dep"
                    path.write_bytes(path.read_bytes() + b"kernel/added.ko:\n")
                result, report, _ = self.inspect(f)
                self.assertEqual(result, 1)
                self.assertIs(report["diagnostic_complete"], False)
                self.assertIs(report["public_cohort_modified"], False)

    def test_report_overflow_is_incomplete_and_existing_receipt_is_not_overwritten(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            (root / "diagnostics").mkdir()
            report = {"diagnostic_complete": True, "modules": [],
                      "authored_oversize": "x" * (bundle.MSM_LIMITS["report_bytes"] + 1)}
            with redirect_stdout(io.StringIO()):
                self.assertEqual(bundle.msm_publish_report(root, report), 1)
            path = root / bundle.MSM_REPORT
            data = path.read_bytes()
            self.assertLessEqual(len(data), bundle.MSM_LIMITS["report_bytes"])
            self.assertIs(json.loads(data)["diagnostic_complete"], False)
            with redirect_stdout(io.StringIO()), self.assertRaises(FileExistsError):
                bundle.msm_publish_report(root, {"diagnostic_complete": False})
            self.assertEqual(path.read_bytes(), data)

    def test_bounded_command_drains_pipes_and_refuses_output_exit_and_time_limits(self):
        # These are authored host Python children, not module loads or cryptography.
        for case in ("ok", "stdout", "stderr", "exit", "timeout"):
            code = {"ok": "import sys;sys.stdout.write('yes');sys.stderr.write('note')",
                    "stdout": "import sys;sys.stdout.write('x'*4097);sys.stdout.flush()",
                    "stderr": "import sys;sys.stderr.write('x'*4097);sys.stderr.flush()",
                    "exit": "import sys;sys.exit(7)",
                    "timeout": "import time;time.sleep(2)"}[case]
            state = {"count": 0}
            with self.subTest(case=case), patch.dict(bundle.MSM_LIMITS, {
                    "command_seconds": 0.5 if case == "timeout" else 5}):
                if case == "ok":
                    value = bundle.msm_command(
                        [sys.executable, "-c", code], dict(os.environ),
                        bundle.time.monotonic() + 10, state, "authored-host-child", 4096)
                    self.assertEqual(value, b"yes")
                    self.assertIs(state["last"]["outputs_complete"], True)
                    self.assertEqual(state["last"]["exit_code"], 0)
                else:
                    with self.assertRaises(bundle.ContractError):
                        bundle.msm_command(
                            [sys.executable, "-c", code], dict(os.environ),
                            bundle.time.monotonic() + 10, state, "authored-host-child", 4096)
                    self.assertIsNotNone(state["last"]["exit_code"])
                    if case in ("stdout", "stderr", "timeout"):
                        self.assertIs(state["last"]["outputs_complete"], False)
                self.assertEqual(state["count"], 1)
                self.assertLessEqual(state["last"]["stdout"]["bytes"], 4096)
                self.assertLessEqual(state["last"]["stderr"]["bytes"], 4096)
        with self.assertRaisesRegex(bundle.ContractError, "msm.time_limit"):
            bundle.msm_command([], {}, 0, {"count": 0}, "not-launched", 0)
        with self.assertRaisesRegex(bundle.ContractError, "msm.command_limit"):
            bundle.msm_command([], {}, bundle.time.monotonic() + 5,
                               {"count": bundle.MSM_LIMITS["commands"]}, "not-launched", 0)

    def test_inspection_cli_does_not_enter_build_or_source_check(self):
        with patch.object(bundle, "inspect_msm_installed", return_value=1) as inspect, \
             patch.object(bundle, "build") as build, \
             patch.object(bundle, "source_check") as source_check:
            self.assertEqual(bundle.main(["inspect-msm-installed", "--build-output", "/authored"]), 1)
        inspect.assert_called_once_with(Path("/authored"))
        build.assert_not_called()
        source_check.assert_not_called()



class MsmModuleProfileTests(unittest.TestCase):
    """Authored files and command stubs test gates, not CMS or a native probe."""

    def setUp(self):
        self.fixtures = BundleContractTests("test_default_and_usb21_module_selection_is_explicit")
        self.fixtures.setUp()
        self.recipe = self.fixtures.recipe

    def configs(self):
        before, after, _, _ = self.fixtures.qce_hash_config_fixture()
        before, after = bundle.parse_config(before), bundle.parse_config(after)
        for values in (before, after):
            values["CONFIG_QCOM_ICC_BWMON"] = "m"
            values.update(bundle.MSM_CONFIG_INVARIANTS)
        return (self.fixtures.qce_canonical_config(before),
                self.fixtures.qce_canonical_config(after))

    def installed_fixture(self, root, missing=None):
        f = self.fixtures.usb_module_fixture(root, bundle.MSM_MODULE_PROFILE, missing=missing)
        # These are authored graph/path fixtures, not a future modinfo result.
        paths = {name: "kernel/" + name for name in f["names"]}
        paths.update({
            "msm.ko": "kernel/drivers/gpu/drm/msm/msm.ko",
            "mdt_loader.ko": "kernel/drivers/soc/qcom/mdt_loader.ko",
            "drm_exec.ko": "kernel/drivers/gpu/drm/drm_exec.ko",
            "gpu-sched.ko": "kernel/drivers/gpu/drm/scheduler/gpu-sched.ko",
            "drm_dp_aux_bus.ko": "kernel/drivers/gpu/drm/display/drm_dp_aux_bus.ko",
        })
        for name, relative in paths.items():
            old, new = f["module_root"] / "kernel" / name, f["module_root"] / relative
            if old != new and old.exists():
                new.parent.mkdir(parents=True, exist_ok=True)
                old.rename(new)
        deps = {
            "msm.ko": ["drm", "drm_kms_helper", "drm_display_helper", "gpu-sched",
                       "drm_dp_aux_bus", "drm_exec", "mdt_loader"],
            "drm.ko": ["drm_panel_orientation_quirks"],
            "drm_kms_helper.ko": ["drm"],
            "drm_display_helper.ko": ["drm", "drm_kms_helper"],
            "drm_exec.ko": ["drm"], "gpu-sched.ko": ["drm"],
            "qcom_pmic_tcpm.ko": ["tcpm"],
        }
        by_name = {bundle.normalized_module(name[:-3]): name for name in f["names"]}
        dep_lines = []
        for name in f["names"]:
            edges = list(deps.get(name, []))
            if name == "msm.ko":
                # depmod may include a transitive edge not in direct modinfo.
                edges.append("drm_panel_orientation_quirks")
            targets = [paths[by_name[bundle.normalized_module(value)]] for value in edges]
            dep_lines.append(paths[name] + ": " + " ".join(targets) + "\n")
        (f["module_root"] / "modules.dep").write_text(
            "".join(dep_lines) + "kernel/outside-module.ko:\n")
        original = f["commands"].run

        def run(argv):
            result = original(argv)
            if argv[:3] == ["modinfo", "-F", "depends"]:
                return (",".join(deps.get(Path(argv[3]).name, [])) + "\n").encode()
            return result

        f["commands"].run = run
        f["paths"], f["depends"] = paths, deps
        return f

    def qualify(self, f):
        with patch.object(bundle, "input_bytes", return_value=f["history"]):
            return bundle.qualify_modules(
                self.recipe, f["installed"], f["public"], f["scratch"],
                f["commands"], f["certificate"], module_profile=bundle.MSM_MODULE_PROFILE)

    def test_msm28_is_explicit_and_keeps_the_old_profiles_and_requested_config(self):
        original = copy.deepcopy(self.recipe)
        profiles = (None, bundle.USB_MODULE_PROFILE, bundle.QCE_HASH_MODULE_PROFILE,
                    bundle.BWMON_MODULE_PROFILE, bundle.MSM_MODULE_PROFILE)
        cohorts = [bundle.module_filenames(self.recipe, profile) for profile in profiles]
        self.assertEqual([len(names) for names in cohorts], [15, 21, 22, 23, 28])
        self.assertEqual(cohorts[0], self.recipe["required_modules"])
        self.assertEqual(cohorts[1], cohorts[0] + list(bundle.USB_MODULE_ADDITIONS))
        self.assertEqual(cohorts[2], cohorts[1] + ["qcrypto.ko"])
        self.assertEqual(cohorts[3], cohorts[2] + ["icc-bwmon.ko"])
        self.assertEqual(cohorts[4], cohorts[3] + [
            "msm.ko", "mdt_loader.ko", "drm_exec.ko", "gpu-sched.ko", "drm_dp_aux_bus.ko"])
        before, after = self.configs()
        configured_recipe = bundle.bwmon_recipe(self.recipe)
        self.assertEqual(bundle.requested_config(before, configured_recipe),
                         bundle.requested_config(before, bundle.qce_hash_recipe(self.recipe)))
        validation = bundle.qce_hash_validation_recipe(configured_recipe, before)
        delta = bundle.qualify_config(before, after, validation)
        self.assertFalse(set(bundle.MSM_CONFIG_INVARIANTS) & set(delta))
        self.assertEqual(configured_recipe["operations"], original["operations"])
        self.assertEqual(len(original["operations"]), 43)
        self.assertEqual(self.recipe, original)
        for bad in ("msm28", "usb-qce-hash-bwmon-msm29-v1", True, 28):
            with self.subTest(profile=bad), self.assertRaises(bundle.ContractError):
                bundle.module_filenames(self.recipe, bad)

    def test_all28_use_common_cms_and_closure_before_msm_input_crosslink(self):
        with tempfile.TemporaryDirectory() as directory:
            f = self.installed_fixture(Path(directory))
            records, closure = self.qualify(f)
            self.assertEqual([row["filename"] for row in records], f["names"])
            self.assertEqual(closure["selected_count"], 28)
            self.assertIs(closure["modinfo_and_depmod_closure"], True)
            self.assertEqual(set(bundle.inventory(f["public"])),
                             {"modules/" + name for name in f["names"]})
            cms = [call for call in f["commands"].calls if call[:3] == ["openssl", "cms", "-verify"]]
            info = [call for call in f["commands"].calls if call[:2] == ["modinfo", "-F"]]
            self.assertEqual((len(cms), len(info)), (28, 28 * 7))
            for call in cms:
                self.assertEqual(call[call.index("-certfile") + 1], str(f["certificate"]))
                self.assertIn("-nointern", call)
                self.assertIn("-noverify", call)
            for row in records:
                self.assertEqual(row["identity"]["sha256"], row["installed_identity"]["sha256"])
                self.assertEqual(row["signature"]["hash"], "sha512")
            history = bundle.historical_modules(f["history"], self.recipe["required_modules"])
            self.assertFalse(set(bundle.MSM_MODULE_ADDITIONS) & set(history))
            before, after = self.configs()
            builtin = b"kernel/drivers/interconnect/qcom/icc-osm-l3.ko\n"
            receipt = bundle.qualify_msm_inputs(before, after, builtin, self.recipe, records)
            self.assertEqual(receipt["schema"], "tb371fc-msm-build-inputs-v1")
            self.assertEqual(receipt["module_profile"], bundle.MSM_MODULE_PROFILE)
            self.assertEqual(receipt["requested_module_count"], 28)
            self.assertEqual(receipt["requested_modules"], f["names"])
            self.assertEqual(receipt["additional_modules"], list(bundle.MSM_MODULE_ADDITIONS))
            self.assertEqual(receipt["msm_module"],
                             next(row for row in records if row["filename"] == "msm.ko"))
            self.assertEqual(receipt["msm_module"]["installed_path"], bundle.MSM_ROOT)
            self.assertEqual(len(receipt["msm_module"]), 8)
            for name, value in bundle.MSM_CONFIG_INVARIANTS.items():
                self.assertEqual(receipt["configuration"][name], {
                    "baseline": {"present": True, "value": value},
                    "effective": {"present": True, "value": value}, "requested_change": False})
            for name, raw in (("baseline_config", before), ("effective_config", after),
                              ("modules_builtin", builtin)):
                self.assertEqual(receipt[name], {"bytes": len(raw), "sha256": bundle.digest(raw)})
            for name in ("module_builtin_present", "native_binding_qualified",
                         "native_pm_qualified", "native_display_qualified", "native_gpu_qualified",
                         "native_icc_request_observed", "physical_or_guest_qualification"):
                self.assertIs(receipt[name], False)

    def test_msm_config_nonbuiltin_and_exact_selected_root_are_required(self):
        with tempfile.TemporaryDirectory() as directory:
            f = self.installed_fixture(Path(directory))
            records, _ = self.qualify(f)
            before, after = self.configs()
            builtin = b"kernel/drivers/interconnect/qcom/icc-osm-l3.ko\n"
            for name, expected in bundle.MSM_CONFIG_INVARIANTS.items():
                for value in (None, "n", "y" if expected == "m" else "m"):
                    for side in ("baseline", "effective"):
                        altered = bundle.parse_config(before if side == "baseline" else after)
                        if value is None:
                            altered.pop(name)
                        else:
                            altered[name] = value
                        raw = self.fixtures.qce_canonical_config(altered)
                        with self.subTest(name=name, value=value, side=side), self.assertRaisesRegex(
                                bundle.ContractError, "MSM baseline and effective invariant"):
                            bundle.qualify_msm_inputs(
                                raw if side == "baseline" else before,
                                raw if side == "effective" else after, builtin, self.recipe, records)
            for entry in (b"drivers/gpu/drm/msm/msm.ko\n", (bundle.MSM_ROOT + "\n").encode()):
                with self.subTest(entry=entry), self.assertRaisesRegex(
                        bundle.ContractError, "MSM must be delivered as a module"):
                    bundle.qualify_msm_inputs(before, after, builtin + entry, self.recipe, records)
            for bad in (records[:-1], list(reversed(records)), records + [records[-1]]):
                with self.subTest(count=len(bad)), self.assertRaisesRegex(
                        bundle.ContractError, "exact ordered 28-module cohort"):
                    bundle.qualify_msm_inputs(before, after, builtin, self.recipe, bad)
            for key, value in (("name", "other"), ("installed_path", "kernel/msm.ko")):
                bad = copy.deepcopy(records)
                next(row for row in bad if row["filename"] == "msm.ko")[key] = value
                with self.subTest(key=key), self.assertRaisesRegex(
                        bundle.ContractError, "MSM signed module root identity"):
                    bundle.qualify_msm_inputs(before, after, builtin, self.recipe, bad)

    def test_qce_and_bwmon_receipts_share28_without_changing_old_receipt_fields(self):
        before, after = self.configs()
        builtin = "".join(path + "\n" for path in
                          self.recipe["qce_hash_profile"]["builtin_objects"]).encode()
        keys = {"module_profile", "requested_modules", "requested_module_count"}
        for function, args, old_profile in (
                (bundle.qualify_qce_hash_builtin, (after, builtin, self.recipe),
                 bundle.QCE_HASH_MODULE_PROFILE),
                (bundle.qualify_bwmon_inputs, (before, after, builtin, self.recipe),
                 bundle.BWMON_MODULE_PROFILE)):
            old = function(*args)
            explicit = function(*args, module_profile=old_profile)
            self.assertEqual(bundle.json_bytes(old), bundle.json_bytes(explicit))
            new = function(*args, module_profile=bundle.MSM_MODULE_PROFILE)
            self.assertEqual(new["module_profile"], bundle.MSM_MODULE_PROFILE)
            self.assertEqual(new["requested_module_count"], 28)
            self.assertEqual(new["requested_modules"],
                             bundle.module_filenames(self.recipe, bundle.MSM_MODULE_PROFILE))
            self.assertEqual({key: value for key, value in old.items() if key not in keys},
                             {key: value for key, value in new.items() if key not in keys})
        for bad in (None, bundle.USB_MODULE_PROFILE, bundle.QCE_HASH_MODULE_PROFILE, True):
            with self.subTest(profile=bad), self.assertRaises(bundle.ContractError):
                bundle.qualify_bwmon_inputs(before, after, builtin, self.recipe, module_profile=bad)

    def test_missing_msm_members_and_actual_external_dependency_edges_reject(self):
        for missing in bundle.MSM_MODULE_ADDITIONS:
            with self.subTest(missing=missing), tempfile.TemporaryDirectory() as directory:
                f = self.installed_fixture(Path(directory), missing=missing)
                with self.assertRaisesRegex(bundle.ContractError, "28 modules missing"):
                    self.qualify(f)
                self.assertEqual(f["commands"].calls, [])
        for kind in ("modinfo", "depmod"):
            with self.subTest(kind=kind), tempfile.TemporaryDirectory() as directory:
                f = self.installed_fixture(Path(directory))
                original = f["commands"].run
                if kind == "modinfo":
                    def run(argv):
                        result = original(argv)
                        if argv[:3] == ["modinfo", "-F", "depends"] and Path(argv[3]).name == "msm.ko":
                            return result.rstrip(b"\n") + b",outside_module\n"
                        return result
                    f["commands"].run = run
                else:
                    path = f["module_root"] / "modules.dep"
                    lines = path.read_text().splitlines()
                    path.write_text("\n".join(
                        line + " kernel/outside-module.ko" if line.startswith(bundle.MSM_ROOT + ":")
                        else line for line in lines) + "\n")
                with self.assertRaisesRegex(bundle.ContractError, kind + " dependency outside selected set"):
                    self.qualify(f)

    def test_new_msm_members_inherit_signature_metadata_and_retention_rejections(self):
        messages = {"unsigned": "unsigned module", "cms": "authored certificate rejection",
                    "hash": "module signature metadata", "vermagic": "module vermagic mismatch",
                    "retention": "module changed while qualifying"}
        for case, message in messages.items():
            with self.subTest(case=case), tempfile.TemporaryDirectory() as directory:
                f = self.installed_fixture(Path(directory))
                module = f["module_root"] / bundle.MSM_ROOT
                original = f["commands"].run
                if case == "unsigned":
                    module.write_bytes(b"owned unsigned module bytes")
                else:
                    def run(argv):
                        result = original(argv)
                        if argv[:3] == ["openssl", "cms", "-verify"] and case == "cms":
                            if Path(argv[argv.index("-content") + 1]).name == "msm.ko.payload":
                                raise bundle.ContractError("authored certificate rejection")
                        if argv[:2] == ["modinfo", "-F"] and Path(argv[3]).name == "msm.ko":
                            if case == "hash" and argv[2] == "sig_hashalgo":
                                return b"sha256\n"
                            if case == "vermagic" and argv[2] == "vermagic":
                                return b"wrong-release SMP preempt mod_unload aarch64\n"
                            if case == "retention" and argv[2] == "sig_key":
                                module.write_bytes(module.read_bytes() + b"changed")
                        return result
                    f["commands"].run = run
                with self.assertRaisesRegex(bundle.ContractError, message):
                    self.qualify(f)
                self.assertFalse((f["public"] / "bundle.json").exists())

    def test_msm28_does_not_accept_new_members_as_historical_signature_evidence(self):
        for name in bundle.MSM_MODULE_ADDITIONS:
            with self.subTest(name=name), tempfile.TemporaryDirectory() as directory:
                f = self.installed_fixture(Path(directory))
                f["history"] = f["history"].replace(b"aux-bridge.ko", name.encode(), 1)
                with self.assertRaisesRegex(bundle.ContractError, "historical module filename set"):
                    self.qualify(f)
                self.assertEqual(f["commands"].calls, [])

    def test_aborted28_build_does_not_publish_a_module_or_native_qualification(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            output = root / "build"
            producer = {"tracked_status": "", "commit": "authored", "tree": "authored"}
            prior = {"target_inventory_sha256": "authored"}
            with patch.object(bundle, "source_identity", return_value=producer), \
                 patch.object(bundle, "qualified_preflight", return_value=(prior, {})), \
                 patch.object(bundle, "prepare", side_effect=bundle.ContractError("authored pre-build stop")), \
                 patch.object(bundle.Commands, "run", side_effect=AssertionError("no command may run")):
                with self.assertRaisesRegex(bundle.ContractError, "authored pre-build stop"):
                    bundle.build(self.recipe, root / "kernel", root / "toolchain",
                                 root / "binutils", root / "preflight", output, 2,
                                 module_profile=bundle.MSM_MODULE_PROFILE)
            receipt = json.loads((output / "diagnostics/build-receipt.json").read_bytes())
            self.assertEqual(receipt["module_profile"], bundle.MSM_MODULE_PROFILE)
            self.assertIs(receipt["qualified_bundle"], False)
            self.assertIs(receipt["physical_or_guest_qualification"], False)
            for key in ("qce_hash_inputs", "bwmon_inputs", "msm_inputs", "modules"):
                self.assertNotIn(key, receipt)
            self.assertFalse((output / "public").exists())

    def test_msm_cli_is_default_off_and_mutually_exclusive_with_all_old_options(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            paths = {name: root / name for name in ("kernel", "toolchain", "binutils", "preflight")}
            for path in paths.values():
                path.write_bytes(b"owned CLI input fixture\n")
            argv = ["build", "--kernel-archive", str(paths["kernel"]),
                    "--toolchain-archive", str(paths["toolchain"]),
                    "--binutils-archive", str(paths["binutils"]),
                    "--source-check-receipt", str(paths["preflight"]),
                    "--output", str(root / "build")]
            option = "--qce-hash-bwmon-msm-modules"
            for selected, profile in (([], None), ([option], bundle.MSM_MODULE_PROFILE)):
                with self.subTest(selected=selected), patch.object(bundle, "build") as build:
                    self.assertEqual(bundle.main(argv + selected), 0)
                    self.assertEqual(build.call_args.kwargs, {"module_profile": profile})
            for other in ("--usb-modules", "--qce-hash-modules", "--qce-hash-bwmon-modules"):
                with self.subTest(other=other), patch.object(bundle, "build") as build, \
                     patch("sys.stderr", new=io.StringIO()), self.assertRaises(SystemExit) as error:
                    bundle.main(argv + [option, other])
                self.assertEqual(error.exception.code, 2)
                build.assert_not_called()



class L3DiagnosticProfileTests(unittest.TestCase):
    def setUp(self):
        self.recipe = bundle.load_recipe()

    def test_explicit_l3_recipe_preserves_defaults_and_binds_only_operation44(self):
        original = copy.deepcopy(self.recipe)
        self.assertEqual(len(original["operations"]), 43)
        self.assertNotIn("diagnostic_profile", original)
        self.assertFalse(bundle.l3_diagnostic_selected(original))
        self.assertEqual(bundle.digest(bundle.json_bytes(original["operations"])),
                         bundle.L3_DIAGNOSTIC_ORIGINAL_OPERATIONS_SHA256)
        selected = bundle.l3_diagnostic_recipe(original)
        self.assertEqual(original, self.recipe)
        self.assertEqual(selected["operations"][:43], original["operations"])
        self.assertEqual(len(selected["operations"]), 44)
        self.assertEqual(sum(op["op"] == "copy" for op in selected["operations"]), 10)
        self.assertEqual(sum(op["op"] == "patch" for op in selected["operations"]), 34)
        self.assertEqual(selected["diagnostic_profile"], bundle.L3_DIAGNOSTIC_PROFILE)
        self.assertTrue(bundle.l3_diagnostic_selected(selected))
        self.assertEqual({k: v for k, v in selected.items()
                          if k not in ("operations", "diagnostic_profile")},
                         {k: v for k, v in original.items() if k != "operations"})
        operation = selected["operations"][43]
        self.assertEqual(operation, bundle.L3_DIAGNOSTIC_OPERATION)
        self.assertEqual(operation["target_identity"], {
            "target": "drivers/interconnect/core.c",
            "before": {"bytes": 27357, "sha256":
                       "f910bf02fbfd335ebb87558c8146c4896abf0d4c056480fd4d182e25ea5336ff"},
            "after": {"bytes": 29584, "sha256":
                      "fd7f0bf46a2a8bf9e3a9f84e85a16b505a2aa54564acb2be1a35cc409684b9aa"},
            "upstream": {"repository": "gregkh/linux", "ref": "v6.12.114",
                         "git_blob_sha": "e3d3350b049467020958b90e6589b778f405cd60"}})
        self.assertIn(operation["input"]["path"], bundle.SOURCE_FILES)
        data = bundle.regular_bytes(bundle.REPO / operation["input"]["path"])
        bundle.check_bytes(data, operation["input"], "L3 diagnostic patch")
        self.assertEqual(bundle.patch_paths(data), ["drivers/interconnect/core.c"])
        self.assertTrue(all(line.startswith(b"+") for _, line in bundle.patch_edit_lines(data)))
        for profile in (None, bundle.USB_MODULE_PROFILE, bundle.QCE_HASH_MODULE_PROFILE,
                        bundle.BWMON_MODULE_PROFILE, bundle.MSM_MODULE_PROFILE):
            with self.subTest(profile=profile):
                self.assertEqual(bundle.module_filenames(selected, profile),
                                 bundle.module_filenames(original, profile))
        selected["operations"][0]["sequence"] = 99
        self.assertEqual(original, self.recipe)
        with self.assertRaises(bundle.ContractError):
            bundle.l3_diagnostic_selected(selected)
        bad = copy.deepcopy(original)
        bad["operations"][0]["sequence"] = 99
        with self.assertRaises(bundle.ContractError):
            bundle.l3_diagnostic_recipe(bad)
        for change in ("profile", "missing44", "extra45", "patch_hash"):
            bad = bundle.l3_diagnostic_recipe(original)
            if change == "profile":
                bad["diagnostic_profile"] = "unrecognized"
            elif change == "missing44":
                bad["operations"].pop()
            elif change == "extra45":
                bad["operations"].append(copy.deepcopy(bad["operations"][-1]))
            else:
                bad["operations"][-1]["input"]["sha256"] = "0" * 64
            with self.subTest(change=change), self.assertRaises(bundle.ContractError):
                bundle.l3_diagnostic_selected(bad)
        with self.assertRaises(bundle.ContractError):
            bundle.l3_diagnostic_recipe(bundle.l3_diagnostic_recipe(original))

    def test_l3_preflight_exact_receipt_modes_and_real_retained_file(self):
        # The target is authored data, not the upstream core.c. Only its expected
        # target-identity constant is substituted; file reads, hashes, inventory,
        # receipt parsing and retention use the actual implementation.
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            path, producer, default = BundleContractTests().preflight(root)
            default_bytes = path.read_bytes()
            self.assertEqual(bundle.qualified_preflight(path, producer)[0], default)
            self.assertEqual(path.read_bytes(), default_bytes)
            with self.assertRaises(bundle.ContractError):
                bundle.qualified_preflight(path, producer, l3_diagnostic=True)
            with self.assertRaises(bundle.ContractError):
                bundle.qualified_preflight(path, producer, l3_diagnostic=1)
            source = path.parent / "linux-6.12.114"
            target_path = source / "drivers/interconnect/core.c"
            target_path.parent.mkdir(parents=True)
            target_data = b"authored L3 retained-source fixture\n"
            target_path.write_bytes(target_data)
            target_path.chmod(0o640)
            after = bundle.identity(target_path)
            operation = copy.deepcopy(bundle.L3_DIAGNOSTIC_OPERATION)
            target = operation["target_identity"]
            before_data = b"authored before\n"
            target["before"] = {"bytes": len(before_data), "sha256": bundle.digest(before_data)}
            target["after"] = {k: after[k] for k in ("bytes", "sha256")}
            selected = copy.deepcopy(default)
            selected["diagnostic_profile"] = bundle.L3_DIAGNOSTIC_PROFILE
            selected["operations"] = [{"sequence": i, "completed": True}
                                      for i in range(1, 44)]
            selected["operations"].append({
                "sequence": 44, "op": "patch", "input": copy.deepcopy(operation["input"]),
                "raw_sha256": operation["input"]["sha256"],
                "effective_sha256": operation["input"]["sha256"], "completed": True,
                "target_identity": {"contract": copy.deepcopy(target),
                                    "before": {**target["before"], "mode": after["mode"]},
                                    "after": dict(after)},
                "header_map": {}, "exclude": []})
            selected["target_inventory"] = bundle.inventory(
                source, {"Makefile", "drivers/interconnect/core.c"})
            selected["target_inventory_sha256"] = bundle.digest(
                bundle.json_bytes(selected["target_inventory"]))
            with patch.object(bundle, "L3_DIAGNOSTIC_OPERATION", operation):
                bundle.write_json(path, selected)
                selected_bytes = path.read_bytes()
                self.assertEqual(bundle.qualified_preflight(
                    path, producer, l3_diagnostic=True)[0], selected)
                self.assertEqual(path.read_bytes(), selected_bytes)
                self.assertEqual(target_path.read_bytes(), target_data)
                with self.assertRaises(bundle.ContractError):
                    bundle.qualified_preflight(path, producer)
                for change in ("missing_marker", "wrong_marker", "missing44", "extra45",
                               "sequence", "incomplete", "input", "raw", "effective",
                               "before", "before_mode", "after", "contract", "exclude",
                               "extra_field", "inventory"):
                    bad = copy.deepcopy(selected)
                    row = bad["operations"][43]
                    if change == "missing_marker":
                        del bad["diagnostic_profile"]
                    elif change == "wrong_marker":
                        bad["diagnostic_profile"] = "unrecognized"
                    elif change == "missing44":
                        bad["operations"].pop()
                    elif change == "extra45":
                        bad["operations"].append(copy.deepcopy(row))
                    elif change == "sequence":
                        row["sequence"] = 45
                    elif change == "incomplete":
                        row["completed"] = False
                    elif change == "input":
                        row["input"]["path"] += ".other"
                    elif change in ("raw", "effective"):
                        row[change + "_sha256"] = "0" * 64
                    elif change == "before":
                        row["target_identity"]["before"]["sha256"] = "0" * 64
                    elif change == "before_mode":
                        row["target_identity"]["before"]["mode"] = "0644"
                    elif change == "after":
                        row["target_identity"]["after"]["bytes"] += 1
                    elif change == "contract":
                        row["target_identity"]["contract"]["target"] = "Makefile"
                    elif change == "exclude":
                        row["exclude"] = ["drivers/interconnect/core.c"]
                    elif change == "extra_field":
                        row["unrecorded"] = True
                    else:
                        del bad["target_inventory"]["drivers/interconnect/core.c"]
                        bad["target_inventory_sha256"] = bundle.digest(
                            bundle.json_bytes(bad["target_inventory"]))
                    bundle.write_json(path, bad)
                    with self.subTest(change=change), self.assertRaises(bundle.ContractError):
                        bundle.qualified_preflight(path, producer, l3_diagnostic=True)
                bundle.write_json(path, selected)
                target_path.write_bytes(target_data + b"changed\n")
                with self.assertRaises(bundle.ContractError):
                    bundle.qualified_preflight(path, producer, l3_diagnostic=True)
                target_path.write_bytes(target_data)
                self.assertEqual(bundle.qualified_preflight(
                    path, producer, l3_diagnostic=True)[0], selected)

    def test_l3_cli_requires_explicit_selection_in_each_phase(self):
        profiles = ((None, None), ("--usb-modules", bundle.USB_MODULE_PROFILE),
                    ("--qce-hash-modules", bundle.QCE_HASH_MODULE_PROFILE),
                    ("--qce-hash-bwmon-modules", bundle.BWMON_MODULE_PROFILE),
                    ("--qce-hash-bwmon-msm-modules", bundle.MSM_MODULE_PROFILE))
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            paths = {name: root / name for name in ("kernel", "toolchain", "binutils", "preflight")}
            for path in paths.values():
                path.write_bytes(b"owned CLI input fixture\n")
            for mode in ("source-check", "build"):
                for enabled in (False, True):
                    for flag, profile in (profiles if mode == "build" else ((None, None),)):
                        argv = [mode, "--kernel-archive", str(paths["kernel"]),
                                "--output", str(root / "output")]
                        if mode == "build":
                            argv += ["--toolchain-archive", str(paths["toolchain"]),
                                     "--binutils-archive", str(paths["binutils"]),
                                     "--source-check-receipt", str(paths["preflight"])]
                            if flag:
                                argv.append(flag)
                        if enabled:
                            argv.append("--l3-icc-diagnostic")
                        function = "build" if mode == "build" else "source_check"
                        with self.subTest(mode=mode, enabled=enabled, profile=profile), \
                             patch.object(bundle, function) as called:
                            self.assertEqual(bundle.main(argv), 0)
                        self.assertEqual(called.call_count, 1)
                        recipe = called.call_args.args[0]
                        self.assertEqual(bundle.l3_diagnostic_selected(recipe), enabled)
                        self.assertEqual(len(recipe["operations"]), 44 if enabled else 43)
                        self.assertEqual(recipe["operations"][:43], self.recipe["operations"])
                        if mode == "build":
                            self.assertEqual(called.call_args.kwargs, {"module_profile": profile})
                        else:
                            self.assertEqual(called.call_args.kwargs, {})

    def test_l3_failed_source_and_build_receipts_keep_selection_without_qualification(self):
        for enabled in (False, True):
            with self.subTest(enabled=enabled), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                recipe = bundle.l3_diagnostic_recipe(self.recipe) if enabled else self.recipe
                archive = root / "archive"
                archive.write_bytes(b"authored wrong archive; never extracted\n")
                producer = {"tracked_status": "", "commit": "authored", "tree": "authored"}
                output = root / "source"
                with patch.object(bundle, "source_identity", return_value=producer), \
                     patch.object(bundle, "extract_sources",
                                  side_effect=AssertionError("no extraction for this wrong archive")), \
                     patch.object(bundle.Commands, "run",
                                  side_effect=AssertionError("no command may run")):
                    with self.assertRaisesRegex(bundle.ContractError, "kernel archive identity"):
                        bundle.source_check(recipe, archive, output)
                source_receipt = json.loads(
                    (output / "prepared/prepared-source.json").read_bytes())
                self.assertIs(source_receipt["qualified_source"], False)
                self.assertEqual(source_receipt["operations"], [])
                self.assertEqual("diagnostic_profile" in source_receipt, enabled)
                if enabled:
                    self.assertEqual(source_receipt["diagnostic_profile"],
                                     bundle.L3_DIAGNOSTIC_PROFILE)
                build_output = root / "build"
                prior = {"target_inventory_sha256": "authored"}
                with patch.object(bundle, "source_identity", return_value=producer), \
                     patch.object(bundle, "qualified_preflight", return_value=(prior, {})) as preflight, \
                     patch.object(bundle, "prepare",
                                  side_effect=bundle.ContractError("authored stop before build")), \
                     patch.object(bundle.Commands, "run",
                                  side_effect=AssertionError("no command may run")):
                    with self.assertRaisesRegex(bundle.ContractError, "authored stop before build"):
                        bundle.build(recipe, archive, root / "toolchain", root / "binutils",
                                     root / "preflight", build_output, 2,
                                     module_profile=bundle.MSM_MODULE_PROFILE)
                if enabled:
                    preflight.assert_called_once_with(
                        root / "preflight", producer, l3_diagnostic=True)
                else:
                    preflight.assert_called_once_with(root / "preflight", producer)
                receipt = json.loads((build_output / "diagnostics/build-receipt.json").read_bytes())
                self.assertIs(receipt["qualified_bundle"], False)
                self.assertIs(receipt["physical_or_guest_qualification"], False)
                self.assertEqual(receipt["module_profile"], bundle.MSM_MODULE_PROFILE)
                self.assertEqual("diagnostic_profile" in receipt, enabled)
                self.assertFalse((build_output / "public").exists())
                if enabled:
                    self.assertEqual(receipt["diagnostic_profile"], bundle.L3_DIAGNOSTIC_PROFILE)


    def test_l3_actual_patched_c_observation_and_bounded_call_semantics(self):
        # Compile the actual new-image observer and apply_constraints text.
        # Symbolic host structs/list/OF/printk/provider stubs test observation and
        # call ordering, not kernel ABI, aggregation, printk timing, MMIO or a guest.
        import shutil
        compiler = shutil.which("cc")
        self.assertIsNotNone(compiler, "L3 observer host contract requires cc; it must not skip")
        operation = bundle.L3_DIAGNOSTIC_OPERATION
        data = bundle.regular_bytes(bundle.REPO / operation["input"]["path"])
        bundle.check_bytes(data, operation["input"], "L3 diagnostic patch")
        blocks = []
        for line in data.splitlines(keepends=True):
            if line.startswith(b"@@ "):
                blocks.append([])
            elif blocks and line[:1] in (b" ", b"+", b"-"):
                blocks[-1].append(line)
        self.assertEqual(len(blocks), 1)
        before = b"".join(line[1:] for line in blocks[0] if line[:1] in (b" ", b"-"))
        after = b"".join(line[1:] for line in blocks[0] if line[:1] in (b" ", b"+"))
        self.assertEqual(bundle.digest(before),
                         "ad1f613e41e1de94944b85fef18ce321bc85bd41c68793dff609dc21fed92cd0")
        self.assertEqual(bundle.digest(after),
                         "fbad385c9ac1ec0bc1a6dc2ed5cf629c9caae7780506d05351efdaef1f3f26c6")
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "l3-observer.c"
            executable = Path(directory) / "l3-observer"
            source.write_text(r"""
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdarg.h>
#include <limits.h>
#include <errno.h>

typedef uint32_t u32;
struct icc_req;
struct icc_node;
struct hlist_head { struct icc_req *first; };
struct hlist_node { struct icc_req *next; };
struct device_node { const char *compatible; };
struct device { const char *name; struct device_node *of_node; };
struct icc_provider {
    struct device *dev;
    int (*set)(struct icc_node *, struct icc_node *);
    int (*aggregate)(struct icc_node *, u32, u32, u32, u32 *, u32 *);
    bool inter_set;
};
struct icc_node {
    int id;
    struct icc_provider *provider;
    struct hlist_head req_list;
    u32 avg_bw, peak_bw, init_avg, init_peak;
};
struct icc_req {
    struct icc_node *node;
    struct device *dev;
    bool enabled;
    u32 tag, avg_bw, peak_bw;
    struct hlist_node req_node;
};
/* A two-node fixture; its layout is not a replacement kernel header. */
struct icc_path { int num_nodes; struct icc_req reqs[2]; };
#define hlist_for_each_entry(pos, head, member) \
    for ((pos) = (head)->first; (pos); (pos) = (pos)->member.next)

static bool synced_state;
static unsigned int record_count, callback_count, aggregate_calls;
static char records[257][512], call_events[8];
static unsigned int call_events_used;
static int callback_result;
static struct icc_node source_node, target_node;
static struct icc_req peers[64];

static void check(int value, int line)
{
    if (!value) {
        fprintf(stderr, "L3 observer fixture failed at line %d\n", line);
        exit(71);
    }
}
#define CHECK(value) check(!!(value), __LINE__)

static void event(char value)
{
    CHECK(call_events_used + 1 < sizeof(call_events));
    call_events[call_events_used++] = value;
    call_events[call_events_used] = '\0';
}

static int of_device_is_compatible(const struct device_node *node, const char *compatible)
{
    return node && strcmp(node->compatible, compatible) == 0;
}
static const char *dev_name(const struct device *dev) { return dev->name; }

static int icc_std_aggregate(struct icc_node *node, u32 tag, u32 avg, u32 peak,
                             u32 *aggregate_avg, u32 *aggregate_peak)
{
    (void)node; (void)tag; (void)avg; (void)peak;
    (void)aggregate_avg; (void)aggregate_peak;
    aggregate_calls++;
    return 0;
}
static int other_aggregate(struct icc_node *node, u32 tag, u32 avg, u32 peak,
                           u32 *aggregate_avg, u32 *aggregate_peak)
{
    return icc_std_aggregate(node, tag, avg, peak, aggregate_avg, aggregate_peak);
}
static int set_callback(struct icc_node *src, struct icc_node *dst)
{
    CHECK(src == &source_node && dst == &target_node);
    callback_count++;
    event('S');
    return callback_result;
}
static void fixture_print(const char *format, ...) __attribute__((format(printf, 1, 2)));
static void fixture_print(const char *format, ...)
{
    va_list args;
    int n;
    CHECK(record_count < 257);
    va_start(args, format);
    n = vsnprintf(records[record_count], sizeof(records[record_count]), format, args);
    va_end(args);
    CHECK(n > 0 && (unsigned int)n < sizeof(records[record_count]));
    CHECK(records[record_count][n - 1] == '\n');
    if (strstr(records[record_count], "phase=before ")) event('B');
    else if (strstr(records[record_count], "phase=after ")) event('A');
    else {
        CHECK(strstr(records[record_count], "phase=budget_exhausted "));
        event('E');
    }
    record_count++;
}
#define pr_info fixture_print
""" + after.decode() + r"""
static unsigned int call_preserving_inputs(struct icc_path *path, int expected)
{
    struct icc_path original_path;
    struct icc_node original_src, original_dst;
    struct icc_req original_peers[64];
    bool original_synced = synced_state;
    unsigned int callbacks_before = callback_count, records_before = record_count;
    memcpy(&original_path, path, sizeof(original_path));
    memcpy(&original_src, &source_node, sizeof(original_src));
    memcpy(&original_dst, &target_node, sizeof(original_dst));
    memcpy(original_peers, peers, sizeof(peers));
    call_events_used = 0;
    call_events[0] = '\0';
    CHECK(apply_constraints(path) == expected);
    CHECK(callback_count == callbacks_before + 1);
    CHECK(memcmp(&original_path, path, sizeof(*path)) == 0);
    CHECK(memcmp(&original_src, &source_node, sizeof(source_node)) == 0);
    CHECK(memcmp(&original_dst, &target_node, sizeof(target_node)) == 0);
    CHECK(memcmp(original_peers, peers, sizeof(peers)) == 0);
    CHECK(synced_state == original_synced && aggregate_calls == 0);
    if (record_count == records_before + 2) CHECK(strcmp(call_events, "BSA") == 0);
    else if (record_count == records_before + 1) CHECK(strcmp(call_events, "ES") == 0);
    else {
        CHECK(record_count == records_before);
        CHECK(strcmp(call_events, "S") == 0);
    }
    return records_before;
}
static void has(unsigned int row, const char *field)
{
    CHECK(row < record_count && strstr(records[row], field) != NULL);
}
int main(void)
{
    struct device_node provider_node = {"qcom,sm8250-epss-l3"};
    struct device provider_dev = {"18590000.interconnect", &provider_node};
    struct device cpu0 = {"cpu0", NULL}, cpu4 = {"cpu4", NULL}, cpu7 = {"cpu7", NULL};
    struct icc_provider provider = {
        .dev = &provider_dev, .set = set_callback, .aggregate = icc_std_aggregate,
        .inter_set = false,
    };
    struct icc_path path;
    unsigned int row, previous, callbacks_before;
    memset(&path, 0, sizeof(path));
    source_node.id = 10000;
    target_node.id = 10001;
    source_node.provider = target_node.provider = &provider;
    path.num_nodes = 2;
    path.reqs[0].node = &source_node;
    path.reqs[1].node = &target_node;
    path.reqs[1].dev = &cpu0;
    path.reqs[1].enabled = true;
    path.reqs[1].tag = 11;
    path.reqs[1].peak_bw = 19660800;
    target_node.req_list.first = &path.reqs[1];
    path.reqs[1].req_node.next = &peers[0];
    peers[0].node = peers[1].node = &target_node;
    peers[0].dev = &cpu4; peers[1].dev = &cpu7;
    peers[0].enabled = peers[1].enabled = true;
    peers[0].tag = 12; peers[1].tag = 13;
    peers[0].peak_bw = peers[1].peak_bw = 19660800;
    peers[0].req_node.next = &peers[1];
    target_node.init_peak = target_node.peak_bw = INT_MAX;

    /* Non-target and non-standard providers never consume the finite budget. */
    source_node.id = 20000; target_node.id = 20001;
    for (unsigned int i = 0; i < 200; i++) call_preserving_inputs(&path, 0);
    source_node.id = 10000; target_node.id = 10001;
    provider_node.compatible = "authored,other-provider";
    for (unsigned int i = 0; i < 200; i++) call_preserving_inputs(&path, 0);
    provider_node.compatible = "qcom,sm8250-epss-l3";
    provider.aggregate = other_aggregate;
    call_preserving_inputs(&path, 0);
    provider.aggregate = icc_std_aggregate;
    CHECK(record_count == 0);

    /* Values are authored snapshots, not a second aggregation implementation. */
    row = call_preserving_inputs(&path, 0);
    CHECK(row == 0);
    has(row, "call=1 src=10000 dst=10001 ");
    has(row, "request_dev=cpu0 request_tag=11 request_enabled=1 ");
    has(row, "request_peak=19660800 raw_peak=19660800 maximum_dev=cpu0 ");
    has(row, "scanned=3 enabled=3 scan_complete=1 ");
    has(row, "init_peak=2147483647 synced=0 aggregate_peak=2147483647\n");
    has(row + 1, "set_rc=0 aggregate_peak=2147483647\n");

    peers[0].peak_bw = UINT32_MAX;
    target_node.peak_bw = UINT32_MAX;
    row = call_preserving_inputs(&path, 0);
    has(row, "request_peak=19660800 raw_peak=4294967295 maximum_dev=cpu4 maximum_tag=12 ");
    has(row, "init_peak=2147483647 synced=0 aggregate_peak=4294967295\n");

    /* A disabled high request does not enter the observed enabled maximum. */
    peers[0].enabled = false;
    synced_state = true;
    target_node.init_peak = 0;
    target_node.peak_bw = 19660800;
    row = call_preserving_inputs(&path, 0);
    has(row, "raw_peak=19660800 maximum_dev=cpu0 ");
    has(row, "scanned=3 enabled=2 scan_complete=1 init_peak=0 synced=1 ");
    has(row + 1, "set_rc=0 aggregate_peak=19660800\n");

    callback_result = -EIO;
    row = call_preserving_inputs(&path, -EIO);
    has(row + 1, "set_rc=-5 ");
    callback_result = 0;

    /* 65 requests: the 65th high value cannot be called a complete raw maximum. */
    for (unsigned int i = 0; i < 64; i++) {
        peers[i].node = &target_node; peers[i].dev = &cpu4;
        peers[i].enabled = true; peers[i].tag = 12; peers[i].peak_bw = 7;
        peers[i].req_node.next = i + 1 < 64 ? &peers[i + 1] : NULL;
    }
    peers[63].peak_bw = UINT32_MAX;
    path.reqs[1].peak_bw = 7;
    target_node.peak_bw = UINT32_MAX;
    row = call_preserving_inputs(&path, 0);
    has(row, "request_peak=7 raw_peak=7 ");
    has(row, "scanned=64 enabled=64 scan_complete=0 ");
    has(row + 1, "aggregate_peak=4294967295\n");

    /* Exactly 64 requests are complete; names are bounded without changing inputs. */
    peers[62].req_node.next = NULL;
    cpu0.name = "abcdefghijklmnopqrstuvwxyz0123456789";
    target_node.peak_bw = 7;
    row = call_preserving_inputs(&path, 0);
    has(row, "request_dev=abcdefghijklmnopqrstuvwx ");
    has(row, "maximum_dev=abcdefghijklmnopqrstuvwx ");
    has(row, "scanned=64 enabled=64 scan_complete=1 ");
    CHECK(strstr(records[row], "abcdefghijklmnopqrstuvwxyz") == NULL);

    for (unsigned int i = 0; i < 128 && record_count < 256; i++)
        call_preserving_inputs(&path, 0);
    CHECK(record_count == 256);
    has(254, "phase=before units=kBps call=128 ");
    has(255, "phase=after call=128 ");
    callbacks_before = callback_count;
    previous = call_preserving_inputs(&path, 0);
    CHECK(previous == 256 && record_count == 257 && callback_count == callbacks_before + 1);
    CHECK(strcmp(records[256], "TB371FC_L3_ICC_DIAGNOSTIC_V1 "
                 "phase=budget_exhausted limit=128 complete=0\n") == 0);
    for (unsigned int i = 0; i < 8; i++) call_preserving_inputs(&path, 0);
    CHECK(record_count == 257);
    puts("l3-observer-contract-ok");
    return 0;
}
""")
            compiled = subprocess.run(
                [compiler, "-std=c11", "-O2", "-Wall", "-Wextra", "-Werror",
                 str(source), "-o", str(executable)],
                capture_output=True, text=True, timeout=30, check=False)
            self.assertEqual(compiled.returncode, 0, compiled.stderr[:4096])
            result = subprocess.run([str(executable)], capture_output=True, text=True,
                                    timeout=5, check=False)
            self.assertEqual(result.returncode, 0, result.stderr[:4096])
            self.assertEqual(result.stdout, "l3-observer-contract-ok\n")



class L3MemorySnapshotTests(unittest.TestCase):
    """Authored host contracts for capture/producer inputs, never a guest run."""

    @staticmethod
    def configured(values=None):
        selected = dict(bundle.L3_MEMORY_CONFIG if values is None else values)
        return ("\n".join(
            "# " + name + " is not set" if value == "n" else name + "=" + value
            for name, value in sorted(selected.items())) + "\n").encode()

    @staticmethod
    def source_inputs(root):
        # Only expected identities are substituted. The source reads, hashes,
        # file type checks and later retention are the production implementation.
        expected = {}
        for index, name in enumerate(bundle.L3_MEMORY_SOURCES):
            path = root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            data = ("authored debugfs dependency %d\n" % index).encode()
            path.write_bytes(data)
            expected[name] = {"bytes": len(data), "sha256": bundle.digest(data)}
        return expected

    @staticmethod
    def patch_after(data):
        return b"".join(line[1:] for line in data.splitlines(keepends=True)
                        if line[:1] in (b" ", b"+") and not line.startswith(b"+++"))

    def memory_fragment(self):
        op = bundle.L3_MEMORY_OPERATION
        data = bundle.regular_bytes(bundle.REPO / op["input"]["path"])
        bundle.check_bytes(data, op["input"], "memory observation patch")
        after = self.patch_after(data)
        start = after.index(b"/*\n * This profile changes")
        apply_start = after.index(b"static int apply_constraints(")
        opening = after.index(b"{", apply_start)
        depth, end = 1, opening + 1
        while depth:
            self.assertLess(end, len(after))
            depth += (after[end] == ord("{")) - (after[end] == ord("}"))
            end += 1
        fragment = after[start:end] + b"\n"
        self.assertEqual(bundle.digest(fragment),
                         "3862d36cd901783c7c4f1de2dbbffe8d144aef9a557018ec5fc0b9a1e88cff13")
        return data, fragment

    def test_memory_profile_is_explicit_and_preserves_old_transport_and_43_operations(self):
        original = bundle.load_recipe()
        before = copy.deepcopy(original)
        old = bundle.l3_diagnostic_recipe(original)
        new = bundle.l3_diagnostic_recipe(original, memory_snapshot=True)
        self.assertEqual(original, before)
        self.assertEqual(new["diagnostic_profile"], "icc-l3-floor-memory-snapshot-v1")
        self.assertEqual(old["diagnostic_profile"], "icc-l3-floor-observation-v1")
        self.assertEqual(old["operations"][43], bundle.L3_DIAGNOSTIC_OPERATION)
        self.assertEqual(new["operations"][43], bundle.L3_MEMORY_OPERATION)
        self.assertEqual(new["operations"][:43], old["operations"][:43])
        self.assertEqual(new["operations"][:43], before["operations"])
        self.assertEqual(bundle.digest(bundle.json_bytes(new["operations"][:43])),
                         bundle.L3_DIAGNOSTIC_ORIGINAL_OPERATIONS_SHA256)
        self.assertTrue(bundle.l3_diagnostic_selected(new))
        self.assertEqual(new["config"], before["config"])
        for profile in (None, bundle.USB_MODULE_PROFILE, bundle.QCE_HASH_MODULE_PROFILE,
                        bundle.BWMON_MODULE_PROFILE, bundle.MSM_MODULE_PROFILE):
            with self.subTest(profile=profile):
                self.assertEqual(bundle.module_filenames(new, profile),
                                 bundle.module_filenames(before, profile))
        for value in (None, 0, 1, "true"):
            with self.subTest(value=value), self.assertRaises(bundle.ContractError):
                bundle.l3_diagnostic_recipe(original, memory_snapshot=value)
        for selected in (old, new):
            with self.assertRaises(bundle.ContractError):
                bundle.l3_diagnostic_recipe(selected, memory_snapshot=True)
        for kind in ("wrong_profile", "old_patch", "extra", "short", "base", "digest"):
            bad = copy.deepcopy(new)
            if kind == "wrong_profile":
                bad["diagnostic_profile"] = "other-memory"
            elif kind == "old_patch":
                bad["operations"][43] = copy.deepcopy(bundle.L3_DIAGNOSTIC_OPERATION)
            elif kind == "extra":
                bad["operations"].append(copy.deepcopy(bad["operations"][-1]))
            elif kind == "short":
                bad["operations"].pop()
            elif kind == "base":
                bad["operations"][0]["sequence"] = 4
            else:
                bad["operations"][43]["input"]["sha256"] = "0" * 64
            with self.subTest(kind=kind), self.assertRaises(bundle.ContractError):
                bundle.l3_diagnostic_selected(bad)
        data, fragment = self.memory_fragment()
        self.assertIn(bundle.L3_MEMORY_OPERATION["input"]["path"], bundle.SOURCE_FILES)
        self.assertEqual(bundle.patch_paths(data), ["drivers/interconnect/core.c"])
        self.assertTrue(all(line.startswith(b"+") for _, line in bundle.patch_edit_lines(data)))
        old_data = bundle.regular_bytes(bundle.REPO / bundle.L3_DIAGNOSTIC_OPERATION["input"]["path"])
        bundle.check_bytes(old_data, bundle.L3_DIAGNOSTIC_OPERATION["input"], "unchanged printk patch")
        old_fragment = self.patch_after(old_data)
        memory_observer = fragment[fragment.index(b"/*\n * Finite TB371FC"):]
        # Exact old payloads, arguments, before/set/after placement and returns.
        self.assertEqual(memory_observer.replace(b"icc_l3_memory_append(", b"pr_info("),
                         old_fragment)
        self.assertNotIn(b"pr_info(", fragment)
        self.assertIn(b'"tb371fc_l3_memory_snapshot", 0400,', data)
        self.assertNotIn(b".write =", fragment)

    def test_memory_config_requires_explicit_access_and_actual_retained_sources(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory)
            expected = self.source_inputs(source)
            configured = self.configured()
            original = configured
            with patch.object(bundle, "L3_MEMORY_SOURCES", expected):
                records = []
                for phase in ("baseline", "effective"):
                    record = bundle.l3_memory_snapshot_inputs(configured, source, phase=phase)
                    records.append(record)
                    self.assertEqual(record["configuration_phase"], phase)
                    self.assertEqual(record["config"],
                                     {"bytes": len(configured), "sha256": bundle.digest(configured)})
                    self.assertEqual(record["configuration"],
                                     {name: {"present": True, "value": value}
                                      for name, value in bundle.L3_MEMORY_CONFIG.items()})
                    self.assertEqual(record["source_identities"],
                                     {name: bundle.identity(source / name) for name in expected})
                    for key in ("requested_config_change", "runtime_cmdline_checked",
                                "debugfs_mount_checked", "snapshot_capture_observed",
                                "consumer_extraction_qualified", "synchronous_console_cause_proven",
                                "physical_or_guest_qualification"):
                        self.assertIs(record[key], False)
                    self.assertEqual(record["limits"], {
                        "callback_pairs": 128, "records": 257, "request_scan": 64,
                        "payload_bytes": 73728, "record_buffer_bytes": 512,
                        "max_record_payload_bytes": 511, "snapshot_header_bytes": 256})
                self.assertEqual(configured, original)
                for name in bundle.L3_MEMORY_CONFIG:
                    for invalid in (None, "m", "0", '"y"',
                                    "n" if bundle.L3_MEMORY_CONFIG[name] == "y" else "y"):
                        values = dict(bundle.L3_MEMORY_CONFIG)
                        if invalid is None:
                            del values[name]
                        else:
                            values[name] = invalid
                        with self.subTest(name=name, invalid=invalid), self.assertRaises(bundle.ContractError):
                            bundle.l3_memory_snapshot_inputs(self.configured(values), source, phase="effective")
                with self.assertRaises(bundle.ContractError):
                    bundle.l3_memory_snapshot_inputs(
                        configured + b"CONFIG_DEBUG_FS=y\n", source, phase="baseline")
                with self.assertRaises(bundle.ContractError):
                    bundle.l3_memory_snapshot_inputs(configured, source, phase="runtime")
                target = source / next(iter(expected))
                raw = target.read_bytes()
                target.write_bytes(raw + b"changed\n")
                with self.assertRaises(bundle.ContractError):
                    bundle.l3_memory_snapshot_inputs(configured, source, phase="effective")
                target.write_bytes(raw)
                self.assertEqual(bundle.l3_memory_snapshot_inputs(
                    configured, source, phase="effective"), records[1])
                target.unlink()
                target.symlink_to(source / list(expected)[1])
                with self.assertRaises(OSError):
                    bundle.l3_memory_snapshot_inputs(configured, source, phase="effective")

    def test_memory_preflight_rechecks_config_sources_profile_and_complete_operation(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            path, producer, default = BundleContractTests().preflight(root)
            source = path.parent / "linux-6.12.114"
            sources = self.source_inputs(source)
            target_path = source / "drivers/interconnect/core.c"
            target_path.parent.mkdir(parents=True)
            target_path.write_bytes(b"authored memory core, not kernel qualification\n")
            target_path.chmod(0o640)
            operation = copy.deepcopy(bundle.L3_MEMORY_OPERATION)
            after = bundle.identity(target_path)
            operation["target_identity"]["after"] = {
                key: after[key] for key in ("bytes", "sha256")}
            baseline = path.parent / "baseline.config"
            baseline.write_bytes(self.configured())
            selected = copy.deepcopy(default)
            selected["diagnostic_profile"] = bundle.L3_MEMORY_PROFILE
            selected["baseline_config"] = bundle.identity(baseline)
            selected["operations"] = [{"sequence": i, "completed": True} for i in range(1, 44)]
            target = operation["target_identity"]
            selected["operations"].append({
                "sequence": 44, "op": "patch", "input": copy.deepcopy(operation["input"]),
                "raw_sha256": operation["input"]["sha256"],
                "effective_sha256": operation["input"]["sha256"], "completed": True,
                "target_identity": {"contract": copy.deepcopy(target),
                                    "before": {**target["before"], "mode": after["mode"]},
                                    "after": after},
                "header_map": {}, "exclude": []})
            selected["target_inventory"] = bundle.inventory(
                source, {"Makefile", "drivers/interconnect/core.c", *sources})
            selected["target_inventory_sha256"] = bundle.digest(bundle.json_bytes(selected["target_inventory"]))
            with patch.object(bundle, "L3_MEMORY_SOURCES", sources), \
                 patch.object(bundle, "L3_MEMORY_OPERATION", operation):
                selected["l3_memory_snapshot"] = bundle.l3_memory_snapshot_inputs(
                    baseline.read_bytes(), source, phase="baseline")
                bundle.write_json(path, selected)
                self.assertEqual(bundle.qualified_preflight(
                    path, producer, l3_memory_snapshot=True)[0], selected)
                for options in ({}, {"l3_diagnostic": True}, {"l3_memory_snapshot": 1},
                                {"l3_diagnostic": True, "l3_memory_snapshot": True}):
                    with self.subTest(options=options), self.assertRaises(bundle.ContractError):
                        bundle.qualified_preflight(path, producer, **options)
                for change in ("profile", "receipt", "config", "source", "phase",
                               "runtime_claim", "typed_false", "typed_presence", "operation", "target", "missing"):
                    bad = copy.deepcopy(selected)
                    if change == "profile":
                        bad["diagnostic_profile"] = bundle.L3_DIAGNOSTIC_PROFILE
                    elif change == "receipt":
                        bad["l3_memory_snapshot"]["limits"]["records"] = 258
                    elif change == "config":
                        bad["baseline_config"]["sha256"] = "0" * 64
                    elif change == "source":
                        bad["l3_memory_snapshot"]["source_identities"][next(iter(sources))]["sha256"] = "0" * 64
                    elif change == "phase":
                        bad["l3_memory_snapshot"]["configuration_phase"] = "effective"
                    elif change == "runtime_claim":
                        bad["l3_memory_snapshot"]["snapshot_capture_observed"] = True
                    elif change == "typed_false":
                        bad["l3_memory_snapshot"]["runtime_cmdline_checked"] = 0
                    elif change == "typed_presence":
                        bad["l3_memory_snapshot"]["configuration"]["CONFIG_DEBUG_FS"]["present"] = 1
                    elif change == "operation":
                        bad["operations"][-1]["completed"] = False
                    elif change == "target":
                        bad["operations"][-1]["target_identity"]["after"]["sha256"] = "0" * 64
                    else:
                        del bad["l3_memory_snapshot"]
                    bundle.write_json(path, bad)
                    with self.subTest(change=change), self.assertRaises(bundle.ContractError):
                        bundle.qualified_preflight(path, producer, l3_memory_snapshot=True)
                bundle.write_json(path, selected)
                for actual_path in (baseline, target_path, source / next(iter(sources))):
                    raw = actual_path.read_bytes()
                    actual_path.write_bytes(raw + b"late change\n")
                    with self.subTest(path=str(actual_path)), self.assertRaises(bundle.ContractError):
                        bundle.qualified_preflight(path, producer, l3_memory_snapshot=True)
                    actual_path.write_bytes(raw)
                self.assertEqual(bundle.qualified_preflight(
                    path, producer, l3_memory_snapshot=True)[0], selected)
                orphan = copy.deepcopy(default)
                orphan["l3_memory_snapshot"] = selected["l3_memory_snapshot"]
                bundle.write_json(path, orphan)
                with self.assertRaises(bundle.ContractError):
                    bundle.qualified_preflight(path, producer)

    def test_memory_cli_both_phases_mutual_exclusion_and_no_implicit_selection(self):
        from contextlib import redirect_stderr
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            inputs = {name: root / name for name in ("kernel", "toolchain", "binutils", "preflight")}
            for path in inputs.values():
                path.write_bytes(b"owned CLI fixture\n")
            for mode in ("source-check", "build"):
                argv = [mode, "--kernel-archive", str(inputs["kernel"]),
                        "--output", str(root / "output")]
                if mode == "build":
                    argv += ["--toolchain-archive", str(inputs["toolchain"]),
                             "--binutils-archive", str(inputs["binutils"]),
                             "--source-check-receipt", str(inputs["preflight"]),
                             "--qce-hash-bwmon-msm-modules"]
                name = "source_check" if mode == "source-check" else "build"
                for option, profile in (([], None),
                                        (["--l3-icc-diagnostic"], bundle.L3_DIAGNOSTIC_PROFILE),
                                        (["--l3-icc-memory-snapshot"], bundle.L3_MEMORY_PROFILE)):
                    with self.subTest(mode=mode, profile=profile), patch.object(bundle, name) as called:
                        self.assertEqual(bundle.main(argv + option), 0)
                    recipe = called.call_args.args[0]
                    self.assertEqual(recipe.get("diagnostic_profile"), profile)
                    self.assertEqual(len(recipe["operations"]), 43 if profile is None else 44)
                    if mode == "build":
                        self.assertEqual(called.call_args.kwargs,
                                         {"module_profile": bundle.MSM_MODULE_PROFILE})
                with redirect_stderr(io.StringIO()), patch.object(bundle, name) as called:
                    with self.assertRaises(SystemExit) as error:
                        bundle.main(argv + ["--l3-icc-diagnostic", "--l3-icc-memory-snapshot"])
                    self.assertEqual(error.exception.code, 2)
                    called.assert_not_called()

    def test_memory_failure_receipts_preserve_profile_without_build_or_guest_qualification(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            recipe = bundle.l3_diagnostic_recipe(bundle.load_recipe(), memory_snapshot=True)
            archive = root / "archive"
            archive.write_bytes(b"wrong authored archive, not extracted\n")
            producer = {"tracked_status": "", "commit": "authored", "tree": "authored"}
            output = root / "source"
            with patch.object(bundle, "source_identity", return_value=producer), \
                 patch.object(bundle, "extract_sources", side_effect=AssertionError("no extraction")), \
                 patch.object(bundle.Commands, "run", side_effect=AssertionError("no build")):
                with self.assertRaisesRegex(bundle.ContractError, "kernel archive identity"):
                    bundle.source_check(recipe, archive, output)
            receipt = json.loads((output / "prepared/prepared-source.json").read_bytes())
            self.assertIs(receipt["qualified_source"], False)
            self.assertEqual(receipt["diagnostic_profile"], bundle.L3_MEMORY_PROFILE)
            self.assertNotIn("l3_memory_snapshot", receipt)
            prior = {"target_inventory_sha256": "authored"}
            with patch.object(bundle, "source_identity", return_value=producer), \
                 patch.object(bundle, "qualified_preflight", return_value=(prior, {})) as preflight, \
                 patch.object(bundle, "prepare", side_effect=bundle.ContractError("authored pre-build stop")), \
                 patch.object(bundle.Commands, "run", side_effect=AssertionError("no build")):
                with self.assertRaisesRegex(bundle.ContractError, "authored pre-build stop"):
                    bundle.build(recipe, archive, root / "tools", root / "binutils", root / "preflight",
                                 root / "build", 2, module_profile=bundle.MSM_MODULE_PROFILE)
            preflight.assert_called_once_with(root / "preflight", producer, l3_memory_snapshot=True)
            receipt = json.loads((root / "build/diagnostics/build-receipt.json").read_bytes())
            self.assertIs(receipt["qualified_bundle"], False)
            self.assertIs(receipt["physical_or_guest_qualification"], False)
            self.assertEqual(receipt["diagnostic_profile"], bundle.L3_MEMORY_PROFILE)
            self.assertNotIn("l3_memory_snapshot", receipt)
            self.assertFalse((root / "build/public").exists())

    def test_memory_effective_config_gate_precedes_kernel_compilation(self):
        from contextlib import ExitStack
        for good in (False, True):
            with self.subTest(good=good), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                recipe = bundle.l3_diagnostic_recipe(bundle.load_recipe(), memory_snapshot=True)
                source = root / "authored-source"
                source.mkdir()
                sources = self.source_inputs(source)
                fixture = BundleContractTests()
                fixture.setUp()
                baseline = fixture.config() + self.configured()
                configured = baseline if good else baseline.replace(b"CONFIG_DEBUG_FS=y\n", b"")
                producer = {"tracked_status": "", "commit": "authored", "tree": "authored"}
                prior = {"target_inventory_sha256": "authored", "target_inventory": {}, "operations": []}
                output = root / "build"
                calls = []

                def prepared(*args):
                    (output / "prepared").mkdir()
                    (output / "prepared/baseline.config").write_bytes(baseline)
                    bundle.write_json(output / "prepared/full-source-inventory.json", {})
                    return source, {"target_inventory": {}, "operations": []}

                def command(_commands, argv, **kwargs):
                    calls.append([str(value) for value in argv])
                    if argv[-1] == "olddefconfig":
                        (output / "out/.config").write_bytes(configured)
                        return b""
                    if str(argv[-1]).endswith("scripts/tools-support-relr.sh"):
                        raise bundle.ContractError("authored stop after memory gate")
                    raise AssertionError("kernel/module command must not run")

                # Existing source/tool/config gates are explicitly inert here.
                # The new effective-config/source gate and receipt/cleanup are real.
                with ExitStack() as stack:
                    for name, value in (
                        ("source_identity", producer), ("qualified_preflight", (prior, {})),
                        ("qualify_config_sources", {}), ("qualify_config", {}),
                        ("qualify_selected_tool_config", {}),
                        ("toolchain", ("authored-", {"tools": {"host_gcc": {"path": "authored-host"}}})),
                        ("build_binutils", ([], {
                            "cc_argv": ["authored-cc"],
                            "selected_tools": {name: {"path": "authored-" + name}
                                               for name in ("ld", "nm", "objcopy")}})),
                    ):
                        stack.enter_context(patch.object(bundle, name, return_value=value))
                    stack.enter_context(patch.object(bundle, "L3_MEMORY_SOURCES", sources))
                    stack.enter_context(patch.object(bundle, "prepare", side_effect=prepared))
                    stack.enter_context(patch.object(bundle.Commands, "run", new=command))
                    stack.enter_context(redirect_stdout(io.StringIO()))
                    with self.assertRaisesRegex(
                            bundle.ContractError, "authored stop after memory gate" if good
                            else "explicit unchanged debugfs"):
                        bundle.build(recipe, root / "kernel", root / "tools", root / "binutils",
                                     root / "preflight", output, 2)
                self.assertEqual(calls[0][-1], "olddefconfig")
                self.assertEqual(len(calls), 2 if good else 1)
                self.assertFalse(any("Image" in row or "modules" in row for row in calls))
                receipt = json.loads((output / "diagnostics/build-receipt.json").read_bytes())
                self.assertIs(receipt["qualified_bundle"], False)
                self.assertIs(receipt["physical_or_guest_qualification"], False)
                self.assertEqual("l3_memory_snapshot" in receipt, good)
                self.assertIs(receipt["private_key_removed"], True)
                if good:
                    self.assertEqual(receipt["l3_memory_snapshot"]["configuration_phase"], "effective")
                    self.assertIs(receipt["l3_memory_snapshot"]["snapshot_capture_observed"], False)
                self.assertFalse((output / "public").exists())

    def test_memory_actual_c_capture_snapshot_lifetime_and_failure_boundaries(self):
        import shutil
        compiler = shutil.which("cc")
        self.assertIsNotNone(compiler, "memory snapshot host contract requires cc, no skip")
        _, fragment = self.memory_fragment()
        # Actual kernel patch functions; only host allocation/lock/VFS/list/OF
        # and provider interfaces are symbolic. No kernel ABI, boot, mount,
        # console timing, cross-CPU scheduler or original timeout is exercised.
        prefix = r"""
#include <stdbool.h>
#include <stdint.h>
#include <stddef.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <errno.h>
#include <limits.h>

typedef uint32_t u32;
typedef long ssize_t;
typedef long long loff_t;
#define __user
#define __printf(a, b) __attribute__((format(printf, a, b)))
#define GFP_KERNEL 0
#define THIS_MODULE NULL

static void check(int value, int line)
{
    if (!value) {
        fprintf(stderr, "L3 memory fixture failed at line %d\n", line);
        exit(72);
    }
}
#define CHECK(value) check(!!(value), __LINE__)

struct inode { int unused; };
struct file { void *private_data; };
struct file_operations {
    void *owner;
    int (*open)(struct inode *, struct file *);
    ssize_t (*read)(struct file *, char *, size_t, loff_t *);
    loff_t (*llseek)(struct file *, loff_t, int);
    int (*release)(struct inode *, struct file *);
    void *write;
};
static int icc_bw_lock;
static bool synced_state, synchronize_after_unlock;
static bool fail_allocation, busy_lock, fail_read;
static unsigned int allocations, frees, lock_attempts, read_calls, opens;
static void *kvzalloc(size_t bytes, int flags)
{
    void *result;
    (void)flags;
    CHECK(!icc_bw_lock);
    if (fail_allocation)
        return NULL;
    result = calloc(1, bytes);
    CHECK(result != NULL);
    allocations++;
    return result;
}
static void kvfree(void *pointer)
{
    CHECK(!icc_bw_lock);
    if (pointer) {
        frees++;
        free(pointer);
    }
}
static int mutex_trylock(int *lock)
{
    CHECK(lock == &icc_bw_lock);
    lock_attempts++;
    if (busy_lock || *lock)
        return 0;
    *lock = 1;
    return 1;
}
static void mutex_unlock(int *lock)
{
    CHECK(lock == &icc_bw_lock && *lock == 1);
    *lock = 0;
    /* Simulate a later sync callback only after this open released the lock. */
    if (synchronize_after_unlock) {
        synced_state = true;
        synchronize_after_unlock = false;
    }
}
static int scnprintf(char *buffer, size_t size, const char *format, ...)
{
    va_list args;
    int count;
    CHECK(!icc_bw_lock);
    va_start(args, format);
    count = vsnprintf(buffer, size, format, args);
    va_end(args);
    CHECK(count >= 0 && (size_t)count < size);
    return count;
}
static int nonseekable_open(struct inode *inode, struct file *file)
{
    (void)inode;
    CHECK(!icc_bw_lock && file->private_data);
    opens++;
    return 0;
}
static loff_t noop_llseek(struct file *file, loff_t offset, int whence)
{
    (void)file; (void)offset; (void)whence;
    return 0;
}
static ssize_t simple_read_from_buffer(char *target, size_t count, loff_t *position,
                                      const void *source, size_t available)
{
    CHECK(!icc_bw_lock);
    read_calls++;
    if (fail_read)
        return -EFAULT;
    if (*position < 0)
        return -EINVAL;
    if ((unsigned long long)*position >= available)
        return 0;
    if (count > available - (size_t)*position)
        count = available - (size_t)*position;
    memcpy(target, (const char *)source + *position, count);
    *position += count;
    return (ssize_t)count;
}
struct icc_req;
struct icc_node;
struct hlist_head { struct icc_req *first; };
struct hlist_node { struct icc_req *next; };
struct device_node { const char *compatible; };
struct device { const char *name; struct device_node *of_node; };
struct icc_provider {
    struct device *dev;
    int (*set)(struct icc_node *, struct icc_node *);
    int (*aggregate)(struct icc_node *, u32, u32, u32, u32 *, u32 *);
    bool inter_set;
};
struct icc_node {
    int id;
    struct icc_provider *provider;
    struct hlist_head req_list;
    u32 avg_bw, peak_bw, init_avg, init_peak;
};
struct icc_req {
    struct icc_node *node;
    struct device *dev;
    bool enabled;
    u32 tag, avg_bw, peak_bw;
    struct hlist_node req_node;
};
struct icc_path { int num_nodes; struct icc_req reqs[2]; };
#define hlist_for_each_entry(pos, head, member) \
    for ((pos) = (head)->first; (pos); (pos) = (pos)->member.next)
static unsigned int aggregate_calls;
static int of_device_is_compatible(const struct device_node *node, const char *compatible)
{
    return node && strcmp(node->compatible, compatible) == 0;
}
static const char *dev_name(const struct device *dev) { return dev->name; }
static int icc_std_aggregate(struct icc_node *node, u32 tag, u32 avg, u32 peak,
                             u32 *aggregate_avg, u32 *aggregate_peak)
{
    (void)node; (void)tag; (void)avg; (void)peak; (void)aggregate_avg; (void)aggregate_peak;
    aggregate_calls++;
    return 0;
}
"""
        suffix = r"""
static struct device_node provider_node = { "qcom,sm8250-epss-l3" };
static struct device provider_dev = { "l3", &provider_node };
static struct device cpu0 = { "cpu0", NULL }, cpu4 = { "cpu4", NULL };
static struct icc_node source_node, target_node;
static struct icc_req peers[64];
static struct icc_path path;
static int callback_result;
static unsigned int callbacks, callback_records;
static int provider_set(struct icc_node *source, struct icc_node *target)
{
    CHECK(icc_bw_lock && source == &source_node && target == &target_node);
    callbacks++;
    callback_records = icc_l3_memory.records;
    return callback_result;
}
static struct icc_provider provider = {
    &provider_dev, provider_set, icc_std_aggregate, false
};
static void setup(void)
{
    path.num_nodes = 2;
    source_node.id = 10000;
    target_node.id = 10001;
    source_node.provider = target_node.provider = &provider;
    target_node.peak_bw = target_node.init_peak = 2147483647u;
    path.reqs[0].node = &source_node;
    path.reqs[1] = (struct icc_req) {
        .node = &target_node, .dev = &cpu0, .enabled = true,
        .tag = 11, .peak_bw = 19660800, .req_node = { &peers[0] }
    };
    peers[0] = (struct icc_req) {
        .node = &target_node, .dev = &cpu4, .enabled = true,
        .tag = 12, .peak_bw = 7
    };
    target_node.req_list.first = &path.reqs[1];
    CHECK(icc_l3_memory_fops.open == icc_l3_memory_open);
    CHECK(icc_l3_memory_fops.read == icc_l3_memory_read);
    CHECK(icc_l3_memory_fops.release == icc_l3_memory_release);
    CHECK(icc_l3_memory_fops.write == NULL);
}
static unsigned int run_call(int expected, unsigned int expected_records)
{
    struct icc_node original_src = source_node, original_dst = target_node;
    struct icc_path original_path = path;
    struct icc_req original_peers[64];
    unsigned int prior_bytes = icc_l3_memory.bytes;
    unsigned int prior_records = icc_l3_memory.records;
    unsigned int prior_calls = callbacks, prior_allocations = allocations;
    memcpy(original_peers, peers, sizeof(peers));
    CHECK(!icc_bw_lock);
    icc_bw_lock = 1;
    CHECK(apply_constraints(&path) == expected);
    CHECK(icc_bw_lock == 1);
    icc_bw_lock = 0;
    CHECK(callbacks == prior_calls + 1);
    CHECK(icc_l3_memory.records == prior_records + expected_records);
    if (expected_records == 2)
        CHECK(callback_records == prior_records + 1);
    CHECK(allocations == prior_allocations && aggregate_calls == 0);
    CHECK(memcmp(&original_src, &source_node, sizeof(source_node)) == 0);
    CHECK(memcmp(&original_dst, &target_node, sizeof(target_node)) == 0);
    CHECK(memcmp(&original_path, &path, sizeof(path)) == 0);
    CHECK(memcmp(original_peers, peers, sizeof(peers)) == 0);
    return prior_bytes;
}
static void contains(unsigned int offset, const char *text)
{
    CHECK(offset < icc_l3_memory.bytes);
    CHECK(strstr(icc_l3_memory.data + offset, text) != NULL);
}
static size_t read_snapshot(struct file *file, char *output, size_t capacity)
{
    loff_t position = 0;
    size_t total = 0;
    unsigned int locks = lock_attempts;
    for (;;) {
        ssize_t got;
        CHECK(total + 17 < capacity);
        got = icc_l3_memory_read(file, output + total, 17, &position);
        CHECK(got >= 0 && got <= 17);
        if (!got)
            break;
        total += got;
    }
    output[total] = '\0';
    CHECK(lock_attempts == locks);
    return total;
}
static void capture_case(void)
{
    unsigned int offset, prior_callbacks;
    source_node.id = 9999;
    for (unsigned int i = 0; i < 200; i++)
        run_call(0, 0);
    source_node.id = 10000;
    provider_node.compatible = "authored,other";
    for (unsigned int i = 0; i < 200; i++)
        run_call(0, 0);
    provider_node.compatible = "qcom,sm8250-epss-l3";
    offset = run_call(0, 2);
    CHECK(offset == 0);
    CHECK(strcmp(icc_l3_memory.data,
        "TB371FC_L3_ICC_DIAGNOSTIC_V1 phase=before units=kBps "
        "call=1 src=10000 dst=10001 request_dev=cpu0 request_tag=11 "
        "request_enabled=1 request_peak=19660800 raw_peak=19660800 "
        "maximum_dev=cpu0 maximum_tag=11 scanned=2 enabled=2 "
        "scan_complete=1 init_peak=2147483647 synced=0 aggregate_peak=2147483647\n"
        "TB371FC_L3_ICC_DIAGNOSTIC_V1 phase=after "
        "call=1 src=10000 dst=10001 set_rc=0 aggregate_peak=2147483647\n") == 0);
    callback_result = -EIO;
    offset = run_call(-EIO, 2);
    contains(offset, "phase=after call=2 src=10000 dst=10001 set_rc=-5 ");
    callback_result = 0;
    for (unsigned int i = 0; i < 64; i++) {
        peers[i] = (struct icc_req) {
            .node = &target_node, .dev = &cpu4, .enabled = true,
            .tag = 12, .peak_bw = 7,
            .req_node = { i + 1 < 64 ? &peers[i + 1] : NULL }
        };
    }
    path.reqs[1].peak_bw = 7;
    peers[63].peak_bw = UINT32_MAX;
    offset = run_call(0, 2);
    contains(offset, "raw_peak=7 maximum_dev=cpu0 maximum_tag=11 scanned=64 enabled=64 scan_complete=0 ");
    peers[62].req_node.next = NULL;
    cpu0.name = "abcdefghijklmnopqrstuvwxyz0123456789";
    offset = run_call(0, 2);
    contains(offset, "request_dev=abcdefghijklmnopqrstuvwx ");
    contains(offset, "maximum_dev=abcdefghijklmnopqrstuvwx ");
    contains(offset, "scanned=64 enabled=64 scan_complete=1 ");
    CHECK(strstr(icc_l3_memory.data + offset, "abcdefghijklmnopqrstuvwxyz") == NULL);
    while (icc_l3_memory.records < 256)
        run_call(0, 2);
    CHECK(icc_l3_memory.records == 256 && !icc_l3_memory.failed);
    offset = run_call(0, 1);
    CHECK(strcmp(icc_l3_memory.data + offset,
        "TB371FC_L3_ICC_DIAGNOSTIC_V1 phase=budget_exhausted limit=128 complete=0\n") == 0);
    prior_callbacks = callbacks;
    for (unsigned int i = 0; i < 12; i++)
        run_call(0, 0);
    CHECK(callbacks == prior_callbacks + 12 && icc_l3_memory.records == 257);
    CHECK(!icc_l3_memory.failed && icc_l3_memory.bytes <= 60617);
    CHECK(allocations == 0 && frees == 0 && lock_attempts == 0 && read_calls == 0);
}
static void snapshot_case(void)
{
    struct inode inode = {0};
    struct file first = {0}, later = {0}, unavailable = {0};
    char one[ICC_L3_MEMORY_BYTES + 512], same[ICC_L3_MEMORY_BYTES + 512];
    size_t length, again;
    loff_t position = 0;
    unsigned int before_allocations, before_frees, before_locks;
    CHECK(icc_l3_memory_open(&inode, &first) == 0);
    length = read_snapshot(&first, one, sizeof(one));
    CHECK(strcmp(one, "TB371FC_L3_ICC_MEMORY_SNAPSHOT_V2 "
        "records=0 bytes=0 capture_failed=0 synced_at_open=0\n") == 0);
    CHECK(icc_l3_memory_release(&inode, &first) == 0 && first.private_data == NULL);
    CHECK(icc_l3_memory.records == 0 && allocations == frees);

    /* A capture-boundary unit case, not recovery from a blocked callback. */
    icc_bw_lock = 1;
    CHECK(icc_l3_diagnostic_before(&source_node, &path.reqs[1]) == 1);
    icc_bw_lock = 0;
    CHECK(icc_l3_memory.records == 1 && callbacks == 0);
    CHECK(icc_l3_memory_open(&inode, &first) == 0);
    length = read_snapshot(&first, one, sizeof(one));
    CHECK(strstr(one, "records=1 ") && strstr(one, "phase=before "));
    CHECK(strstr(one, "phase=after ") == NULL);
    cpu0.name = "changed-after-capture";
    run_call(0, 2);
    busy_lock = true;
    again = read_snapshot(&first, same, sizeof(same));
    CHECK(again == length && memcmp(one, same, length) == 0);
    CHECK(strstr(same, "request_dev=cpu0 ") && !strstr(same, "changed-after-capture"));
    before_allocations = allocations; before_frees = frees; before_locks = lock_attempts;
    CHECK(icc_l3_memory_open(&inode, &unavailable) == -EAGAIN);
    CHECK(unavailable.private_data == NULL && !icc_bw_lock);
    CHECK(allocations == before_allocations + 1 && frees == before_frees + 1);
    CHECK(lock_attempts == before_locks + 1);
    busy_lock = false;
    fail_allocation = true;
    before_locks = lock_attempts;
    CHECK(icc_l3_memory_open(&inode, &unavailable) == -ENOMEM);
    CHECK(unavailable.private_data == NULL && lock_attempts == before_locks);
    fail_allocation = false;
    CHECK(icc_l3_memory_open(&inode, &later) == 0);
    read_snapshot(&later, same, sizeof(same));
    CHECK(strstr(same, "records=3 ") && strstr(same, "changed-after-capture"));
    CHECK(strstr(same, "phase=after call=1 ") == NULL);
    CHECK(strstr(same, "phase=after call=2 ") != NULL);
    fail_read = true;
    CHECK(icc_l3_memory_read(&first, same, sizeof(same), &position) == -EFAULT);
    CHECK(position == 0);
    fail_read = false;
    again = read_snapshot(&first, same, sizeof(same));
    CHECK(again == length && memcmp(one, same, length) == 0);
    CHECK(icc_l3_memory_release(&inode, &later) == 0);
    CHECK(icc_l3_memory_release(&inode, &first) == 0);
    CHECK(allocations == frees && icc_l3_memory.records == 3);
}
static void synced_at_open_case(void)
{
    struct inode inode = {0};
    struct file first = {0}, later = {0};
    char before[ICC_L3_MEMORY_BYTES + 512], after[ICC_L3_MEMORY_BYTES + 512];
    char again[ICC_L3_MEMORY_BYTES + 512];
    size_t before_bytes, after_bytes;
    unsigned int records, bytes;

    run_call(0, 2);
    records = icc_l3_memory.records;
    bytes = icc_l3_memory.bytes;
    CHECK(!synced_state);
    synchronize_after_unlock = true;
    CHECK(icc_l3_memory_open(&inode, &first) == 0);
    CHECK(synced_state && !synchronize_after_unlock && !icc_bw_lock);
    before_bytes = read_snapshot(&first, before, sizeof(before));
    /* The real open must format its locked local, not reread the global. */
    CHECK(strstr(before, "capture_failed=0 synced_at_open=0\n") != NULL);
    CHECK(icc_l3_memory.records == records && icc_l3_memory.bytes == bytes);

    CHECK(icc_l3_memory_open(&inode, &later) == 0);
    after_bytes = read_snapshot(&later, after, sizeof(after));
    CHECK(strstr(after, "capture_failed=0 synced_at_open=1\n") != NULL);
    CHECK(before_bytes == after_bytes);
    CHECK(strcmp(strchr(before, '\n') + 1, strchr(after, '\n') + 1) == 0);
    CHECK(icc_l3_memory.records == records && icc_l3_memory.bytes == bytes);

    run_call(0, 2);
    CHECK(read_snapshot(&first, again, sizeof(again)) == before_bytes);
    CHECK(memcmp(again, before, before_bytes) == 0);
    CHECK(read_snapshot(&later, again, sizeof(again)) == after_bytes);
    CHECK(memcmp(again, after, after_bytes) == 0);
    CHECK(icc_l3_memory_release(&inode, &first) == 0);
    CHECK(icc_l3_memory_release(&inode, &later) == 0);
    CHECK(allocations == frees);
}
static void capacity_case(void)
{
    struct inode inode = {0};
    struct file file = {0};
    char oversized[600], result[ICC_L3_MEMORY_BYTES + 512];
    unsigned int bytes, records;
    run_call(0, 2);
    bytes = icc_l3_memory.bytes; records = icc_l3_memory.records;
    memset(oversized, 'x', sizeof(oversized));
    oversized[sizeof(oversized) - 2] = '\n';
    oversized[sizeof(oversized) - 1] = '\0';
    icc_bw_lock = 1;
    icc_l3_memory_append("%s", oversized);
    icc_bw_lock = 0;
    CHECK(icc_l3_memory.failed && icc_l3_memory.bytes == bytes && icc_l3_memory.records == records);
    callback_result = -EIO;
    run_call(-EIO, 0);
    CHECK(icc_l3_memory_open(&inode, &file) == 0);
    read_snapshot(&file, result, sizeof(result));
    CHECK(strstr(result, "records=2 ") && strstr(result, "capture_failed=1 synced_at_open=0\n"));
    CHECK(icc_l3_memory_release(&inode, &file) == 0);
    CHECK(allocations == frees);
}
static void record_limit_case(void)
{
    struct inode inode = {0};
    struct file file = {0};
    char result[ICC_L3_MEMORY_BYTES + 512];
    unsigned int bytes;
    icc_bw_lock = 1;
    for (unsigned int i = 0; i < 257; i++)
        icc_l3_memory_append("authored record %u\n", i);
    bytes = icc_l3_memory.bytes;
    CHECK(icc_l3_memory.records == 257 && !icc_l3_memory.failed);
    icc_l3_memory_append("record 258 must not commit\n");
    CHECK(icc_l3_memory.failed && icc_l3_memory.bytes == bytes && icc_l3_memory.records == 257);
    icc_bw_lock = 0;
    CHECK(icc_l3_memory_open(&inode, &file) == 0);
    read_snapshot(&file, result, sizeof(result));
    CHECK(strstr(result, "records=257 ") && strstr(result, "capture_failed=1 synced_at_open=0\n"));
    CHECK(!strstr(result, "record 258"));
    CHECK(icc_l3_memory_release(&inode, &file) == 0);
    CHECK(allocations == frees);
}
static void byte_limit_case(void)
{
    struct inode inode = {0};
    struct file file = {0};
    char line[512], result[ICC_L3_MEMORY_BYTES + 512];
    unsigned int committed = 0, bytes;
    memset(line, 'x', sizeof(line));
    line[510] = '\n';
    line[511] = '\0';
    icc_bw_lock = 1;
    while (ICC_L3_MEMORY_BYTES - icc_l3_memory.bytes >= 511) {
        icc_l3_memory_append("%s", line);
        committed++;
    }
    bytes = icc_l3_memory.bytes;
    CHECK(committed == 144 && icc_l3_memory.records == 144 && bytes == 73584);
    CHECK(!icc_l3_memory.failed);
    icc_l3_memory_append("%s", line);
    CHECK(icc_l3_memory.failed && icc_l3_memory.bytes == bytes && icc_l3_memory.records == committed);
    icc_bw_lock = 0;
    CHECK(icc_l3_memory_open(&inode, &file) == 0);
    read_snapshot(&file, result, sizeof(result));
    CHECK(strstr(result, "records=144 bytes=73584 capture_failed=1 synced_at_open=0\n"));
    CHECK(icc_l3_memory_release(&inode, &file) == 0);
    /* Corrupt counters are not copied beyond either bound by open. */
    icc_l3_memory.bytes = ICC_L3_MEMORY_BYTES + 1;
    CHECK(icc_l3_memory_open(&inode, &file) == -EIO && file.private_data == NULL);
    icc_l3_memory.bytes = bytes;
    icc_l3_memory.records = ICC_L3_MEMORY_RECORDS + 1;
    CHECK(icc_l3_memory_open(&inode, &file) == -EIO && file.private_data == NULL);
    CHECK(allocations == frees && !icc_bw_lock);
}
static void embedded_lf_case(void)
{
    struct inode inode = {0};
    struct file file = {0};
    char result[ICC_L3_MEMORY_BYTES + 512];
    cpu0.name = "cpu\ninjected";
    run_call(0, 0);
    CHECK(callbacks == 1 && icc_l3_memory.failed);
    CHECK(icc_l3_memory.records == 0 && icc_l3_memory.bytes == 0);
    CHECK(icc_l3_memory_open(&inode, &file) == 0);
    read_snapshot(&file, result, sizeof(result));
    CHECK(strcmp(result, "TB371FC_L3_ICC_MEMORY_SNAPSHOT_V2 "
        "records=0 bytes=0 capture_failed=1 synced_at_open=0\n") == 0);
    CHECK(icc_l3_memory_release(&inode, &file) == 0);
    CHECK(allocations == frees);
}
static void maximum_header_case(void)
{
    struct inode inode = {0};
    struct file file = {0};
    char line[288], result[ICC_L3_MEMORY_BYTES + 512];
    icc_bw_lock = 1;
    for (unsigned int i = 0; i < 257; i++) {
        unsigned int length = i < 31 ? 286 : 287;
        memset(line, 'x', sizeof(line));
        line[length - 1] = '\n';
        line[length] = '\0';
        icc_l3_memory_append("%s", line);
    }
    CHECK(icc_l3_memory.records == 257 && icc_l3_memory.bytes == 73728 && !icc_l3_memory.failed);
    icc_l3_memory_append("beyond both limits\n");
    CHECK(icc_l3_memory.failed && icc_l3_memory.records == 257 && icc_l3_memory.bytes == 73728);
    icc_bw_lock = 0;
    CHECK(icc_l3_memory_open(&inode, &file) == 0);
    CHECK(read_snapshot(&file, result, sizeof(result)) == 92 + 73728);
    CHECK(strncmp(result, "TB371FC_L3_ICC_MEMORY_SNAPSHOT_V2 "
        "records=257 bytes=73728 capture_failed=1 synced_at_open=0\n", 92) == 0);
    CHECK(icc_l3_memory_release(&inode, &file) == 0);
    CHECK(allocations == frees);
}
int main(int argc, char **argv)
{
    CHECK(argc == 2);
    setup();
    if (!strcmp(argv[1], "capture"))
        capture_case();
    else if (!strcmp(argv[1], "snapshot"))
        snapshot_case();
    else if (!strcmp(argv[1], "synced-at-open"))
        synced_at_open_case();
    else if (!strcmp(argv[1], "capacity"))
        capacity_case();
    else if (!strcmp(argv[1], "record-limit"))
        record_limit_case();
    else if (!strcmp(argv[1], "byte-limit"))
        byte_limit_case();
    else if (!strcmp(argv[1], "embedded-lf"))
        embedded_lf_case();
    else if (!strcmp(argv[1], "maximum-header"))
        maximum_header_case();
    else
        CHECK(false);
    puts("l3-memory-host-contract-ok");
    return 0;
}
"""
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "l3-memory.c"
            executable = Path(directory) / "l3-memory"
            source.write_text(prefix + fragment.decode() + suffix)
            compiled = subprocess.run(
                [compiler, "-std=c11", "-O2", "-Wall", "-Wextra", "-Werror",
                 str(source), "-o", str(executable)],
                capture_output=True, text=True, timeout=30, check=False)
            self.assertEqual(compiled.returncode, 0, compiled.stderr[:4096])
            for case in ("capture", "snapshot", "synced-at-open", "capacity", "record-limit", "byte-limit",
                         "embedded-lf", "maximum-header"):
                with self.subTest(case=case):
                    result = subprocess.run(
                        [str(executable), case], capture_output=True, text=True,
                        timeout=5, check=False)
                    self.assertEqual(result.returncode, 0, result.stderr[:4096])
                    self.assertEqual(result.stdout, "l3-memory-host-contract-ok\n")



class VenusCoreDeliveryTests(unittest.TestCase):
    """Owned files and explicit command/source stubs, never kernel or probe proof."""

    HELPER = "kernel/drivers/media/authored/venus-buffer-helper.ko"
    EXTRA = "kernel/drivers/media/authored/venus-extra.ko"

    def setUp(self):
        self.msm = MsmModuleProfileTests()
        self.msm.setUp()
        self.recipe = bundle.l3_diagnostic_recipe(self.msm.recipe, memory_snapshot=True)

    def fixture(self, directory, extra=False):
        root = Path(directory).resolve()
        f = self.msm.installed_fixture(root)
        f.update({"root": root, "recipe": copy.deepcopy(self.recipe), "tool_calls": [],
                  "on_command": None, "extra_dep_rows": {}})
        for relative in (bundle.VENUS_ROOT, self.HELPER, *((self.EXTRA,) if extra else ())):
            path = f["module_root"] / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(MsmInstalledDiagnosticTests.signed_fixture(path.name))
            path.chmod(0o644)
            f["paths"][path.name] = relative
        f["depends"].update({
            "venus-core.ko": ["mdt_loader", "venus_buffer_helper"],
            "venus-buffer-helper.ko": ["v4l2_cci"],
        })
        if extra:
            f["depends"]["venus-buffer-helper.ko"].append("venus_extra")
            f["depends"]["venus-extra.ko"] = []
        f["dep_extra"] = {
            "msm.ko": ["drm_panel_orientation_quirks"],
            "venus-core.ko": ["v4l2_cci"],
        }
        f["tools"] = {"tools": {}}
        for name in ("modinfo", "openssl"):
            path = root / "tools" / name
            path.parent.mkdir(exist_ok=True)
            path.write_bytes(b"AUTHORED_TOOL_BOUNDARY_NOT_EXECUTED:" + name.encode())
            path.chmod(0o755)
            f["tools"]["tools"]["host_" + name] = {"path": str(path), **bundle.identity(path)}
        self.write_dep(f)

        def run(argv):
            args = [str(value) for value in argv]
            f["commands"].calls.append(args)
            result = None
            if Path(args[0]).name == "modinfo":
                self.assertEqual(args[1], "-F")
                self.assertEqual(len(args), 4)
                name = Path(args[3]).name
                expected = f["module_root"] / f["paths"][name]
                self.assertEqual(Path(args[3]).read_bytes(), expected.read_bytes())
                info = {
                    "name": bundle.normalized_module(name[:-3]),
                    "vermagic": f["recipe"]["config"]["new_release"] + " SMP preempt mod_unload aarch64",
                    "depends": ",".join(f["depends"].get(name, [])),
                    "sig_id": "PKCS#7", "sig_hashalgo": "sha512",
                    "signer": "AUTHORED_CMS_STUB_NOT_CRYPTO_PROOF", "sig_key": "AA:BB",
                }
                result = (info[args[2]] + "\n").encode()
            elif args[1:3] == ["cms", "-verify"]:
                self.assertIn("-nointern", args)
                self.assertIn("-noverify", args)
                self.assertEqual(args[-2:], ["-out", "/dev/null"])
                result = b""
            if f["on_command"] is not None:
                result = f["on_command"](args, result)
            if result is None:
                raise AssertionError("unexpected authored tool boundary")
            return result

        def bounded(argv, env, deadline, state, kind, stdout_limit):
            bundle.msm_deadline(deadline)
            bundle.require(state["count"] < bundle.MSM_LIMITS["commands"], "msm.command_limit")
            state["count"] += 1
            f["tool_calls"].append((kind, [str(value) for value in argv]))
            result = run(argv)
            bundle.require(len(result) <= stdout_limit, "msm.command_output")
            state["last"] = {"kind": kind, "exit_code": 0, "started": True,
                             "outputs_complete": True}
            return result

        f["commands"].run, f["bounded"] = run, bounded
        return f

    @staticmethod
    def write_dep(f):
        by_name = {bundle.normalized_module(name[:-3]): path for name, path in f["paths"].items()}
        rows = []
        for name, relative in f["paths"].items():
            edges = f["depends"].get(name, []) + f["dep_extra"].get(name, [])
            rows.append(relative + ": " + " ".join(
                by_name.get(bundle.normalized_module(value), "kernel/" + value + ".ko")
                for value in edges) + "\n")
        for path, targets in f["extra_dep_rows"].items():
            rows.append(path + ": " + " ".join(targets) + "\n")
        (f["module_root"] / "modules.dep").write_text("".join(rows))

    def discover(self, f):
        with patch.object(bundle, "msm_command", side_effect=f["bounded"]):
            result = bundle.discover_venus_core(
                f["recipe"], f["root"], f["tools"], bundle.clean_environment(f["recipe"]))
        self.assertEqual(list(f["root"].glob("icc-venus-discovery-*")), [])
        return result

    def qualify(self, f, selection):
        with patch.object(bundle, "input_bytes", return_value=f["history"]):
            return bundle.qualify_modules(
                f["recipe"], f["installed"], f["public"], f["scratch"],
                f["commands"], f["certificate"], module_profile=bundle.VENUS_MODULE_PROFILE,
                resolved_selection=selection)

    def receipt(self, f, selection, retained, records, closure):
        baseline, configured = self.msm.configs()
        before, after = bundle.parse_config(baseline), bundle.parse_config(configured)
        for values in (before, after):
            values["CONFIG_VIDEO_QCOM_VENUS"] = "m"
            values.update(bundle.L3_MEMORY_CONFIG)
        baseline = self.msm.fixtures.qce_canonical_config(before)
        configured = self.msm.fixtures.qce_canonical_config(after)
        builtin = "".join(path + "\n" for path in
                          f["recipe"]["qce_hash_profile"]["builtin_objects"]).encode()
        # Only the test's owned baseline identity is substituted; no private baseline is read.
        f["recipe"]["baseline"]["ikconfig"] = {"bytes": len(baseline), "sha256": bundle.digest(baseline)}
        fixed_sources = {path: {**ident, "mode": "0644"} for path, ident in bundle.VENUS_SOURCES.items()}
        record = {
            "module_profile": bundle.VENUS_MODULE_PROFILE,
            "diagnostic_profile": bundle.L3_MEMORY_PROFILE,
            "modules": records, "dependency_closure": closure,
            "config_dependency_sources": {"fixed_sources": fixed_sources},
            "qce_hash_inputs": bundle.qualify_qce_hash_builtin(
                configured, builtin, f["recipe"], module_profile=bundle.MSM_MODULE_PROFILE),
            "bwmon_inputs": bundle.qualify_bwmon_inputs(
                baseline, configured, builtin, f["recipe"], module_profile=bundle.MSM_MODULE_PROFILE),
            "msm_inputs": bundle.qualify_msm_inputs(
                baseline, configured, builtin, f["recipe"], records[:28]),
        }
        record["venus_core_inputs"] = bundle.qualify_venus_core_inputs(
            baseline, configured, builtin, f["recipe"], records, selection, closure, fixed_sources)
        bundle.venus_rebind_receipts(f["recipe"], record, selection["resolved_modules"])
        record["venus_core_inputs"]["final_installed_retention"] = bundle.verify_venus_retained(
            f["root"], retained)
        for leaf, data in (("config", configured), ("modules.builtin", builtin)):
            (f["public"] / leaf).write_bytes(data)
            (f["public"] / leaf).chmod(0o644)
        record["public_files"] = bundle.inventory(f["public"])
        f.update({"baseline": baseline, "configured": configured, "builtin": builtin, "record": record})
        self.assertEqual(bundle.venus_sealed_names(f["recipe"], record), selection["resolved_modules"])
        return record

    def seal_for_msm_diagnostic(self, f, record):
        (f["root"] / "diagnostics").mkdir()
        (f["root"] / "out/certs").mkdir(parents=True)
        certificate = b"AUTHORED_NEW_CERTIFICATE_" + b"X" * 300
        (f["root"] / "out/certs/signing_key.x509").write_bytes(certificate)
        for leaf, data in {
            "Image": b"AUTHORED_IMAGE_" + certificate + b"_END",
            "signing-certificate.der": certificate,
            "Module.symvers": b"owned symbols\n", "modules.order": b"owned modules order\n",
        }.items():
            (f["public"] / leaf).write_bytes(data)
            (f["public"] / leaf).chmod(0o644)
        producer = {"commit": "a" * 40, "tree": "b" * 40,
                    "tracked_status": "", "files": {"authored": "not actual producer qualification"}}
        record.update({
            "schema": "tb371fc-icc-kernel-bundle-v1", "qualified_bundle": True,
            "private_key_removed": True, "producer": producer,
            "key_policy": {"new_default_kbuild_key": True,
                           "public_certificate_in_Image_once": True, "private_key_uploaded": False},
            "kernel_release": f["recipe"]["config"]["new_release"], "toolchain": f["tools"],
            "generated_certificate": bundle.identity(f["root"] / "out/certs/signing_key.x509"),
            "public_files": bundle.inventory(f["public"]),
        })
        raw = bundle.json_bytes(record)
        (f["public"] / "bundle.json").write_bytes(raw)
        (f["root"] / "diagnostics/build-receipt.json").write_bytes(raw)
        f.update({"producer": producer, "certificate_der": certificate})

    def inspect(self, f):
        original = f["bounded"]
        def commands(argv, env, deadline, state, kind, stdout_limit):
            if kind == "certificate-pem":
                self.assertEqual(Path(argv[argv.index("-in") + 1]).read_bytes(), f["certificate_der"])
                Path(argv[argv.index("-out") + 1]).write_bytes(b"AUTHORED_INSPECT_PEM\n")
                state["count"] += 1
                return b""
            return original(argv, env, deadline, state, kind, stdout_limit)
        public_before = {p.relative_to(f["public"]).as_posix(): p.read_bytes()
                         for p in f["public"].rglob("*") if p.is_file()}
        receipt_before = (f["root"] / "diagnostics/build-receipt.json").read_bytes()
        with patch.object(bundle, "load_recipe", return_value=f["recipe"]), \
             patch.object(bundle, "source_identity", return_value=f["producer"]), \
             patch.object(bundle, "msm_command", side_effect=commands), redirect_stdout(io.StringIO()):
            status = bundle.inspect_msm_installed(f["root"])
        self.assertEqual(public_before, {p.relative_to(f["public"]).as_posix(): p.read_bytes()
                                        for p in f["public"].rglob("*") if p.is_file()})
        self.assertEqual(receipt_before, (f["root"] / "diagnostics/build-receipt.json").read_bytes())
        self.assertEqual(list(f["root"].glob("icc-msm-private-*")), [])
        return status, json.loads((f["root"] / bundle.MSM_REPORT).read_bytes())

    def test_selection_is_explicit_memory_only_and_preserves_all_old_cohorts(self):
        original = copy.deepcopy(self.recipe)
        selected = bundle.venus_core_recipe(self.recipe)
        self.assertEqual(self.recipe, original)
        self.assertEqual(selected["operations"], original["operations"])
        self.assertEqual(selected["operations"][:43], self.msm.recipe["operations"])
        self.assertEqual(selected["operations"][43], bundle.L3_MEMORY_OPERATION)
        self.assertEqual(selected["config"]["required_changes"],
                         bundle.bwmon_recipe(self.recipe)["config"]["required_changes"])
        self.assertEqual(selected["config"]["guarded_changes"], original["config"]["guarded_changes"])
        self.assertEqual(selected["config"]["invariants"]["CONFIG_VIDEO_QCOM_VENUS"], "m")
        self.assertEqual(set(selected["config"]["dependency_sources"]) -
                         set(bundle.bwmon_recipe(self.recipe)["config"]["dependency_sources"]),
                         set(bundle.VENUS_SOURCES))
        for profile, count in ((None, 15), (bundle.USB_MODULE_PROFILE, 21),
                               (bundle.QCE_HASH_MODULE_PROFILE, 22),
                               (bundle.BWMON_MODULE_PROFILE, 23), (bundle.MSM_MODULE_PROFILE, 28)):
            self.assertEqual(len(bundle.module_filenames(self.recipe, profile)), count)
        with self.assertRaisesRegex(bundle.ContractError, "unknown module profile"):
            bundle.module_filenames(self.recipe, bundle.VENUS_MODULE_PROFILE)
        for recipe in (self.msm.recipe, bundle.l3_diagnostic_recipe(self.msm.recipe)):
            with self.subTest(profile=recipe.get("diagnostic_profile")), \
                 self.assertRaisesRegex(bundle.ContractError, "memory-snapshot"):
                bundle.venus_core_recipe(recipe)
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            files = {name: root / name for name in ("kernel", "toolchain", "binutils", "preflight")}
            for path in files.values():
                path.write_bytes(b"owned CLI input\n")
            argv = ["build", "--kernel-archive", str(files["kernel"]),
                    "--toolchain-archive", str(files["toolchain"]),
                    "--binutils-archive", str(files["binutils"]),
                    "--source-check-receipt", str(files["preflight"]), "--output", str(root / "build")]
            with patch.object(bundle, "build") as build:
                self.assertEqual(bundle.main(argv + ["--venus-core-modules", "--l3-icc-memory-snapshot"]), 0)
            self.assertEqual(build.call_args.kwargs, {"module_profile": bundle.VENUS_MODULE_PROFILE})
            self.assertEqual(build.call_args.args[0]["diagnostic_profile"], bundle.L3_MEMORY_PROFILE)
            for other in ("--usb-modules", "--qce-hash-modules",
                          "--qce-hash-bwmon-modules", "--qce-hash-bwmon-msm-modules"):
                with self.subTest(other=other), patch.object(bundle, "build") as build, \
                     patch("sys.stderr", new=io.StringIO()), self.assertRaises(SystemExit) as error:
                    bundle.main(argv + ["--venus-core-modules", other])
                self.assertEqual(error.exception.code, 2)
                build.assert_not_called()
            with patch.object(bundle, "source_identity", side_effect=AssertionError("no build may start")), \
                 self.assertRaisesRegex(bundle.ContractError, "memory-snapshot"):
                bundle.main(argv + ["--venus-core-modules"])
            self.assertFalse((root / "build").exists())

    def test_actual_installed_graphs_drive_the_count_common_gates_and_union_order(self):
        counts = []
        for extra in (False, True):
            with self.subTest(extra=extra), tempfile.TemporaryDirectory() as directory:
                f = self.fixture(directory, extra=extra)
                selection, retained = self.discover(f)
                names = bundle.venus_selection_names(f["recipe"], selection)
                counts.append(len(names))
                base = bundle.module_filenames(f["recipe"], bundle.MSM_MODULE_PROFILE)
                self.assertEqual(names[:len(base)], base)
                self.assertEqual(names[len(base):], [Path(path).name for path in
                    sorted(set(selection["root_modinfo_reachable"]) - set(selection["selected_paths"][:28]))])
                self.assertNotEqual(selection["modinfo_graph"][bundle.VENUS_ROOT],
                                    selection["depmod_graph"][bundle.VENUS_ROOT])
                self.assertEqual(selection["root_modinfo_reachable"], selection["root_depmod_reachable"])
                position = {path: index for index, path in enumerate(selection["load_order"])}
                for graph in (selection["modinfo_graph"], selection["depmod_graph"]):
                    for path, dependencies in graph.items():
                        for dependency in dependencies:
                            self.assertLess(position[dependency], position[path])
                self.assertEqual(selection["metadata_command_count"], 2 * len(names))
                self.assertEqual(selection["module_read_bytes"], sum(
                    (f["module_root"] / path).stat().st_size for path in selection["selected_paths"]))
                f["commands"].calls.clear()
                records, closure = self.qualify(f, selection)
                self.assertEqual(bundle.venus_bind_qualified(f["recipe"], selection, records, closure), names)
                self.assertEqual(sum(call[:3] == ["openssl", "cms", "-verify"]
                                     for call in f["commands"].calls), len(names))
                self.assertEqual(sum(call[:2] == ["modinfo", "-F"]
                                     for call in f["commands"].calls), 7 * len(names))
                self.assertEqual(set(bundle.inventory(f["public"])), {"modules/" + name for name in names})
                result = bundle.verify_venus_retained(f["root"], retained)
                self.assertIs(result["installed_inputs_retained"], True)
                self.assertEqual(result["files"], len(names) + 1)
                # These are two authored graphs, not predictions about the real installed tree.
        self.assertEqual(counts[1], counts[0] + 1)

    def test_missing_ambiguous_symlinked_and_unindexed_dependencies_reject(self):
        cases = ("root-index", "root-file", "base-index", "dependency-file",
                 "dependency-index", "normalized-alias", "duplicate-row", "module-symlink")
        for case in cases:
            with self.subTest(case=case), tempfile.TemporaryDirectory() as directory:
                f = self.fixture(directory)
                dep = f["module_root"] / "modules.dep"
                if case in ("root-index", "base-index", "dependency-index"):
                    target = {"root-index": bundle.VENUS_ROOT, "base-index": bundle.MSM_ROOT,
                              "dependency-index": self.HELPER}[case]
                    dep.write_text("".join(line for line in dep.read_text().splitlines(keepends=True)
                                           if not line.startswith(target + ":")))
                elif case in ("root-file", "dependency-file"):
                    (f["module_root"] / (bundle.VENUS_ROOT if case == "root-file" else self.HELPER)).unlink()
                elif case == "normalized-alias":
                    alias = "kernel/alias/venus_buffer_helper.ko"
                    f["extra_dep_rows"][alias] = []
                    self.write_dep(f)
                elif case == "duplicate-row":
                    dep.write_text(dep.read_text() + bundle.VENUS_ROOT + ":\n")
                else:
                    module = f["module_root"] / self.HELPER
                    data = module.read_bytes()
                    module.unlink()
                    target = module.with_suffix(".actual")
                    target.write_bytes(data)
                    module.symlink_to(target.name)
                with self.assertRaises((bundle.ContractError, OSError)):
                    self.discover(f)
                self.assertEqual(list(f["root"].glob("icc-venus-discovery-*")), [])
                self.assertFalse((f["public"] / "bundle.json").exists())

    def test_graph_mismatch_cycles_and_union_only_cycle_are_rejected(self):
        for case in ("root-set", "modinfo-cycle", "union-cycle"):
            with self.subTest(case=case), tempfile.TemporaryDirectory() as directory:
                f = self.fixture(directory)
                if case == "root-set":
                    f["dep_extra"]["venus-core.ko"].append("drm")
                elif case == "modinfo-cycle":
                    f["depends"]["venus-buffer-helper.ko"].append("venus_core")
                else:
                    # Each root graph is acyclic; only their union introduces a cycle.
                    f["depends"]["venus-core.ko"].append("v4l2_cci")
                    f["dep_extra"]["venus-core.ko"] = []
                    self.write_dep(f)
                    dep = f["module_root"] / "modules.dep"
                    data = dep.read_text()
                    helper_line = self.HELPER + ": " + f["paths"]["v4l2-cci.ko"] + "\n"
                    self.assertIn(helper_line, data)
                    data = data.replace(helper_line, self.HELPER + ":\n")
                    leaf_line = f["paths"]["v4l2-cci.ko"] + ": \n"
                    self.assertIn(leaf_line, data)
                    dep.write_text(data.replace(leaf_line, f["paths"]["v4l2-cci.ko"] + ": " + self.HELPER + "\n"))
                if case != "union-cycle":
                    self.write_dep(f)
                with self.assertRaisesRegex(bundle.ContractError,
                        "venus.root_closure_mismatch" if case == "root-set" else "dependency_cycle"):
                    self.discover(f)

    def test_old28_does_not_expand_and_new_root_cannot_expand_unrelated_base_dependencies(self):
        with tempfile.TemporaryDirectory() as directory:
            f = self.fixture(directory)
            f["depends"]["msm.ko"].append("outside_module")
            f["extra_dep_rows"]["kernel/outside_module.ko"] = []
            self.write_dep(f)
            with self.assertRaisesRegex(bundle.ContractError, "base_dependency_outside_selected"):
                self.discover(f)
        with tempfile.TemporaryDirectory() as directory:
            f = self.fixture(directory)
            selection, _ = self.discover(f)
            with patch.object(bundle, "input_bytes", return_value=f["history"]), \
                 self.assertRaisesRegex(bundle.ContractError, "resolved inventory requires"):
                bundle.qualify_modules(
                    f["recipe"], f["installed"], f["public"], f["scratch"], f["commands"],
                    f["certificate"], module_profile=bundle.MSM_MODULE_PROFILE,
                    resolved_selection=selection)
            self.assertFalse((f["public"] / "modules").exists())
        with tempfile.TemporaryDirectory() as directory:
            f = self.fixture(directory)
            f["depends"]["msm.ko"].append("venus_core")
            self.write_dep(f)
            with patch.object(bundle, "input_bytes", return_value=f["history"]), \
                 self.assertRaisesRegex(bundle.ContractError, "modinfo dependency outside selected set"):
                bundle.qualify_modules(
                    f["recipe"], f["installed"], f["public"], f["scratch"], f["commands"],
                    f["certificate"], module_profile=bundle.MSM_MODULE_PROFILE)

    def test_discovery_bounds_and_invalid_metadata_are_blocking_not_partial_success(self):
        for key, limit in (("nodes", 28), ("edges", 1), ("depth", 1),
                           ("dep_bytes", 20), ("module_bytes", 20), ("module_read_bytes", 20)):
            with self.subTest(bound=key), tempfile.TemporaryDirectory() as directory:
                f = self.fixture(directory)
                with patch.dict(bundle.MSM_LIMITS, {key: limit}), \
                     self.assertRaises(bundle.ContractError):
                    self.discover(f)
                self.assertEqual(list(f["root"].glob("icc-venus-discovery-*")), [])
        for value in (b"mdt_loader,mdt-loader\n", b"../escape\n", b"mdt_loader,\n", b"bad\x00field\n",
                      b"A" * 4097):
            with self.subTest(value=value[:32]), tempfile.TemporaryDirectory() as directory:
                f = self.fixture(directory)
                def alter(args, result):
                    if args[1:3] == ["-F", "depends"] and Path(args[-1]).name == "venus-core.ko":
                        return value
                    return result
                f["on_command"] = alter
                with self.assertRaises(bundle.ContractError):
                    self.discover(f)

    def test_selection_rejects_forged_counts_graphs_identity_types_and_orders(self):
        with tempfile.TemporaryDirectory() as directory:
            f = self.fixture(directory)
            good, _ = self.discover(f)
            changes = (
                lambda s: s.update(resolved_module_count=True),
                lambda s: s.update(installed_dep_rows=True),
                lambda s: s.update(metadata_command_count=True),
                lambda s: s.update(module_read_bytes=True),
                lambda s: s.update(discovery_inputs_retained=1),
                lambda s: s.update(unknown_field=False),
                lambda s: s.update(requested_root=bundle.MSM_ROOT),
                lambda s: s["resolved_modules"].reverse(),
                lambda s: s["load_order"].reverse(),
                lambda s: s["root_depmod_reachable"].pop(),
                lambda s: s["discovery_modules"][bundle.VENUS_ROOT]["identity"].update(bytes=True),
                lambda s: s["discovery_modules"][bundle.VENUS_ROOT]["metadata_fields"]["name"].update(bytes=True),
                lambda s: s["modinfo_graph"][bundle.VENUS_ROOT].append(bundle.MSM_ROOT),
            )
            for change in changes:
                with self.subTest(change=change):
                    bad = copy.deepcopy(good)
                    change(bad)
                    with self.assertRaises(bundle.ContractError):
                        bundle.venus_selection_names(f["recipe"], bad)

    def test_venus_config_sources_are_actual_reads_and_invariants_never_rewrite_m(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            recipe = self.msm.fixtures.config_source_fixture(root)
            recipe = bundle.l3_diagnostic_recipe(recipe, memory_snapshot=True)
            sources = {}
            for group in (recipe["qce_hash_profile"]["dependency_sources"],
                          recipe["bwmon_profile"]["dependency_sources"], bundle.VENUS_SOURCES):
                for name in group:
                    path = root / name
                    path.parent.mkdir(parents=True, exist_ok=True)
                    data = ("AUTHORED_SOURCE_" + name + "\n").encode()
                    path.write_bytes(data)
                    ident = {"bytes": len(data), "sha256": bundle.digest(data)}
                    if name in bundle.VENUS_SOURCES:
                        sources[name] = ident
                    else:
                        group[name] = ident
            with patch.object(bundle, "VENUS_SOURCES", sources):
                selected = bundle.venus_core_recipe(recipe)
                inventory = bundle.inventory(root)
                result = bundle.qualify_config_sources(root, inventory, selected)
                self.assertEqual(set(result["fixed_sources"]), set(selected["config"]["dependency_sources"]))
                path = root / "drivers/media/platform/qcom/venus/Makefile"
                path.write_bytes(path.read_bytes() + b"changed\n")
                with self.assertRaisesRegex(bundle.ContractError, "fixed config dependency"):
                    bundle.qualify_config_sources(root, inventory, selected)
        baseline, configured = self.msm.configs()
        before, after = bundle.parse_config(baseline), bundle.parse_config(configured)
        for values in (before, after):
            values["CONFIG_VIDEO_QCOM_VENUS"] = "m"
        baseline = self.msm.fixtures.qce_canonical_config(before)
        configured = self.msm.fixtures.qce_canonical_config(after)
        selected = bundle.venus_core_recipe(self.recipe)
        self.assertEqual(bundle.requested_config(baseline, selected),
                         bundle.requested_config(baseline, bundle.bwmon_recipe(self.recipe)))
        validation = bundle.qce_hash_validation_recipe(selected, baseline)
        self.assertNotIn("CONFIG_VIDEO_QCOM_VENUS",
                         bundle.qualify_config(baseline, configured, validation))
        for value in ("n", "y", None):
            changed = dict(after)
            if value is None:
                del changed["CONFIG_VIDEO_QCOM_VENUS"]
            else:
                changed["CONFIG_VIDEO_QCOM_VENUS"] = value
            with self.subTest(value=value), self.assertRaises(bundle.ContractError):
                bundle.qualify_config(baseline, self.msm.fixtures.qce_canonical_config(changed), validation)

    def test_receipts_bind_same_cohort_config_builtin_sources_and_delivery_only_scope(self):
        with tempfile.TemporaryDirectory() as directory:
            f = self.fixture(directory)
            selection, retained = self.discover(f)
            records, closure = self.qualify(f, selection)
            record = self.receipt(f, selection, retained, records, closure)
            names = selection["resolved_modules"]
            for key in ("qce_hash_inputs", "bwmon_inputs", "msm_inputs", "venus_core_inputs"):
                self.assertEqual(record[key]["module_profile"], bundle.VENUS_MODULE_PROFILE)
                self.assertEqual(record[key]["requested_module_count"], len(names))
                self.assertEqual(record[key]["requested_modules"], names)
            receipt = record["venus_core_inputs"]
            self.assertEqual(receipt["venus_core_module"],
                             next(row for row in records if row["filename"] == "venus-core.ko"))
            self.assertEqual(receipt["additional_modules"], names[28:])
            self.assertEqual(receipt["configuration"]["CONFIG_VIDEO_QCOM_VENUS"], {
                "baseline": {"present": True, "value": "m"},
                "effective": {"present": True, "value": "m"}, "requested_change": False})
            for key in (*bundle.VENUS_SCOPE_FALSE, "external_firmware_input_added", "module_builtin_present"):
                self.assertIs(receipt[key], False)
            args = (f["baseline"], f["configured"], f["builtin"], f["recipe"],
                    records, selection, closure, record["config_dependency_sources"]["fixed_sources"])
            for field in (0, 1):
                for value in ("n", "y", None):
                    values = bundle.parse_config(args[field])
                    if value is None:
                        del values["CONFIG_VIDEO_QCOM_VENUS"]
                    else:
                        values["CONFIG_VIDEO_QCOM_VENUS"] = value
                    changed = list(args)
                    changed[field] = self.msm.fixtures.qce_canonical_config(values)
                    with self.subTest(field=field, value=value), self.assertRaises(bundle.ContractError):
                        bundle.qualify_venus_core_inputs(*changed)
            for path in (bundle.VENUS_ROOT, bundle.VENUS_ROOT.removeprefix("kernel/")):
                changed = list(args)
                changed[2] += (path + "\n").encode()
                with self.subTest(builtin=path), self.assertRaisesRegex(bundle.ContractError, "not built-in"):
                    bundle.qualify_venus_core_inputs(*changed)
            changed = list(args)
            changed[-1] = copy.deepcopy(args[-1])
            changed[-1]["drivers/media/platform/qcom/venus/core.c"]["sha256"] = "0" * 64
            with self.assertRaisesRegex(bundle.ContractError, "source_identity"):
                bundle.qualify_venus_core_inputs(*changed)
            mutations = (
                lambda r: r["venus_core_inputs"]["configuration"]["CONFIG_VIDEO_QCOM_VENUS"].update(requested_change=0),
                lambda r: r["venus_core_inputs"]["final_installed_retention"].update(files=True),
                lambda r: r["venus_core_inputs"]["final_installed_retention"].update(installed_inputs_retained=1),
                lambda r: r["venus_core_inputs"]["effective_config"].update(sha256="0" * 64),
                lambda r: r["qce_hash_inputs"].update(module_profile=bundle.QCE_HASH_MODULE_PROFILE),
                lambda r: r["bwmon_inputs"].update(requested_module_count=23),
                lambda r: r["msm_inputs"].update(requested_modules=names[:28]),
                lambda r: r["venus_core_inputs"].update(native_probe_qualified=True),
            )
            for mutate in mutations:
                invalid = copy.deepcopy(record)
                mutate(invalid)
                with self.subTest(mutate=mutate), self.assertRaises(bundle.ContractError):
                    bundle.venus_sealed_names(f["recipe"], invalid)

    def test_every_discovered_module_reaches_common_cms_abi_metadata_and_retention_gates(self):
        for case, message in (("unsigned", "unsigned module"), ("machine", "AArch64"),
                              ("cms", "authored CMS rejection"), ("vermagic", "vermagic mismatch"),
                              ("signature", "signature metadata"), ("change", "changed while qualifying"),
                              ("metadata", "qualified_module_changed")):
            with self.subTest(case=case), tempfile.TemporaryDirectory() as directory:
                f = self.fixture(directory)
                module = f["module_root"] / bundle.VENUS_ROOT
                if case == "unsigned":
                    module.write_bytes(b"AUTHORED_UNSIGNED_VENUS")
                elif case == "machine":
                    data = bytearray(module.read_bytes())
                    struct.pack_into("<H", data, 18, 62)
                    module.write_bytes(data)
                selection, _ = self.discover(f)
                def alter(args, result):
                    if args[1:3] == ["cms", "-verify"] and case == "cms" and \
                            Path(args[args.index("-content") + 1]).name == "venus-core.ko.payload":
                        raise bundle.ContractError("authored CMS rejection")
                    if args[:3] == ["modinfo", "-F", "vermagic"] and \
                            Path(args[-1]).name == "venus-core.ko" and case == "vermagic":
                        return b"wrong release\n"
                    if args[:3] == ["modinfo", "-F", "sig_hashalgo"] and \
                            Path(args[-1]).name == "venus-core.ko" and case == "signature":
                        return b"sha256\n"
                    if args[:3] == ["modinfo", "-F", "sig_key"] and \
                            Path(args[-1]).name == "venus-core.ko" and case == "change":
                        module.write_bytes(module.read_bytes() + b"LATE_CHANGE")
                    if args[:3] == ["modinfo", "-F", "depends"] and \
                            Path(args[-1]).name == "venus-core.ko" and case == "metadata":
                        return b"mdt_loader,venus_buffer_helper,drm\n"
                    return result
                f["on_command"] = alter
                with self.assertRaisesRegex(bundle.ContractError, message):
                    records, closure = self.qualify(f, selection)
                    bundle.venus_bind_qualified(f["recipe"], selection, records, closure)
                self.assertFalse((f["public"] / "bundle.json").exists())

    def test_installed_dependency_bytes_inodes_and_modinfo_alias_are_retained(self):
        for case in ("module-bytes", "module-inode", "dep-bytes", "dep-inode",
                     "tool-bytes", "tool-alias", "directory-symlink"):
            with self.subTest(case=case), tempfile.TemporaryDirectory() as directory:
                f = self.fixture(directory)
                # The real tool path is an alias; identity belongs to its fixed target.
                alias = Path(f["tools"]["tools"]["host_modinfo"]["path"])
                target = alias.with_name("authored-kmod")
                alias.rename(target)
                alias.symlink_to(target.name)
                selection, retained = self.discover(f)
                self.assertEqual(selection["modinfo_tool"], bundle.identity(target))
                self.assertTrue(all(call[1][0] == str(alias) for call in f["tool_calls"]))
                if case.startswith("module"):
                    path = f["module_root"] / bundle.VENUS_ROOT
                elif case.startswith("dep-"):
                    path = f["module_root"] / "modules.dep"
                else:
                    path = target
                if case.endswith("bytes"):
                    path.write_bytes(path.read_bytes() + b"LATE")
                elif case.endswith("inode"):
                    replacement = path.with_name(path.name + ".replacement")
                    replacement.write_bytes(path.read_bytes())
                    replacement.chmod(path.stat().st_mode & 0o777)
                    replacement.replace(path)
                elif case == "tool-alias":
                    replacement = target.with_name("authored-kmod-other")
                    replacement.write_bytes(target.read_bytes())
                    replacement.chmod(0o755)
                    alias.unlink()
                    alias.symlink_to(replacement.name)
                else:
                    parent = (f["module_root"] / bundle.VENUS_ROOT).parent
                    moved = parent.with_name("venus-moved")
                    parent.rename(moved)
                    parent.symlink_to(moved.name, target_is_directory=True)
                with self.assertRaises((bundle.ContractError, OSError)):
                    bundle.verify_venus_retained(f["root"], retained)

    def test_existing_postseal_msm_diagnostic_admits_new_profile_without_repacking_or_changing_root(self):
        for case in ("valid", "profile-confusion", "unretained", "graph-forgery"):
            with self.subTest(case=case), tempfile.TemporaryDirectory() as directory:
                f = self.fixture(directory)
                selection, retained = self.discover(f)
                records, closure = self.qualify(f, selection)
                record = self.receipt(f, selection, retained, records, closure)
                if case == "profile-confusion":
                    record["module_profile"] = bundle.MSM_MODULE_PROFILE
                elif case == "unretained":
                    record["venus_core_inputs"]["final_installed_retention"]["installed_inputs_retained"] = False
                elif case == "graph-forgery":
                    record["venus_core_inputs"]["selection"]["load_order"].reverse()
                self.seal_for_msm_diagnostic(f, record)
                status, result = self.inspect(f)
                self.assertEqual(status, 0 if case == "valid" else 1)
                self.assertIs(result["diagnostic_complete"], case == "valid")
                self.assertEqual(result["root"], bundle.MSM_ROOT)
                self.assertIs(result["public_cohort_modified"], False)
                self.assertIs(result["native_probe_executed"], False)
                self.assertIs(result["physical_hardware_tested"], False)
                if case == "valid":
                    self.assertEqual(result["binding"]["public_module_count"], len(selection["resolved_modules"]))
                    self.assertEqual(result["binding"]["module_profile"], bundle.VENUS_MODULE_PROFILE)
                    self.assertNotIn(bundle.VENUS_ROOT, result["modinfo_reachable"])
                    self.assertTrue(all(row["already_in_public_cohort"] for row in result["modules"]))
                    self.assertIs(result["temporary_materials_removed"], True)
                else:
                    self.assertEqual(result["modules"], [])

    def test_new_profile_failure_keeps_original_key_cleanup_and_never_seals_public(self):
        with tempfile.TemporaryDirectory() as directory:
            root, output = Path(directory), Path(directory) / "build"
            producer = {"tracked_status": "", "commit": "authored", "tree": "authored"}
            prior = {"target_inventory_sha256": "authored"}
            def stop(*args, **kwargs):
                key = output / "out/certs/signing_key.pem"
                key.parent.mkdir(parents=True)
                key.write_bytes(b"AUTHORED_FAILURE_CLEANUP_SENTINEL")
                raise bundle.ContractError("authored source preparation failure")
            with patch.object(bundle, "source_identity", return_value=producer), \
                 patch.object(bundle, "qualified_preflight", return_value=(prior, {})), \
                 patch.object(bundle, "prepare", side_effect=stop), \
                 patch.object(bundle.Commands, "run", side_effect=AssertionError("no command may run")):
                with self.assertRaisesRegex(bundle.ContractError, "authored source preparation failure"):
                    bundle.build(self.recipe, root / "kernel", root / "toolchain", root / "binutils",
                                 root / "preflight", output, 2, module_profile=bundle.VENUS_MODULE_PROFILE)
            receipt = json.loads((output / "diagnostics/build-receipt.json").read_bytes())
            self.assertEqual(receipt["module_profile"], bundle.VENUS_MODULE_PROFILE)
            self.assertEqual(receipt["diagnostic_profile"], bundle.L3_MEMORY_PROFILE)
            self.assertIs(receipt["qualified_bundle"], False)
            self.assertIs(receipt["private_key_removed"], True)
            self.assertIs(receipt["physical_or_guest_qualification"], False)
            self.assertNotIn("venus_core_inputs", receipt)
            self.assertFalse((output / "out/certs/signing_key.pem").exists())
            self.assertFalse((output / "public").exists())

    def test_build_installs_then_discovers_then_qualifies_and_seals_only_retained_n_plus_seven(self):
        from contextlib import ExitStack
        import shutil
        for late_inode_change in (False, True):
            with self.subTest(late_inode_change=late_inode_change), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                seed = self.fixture(root / "authored-installed-seed", extra=True)
                source = root / "authored-source"
                source.mkdir()
                recipe = self.msm.fixtures.config_source_fixture(source)
                recipe = bundle.l3_diagnostic_recipe(recipe, memory_snapshot=True)
                venus_sources, memory_sources = {}, {}
                for group, destination in (
                    (recipe["qce_hash_profile"]["dependency_sources"], None),
                    (recipe["bwmon_profile"]["dependency_sources"], None),
                    (bundle.VENUS_SOURCES, venus_sources),
                    (bundle.L3_MEMORY_SOURCES, memory_sources),
                ):
                    for name in group:
                        data = ("AUTHORED_BUILD_SOURCE_" + name + "\n").encode()
                        path = source / name
                        path.parent.mkdir(parents=True, exist_ok=True)
                        path.write_bytes(data)
                        ident = {"bytes": len(data), "sha256": bundle.digest(data)}
                        if destination is None:
                            group[name] = ident
                        else:
                            destination[name] = ident
                (source / "scripts/tools-support-relr.sh").write_bytes(b"AUTHORED_NOT_EXECUTED\n")
                baseline, configured = self.msm.configs()
                before, after = bundle.parse_config(baseline), bundle.parse_config(configured)
                for values in (before, after):
                    values["CONFIG_VIDEO_QCOM_VENUS"] = "m"
                    values.update(bundle.L3_MEMORY_CONFIG)
                baseline = self.msm.fixtures.qce_canonical_config(before)
                configured = self.msm.fixtures.qce_canonical_config(after)
                recipe["baseline"]["ikconfig"] = {"bytes": len(baseline), "sha256": bundle.digest(baseline)}
                archive, preflight = root / "kernel.tar.xz", root / "preflight.json"
                archive.write_bytes(b"AUTHORED_SOURCE_ARCHIVE_NOT_EXTRACTED")
                preflight.write_bytes(b"AUTHORED_PREFLIGHT_NOT_SOURCE_QUALIFICATION")
                producer = {"tracked_status": "", "commit": "a" * 40, "tree": "b" * 40}
                prior = {"target_inventory_sha256": bundle.digest(bundle.json_bytes({})),
                         "target_inventory": {}, "operations": recipe["operations"]}
                output = root / "build"
                release = recipe["config"]["new_release"]
                certificate = b"AUTHORED_BUILD_CERTIFICATE_" + b"C" * 300
                header = bytearray(64)
                header[56:60] = b"ARMd"
                image = bytes(header) + certificate + b"IKCFG_ST" + gzip.compress(configured, mtime=0) + b"IKCFG_ED"
                builtin = "".join(path + "\n" for path in (
                    "drivers/interconnect/qcom/icc-osm-l3.ko",
                    "drivers/phy/qualcomm/phy-qcom-qmp-ufs.ko",
                    *recipe["qce_hash_profile"]["builtin_objects"])).encode()
                events = []
                tools = copy.deepcopy(seed["tools"])
                tools["tools"]["host_gcc"] = {"path": "AUTHORED_HOST_CC"}
                tools["tools"]["host_depmod"] = {"path": "AUTHORED_DEPMOD"}
                binutils = {"cc_argv": ["AUTHORED_CC"],
                            "selected_tools": {name: {"path": "AUTHORED_" + name}
                                               for name in ("ld", "nm", "objcopy")}}

                def prepared(*args):
                    (output / "prepared").mkdir()
                    (output / "prepared/baseline.config").write_bytes(baseline)
                    bundle.write_json(output / "prepared/full-source-inventory.json", bundle.inventory(source))
                    return source, {"target_inventory": {}, "operations": recipe["operations"],
                                    "archive": bundle.identity(archive)}

                def command(commands, argv, **kwargs):
                    args = [str(value) for value in argv]
                    commands.records.append({"argv": args, "exit_code": 0, "authored_tool_boundary": True})
                    if args[-1] == "olddefconfig":
                        events.append("olddefconfig")
                        (output / "out/.config").write_bytes(configured)
                        return b""
                    if args[-1].endswith("scripts/tools-support-relr.sh"):
                        return b""
                    if args[-1] == "kernelrelease":
                        return (release + "\n").encode()
                    if args[-2:] == ["Image", "modules"]:
                        events.append("compile")
                        for relative, data in {
                            "arch/arm64/boot/Image": image, "modules.builtin": builtin,
                            "certs/signing_key.x509": certificate,
                            "certs/x509_certificate_list": b"",
                            "certs/signing_key.pem": b"AUTHORED_PRIVATE_KEY_CLEANUP",
                            "Module.symvers": b"authored symbols\n", "modules.order": b"authored order\n",
                        }.items():
                            path = output / "out" / relative
                            path.parent.mkdir(parents=True, exist_ok=True)
                            path.write_bytes(data)
                        return b""
                    if "modules_install" in args:
                        events.append("install")
                        target = output / "installed/lib/modules" / release
                        shutil.copytree(seed["module_root"], target)
                        return b""
                    if args[:2] == ["openssl", "x509"]:
                        if "-out" in args:
                            Path(args[args.index("-out") + 1]).write_bytes(b"AUTHORED_PUBLIC_PEM\n")
                            return b""
                        return b"Public Key Algorithm: rsaEncryption\n"
                    return seed["commands"].run(argv)

                original_discovery = bundle.discover_venus_core
                original_qualification = bundle.qualify_modules
                def discovery(*args, **kwargs):
                    self.assertIn("install", events)
                    self.assertTrue((output / "out/certs/signing_key.pem").is_file())
                    events.append("discover")
                    return original_discovery(*args, **kwargs)
                def qualification(*args, **kwargs):
                    self.assertEqual(events[-1], "discover")
                    events.append("qualify")
                    self.assertEqual(kwargs["module_profile"], bundle.VENUS_MODULE_PROFILE)
                    self.assertIn("resolved_selection", kwargs)
                    return original_qualification(*args, **kwargs)
                def tool_retention(*args):
                    events.append("late-tool-retention")
                    if late_inode_change:
                        target = output / "installed/lib/modules" / release / bundle.VENUS_ROOT
                        replacement = target.with_name("same-bytes.ko")
                        replacement.write_bytes(target.read_bytes())
                        replacement.chmod(target.stat().st_mode & 0o777)
                        replacement.replace(target)

                # Compilation, source assembly and toolchain qualification are simulated.
                # Installed reads, config/delta checks, Image IKCONFIG, dynamic graphs, common
                # module predicates, all copies, final retention and public sealing are real.
                with ExitStack() as stack:
                    for name, value in (
                        ("source_identity", producer),
                        ("qualified_preflight", (prior, bundle.identity(preflight))),
                        ("toolchain", ("AUTHORED-", tools)), ("build_binutils", ([], binutils)),
                        ("qualify_selected_tool_config", {"authored_toolchain_boundary": True}),
                    ):
                        stack.enter_context(patch.object(bundle, name, return_value=value))
                    stack.enter_context(patch.object(bundle, "prepare", side_effect=prepared))
                    stack.enter_context(patch.object(bundle, "VENUS_SOURCES", venus_sources))
                    stack.enter_context(patch.object(bundle, "L3_MEMORY_SOURCES", memory_sources))
                    stack.enter_context(patch.object(bundle, "input_bytes", return_value=seed["history"]))
                    stack.enter_context(patch.object(bundle.Commands, "run", new=command))
                    stack.enter_context(patch.object(bundle, "msm_command", side_effect=seed["bounded"]))
                    stack.enter_context(patch.object(bundle, "discover_venus_core", side_effect=discovery))
                    stack.enter_context(patch.object(bundle, "qualify_modules", side_effect=qualification))
                    stack.enter_context(patch.object(bundle, "verify_toolchain_retained", side_effect=tool_retention))
                    stack.enter_context(redirect_stdout(io.StringIO()))
                    if late_inode_change:
                        with self.assertRaisesRegex(bundle.ContractError, "venus.installed_inputs_changed"):
                            bundle.build(recipe, archive, root / "tools", root / "binutils", preflight,
                                         output, 2, module_profile=bundle.VENUS_MODULE_PROFILE)
                    else:
                        bundle.build(recipe, archive, root / "tools", root / "binutils", preflight,
                                     output, 2, module_profile=bundle.VENUS_MODULE_PROFILE)
                        record = json.loads((output / "public/bundle.json").read_bytes())
                        names = bundle.venus_sealed_names(recipe, record)
                        self.assertEqual(len(record["public_files"]), len(names) + 6)
                        self.assertEqual(len(bundle.inventory(output / "public")), len(names) + 7)
                        self.assertEqual((output / "public/bundle.json").read_bytes(),
                                         (output / "diagnostics/build-receipt.json").read_bytes())
                        self.assertEqual(record["venus_core_inputs"]["selection"]["resolved_modules"],
                                         [row["filename"] for row in record["modules"]])
                self.assertEqual(events, ["olddefconfig", "compile", "install", "discover",
                                          "qualify", "late-tool-retention"])
                record = json.loads((output / "diagnostics/build-receipt.json").read_bytes())
                self.assertIs(record["qualified_bundle"], not late_inode_change)
                self.assertIs(record["private_key_removed"], True)
                self.assertFalse((output / "out/certs/signing_key.pem").exists())
                self.assertEqual((output / "public").exists(), not late_inode_change)


class L3TraceEventsProfileTests(unittest.TestCase):
    """Owned bytes and tool stubs exercise admission, not Kconfig or guest events."""

    ENABLED = (
        "FTRACE", "ENABLE_DEFAULT_TRACERS", "TRACING", "RING_BUFFER", "TRACEPOINTS",
        "NOP_TRACER", "EVENT_TRACING", "CONTEXT_SWITCH_TRACER", "BRANCH_PROFILE_NONE",
    )
    DISABLED = (
        "BOOTTIME_TRACING", "FUNCTION_TRACER", "STACK_TRACER", "IRQSOFF_TRACER",
        "PREEMPT_TRACER", "SCHED_TRACER", "HWLAT_TRACER", "OSNOISE_TRACER",
        "TIMERLAT_TRACER", "FTRACE_SYSCALLS", "TRACER_SNAPSHOT",
        "PROFILE_ANNOTATED_BRANCHES", "UPROBE_EVENTS", "SYNTH_EVENTS", "USER_EVENTS",
        "HIST_TRIGGERS", "TRACE_EVENT_INJECT", "TRACEPOINT_BENCHMARK",
        "RING_BUFFER_BENCHMARK", "TRACE_EVAL_MAP_FILE", "RING_BUFFER_STARTUP_TEST",
        "RING_BUFFER_VALIDATE_TIME_DELTAS", "PREEMPTIRQ_DELAY_TEST", "RV", "TRACE_MMIO_ACCESS",
    )
    EXTRA_PATHS = {
        "videobuf2-common.ko": "kernel/drivers/media/common/videobuf2/videobuf2-common.ko",
        "videobuf2-v4l2.ko": "kernel/drivers/media/common/videobuf2/videobuf2-v4l2.ko",
        "v4l2-mem2mem.ko": "kernel/drivers/media/v4l2-core/v4l2-mem2mem.ko",
    }

    def setUp(self):
        self.msm = MsmModuleProfileTests()
        self.msm.setUp()
        self.fixtures = self.msm.fixtures
        self.venus = VenusCoreDeliveryTests()
        self.venus.setUp()
        self.recipe = bundle.l3_diagnostic_recipe(bundle.load_recipe(), memory_snapshot=True)

    def configs(self, recipe=None, context=None):
        # The AFTER fixture is authored independently of trace_events_expectations.
        # No Kconfig execution or fixed production baseline read occurs here.
        selected = copy.deepcopy(self.recipe if recipe is None else recipe)
        before = bundle.parse_config(self.msm.configs()[0])
        profile = selected["l3_icc_trace_events_profile"]
        for name, value in {**profile["baseline_configuration"],
                            **profile["baseline_context"]}.items():
            if value is None:
                before.pop(name, None)
            else:
                before[name] = value
        before.update({"CONFIG_SYSFS": "y", "CONFIG_BLOCK": "y",
                       "CONFIG_FORTIFY_SOURCE": "y", "CONFIG_GCOV_KERNEL": "n",
                       "CONFIG_NET": "y", "CONFIG_INET": "y", "CONFIG_DEBUG_KERNEL": "y",
                       "CONFIG_SAMPLES": "n", "CONFIG_VIDEO_QCOM_VENUS": "m", **bundle.L3_MEMORY_CONFIG})
        for name, value in (context or {}).items():
            if value is None:
                before.pop(name, None)
            else:
                before[name] = value
        baseline = self.fixtures.qce_canonical_config(before)
        selected["baseline"]["ikconfig"] = {"bytes": len(baseline), "sha256": bundle.digest(baseline)}
        old_request = bundle.venus_core_recipe(selected)
        old_validation = bundle.qce_hash_validation_recipe(old_request, baseline)
        after = dict(before)
        for name, change in old_validation["config"]["required_changes"].items():
            if change["to"] is None:
                after.pop(name, None)
            else:
                after[name] = change["to"]
        off_configured = self.fixtures.qce_canonical_config(after)
        after.update({"CONFIG_" + name: "y" for name in self.ENABLED})
        after.update({"CONFIG_" + name: "n" for name in self.DISABLED})
        conditional = {
            "CONFIG_BLK_DEV_IO_TRACE": before.get("CONFIG_BLOCK") == before.get("CONFIG_SYSFS") == "y",
            "CONFIG_PROFILE_ALL_BRANCHES": before.get("CONFIG_FORTIFY_SOURCE") != "y",
            "CONFIG_GCOV_PROFILE_FTRACE": before.get("CONFIG_GCOV_KERNEL") == "y",
            "CONFIG_DEBUG_PAGE_REF": before.get("CONFIG_DEBUG_KERNEL") == "y",
            "CONFIG_NET_DROP_MONITOR": before.get("CONFIG_NET") == before.get("CONFIG_INET") == "y",
            "CONFIG_ATH_TRACEPOINTS": before.get("CONFIG_WLAN_VENDOR_ATH") == before.get("CONFIG_ATH_DEBUG") == "y",
            "CONFIG_BRCM_TRACING": any(before.get(name) in ("m", "y") for name in
                                       ("CONFIG_BRCMSMAC", "CONFIG_BRCMFMAC")),
        }
        for suffix in ("EVENTS", "CUSTOM_EVENTS", "PRINTK", "ARRAY"):
            conditional["CONFIG_SAMPLE_TRACE_" + suffix] = before.get("CONFIG_SAMPLES") == "y"
        for target, dependency in (
            ("MAC80211_MESSAGE_TRACING", "MAC80211"), ("BATMAN_ADV_TRACING", "BATMAN_ADV"),
            ("QCOM_PMIC_PDCHARGER_ULOG", "RPMSG"), ("STM_SOURCE_FTRACE", "STM"),
            ("IWLWIFI_DEVICE_TRACING", "IWLWIFI"),
        ):
            conditional["CONFIG_" + target] = before.get("CONFIG_" + dependency) in ("m", "y")
        for target, dependency in (
            ("ATH5K_TRACER", "ATH5K"), ("ATH6KL_TRACING", "ATH6KL"), ("ATH10K_TRACING", "ATH10K"),
            ("ATH11K_TRACING", "ATH11K"), ("ATH12K_TRACING", "ATH12K"), ("WIL6210_TRACING", "WIL6210"),
        ):
            conditional["CONFIG_" + target] = (before.get("CONFIG_WLAN_VENDOR_ATH") == "y" and
                                                before.get("CONFIG_" + dependency) in ("m", "y"))
        for name, visible in conditional.items():
            if visible:
                after[name] = "n"
            else:
                after.pop(name, None)
        return selected, baseline, self.fixtures.qce_canonical_config(after), off_configured

    def selected_configs(self, recipe=None, context=None):
        recipe, baseline, configured, off_configured = self.configs(recipe, context)
        recipe = bundle.trace_events_recipe(recipe)
        requested_recipe = bundle.trace_events_configuration_recipe(bundle.venus_core_recipe(recipe), baseline)
        validation = bundle.trace_events_validation_recipe(
            bundle.qce_hash_validation_recipe(requested_recipe, baseline), baseline)
        requested = bundle.requested_config(baseline, requested_recipe)
        return recipe, baseline, requested, configured, requested_recipe, validation, off_configured

    @staticmethod
    def owned_dependencies(source, recipe):
        # Only the expected source identities and their policy hash are replaced
        # for owned files. The production reads, hash checks and retention execute.
        profile = recipe["l3_icc_trace_events_profile"]
        for name in profile["dependency_sources"]:
            path = source / name
            path.parent.mkdir(parents=True, exist_ok=True)
            if not path.exists():
                path.write_bytes(("AUTHORED_TRACE_DEPENDENCY_" + name + "\n").encode())
            data = path.read_bytes()
            profile["dependency_sources"][name] = {
                "bytes": len(data), "sha256": bundle.digest(data),
                "url": "owned-fixture-not-upstream-qualification"}
        return bundle.digest(bundle.json_bytes(profile))

    def test_default_off_recipe_projection_requests_and_preflight_keep_old_reads(self):
        recipe = bundle.load_recipe()
        old = copy.deepcopy(recipe)
        del old["l3_icc_trace_events_profile"]
        raw = (json.dumps(old, indent=2) + "\n").encode()
        self.assertEqual((len(raw), bundle.digest(raw)),
                         (40118, "cd14865984358a0bd70034af02407713cf8d20ddc61244bc2457914b3865e499"))
        baseline, _, _, _ = self.fixtures.qce_hash_config_fixture()
        original = bundle.requested_config(baseline, bundle.qce_hash_recipe(old))
        dormant = copy.deepcopy(recipe)
        dormant["l3_icc_trace_events_profile"] = {"deliberately": "unread while off"}
        with patch.object(bundle, "trace_events_profile", side_effect=AssertionError("new policy read")), \
             patch.object(bundle, "trace_events_sources", side_effect=AssertionError("new source read")):
            self.assertIs(bundle.trace_events_selected(dormant), False)
            self.assertEqual(bundle.requested_config(baseline, bundle.qce_hash_recipe(dormant)), original)
            with tempfile.TemporaryDirectory() as directory:
                path, producer, expected = self.fixtures.preflight(Path(directory))
                actual, _ = bundle.qualified_preflight(path, producer)
                self.assertEqual(actual, expected)
        self.assertEqual(len(recipe["operations"]), 43)
        self.assertEqual(bundle.l3_diagnostic_recipe(recipe, memory_snapshot=True)["operations"],
                         bundle.l3_diagnostic_recipe(old, memory_snapshot=True)["operations"])

    def test_selector_cli_matches_both_phases_and_rejects_other_profiles_before_io(self):
        for bad in (bundle.load_recipe(), bundle.l3_diagnostic_recipe(bundle.load_recipe())):
            with self.assertRaises(bundle.ContractError):
                bundle.trace_events_recipe(bad)
        selected = bundle.trace_events_recipe(self.recipe)
        self.assertEqual(selected["operations"], self.recipe["operations"])
        with self.assertRaises(bundle.ContractError):
            bundle.trace_events_recipe(selected)
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            inputs = {name: root / name for name in ("kernel", "toolchain", "binutils", "preflight")}
            for path in inputs.values():
                path.write_bytes(b"OWNED_CLI_INPUT\n")
            for mode in ("source-check", "build"):
                args = [mode, "--kernel-archive", str(inputs["kernel"]), "--output", str(root / "out")]
                if mode == "build":
                    args += ["--toolchain-archive", str(inputs["toolchain"]),
                             "--binutils-archive", str(inputs["binutils"]),
                             "--source-check-receipt", str(inputs["preflight"]), "--venus-core-modules"]
                name = "source_check" if mode == "source-check" else "build"
                with patch.object(bundle, name) as called:
                    self.assertEqual(bundle.main(args + ["--l3-icc-memory-snapshot",
                                                         "--l3-icc-trace-events"]), 0)
                    chosen = called.call_args.args[0]
                    self.assertIs(bundle.trace_events_selected(chosen), True)
                    self.assertEqual(chosen["operations"], self.recipe["operations"])
                    if mode == "build":
                        self.assertEqual(called.call_args.kwargs, {"module_profile": bundle.VENUS_MODULE_PROFILE})
                invalid = [args + ["--l3-icc-trace-events"]]
                if mode == "build":
                    invalid.append(args[:-1] + ["--qce-hash-bwmon-msm-modules",
                                               "--l3-icc-memory-snapshot", "--l3-icc-trace-events"])
                for argv in invalid:
                    with self.subTest(mode=mode, argv=argv), patch.object(bundle, name) as called:
                        with self.assertRaises(bundle.ContractError):
                            bundle.main(argv)
                        called.assert_not_called()
        for module_profile in (None, bundle.MSM_MODULE_PROFILE):
            with patch.object(bundle, "source_identity", side_effect=AssertionError("source read")):
                with self.assertRaisesRegex(bundle.ContractError, "requires --venus-core"):
                    bundle.build(selected, None, None, None, None, None, 2, module_profile=module_profile)

    def test_absent_requests_are_two_exact_complete_lines_and_never_disabled_aliases(self):
        recipe, baseline, requested, _, request, _, _ = self.selected_configs()
        self.assertEqual(requested.count(b"CONFIG_ENABLE_DEFAULT_TRACERS=y\n"), 1)
        self.assertEqual(requested.count(b"# CONFIG_UPROBE_EVENTS is not set\n"), 1)
        self.assertTrue(requested.endswith(b"CONFIG_ENABLE_DEFAULT_TRACERS=y\n# CONFIG_UPROBE_EVENTS is not set\n"))
        self.assertEqual(bundle.config_delta(baseline, requested), request["config"]["required_changes"])
        mutations = [
            baseline + b"# CONFIG_ENABLE_DEFAULT_TRACERS is not set\n",
            baseline + b"CONFIG_UPROBE_EVENTS=n\n",
            baseline + b"CONFIG_UPROBE_EVENTS=y\n",
            baseline + b"# CONFIG_UPROBE_EVENTS is not set\nCONFIG_UPROBE_EVENTS=n\n",
            baseline.replace(b"# CONFIG_FTRACE is not set\n", b"CONFIG_FTRACE=n\n"),
            baseline[:-1], baseline + b"# non-ASCII \xff\n",
        ]
        for data in mutations:
            with self.subTest(tail=data[-80:]), self.assertRaises((bundle.ContractError, UnicodeDecodeError)):
                bundle.requested_config(data, request)
        changed = copy.deepcopy(request)
        changed["config"]["required_changes"]["CONFIG_NOT_A_TRACE_REQUEST"] = {"from": None, "to": "y"}
        with self.assertRaises(bundle.ContractError):
            bundle.requested_config(baseline, changed)
        tampered = copy.deepcopy(recipe)
        tampered["l3_icc_trace_events_profile"]["requested_changes"]["CONFIG_UPROBE_EVENTS"]["to"] = "y"
        with self.assertRaisesRegex(bundle.ContractError, "fixed profile identity"):
            bundle.trace_events_selected(tampered)

    def test_exact_closure_rejects_extra_probes_instrumentation_missing_and_old_gate_drift(self):
        recipe, baseline, _, configured, _, validation, _ = self.selected_configs()
        before, expected, trace_delta = bundle.trace_events_expectations(baseline, recipe)
        self.assertEqual(set(recipe["l3_icc_trace_events_profile"]["enabled"]),
                         {"CONFIG_" + name for name in self.ENABLED})
        self.assertEqual(set(recipe["l3_icc_trace_events_profile"]["disabled"]),
                         {"CONFIG_" + name for name in self.DISABLED})
        self.assertEqual(bundle.qualify_config(baseline, configured, validation),
                         validation["config"]["required_changes"])
        self.assertEqual(trace_delta["CONFIG_FTRACE"], {"from": "n", "to": "y"})
        self.assertEqual(expected["CONFIG_UPROBE_EVENTS"], "n")
        self.assertIsNone(expected["CONFIG_KPROBE_EVENTS"])
        self.assertIsNone(expected["CONFIG_BPF_EVENTS"])
        original = bundle.parse_config(configured)
        for name, value in (
            ("CONFIG_UNDECLARED_TRACE_SIDE_EFFECT", "y"), ("CONFIG_FTRACE", "n"),
            ("CONFIG_TRACING", None), ("CONFIG_FUNCTION_TRACER", "y"),
            ("CONFIG_DYNAMIC_FTRACE", "y"), ("CONFIG_KPROBES", "y"),
            ("CONFIG_KPROBE_EVENTS", "y"), ("CONFIG_UPROBE_EVENTS", "y"),
            ("CONFIG_BPF_EVENTS", "y"), ("CONFIG_UPROBES", "y"),
            ("CONFIG_INTERCONNECT_QCOM_OSM_L3", "m"), ("CONFIG_MODULE_SIG_FORCE", "n"),
            ("CONFIG_VIDEO_QCOM_VENUS", "y"),
        ):
            bad = dict(original)
            if value is None:
                bad.pop(name)
            else:
                bad[name] = value
            with self.subTest(name=name), self.assertRaises(bundle.ContractError):
                bundle.qualify_config(baseline, self.fixtures.qce_canonical_config(bad), validation)
        for name in ("CONFIG_FTRACE", "CONFIG_KPROBES"):
            bad = dict(before)
            bad.pop(name)
            changed = copy.deepcopy(recipe)
            data = self.fixtures.qce_canonical_config(bad)
            changed["baseline"]["ikconfig"] = {"bytes": len(data), "sha256": bundle.digest(data)}
            with self.subTest(absent=name), self.assertRaisesRegex(bundle.ContractError, "baseline value/absence"):
                bundle.trace_events_expectations(data, changed)

    def test_conditional_visibility_uses_before_and_keeps_absence_distinct(self):
        cases = [
            {},
            {"CONFIG_BLOCK": "n", "CONFIG_FORTIFY_SOURCE": "n", "CONFIG_GCOV_KERNEL": "y"},
            {"CONFIG_SYSFS": None, "CONFIG_FORTIFY_SOURCE": None, "CONFIG_GCOV_KERNEL": None},
            {"CONFIG_BLOCK": None, "CONFIG_SYSFS": "n", "CONFIG_FORTIFY_SOURCE": "y"},
        ]
        for context in cases:
            with self.subTest(context=context):
                recipe, baseline, _, configured, _, validation, _ = self.selected_configs(context=context)
                actual = bundle.parse_config(configured)
                _, expected, delta = bundle.trace_events_expectations(baseline, recipe)
                self.assertEqual(bundle.qualify_config(baseline, configured, validation),
                                 validation["config"]["required_changes"])
                for name in ("CONFIG_BLK_DEV_IO_TRACE", "CONFIG_PROFILE_ALL_BRANCHES", "CONFIG_GCOV_PROFILE_FTRACE"):
                    self.assertEqual(actual.get(name), expected[name])
                    self.assertEqual(name in actual, expected[name] is not None)
                    self.assertEqual(name in delta, expected[name] is not None)
        recipe, baseline, _, _ = self.configs(context={"CONFIG_GCOV_KERNEL": "m"})
        recipe = bundle.trace_events_recipe(recipe)
        with self.assertRaisesRegex(bundle.ContractError, "finite baseline context"):
            bundle.trace_events_expectations(baseline, recipe)

    def test_precompile_preview_is_bounded_and_does_not_learn_unknown_after_keys(self):
        context = {name: "m" for name in self.recipe["l3_icc_trace_events_profile"]["module_context"]}
        context.update({"CONFIG_WLAN_VENDOR_ATH": "y", "CONFIG_ATH_DEBUG": "y",
                        "CONFIG_SAMPLES": "y", "CONFIG_GCOV_KERNEL": "y", "CONFIG_FORTIFY_SOURCE": "n"})
        _, baseline, _, configured, _, validation, _ = self.selected_configs(context=context)
        original = copy.deepcopy(validation)
        changed = bundle.parse_config(configured)
        for index in range(100):
            changed["CONFIG_UNDECLARED_%03d" % index] = '"' + "X" * 1000 + '"'
        data = self.fixtures.qce_canonical_config(changed)
        stream = io.StringIO()
        with redirect_stdout(stream):
            result = bundle.trace_events_delta_preview(baseline, data, validation)
        self.assertEqual(result["unexpected_count"], 100)
        self.assertEqual(len(result["unexpected"]), 8)
        self.assertIs(result["unexpected_truncated"], True)
        self.assertLessEqual(len(bundle.json_bytes(result)), 16 * 1024)
        self.assertLess(len(stream.getvalue().encode()), 16 * 1024)
        self.assertEqual(validation, original)
        with self.assertRaisesRegex(bundle.ContractError, "unexpected olddefconfig"):
            bundle.qualify_config(baseline, data, validation)

    def test_receipts_read_actual_owned_sources_and_preserve_false_runtime_scope(self):
        recipe, baseline, requested, configured, request, validation, _ = self.selected_configs()
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory)
            policy = self.owned_dependencies(source, recipe)
            request["l3_icc_trace_events_profile"] = recipe["l3_icc_trace_events_profile"]
            with patch.object(bundle, "L3_TRACE_EVENTS_PROFILE_SHA256", policy):
                self.assertEqual(bundle.qualify_config(baseline, configured, validation),
                                 validation["config"]["required_changes"])
                before = bundle.trace_events_source_inputs(baseline, source, recipe)
                result = bundle.trace_events_build_inputs(baseline, requested, configured, source, request)
                self.assertNotEqual(before["schema"], result["schema"])
                self.assertEqual(result["baseline_config"], recipe["baseline"]["ikconfig"])
                self.assertEqual(result["effective_config"], {"bytes": len(configured), "sha256": bundle.digest(configured)})
                self.assertEqual(result["requested_config"], {"bytes": len(requested), "sha256": bundle.digest(requested)})
                self.assertEqual((result["base_source_operations"], result["total_source_operations"]), (43, 44))
                self.assertEqual(len(result["dependency_sources"]), 34)
                for name in ("function_instrumentation_requested", "tracefs_registration_verified",
                             "interconnect_events_available_verified", "physical_or_guest_qualification"):
                    self.assertIs(result[name], False)
                self.assertLessEqual(len(bundle.json_bytes({bundle.L3_TRACE_EVENTS_FIELD: result})), 128 * 1024)
                leaf = source / "kernel/trace/Kconfig"
                original = leaf.read_bytes()
                leaf.write_bytes(original + b"late actual source change\n")
                with self.assertRaisesRegex(bundle.ContractError, "dependency .*identity mismatch"):
                    bundle.trace_events_build_inputs(baseline, requested, configured, source, request)
                leaf.write_bytes(original)
                target = source / "owned-replacement"
                target.write_bytes(original)
                leaf.unlink()
                leaf.symlink_to(target)
                with self.assertRaises(OSError):
                    bundle.trace_events_source_inputs(baseline, source, recipe)
        with self.assertRaisesRegex(bundle.ContractError, "receipt exceeds 128"):
            bundle.trace_events_bounded({"large": "x" * (128 * 1024)})
        bad = self.selected_configs()[0]
        bad["baseline"]["ikconfig"]["sha256"] = "0" * 64
        with self.assertRaisesRegex(bundle.ContractError, "baseline IKCONFIG"):
            bundle.trace_events_expectations(baseline, bad)

    def test_before_module_context_preserves_m_and_requests_iwlwifi_disable_only_when_visible(self):
        profile = self.recipe["l3_icc_trace_events_profile"]
        for mode in (None, "n", "m", "y"):
            context = {name: mode for name in profile["module_context"]}
            context.update({"CONFIG_WLAN_VENDOR_ATH": "y", "CONFIG_ATH_DEBUG": "y",
                            "CONFIG_SAMPLES": "y"})
            with self.subTest(mode=mode):
                recipe, baseline, requested, configured, request, validation, _ = self.selected_configs(context=context)
                before, expected, delta = bundle.trace_events_expectations(baseline, recipe)
                self.assertEqual(before.get("CONFIG_RPMSG"), mode)
                self.assertEqual(expected["CONFIG_RPMSG"], mode)
                self.assertEqual(expected["CONFIG_QCOM_PMIC_PDCHARGER_ULOG"],
                                 "n" if mode in ("m", "y") else None)
                self.assertEqual(expected["CONFIG_IWLWIFI_DEVICE_TRACING"],
                                 "n" if mode in ("m", "y") else None)
                self.assertEqual("CONFIG_IWLWIFI_DEVICE_TRACING" in request["config"]["required_changes"],
                                 mode in ("m", "y"))
                self.assertEqual(bundle.parse_config(requested).get("CONFIG_IWLWIFI_DEVICE_TRACING"),
                                 "n" if mode in ("m", "y") else None)
                self.assertEqual(bundle.qualify_config(baseline, configured, validation),
                                 validation["config"]["required_changes"])
                self.assertNotIn("CONFIG_RPMSG", delta)
                for name in ("CONFIG_SAMPLE_TRACE_EVENTS", "CONFIG_SAMPLE_TRACE_CUSTOM_EVENTS",
                             "CONFIG_SAMPLE_TRACE_PRINTK", "CONFIG_SAMPLE_TRACE_ARRAY"):
                    self.assertEqual(expected[name], "n")

    def test_active_kunit_sanitizer_combinations_are_rejected_before_new_instrumentation(self):
        for sanitizer in ("CONFIG_KASAN", "CONFIG_KCSAN", "CONFIG_KFENCE", "CONFIG_KMSAN"):
            for unit in ("m", "y"):
                context = {sanitizer: "y", "CONFIG_KUNIT": unit}
                with self.subTest(sanitizer=sanitizer, unit=unit):
                    recipe, baseline, _, _ = self.configs(context=context)
                    # The off request generator is unchanged; it does not impose
                    # the new opt-in combination gate or rewrite ALL_TESTS.
                    self.assertNotIn(b"CONFIG_ENABLE_DEFAULT_TRACERS",
                                     bundle.requested_config(baseline, bundle.venus_core_recipe(recipe)))
                    selected = bundle.trace_events_recipe(recipe)
                    with self.assertRaisesRegex(bundle.ContractError, "active KUnit/sanitizer combination"):
                        bundle.trace_events_expectations(baseline, selected)
        recipe, baseline, _, _, _, _, _ = self.selected_configs(
            context={"CONFIG_KUNIT": "m", "CONFIG_KASAN": "n"})
        _, expected, _ = bundle.trace_events_expectations(baseline, recipe)
        for name in recipe["l3_icc_trace_events_profile"]["unchanged_absent"]:
            self.assertIsNone(expected[name])

    def test_source_preflight_binds_same_selection_actual_files_and_unmodified_receipt(self):
        recipe, baseline, _, _, _, _, _ = self.selected_configs()
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            path, producer, record = self.fixtures.preflight(root)
            source = path.parent / "linux-6.12.114"
            memory_sources = L3MemorySnapshotTests.source_inputs(source)
            policy = self.owned_dependencies(source, recipe)
            target_path = source / "drivers/interconnect/core.c"
            target_path.parent.mkdir(parents=True, exist_ok=True)
            target_path.write_bytes(b"AUTHORED_MEMORY_CORE_NOT_KERNEL_QUALIFICATION\n")
            after = bundle.identity(target_path)
            operation = copy.deepcopy(bundle.L3_MEMORY_OPERATION)
            operation["target_identity"]["after"] = {key: after[key] for key in ("bytes", "sha256")}
            recipe["operations"][-1] = copy.deepcopy(operation)
            target = operation["target_identity"]
            baseline_path = path.parent / "baseline.config"
            baseline_path.write_bytes(baseline)
            record.update({
                "diagnostic_profile": bundle.L3_MEMORY_PROFILE,
                "trace_events_profile": bundle.L3_TRACE_EVENTS_PROFILE,
                "baseline_config": bundle.identity(baseline_path),
                "operations": [{"sequence": number, "completed": True} for number in range(1, 44)] + [{
                    "sequence": 44, "op": "patch", "input": copy.deepcopy(operation["input"]),
                    "raw_sha256": operation["input"]["sha256"],
                    "effective_sha256": operation["input"]["sha256"], "completed": True,
                    "target_identity": {"contract": copy.deepcopy(target),
                                        "before": {**target["before"], "mode": after["mode"]}, "after": after},
                    "header_map": {}, "exclude": [],
                }],
            })
            record["target_inventory"] = bundle.inventory(source)
            record["target_inventory_sha256"] = bundle.digest(bundle.json_bytes(record["target_inventory"]))
            with patch.object(bundle, "L3_MEMORY_SOURCES", memory_sources), \
                 patch.object(bundle, "L3_MEMORY_OPERATION", operation), \
                 patch.object(bundle, "L3_TRACE_EVENTS_PROFILE_SHA256", policy):
                record["l3_memory_snapshot"] = bundle.l3_memory_snapshot_inputs(baseline, source, phase="baseline")
                record[bundle.L3_TRACE_EVENTS_FIELD] = bundle.trace_events_source_inputs(baseline, source, recipe)
                bundle.write_json(path, record)
                read = lambda: bundle.qualified_preflight(
                    path, producer, l3_memory_snapshot=True, trace_events=recipe)
                self.assertEqual(read()[0], record)
                for field, value in (
                    ("required_module_count", 33), ("tracefs_registration_verified", True),
                    ("physical_or_guest_qualification", 0), ("base_source_operations", 42),
                ):
                    bad = copy.deepcopy(record)
                    bad[bundle.L3_TRACE_EVENTS_FIELD][field] = value
                    bundle.write_json(path, bad)
                    with self.subTest(field=field), self.assertRaisesRegex(bundle.ContractError, "input facts differ"):
                        read()
                for key in ("trace_events_profile", bundle.L3_TRACE_EVENTS_FIELD):
                    bad = copy.deepcopy(record)
                    del bad[key]
                    bundle.write_json(path, bad)
                    with self.subTest(missing=key), self.assertRaises(bundle.ContractError):
                        read()
                bundle.write_json(path, record)
                with patch.object(bundle, "trace_events_sources", side_effect=AssertionError("unselected source read")):
                    with self.assertRaisesRegex(bundle.ContractError, "cannot enter an unselected"):
                        bundle.qualified_preflight(path, producer, l3_memory_snapshot=True)
                for leaf in (baseline_path, source / "kernel/trace/Kconfig"):
                    raw = leaf.read_bytes()
                    leaf.write_bytes(raw + b"late retained input change\n")
                    with self.subTest(late=str(leaf)), self.assertRaises(bundle.ContractError):
                        read()
                    leaf.write_bytes(raw)
                self.assertEqual(read()[0], record)

    def installed_seed(self, directory, count=32):
        seed = self.venus.fixture(directory)
        helper = seed["paths"].pop("venus-buffer-helper.ko")
        (seed["module_root"] / helper).unlink()
        del seed["depends"]["venus-buffer-helper.ko"]
        for name, relative in self.EXTRA_PATHS.items():
            path = seed["module_root"] / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(MsmInstalledDiagnosticTests.signed_fixture(name))
            path.chmod(0o644)
            seed["paths"][name] = relative
        seed["depends"].update({
            "venus-core.ko": ["mdt_loader", "videobuf2_v4l2", "v4l2_mem2mem"],
            "videobuf2-v4l2.ko": ["videobuf2_common"],
            "v4l2-mem2mem.ko": ["videobuf2_common"],
            "videobuf2-common.ko": [],
        })
        # The removed helper made v4l2_cci reachable in the old Venus graph.
        # Keep a depmod-only transitive edge within this replacement graph so
        # both root closures agree for the authored N31, N32 and N33 cases.
        seed["dep_extra"]["venus-core.ko"] = ["videobuf2_common"]
        if count == 31:
            relative = seed["paths"].pop("videobuf2-v4l2.ko")
            (seed["module_root"] / relative).unlink()
            del seed["depends"]["videobuf2-v4l2.ko"]
            seed["depends"]["venus-core.ko"].remove("videobuf2_v4l2")
        elif count == 33:
            relative = "kernel/drivers/media/platform/qcom/venus/venus-extra.ko"
            path = seed["module_root"] / relative
            path.write_bytes(MsmInstalledDiagnosticTests.signed_fixture(path.name))
            path.chmod(0o644)
            seed["paths"][path.name] = relative
            seed["depends"][path.name] = []
            seed["depends"]["venus-core.ko"].append("venus_extra")
        self.venus.write_dep(seed)
        return seed

    def build_fixture(self, root, case="valid"):
        from contextlib import ExitStack
        import shutil
        trace_selected = not case.startswith("off-")
        count = 31 if case.endswith("-31") else 33 if case.endswith("-33") else 32
        seed = self.installed_seed(root / "owned-installed", count=count)
        source = root / "owned-source"
        source.mkdir()
        recipe = self.fixtures.config_source_fixture(source)
        recipe = bundle.l3_diagnostic_recipe(recipe, memory_snapshot=True)
        venus_sources, memory_sources = {}, {}
        for group, destination in (
            (recipe["qce_hash_profile"]["dependency_sources"], None),
            (recipe["bwmon_profile"]["dependency_sources"], None),
            (bundle.VENUS_SOURCES, venus_sources), (bundle.L3_MEMORY_SOURCES, memory_sources),
        ):
            for name in group:
                path = source / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(("AUTHORED_BUILD_DEPENDENCY_" + name + "\n").encode())
                data = path.read_bytes()
                ident = {"bytes": len(data), "sha256": bundle.digest(data)}
                if destination is None:
                    group[name] = ident
                else:
                    destination[name] = ident
        (source / "scripts").mkdir(exist_ok=True)
        (source / "scripts/tools-support-relr.sh").write_bytes(b"AUTHORED_NOT_EXECUTED\n")
        recipe, baseline, configured, off_configured = self.configs(
            recipe, {"CONFIG_IWLWIFI": "m"} if case == "iwlwifi-enabled" else None)
        policy = self.owned_dependencies(source, recipe)
        if not trace_selected:
            configured = off_configured
        if case == "unknown-delta":
            configured += b"CONFIG_UNDECLARED_TRACE_SIDE_EFFECT=y\n"
        archive, preflight = root / "kernel.tar.xz", root / "preflight.json"
        archive.write_bytes(b"AUTHORED_ARCHIVE_NOT_EXTRACTED")
        preflight.write_bytes(b"AUTHORED_PREFLIGHT_NOT_SOURCE_QUALIFICATION")
        producer = {"tracked_status": "", "commit": "a" * 40, "tree": "b" * 40}
        prior = {"target_inventory_sha256": bundle.digest(bundle.json_bytes({})),
                 "target_inventory": {}, "operations": recipe["operations"]}
        output, release = root / "build", recipe["config"]["new_release"]
        certificate = b"AUTHORED_NEW_CERTIFICATE_" + b"C" * 300
        header = bytearray(64)
        header[56:60] = b"ARMd"
        image = bytes(header) + certificate + b"IKCFG_ST" + gzip.compress(configured, mtime=0) + b"IKCFG_ED"
        builtin = "".join(name + "\n" for name in (
            "drivers/interconnect/qcom/icc-osm-l3.ko", "drivers/phy/qualcomm/phy-qcom-qmp-ufs.ko",
            *recipe["qce_hash_profile"]["builtin_objects"])).encode()
        tools = copy.deepcopy(seed["tools"])
        tools["tools"]["host_gcc"] = {"path": "AUTHORED_HOST_CC"}
        tools["tools"]["host_depmod"] = {"path": "AUTHORED_DEPMOD"}
        binutils = {"cc_argv": ["AUTHORED_CC"],
                    "selected_tools": {name: {"path": "AUTHORED_" + name} for name in ("ld", "nm", "objcopy")}}
        events, stream = [], io.StringIO()

        def prepared(*args):
            (output / "prepared").mkdir()
            baseline_path = output / "prepared/baseline.config"
            baseline_path.write_bytes(baseline)
            bundle.write_json(output / "prepared/full-source-inventory.json", bundle.inventory(source))
            record = {"target_inventory": {}, "operations": recipe["operations"],
                      "baseline_config": bundle.identity(baseline_path), "archive": bundle.identity(archive)}
            if trace_selected:
                record[bundle.L3_TRACE_EVENTS_FIELD] = bundle.trace_events_source_inputs(baseline, source, recipe)
            return source, record

        def command(commands, argv, **kwargs):
            args = [str(value) for value in argv]
            commands.records.append({"argv": args, "exit_code": 0, "authored_tool_boundary": True})
            if args[-1] == "olddefconfig":
                events.append("olddefconfig")
                (output / "out/.config").write_bytes(configured)
                return b""
            if args[-1].endswith("scripts/tools-support-relr.sh"):
                return b""
            if args[-1] == "kernelrelease":
                return (release + "\n").encode()
            if args[-2:] == ["Image", "modules"]:
                events.append("compile")
                for relative, data in {
                    "arch/arm64/boot/Image": image, "modules.builtin": builtin,
                    "certs/signing_key.x509": certificate, "certs/x509_certificate_list": b"",
                    "certs/signing_key.pem": b"OWNED_PRIVATE_KEY_CLEANUP",
                    "Module.symvers": b"owned symbols\n", "modules.order": b"owned order\n",
                }.items():
                    path = output / "out" / relative
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_bytes(data)
                return b""
            if "modules_install" in args:
                events.append("install")
                shutil.copytree(seed["module_root"], output / "installed/lib/modules" / release)
                return b""
            if args[:2] == ["openssl", "x509"]:
                if "-out" in args:
                    Path(args[args.index("-out") + 1]).write_bytes(b"OWNED_PUBLIC_PEM\n")
                    return b""
                return b"Public Key Algorithm: rsaEncryption\n"
            return seed["commands"].run(argv)

        original_discovery, original_seal = bundle.discover_venus_core, bundle.venus_sealed_names
        def discovery(*args, **kwargs):
            self.assertIn("install", events)
            events.append("discover")
            result = original_discovery(*args, **kwargs)
            self.assertEqual(result[0]["resolved_module_count"], count)
            return result

        def tool_retention(*args):
            events.append("old-tool-retention")
            if case == "late-source":
                path = source / "kernel/trace/Kconfig"
                path.write_bytes(path.read_bytes() + b"late dependency mutation\n")

        def seal(*args):
            names = original_seal(*args)
            if "after-old-config-check" not in events:
                events.append("after-old-config-check")
                if case == "late-config":
                    path = output / "out/.config"
                    path.write_bytes(path.read_bytes() + b"# late effective config mutation\n")
                elif case == "late-requested":
                    path = output / "diagnostics/trace-events-requested.config"
                    path.write_bytes(path.read_bytes() + b"# late request mutation\n")
                elif case == "late-receipt":
                    args[1][bundle.L3_TRACE_EVENTS_FIELD]["configuration_closure_verified"] = False
            return names

        failure = None
        # Only source assembly, tool execution and toolchain admission are stubs.
        # Whole config/delta admission, actual owned dependency reads, Image/config
        # equality, installed discovery/signature predicates, sealing and retention
        # are production functions. This is not a kernel build or crypto proof.
        with ExitStack() as stack:
            stack.enter_context(patch.object(bundle, "L3_TRACE_EVENTS_PROFILE_SHA256", policy))
            stack.enter_context(patch.object(bundle, "VENUS_SOURCES", venus_sources))
            stack.enter_context(patch.object(bundle, "L3_MEMORY_SOURCES", memory_sources))
            if trace_selected:
                recipe = bundle.trace_events_recipe(recipe)
                prior[bundle.L3_TRACE_EVENTS_FIELD] = bundle.trace_events_source_inputs(baseline, source, recipe)
            else:
                stack.enter_context(patch.object(bundle, "trace_events_sources",
                                                 side_effect=AssertionError("off trace source read")))
            for name, value in (
                ("source_identity", producer), ("qualified_preflight", (prior, bundle.identity(preflight))),
                ("toolchain", ("AUTHORED-", tools)), ("build_binutils", ([], binutils)),
                ("qualify_selected_tool_config", {"authored_toolchain_boundary": True}),
            ):
                stack.enter_context(patch.object(bundle, name, return_value=value))
            stack.enter_context(patch.object(bundle, "prepare", side_effect=prepared))
            stack.enter_context(patch.object(bundle, "input_bytes", return_value=seed["history"]))
            stack.enter_context(patch.object(bundle.Commands, "run", new=command))
            stack.enter_context(patch.object(bundle, "msm_command", side_effect=seed["bounded"]))
            stack.enter_context(patch.object(bundle, "discover_venus_core", side_effect=discovery))
            stack.enter_context(patch.object(bundle, "verify_toolchain_retained", side_effect=tool_retention))
            stack.enter_context(patch.object(bundle, "venus_sealed_names", side_effect=seal))
            stack.enter_context(redirect_stdout(stream))
            try:
                bundle.build(recipe, archive, root / "tools", root / "binutils", preflight,
                             output, 2, module_profile=bundle.VENUS_MODULE_PROFILE)
            except bundle.ContractError as exc:
                failure = str(exc)
        record = json.loads((output / "diagnostics/build-receipt.json").read_bytes())
        self.assertIs(record["qualified_bundle"], failure is None)
        self.assertIs(record["private_key_removed"], True)
        self.assertFalse((output / "out/certs/signing_key.pem").exists())
        self.assertEqual((output / "public").exists(), failure is None)
        return record, events, stream.getvalue(), failure, recipe, output

    def test_actual_build_control_flow_checks_full_delta_before_image_and_seals_retained_n32(self):
        for case in ("valid", "iwlwifi-enabled", "unknown-delta"):
            with self.subTest(case=case), tempfile.TemporaryDirectory() as directory:
                record, events, stdout, failure, recipe, output = self.build_fixture(Path(directory), case)
                self.assertIn("ICC_TRACE_EVENTS_CONFIG_DELTA_V1 ", stdout)
                if case == "unknown-delta":
                    self.assertIn("unexpected olddefconfig changes", failure)
                    self.assertEqual(events, ["olddefconfig"])
                    self.assertNotIn(bundle.L3_TRACE_EVENTS_FIELD, record)
                    self.assertIn("CONFIG_UNDECLARED_TRACE_SIDE_EFFECT", stdout)
                else:
                    self.assertIsNone(failure)
                    self.assertEqual(events[:4], ["olddefconfig", "compile", "install", "discover"])
                    self.assertEqual(len(record["modules"]), 32)
                    self.assertEqual(len(record["public_files"]), 38)
                    self.assertEqual(len(bundle.inventory(output / "public")), 39)
                    self.assertEqual((output / "public/bundle.json").read_bytes(),
                                     (output / "diagnostics/build-receipt.json").read_bytes())
                    inputs = record[bundle.L3_TRACE_EVENTS_FIELD]
                    self.assertEqual("CONFIG_IWLWIFI_DEVICE_TRACING" in inputs["requested_changes"],
                                     case == "iwlwifi-enabled")
                    self.assertIs(inputs["configuration_closure_verified"], True)
                    self.assertIs(inputs["tracefs_registration_verified"], False)
                    self.assertIs(inputs["physical_or_guest_qualification"], False)
                    self.assertEqual(inputs["effective_config"], {
                        key: record["public_files"]["config"][key] for key in ("bytes", "sha256")})

    def test_after_old_final_gates_actual_dependency_config_request_and_receipt_drift_block_public(self):
        for case, message in (
            ("late-source", "trace-events dependency"),
            ("late-config", "retained effective/baseline/requested config changed"),
            ("late-requested", "retained effective/baseline/requested config changed"),
            ("late-receipt", "final source/config input facts changed"),
        ):
            with self.subTest(case=case), tempfile.TemporaryDirectory() as directory:
                record, events, _, failure, _, _ = self.build_fixture(Path(directory), case)
                self.assertIn("old-tool-retention", events)
                self.assertIn("after-old-config-check", events)
                self.assertIn(message, failure)
                self.assertIs(record["qualified_bundle"], False)
                self.assertIn(bundle.L3_TRACE_EVENTS_FIELD, record)

    def test_real_installed_graph_n31_n33_are_rejected_only_for_selected_trace_cohort(self):
        for case in ("on-31", "on-33", "off-31"):
            with self.subTest(case=case), tempfile.TemporaryDirectory() as directory:
                record, events, stdout, failure, _, _ = self.build_fixture(Path(directory), case)
                self.assertEqual(events[:4], ["olddefconfig", "compile", "install", "discover"])
                if case.startswith("on-"):
                    self.assertIn("actual unchanged N32", failure)
                    self.assertIs(record["qualified_bundle"], False)
                else:
                    self.assertIsNone(failure)
                    self.assertEqual(len(record["modules"]), 31)
                    self.assertNotIn(bundle.L3_TRACE_EVENTS_FIELD, record)
                    self.assertNotIn("trace_events_profile", record)
                    self.assertNotIn("ICC_TRACE_EVENTS_CONFIG_DELTA_V1", stdout)

    def test_workflow_uses_one_fixed_normal_push_selector_for_source_and_build(self):
        path = bundle.REPO / ".github/workflows/icc-kernel-bundle.yml"
        text = path.read_text()
        branch = "codex/l3-icc-trace-events-producer-20261213-847964cc"
        self.assertIn("branches: [main, '" + branch + "']", text)
        self.assertIn("if: github.event_name != 'pull_request' || github.head_ref != '" + branch + "'", text)
        self.assertIn("github.event_name == 'push' && github.ref == 'refs/heads/" + branch + "'", text)
        self.assertEqual(text.count('case "$ICC_TRACE_EVENTS" in'), 2)
        self.assertEqual(text.count('true) trace_options+=(--l3-icc-trace-events) ;;'), 2)
        self.assertEqual(text.count('--l3-icc-memory-snapshot "${trace_options[@]}"'), 2)
        self.assertIn("timeout-minutes: 240", text)
        self.assertIn('test_icc_kernel_bundle.py', text)
        self.assertIn('python3 -B -O scripts/research/build/test_icc_kernel_bundle.py', text)
        self.assertIn("if: success() && steps.bundle.outcome == 'success'", text)


if __name__ == "__main__":
    unittest.main(verbosity=2)
