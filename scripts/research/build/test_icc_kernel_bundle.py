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
import tarfile
import tempfile
import unittest
from unittest.mock import patch

import icc_kernel_bundle as bundle

# Independent record of the olddefconfig baseline/effective pair observed in
# GitHub Actions run 48879263145 (head 077727ad37a0bbd6a31b75f25aaee83a299207ef),
# transcribed from the diagnostics artifact
# tb371fc-icc-diagnostics-48879263145-1 (build/diagnostics/effective.config and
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
 'CONFIG_LOCALVERSION': {'from': '"-tb371fc-round17"', 'to': '"-tb371fc-icc1"'}}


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
        self.assertEqual(len(delta), 15)  # two requested plus thirteen guarded
        self.assertNotIn("CONFIG_RELR", delta)
        self.assertNotIn("CONFIG_TOOLS_SUPPORT_RELR", delta)
        self.assertEqual(self.recipe["config"]["toolchain_metadata_only"],
                         ["CONFIG_CC_VERSION_TEXT", "CONFIG_AS_VERSION", "CONFIG_LD_VERSION"])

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
                 "operations": [{"completed": True} for _ in range(42)],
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

    def test_uart_report_patch_preserves_all_41_inputs_and_binds_target(self):
        ops = self.recipe["operations"]
        self.assertEqual(len(ops), 42)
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
        self.assertEqual([op["sequence"] for op in ops], list(range(1, 43)))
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


if __name__ == "__main__":
    unittest.main(verbosity=2)
