#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Source/real-newc regressions; synthetic archives do not claim a guest run."""
import gzip
import hashlib
import importlib.util
from pathlib import Path
import stat
import unittest
from unittest import mock

import build_early_suppliers as build
import derive_early_suppliers_initrd as image

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[3]
legacy = image.load_legacy(REPO)


def newc(entries):
    data = bytearray()
    for ino, (name, mode, value, nlink) in enumerate(entries + [("TRAILER!!!", 0, b"", 1)], 1):
        raw = name.encode() + b"\0"
        fields = (ino, mode, 0, 0, nlink, 12345, len(value), 0, 0, 0, 0, len(raw), 0)
        data.extend(b"070701" + b"".join(f"{x:08x}".encode() for x in fields))
        data.extend(raw)
        data.extend(b"\0" * ((-len(data)) % 4))
        data.extend(value)
        data.extend(b"\0" * ((-len(data)) % 4))
    data.extend(b"\0" * ((-len(data)) % 512))
    return bytes(data)


class SourceTests(unittest.TestCase):
    def parent(self):
        path = REPO / build.PARENT_RECIPE
        spec = importlib.util.spec_from_file_location("supplier_parent_test", path)
        base = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(base)
        original = (REPO / "scripts/research/selinux/early_init.c").read_bytes()
        guard = path.with_name("audit_printk_guard.inc").read_bytes()
        source, unused = base.derive_source(original, guard, 3835468, audit_printk_optional=True)
        return source

    def test_exact_parent_security_flow_precedes_supplier_load(self):
        source = self.parent()
        fragment = (HERE / "early_suppliers.inc").read_bytes()
        result = build.derive_source(source, fragment)
        self.assertEqual(result.count(b"load_early_suppliers(&api, labels);"), 1)
        call = result.index(b"load_early_suppliers(&api, labels);")
        self.assertLess(result.index(b'api.restorecon("/", flags)'), call)
        self.assertLess(result.index(b'fail("enforcing-state-changed")'), call)
        self.assertLess(call, result.index(b'phase = "exec-systemd";'))
        # Removing the four declared insertions recovers every original byte.
        recovered = result.replace(build.MARKER.encode(), b"TB371FC_EARLY_SELINUX_PORTABLE_V1", 1)
        recovered = recovered.replace(build.FAIL_DIAGNOSTIC, b"", 1)
        recovered = recovered.replace(fragment + b"\n", b"", 1)
        recovered = recovered.replace(b"        load_early_suppliers(&api, labels);\n", b"", 1)
        self.assertEqual(recovered, source)
        self.assertIn(b'O_NOFOLLOW | O_NONBLOCK', result)
        self.assertEqual(result.count(b'_exit(EXIT_FAILURE);'), source.count(b'_exit(EXIT_FAILURE);'))

    def test_changed_parent_rejected(self):
        with self.assertRaisesRegex(ValueError, "qualified portable parent"):
            build.derive_source(self.parent() + b"\n", b"")

    def test_explicit_oomd_parent_retains_its_policy_size(self):
        parent = self.parent().replace(b"st.st_size != 3835468", b"st.st_size != 3835480", 1)
        self.assertEqual(build.sha(parent), build.PARENT_PROFILES["oomd-journal-v1"]["source_sha256"])
        derived = build.derive_source(parent, (HERE / "early_suppliers.inc").read_bytes(), "oomd-journal-v1")
        self.assertIn(b"st.st_size != 3835480", derived)
        self.assertNotIn(b"st.st_size != 3835468", derived)
        with self.assertRaisesRegex(ValueError, "qualified portable parent"):
            build.derive_source(parent, b"", "portable-v1")

    def test_canonical_parent_cannot_use_oomd_binding(self):
        with self.assertRaisesRegex(ValueError, "qualified portable parent"):
            build.derive_source(self.parent(), b"", "oomd-journal-v1")

    def native_parent(self):
        return self.parent().replace(b"TB371FC_EARLY_SELINUX_PORTABLE_V1", b"TB371FC_EARLY_SELINUX_V4", 1).replace(
            b"        /* No request: leave printk/audit settings unchanged. */",
            b"        /* No opt-in: retain the kernel defaults on the native board.\n"
            b"         * Explicit diagnostic requests still require the generic-VM guard. */", 1)

    def test_native_ancestor_retains_every_non_supplier_source_byte(self):
        parent = self.native_parent()
        self.assertEqual(build.sha(parent), build.PARENT_PROFILES["native-development-v1"]["source_sha256"])
        fragment = (HERE / "early_suppliers.inc").read_bytes()
        result = build.derive_source(parent, fragment, "native-development-v1")
        recovered = result.replace(build.MARKER.encode(), b"TB371FC_EARLY_SELINUX_V4", 1)
        recovered = recovered.replace(build.FAIL_DIAGNOSTIC, b"", 1).replace(fragment + b"\n", b"", 1)
        recovered = recovered.replace(b"        load_early_suppliers(&api, labels);\n", b"", 1)
        self.assertEqual(recovered, parent)
        self.assertLess(result.index(b'fail("enforcing-state-changed")'),
                        result.index(b"load_early_suppliers(&api, labels);"))

    def test_native_and_portable_ancestors_cannot_be_interchanged(self):
        for source, profile in ((self.native_parent(), "portable-v1"),
                                (self.parent(), "native-development-v1")):
            with self.subTest(profile=profile), self.assertRaisesRegex(ValueError, "qualified portable parent"):
                build.derive_source(source, b"", profile)

    def test_native_parent_cannot_accept_a_portable_receipt(self):
        class Args:
            native_media_result = None
        with self.assertRaisesRegex(ValueError, "fixed native-development parent receipt"):
            build.native_parent_inputs(None, Args(), {"completed": True}, b"{}", Path("/unused"),
                                        build.PARENT_PROFILES["native-development-v1"])

    def test_matching_waiter_changes_only_exact_target_size(self):
        original = (REPO / build.WAITER_SOURCE).read_bytes()
        derived = build.derive_waiter(original, 73000)
        self.assertEqual(derived.replace(b"#define HELPER_SIZE 73000", b"#define HELPER_SIZE 72528", 1),
                         original)
        for source, size in ((original + b"\n", 73000), (original, 72528), (original, 0)):
            with self.subTest(size=size), self.assertRaises(ValueError):
                build.derive_waiter(source, size)

    def test_second_member_replacement_preserves_first(self):
        old_init = b"synthetic-old-init"
        old_waiter = b"synthetic-old-waiter"
        entries = [(".", stat.S_IFDIR | 0o755, b"", 2),
                   ("init", stat.S_IFREG | 0o755, old_init, 1),
                   ("init.tmpfs-wait", stat.S_IFREG | 0o755, old_waiter, 1)]
        archive = legacy.Newc(newc(entries), "two-member-fixture")
        first = image.replace_member(legacy, archive, b"new init", "init", build.sha(old_init), len(old_init))
        second = image.replace_member(legacy, legacy.Newc(first, "first"), b"new waiter",
                                      "init.tmpfs-wait", build.sha(old_waiter), len(old_waiter))
        final = legacy.Newc(second, "final")
        self.assertEqual(bytes(final.payload(final.regular("init"))), b"new init")
        self.assertEqual(bytes(final.payload(final.regular("init.tmpfs-wait"))), b"new waiter")


