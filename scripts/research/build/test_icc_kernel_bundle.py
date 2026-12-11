#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Host contract tests only. No kernel build, QEMU, device, or network access."""
import copy
import gzip
import io
import json
import os
from pathlib import Path
import struct
import tarfile
import tempfile
import unittest
from unittest.mock import patch

import icc_kernel_bundle as bundle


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
                 "operations": [{"completed": True} for _ in range(41)],
                 "target_inventory": inventory,
                 "target_inventory_sha256": bundle.digest(bundle.json_bytes(inventory))}
        receipt = prepared / "prepared-source.json"
        bundle.write_json(receipt, value)
        return receipt, producer, value

    def test_fixed_base_order_and_three_explicit_mappings(self):
        self.assertEqual(self.recipe["source_commit"], bundle.BASE)
        ops = self.recipe["operations"]
        self.assertEqual([op["sequence"] for op in ops], list(range(1, 42)))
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
        op = self.recipe["operations"][-1]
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
            value["operations"].pop()
            bundle.write_json(path, value)
            with self.assertRaises(bundle.ContractError):
                bundle.qualified_preflight(path, producer)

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
