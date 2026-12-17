"""Host fixtures only: no firmware, no board access."""
import hashlib
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import qca6390_early as bt


class Early(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.src = Path(temp.name)
        self.new = {"lib": (None, b""), "lib/firmware": (None, b""),
                    "wifi-load.paths": (None, b"/wifi.ko\n/drivers/bluetooth/hci_uart.ko\n")}
        self.original = self.new.copy()
        self.fake = {}
        for name in bt.FILES:
            data = name.encode()
            (self.src / name).write_bytes(data)
            self.fake[name] = len(data), hashlib.sha256(data).hexdigest()

    def add(self):
        with patch.object(bt, "FILES", self.fake):
            bt.add_qca6390(self.new, lambda mode, length: (mode, length), self.src)

    def test_pair_only(self):
        (self.src / "extra").write_text("not packaged")
        self.add()
        self.assertEqual(list(self.new), list(self.original) + [bt.DIR] +
                         [bt.DIR + "/" + n for n in self.fake])
        for key, entry in self.original.items():
            self.assertIs(self.new[key], entry)
        for key in list(self.new)[len(self.original):]:
            hdr, data = self.new[key]
            self.assertEqual(hdr, (0o40755 if key == bt.DIR else 0o100644, len(key) + 3))
            self.assertEqual(data, b"" if key == bt.DIR else Path(key).name.encode())
        with self.assertRaises(ValueError):
            self.add()

    def test_digest_atomic(self):
        (self.src / "htnv20.bin").write_bytes(b"x" * len("htnv20.bin"))
        with self.assertRaisesRegex(ValueError, "digest"):
            self.add()
        self.assertEqual(self.new, self.original)

    def test_source_missing(self):
        (self.src / "htnv20.bin").unlink()
        with self.assertRaises(FileNotFoundError):
            self.add()
        self.assertEqual(self.new, self.original)

    def test_profile_drift(self):
        self.new["wifi-load.paths"] = (None, b"/wifi.ko\n")
        with self.assertRaisesRegex(ValueError, "insertion"):
            self.add()

    def test_real_pins_reject_fixtures(self):
        with self.assertRaisesRegex(ValueError, "size"):
            bt.add_qca6390(self.new, None, self.src)
        self.assertEqual(self.new, self.original)


if __name__ == "__main__":
    unittest.main()
