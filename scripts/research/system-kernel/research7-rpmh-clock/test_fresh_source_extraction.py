#!/usr/bin/env python3
"""Regression for the real source01 symlink mismatch, using tiny public fixtures.

No kernel source, private key or production receipt is created here. Fixture
directories are deliberately retained.
"""
import ast
import io
import os
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile
import unittest

REPO = Path(__file__).resolve().parents[4]
FACTORY = REPO / "docs/research/2026-12-01/evidence/fresh-ssd-controls/source-factory04"
REL = "tools/testing/selftests/powerpc/primitives/asm/asm-compat.h"
RAW_LINK = "../.././../../../../arch/powerpc/include/asm/asm-compat.h"
CANONICAL_LINK = "../../../../../../arch/powerpc/include/asm/asm-compat.h"


def extraction_program():
    tree = ast.parse((FACTORY / "source_contract.py").read_bytes())
    rows = [n for n in tree.body if isinstance(n, ast.Assign)
            and any(isinstance(t, ast.Name) and t.id == "EXTRACT_PROGRAM" for t in n.targets)]
    if len(rows) != 1:
        raise AssertionError("one production extractor literal required")
    return ast.literal_eval(rows[0].value)


class SourceExtractionTests(unittest.TestCase):
    def setUp(self):
        self.work = Path(tempfile.mkdtemp(prefix="tb371fc-source-extract-fixture-"))
        self.archive = self.work / "fixture.tar"
        self.destination = self.work / "linux"
        self.program = extraction_program()

    def archive_fixture(self, escape=None):
        with tarfile.open(self.archive, "w") as stream:
            member = tarfile.TarInfo("linux-6.12.114")
            member.type = tarfile.DIRTYPE
            member.mode = 0o755
            stream.addfile(member)
            raw = b"synthetic source header\n"
            member = tarfile.TarInfo("linux-6.12.114/arch/powerpc/include/asm/asm-compat.h")
            member.size = len(raw)
            member.mode = 0o644
            stream.addfile(member, io.BytesIO(raw))
            member = tarfile.TarInfo("linux-6.12.114/" + REL)
            member.type = tarfile.SYMTYPE
            member.linkname = RAW_LINK
            member.mode = 0o777
            stream.addfile(member)
            if escape:
                member = tarfile.TarInfo("linux-6.12.114/../../" + escape)
                member.size = 7
                stream.addfile(member, io.BytesIO(b"outside"))

    def extract(self):
        return subprocess.run([sys.executable, "-B", "-c", self.program,
                               str(self.archive), str(self.destination)],
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=10)

    def test_real_noncanonical_link_difference_is_reproduced_and_fixed(self):
        self.archive_fixture()
        old = self.work / "gnu-tar"
        old.mkdir()
        subprocess.run(["tar", "--extract", "--file", str(self.archive),
                        "--directory", str(old), "--strip-components=1",
                        "--no-same-owner", "--no-same-permissions"],
                       check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=10)
        self.assertEqual(os.readlink(old / REL), RAW_LINK)
        result = self.extract()
        self.assertEqual(result.returncode, 0, result.stderr.decode())
        self.assertEqual(os.readlink(self.destination / REL), CANONICAL_LINK)
        self.assertEqual((self.destination / REL).read_bytes(), b"synthetic source header\n")

    def test_existing_source_generation_is_preserved(self):
        self.archive_fixture()
        self.destination.mkdir()
        sentinel = self.destination / "retain-me"
        sentinel.write_bytes(b"retained previous attempt")
        result = self.extract()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(b"retain existing extraction", result.stderr)
        self.assertEqual(sentinel.read_bytes(), b"retained previous attempt")

    def test_data_filter_rejects_path_escape(self):
        marker = "escape-marker-" + self.work.name
        self.archive_fixture(escape=marker)
        result = self.extract()
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse((self.work.parent / marker).exists())


if __name__ == "__main__":
    unittest.main()