class ArchiveTests(unittest.TestCase):
    def setUp(self):
        self.fake_init = b"synthetic-original".ljust(72528, b"\0")
        self.entries = [(".", stat.S_IFDIR | 0o755, b"", 2),
                        ("init", stat.S_IFREG | 0o755, self.fake_init, 1),
                        ("payload", stat.S_IFREG | 0o640, b"unchanged\r\nbytes", 1),
                        ("alias", stat.S_IFLNK | 0o777, b"payload", 1)]

    def test_replacement_preserves_other_raw_records_and_links(self):
        original = legacy.Newc(newc(self.entries), "fixture")
        with mock.patch.object(image, "PARENT_ELF_SHA", hashlib.sha256(self.fake_init).hexdigest()):
            result = image.replace_init(legacy, original, b"replacement" * 7000)
        after = legacy.Newc(result, "candidate")
        self.assertEqual(bytes(after.payload(after.regular("alias"))), b"unchanged\r\nbytes")
        for name in (".", "payload", "alias"):
            fields = ("path", "mode", "uid", "gid", "nlink", "inode_key", "stored_size", "size", "sha256")
            self.assertEqual({k: original.entries[name][k] for k in fields},
                             {k: after.entries[name][k] for k in fields})

    def test_unqualified_original_init_rejected(self):
        with self.assertRaisesRegex(ValueError, "fixed ordinary portable init"):
            image.replace_init(legacy, legacy.Newc(newc(self.entries), "fixture"), b"new")

    def test_hardlinked_init_rejected(self):
        self.entries[1] = ("init", stat.S_IFREG | 0o755, self.fake_init, 2)
        with mock.patch.object(image, "PARENT_ELF_SHA", hashlib.sha256(self.fake_init).hexdigest()):
            with self.assertRaisesRegex(ValueError, "fixed ordinary portable init"):
                image.replace_init(legacy, legacy.Newc(newc(self.entries), "fixture"), b"new")

    def test_second_gzip_member_and_corruption_rejected(self):
        early = newc([])
        main = gzip.compress(newc(self.entries), mtime=0)
        self.assertEqual(image.parse_image(legacy, early + main).records, 4)
        for bad in (early + main + gzip.compress(b"extra"), early + main[:-1]):
            with self.subTest(size=len(bad)), self.assertRaises(ValueError):
                image.parse_image(legacy, bad)

    def test_actual_dracut_root_directory_is_preserved(self):
        early = newc([(".", stat.S_IFDIR | 0o700, b"", 2)])
        main = gzip.compress(newc(self.entries), mtime=0)
        self.assertEqual(len(early), 512)
        self.assertEqual(image.parse_image(legacy, early + main).records, 4)

    def test_other_early_archive_payload_rejected(self):
        early = newc([("unexpected", stat.S_IFREG | 0o644, b"payload", 1)])
        main = gzip.compress(newc(self.entries), mtime=0)
        with self.assertRaisesRegex(ValueError, "only its empty root"):
            image.parse_image(legacy, early + main)


