#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Reject stale identities, aliases and metadata drift without opening media."""
import copy
from pathlib import Path
from types import SimpleNamespace
import unittest
import build_native_display_media as media


class NativeMediaTests(unittest.TestCase):
    def test_command_and_member_paths_are_canonical(self):
        for value in [".", "../root", "/absolute", "a/../b", "a\nb", 'a"b', "a\\b", "a//b", "./a", "a b"]:
            with self.subTest(value=value), self.assertRaises(ValueError):
                media.relative(value)
        for value in ['relative', '/tmp/a"b', "/tmp/a\nb", "/tmp/../b", "/tmp/a b", "/tmp/./a"]:
            with self.subTest(value=value), self.assertRaises(ValueError):
                media.command_path(Path(value) if value == "relative" else value)

    def test_complete_label_includes_one_terminal_nul(self):
        good = b"system_u:object_r:modules_object_t:s0\0"
        media.validate_context(good, len(good))
        for value, size in [(good[:-1], len(good)), (good[:-1], len(good)-1),
                            (good + b"tail", len(good)+4), (good[:-1]+b"\0x\0", len(good)+2)]:
            with self.subTest(value=value), self.assertRaises(ValueError):
                media.validate_context(value, size)

    def test_single_inode_has_its_original_owner_and_mode(self):
        text = ('Inode: 17 Type: regular Mode: 0640\n'
                'User: 1001 Group: 1002 Project: 0 Size: 39\nLinks: 1\n'
                'Extended attributes:\n  security.selinux (38) = "context"\n')
        found = media.inspect_stat(text)
        self.assertEqual((found["mode"], found["uid"], found["gid"]), (0o640, 1001, 1002))
        for changed in [text.replace("Links: 1", "Links: 2"), text.replace("regular", "symlink"),
                        text + "  system.posix_acl_access (52)\n", text.replace("(38)", "(4097)"),
                        text.replace('  security.selinux (38) = "context"\n', "")]:
            with self.subTest(changed=changed), self.assertRaises(ValueError):
                media.inspect_stat(changed)

    def test_debugfs_failure_is_not_success_from_process_exit(self):
        blocks = media.debug_blocks(b"debugfs: stat /missing\n")
        with self.assertRaises(ValueError):
            media.inspect_stat(blocks["stat /missing"])

    def test_duplicate_debugfs_command_rejected(self):
        with self.assertRaises(ValueError):
            media.debug_blocks(b"debugfs: stat /a\nx\ndebugfs: stat /a\ny\n")

    def test_active_release_namespace_rejects_stale_index_and_symlink(self):
        root = media.PREFIX.rstrip("/")
        expected = [media.PREFIX + "modules.dep"]
        good = {"ls -p /" + root: "/10/040700/0/0/.//\n/2/040755/0/0/..//\n/12/100600/0/0/modules.dep/12/\n"}
        self.assertEqual(media.parse_module_listing(good, expected), {"files": 1, "directories": 1})
        for body in [good["ls -p /"+root] + "/13/100600/0/0/stale.bin/2/\n",
                     good["ls -p /"+root].replace("100600", "120777")]:
            with self.subTest(body=body), self.assertRaises(ValueError):
                media.parse_module_listing({"ls -p /"+root: body}, expected)

    def archive_fixture(self):
        manifest = {"directories": [["usr",0o755],["usr/lib",0o755]],
                    "symlinks":[["lib","usr/lib"]],
                    "files":[["init",0o755,"literal","x",1,"a"*64]],
                    "initrd_module_paths":["kernel/test.ko"]}
        modules = {"kernel/test.ko":{"mode":0o600,"bytes":3,"sha256":"b"*64}}
        indexes = {name:{"bytes":0,"sha256":"c"*64} for name in media.INDEX_NAMES}
        expected = media.expected_archive_map(manifest,modules,indexes)
        entries = {}
        for name,row in expected.items():
            entries[name] = dict(row,uid=0,gid=0,nlink=1 if row["kind"] != "directory" else 2,
                                 size=row.get("size",0),stored_size=row.get("size",0))
        return expected, SimpleNamespace(entries=entries, records=len(entries))

    def test_exact_archive_positive(self):
        expected, parsed = self.archive_fixture()
        result = media.verify_archive_map(parsed,expected)
        self.assertTrue(result["modes_types_and_links_exact"])

    def test_archive_rejects_unknown_or_missing_path(self):
        expected, parsed = self.archive_fixture()
        parsed.entries["unknown"] = copy.deepcopy(parsed.entries["init"])
        parsed.records += 1
        with self.assertRaises(ValueError):
            media.verify_archive_map(parsed, expected)
        expected, parsed = self.archive_fixture()
        del parsed.entries["init"];parsed.records-=1
        with self.assertRaises(ValueError):
            media.verify_archive_map(parsed, expected)

    def test_archive_rejects_permission_and_owner_drift(self):
        for path, key, value in [(".", "mode", 0o40700), ("init","uid",1000),
                                 ("lib","gid",1000), (media.PREFIX+"modules.dep","mode",0o100644)]:
            expected, parsed = self.archive_fixture()
            parsed.entries[path][key]=value
            with self.subTest(path=path,key=key), self.assertRaises(ValueError):
                media.verify_archive_map(parsed,expected)

    def test_archive_rejects_regular_alias_and_changed_link(self):
        expected, parsed = self.archive_fixture()
        parsed.entries["init"].update(kind="symlink",mode=0o120777,target="elsewhere")
        with self.assertRaises(ValueError):
            media.verify_archive_map(parsed,expected)
        expected, parsed = self.archive_fixture()
        parsed.entries["lib"]["target"]="../../outside"
        with self.assertRaises(ValueError):
            media.verify_archive_map(parsed,expected)

    def test_archive_rejects_changed_signed_payload(self):
        expected, parsed = self.archive_fixture()
        parsed.entries[media.PREFIX+"kernel/test.ko"]["sha256"]="d"*64
        with self.assertRaises(ValueError):
            media.verify_archive_map(parsed,expected)

    def test_archive_rejects_duplicate_record_and_hardlink(self):
        expected, parsed = self.archive_fixture()
        parsed.records += 1
        with self.assertRaises(ValueError):
            media.verify_archive_map(parsed,expected)
        expected, parsed = self.archive_fixture()
        parsed.entries["init"]["nlink"]=2
        with self.assertRaises(ValueError):
            media.verify_archive_map(parsed,expected)


if __name__ == "__main__":
    unittest.main()
