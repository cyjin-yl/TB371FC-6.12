#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Synthetic source tests. No OEM bytes or hardware fixtures."""
import hashlib
import io
import os
from pathlib import Path
import struct
import tarfile
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
import zlib

from inspect_tfa9894_speaker_cohort import (
    Container, LANES, MEMBER, PM, archive_member, bitfield, fixed_bytes,
)


def fixture():
    """Construct enough of the packed ABI for all four exact addresses."""
    result = bytearray(PM.size + 4 * len(LANES))

    def add(data):
        pos = len(result)
        result.extend(data)
        return pos

    def ptr(kind, offset=0):
        return struct.pack("<I", kind << 24 | offset)

    def bf(field, value):
        return ptr(16, add(struct.pack("<HH", value, field)))

    def name(value):
        return ptr(3, add(value.encode() + b"\x00"))

    def profile(title, active, default=b""):
        seq = active + ptr(17) + default
        return ptr(1, add(struct.pack("<BBH", 1 + len(seq) // 4, 0, 0x1234)
                          + name(title) + seq))

    for idx, (address, lane, _, _, src) in enumerate(LANES):
        opaque = ptr(4, add(b"\x00\x01"))  # opaque by design; parser never opens it
        # 0x24c3 is a source, not whichever payload sink serves this amp.
        records = (bf(0x24c3, src) + bf(0x2303, 0 if idx < 2 else 2)
                   + bf(0x2343, 1 if idx < 2 else 3))
        profs = profile("music", bf(0x30, 1) + bf(0x40, 1) + opaque, bf(0x30, 0))
        for title in ("ringtone", "ringtone_hs", "voice", "voip", "lowpower", "mmi",
                      "lowvolume", "bypass"):
            profs += profile(title, opaque)
        profs += profile("powerdown.standby", bf(0, 1))
        profs += profile("calibrate.cal", bf(0x30, 1) + bf(0xf010, 1))
        table = records + profs
        device = add(struct.pack("<BBBBI", len(table) // 4, 0, address, 0, 0)
                     + name(lane) + table)
        result[PM.size + idx * 4:PM.size + (idx + 1) * 4] = ptr(0, device)
    header = PM.pack(b"PM", b"3_", b"01", len(result), 0, 0,
                     bytes(8), bytes(8), bytes(8), 4, 12, 2)
    result[:PM.size] = header
    fix_crc(result)
    return result


def fix_crc(data):
    struct.pack_into("<I", data, 10, zlib.crc32(data[14:]))


class OfflineQS(unittest.TestCase):
    def test_all_four_lanes_and_source_sink_are_distinct(self):
        result = Container(fixture()).describe()
        self.assertEqual(result["gate"], "blocked")
        self.assertFalse(result["playback_authorized"])
        lanes = result["lanes"]
        self.assertEqual([d["i2c_address"] for d in lanes], ["0x34", "0x37", "0x36", "0x35"])
        f = [d["device_declared"]["declared_fields"] for d in lanes]
        self.assertEqual([x["TDMCF2S"] for x in f], [0, 1, 2, 3])
        self.assertEqual([(x["TDMSPKS"], x["TDMDCS"]) for x in f],
                         [(0, 1), (0, 1), (2, 3), (2, 3)])
        self.assertTrue(all(d["actual_calibration"] is None for d in lanes))

    def test_profile_defaults_do_not_mask_preload_and_cal_flags_are_not_evidence(self):
        lane = Container(fixture()).describe()["lanes"][0]
        music, standby, cal = (lane["profiles"][k] for k in (0, 9, 10))
        self.assertEqual(music["active"]["declared_fields"]["AMPE"], 1)
        self.assertEqual(music["default_restore"]["declared_fields"]["AMPE"], 0)
        self.assertEqual(music["active"]["opaque_file_patch_command_or_dspmem_count"], 1)
        self.assertTrue(standby["standby_name"])
        self.assertEqual(standby["active"]["declared_fields"], {"PWDN": 1})
        self.assertTrue(cal["calibration_name"])
        self.assertEqual(cal["active"]["cal_fields_mentioned_not_measurements"], ["MTPEX"])
        self.assertIsNone(lane["actual_calibration"])
        self.assertFalse(lane["muted_preload_proven"])

    def test_reject_altered_crc_and_truncation(self):
        bad = fixture()
        bad[-1] ^= 0xff
        with self.assertRaisesRegex(ValueError, "CRC"):
            Container(bad)
        with self.assertRaisesRegex(ValueError, "truncated"):
            Container(bad[:12])

    def test_reject_wrong_lane_order_and_out_of_bounds_index_even_when_crc_matches(self):
        bad = fixture()
        a, b = PM.size, PM.size + 4
        bad[a:a+4], bad[b:b+4] = bad[b:b+4], bad[a:a+4]
        fix_crc(bad)
        with self.assertRaisesRegex(ValueError, "lane order"):
            Container(bad).describe()
        struct.pack_into("<I", bad, a, len(bad) + 1)
        fix_crc(bad)
        with self.assertRaisesRegex(ValueError, "outside payload"):
            Container(bad).describe()

    def test_field_decoder_handles_nibbles_and_rejects_impossible_width(self):
        self.assertEqual(bitfield(0x24c3), (0x24, 12, 0xf000))
        with self.assertRaisesRegex(ValueError, "width|range"):
            bitfield(0x24cf)

    def test_strict_file_hash_no_follow_or_nonregular_read(self):
        with TemporaryDirectory(prefix="tb371fc-tfa-offline-") as root:
            data = bytes(fixture())
            pin = (len(data), hashlib.sha256(data).hexdigest())
            good = Path(root, "owned.bin")
            good.write_bytes(data)
            self.assertEqual(fixed_bytes(good, pin), data)
            with self.assertRaisesRegex(ValueError, "SHA"):
                fixed_bytes(good, (pin[0], "0" * 64))
            link = Path(root, "not-direct")
            link.symlink_to(good)
            fifo = Path(root, "not-ordinary")
            os.mkfifo(fifo)
            for p in (link, fifo):
                with self.subTest(name=p.name), patch("os.open") as reader:
                    with self.assertRaisesRegex(ValueError, "ordinary"):
                        fixed_bytes(p, pin)
                    reader.assert_not_called()

    def test_archive_only_accepts_the_exact_regular_member(self):
        data = bytes(fixture())
        pin = (len(data), hashlib.sha256(data).hexdigest())

        def pack(kind):
            stream = io.BytesIO()
            with tarfile.open(fileobj=stream, mode="w:gz") as archive:
                for _ in range(2 if kind == "duplicate" else 1):
                    info = tarfile.TarInfo(MEMBER)
                    if kind == "symlink":
                        info.type = tarfile.SYMTYPE
                        info.linkname = "elsewhere"
                        archive.addfile(info)
                    else:
                        info.size = len(data)
                        archive.addfile(info, io.BytesIO(data))
            return stream.getvalue()

        with patch("inspect_tfa9894_speaker_cohort.QS", pin):
            self.assertEqual(archive_member(pack("normal")), data)
            for kind in ("duplicate", "symlink"):
                with self.subTest(kind=kind), self.assertRaisesRegex(ValueError, "member"):
                    archive_member(pack(kind))


if __name__ == "__main__":
    unittest.main()