class InventoryTests(unittest.TestCase):
    def archive(self, builtin):
        regulator = "kernel/drivers/regulator/qcom-rpmh-regulator.ko"
        display = "kernel/drivers/clk/qcom/dispcc-sm8250.ko"
        qnoc = "kernel/drivers/interconnect/qcom/qnoc-sm8250.ko"
        icc = "kernel/drivers/interconnect/qcom/icc-rpmh.ko"
        modules = [regulator, display] + ([] if builtin else [icc, qnoc])
        deps = "".join(name + ":" + (" " + icc if name == qnoc else "") + "\n" for name in modules)
        payloads = {image.PREFIX + name: ("synthetic " + name).encode() for name in modules}
        payloads[image.PREFIX + "modules.dep"] = deps.encode()
        payloads[image.PREFIX + "modules.builtin"] = (qnoc + "\n").encode() if builtin else b""
        directories = {"."}
        for name in payloads:
            directories.update(str(p) for p in Path(name).parents if str(p) != ".")
        entries = [(name, stat.S_IFDIR | 0o755, b"", 2)
                   for name in sorted(directories, key=lambda x: (x.count("/"), x))]
        entries.extend((name, stat.S_IFREG | 0o644, data, 1) for name, data in sorted(payloads.items()))
        return legacy.Newc(newc(entries), "inventory")

    def test_inventory_selects_real_loadable_dependency_closure(self):
        result = image.supplier_inventory(self.archive(False))
        self.assertEqual([r["kind"] for r in result["suppliers"]], ["signed-loadable"] * 3)
        self.assertEqual(len(result["suppliers"][1]["dependency_closure"]), 2)

    def test_builtin_provider_requires_no_fake_module_file(self):
        result = image.supplier_inventory(self.archive(True))
        self.assertEqual(result["suppliers"][1]["kind"], "builtin")
        self.assertEqual(result["included_module_count"], 2)

    def test_absent_builtin_provider_fails(self):
        archive = self.archive(True)
        del archive.entries[image.PREFIX + "modules.builtin"]
        with self.assertRaisesRegex(ValueError, "missing"):
            image.supplier_inventory(archive)


if __name__ == "__main__":
    unittest.main()
