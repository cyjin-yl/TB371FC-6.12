#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Read pinned TB371FC OEM speaker metadata from an ordinary offline file.

No extraction to disk, hardware interface, subprocess, firmware loading,
calibration, mixer writes or replay. This report cannot authorize playback.
"""
import argparse
from collections import Counter
import hashlib
import io
import json
import os
from pathlib import Path
import re
import stat
import struct
import tarfile
import zlib

ARCHIVE = (15747897, "fc331d84ed585457b4183b08f799a49d9839d3114bf5ec2f281a725b87fe5f92")
QS = (26245, "a3f641609cbb617ea2c3169e5a9edc6c04f89a342e99fd96dacc44f216cdfa81")
MEMBER = "vendor/firmware/tfa98xx_QS.cnt"

# Packed tfa98xx_parameters.h from the exact TFA downstream import.
PM = struct.Struct("<2s2s2sIIH8s8s8sHHH")
DEV = struct.Struct("<BBBBI")
PROFILE = struct.Struct("<BBH")
DEVICE, PROF, REG, STRING, FILE, PATCH = range(6)
BITFIELD, DEFAULT, LIVEDATA, CMD, CF_MEM = 16, 17, 18, 21, 26
DESCRIPTOR_KINDS = 29
LANES = (
    (0x34, "pri_l", "left-up-speaker", 115, 0),
    (0x37, "pri_r", "right-up-speaker", 116, 1),
    (0x36, "sec_l", "left-down-speaker", 118, 2),
    (0x35, "sec_r", "right-down-speaker", 117, 3),
)
FIELDS = {
    # N1/N2 agreements in tfa9894_tfafieldnames{,_N2}.h. Labels are
    # intended configuration fields, not a live read of any register.
    "PWDN": 0x0000, "CFE": 0x0020, "AMPE": 0x0030, "DCA": 0x0040,
    "TDMSPKE": 0x2010, "TDMDCE": 0x2020,
    "TDMSLOTS": 0x2183, "TDMSLLN": 0x2204, "TDMSSIZE": 0x22a4,
    "TDMSPKS": 0x2303, "TDMDCS": 0x2343, "TDMCF2S": 0x24c3, "CFSM": 0x5130,
}
CAL_FIELDS = {"MTPOTC": 0xf000, "MTPEX": 0xf010, "R25C": 0xf50f}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def fixed_bytes(path, pin):
    """Reject pseudo-files, links and special files before reading payload bytes."""
    size, sha = pin
    path = Path(path)
    resolved = path.resolve(strict=True)
    require(not any(resolved == p or p in resolved.parents
                    for p in map(Path, ("/dev", "/proc", "/sys"))),
            "use an offline copy, not a device or kernel file")
    require(stat.S_ISREG(path.lstat().st_mode), "ordinary non-symlink file required")
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        st = os.fstat(stream.fileno())
        require(stat.S_ISREG(st.st_mode) and st.st_size == size, "unexpected input size/type")
        data = stream.read(size + 1)
    require(len(data) == size and hashlib.sha256(data).hexdigest() == sha, "input SHA/size mismatch")
    return data


def archive_member(data):
    found = None
    with tarfile.open(fileobj=io.BytesIO(data), mode="r|gz") as archive:
        for member in archive:
            if member.name != MEMBER:
                continue
            require(found is None and member.isreg() and member.size == QS[0],
                    "duplicate, non-ordinary or oversized QS member")
            with archive.extractfile(member) as stream:
                found = stream.read(QS[0] + 1)
    require(found is not None and len(found) == QS[0]
            and hashlib.sha256(found).hexdigest() == QS[1], "QS member SHA/size mismatch")
    return found


def bitfield(field):
    address, pos, width = field >> 8, (field >> 4) & 15, (field & 15) + 1
    require(pos + width <= 16, "invalid bitfield range")
    return address, pos, ((1 << width) - 1) << pos


class Container:
    def __init__(self, data):
        self.data = data
        hdr = self.unpack(PM, 0)
        require(hdr[:3] == (b"PM", b"3_", b"01"), "unexpected QS container version")
        require(hdr[3] == len(data) and hdr[4] == zlib.crc32(data[14:]), "PM size or CRC mismatch")
        self.ndev, self.nprofiles, self.nlivedata = hdr[-3:]
        require((self.ndev, self.nprofiles, self.nlivedata) == (4, 12, 2),
                "unexpected QS index counts")
        self.start = PM.size + self.ndev * 4

    def unpack(self, schema, offset):
        require(0 <= offset <= len(self.data) - schema.size, "truncated descriptor")
        return schema.unpack_from(self.data, offset)

    def ptr(self, offset):
        word, = self.unpack(struct.Struct("<I"), offset)
        kind, off = word >> 24, word & 0xffffff
        require(kind < DESCRIPTOR_KINDS, "unknown QS descriptor kind")
        if kind in (DEVICE, PROF, REG, STRING, FILE, PATCH, BITFIELD, LIVEDATA):
            require(self.start <= off < len(self.data), "descriptor offset outside payload")
        return kind, off

    def name(self, pointer):
        kind, start = self.ptr(pointer)
        require(kind == STRING, "text reference is not a string descriptor")
        end = self.data.find(b"\x00", start, min(start + 96, len(self.data)))
        require(end > start, "missing bounded string terminator")
        val = self.data[start:end].decode("ascii")
        require(re.fullmatch(r"[A-Za-z0-9_.-]+", val) is not None, "unexpected name characters")
        return val

    def pointers(self, offset, count):
        require(count >= 0 and offset + 4 * count <= len(self.data), "truncated descriptor list")
        return [self.ptr(offset + i * 4) for i in range(count)]

    def summarize(self, descriptors):
        """Fold declared register masks in list order, never execute them.

        A full field is reported only when the list defines every bit.
        DSP/patch opaqueness is tracked separately, not assumed harmless.
        """
        values = {}
        covered = {}
        for kind, offset in descriptors:
            if kind == BITFIELD:
                val, field = self.unpack(struct.Struct("<HH"), offset)
                addr, pos, mask = bitfield(field)
                require((val << pos) <= mask, "bitfield value outside width")
                val <<= pos
            elif kind == REG:
                addr, val, mask = self.unpack(struct.Struct("<BHH"), offset)
            else:
                continue
            values[addr] = (values.get(addr, 0) & ~mask) | (val & mask)
            covered[addr] = covered.get(addr, 0) | mask
        fields = {}
        for name, field in FIELDS.items():
            addr, pos, mask = bitfield(field)
            if covered.get(addr, 0) & mask == mask:
                fields[name] = (values[addr] & mask) >> pos
        hints = []
        for name, field in CAL_FIELDS.items():
            addr, _, mask = bitfield(field)
            if covered.get(addr, 0) & mask:
                hints.append(name)
        return {
            "declared_fields": fields, "cal_fields_mentioned_not_measurements": hints,
            "opaque_file_patch_command_or_dspmem_count":
                sum(kind in (FILE, PATCH, CMD, CF_MEM) for kind, _ in descriptors),
            "descriptor_kinds": dict(Counter(str(kind) for kind, _ in descriptors)),
        }

    def profiles(self, descriptors):
        result = []
        for kind, offset in descriptors:
            if kind != PROF:
                continue
            n, group, identity = self.unpack(PROFILE, offset)
            require(identity == 0x1234 and n > 0, "invalid profile header")
            name = self.name(offset + PROFILE.size)
            entries = self.pointers(offset + PROFILE.size + 4, n - 1)
            markers = [i for i, (tag, _) in enumerate(entries) if tag == DEFAULT]
            require(len(markers) <= 1, "ambiguous profile default boundary")
            cut = markers[0] if markers else len(entries)
            active, defaults = entries[:cut], entries[cut + bool(markers):]
            result.append({
                "index": len(result), "name": name, "group": group,
                "standby_name": ".standby" in name, "calibration_name": ".cal" in name,
                "active": self.summarize(active), "default_restore": self.summarize(defaults),
            })
        require(len(result) == 11 and len({p["name"] for p in result}) == 11,
                "unexpected per-device profile split")
        require(result[0]["name"] == "music", "unexpected preloaded profile 0")
        return result

    def describe(self):
        rows = []
        for index, (expected_addr, expected_name, qrd, reset, slot) in enumerate(LANES):
            tag, offset = self.ptr(PM.size + 4 * index)
            require(tag == DEVICE, "device index does not point to a device")
            n, _, addr, _, ident = self.unpack(DEV, offset)
            name = self.name(offset + DEV.size)
            require((addr, name, ident) == (expected_addr, expected_name, 0),
                    "unexpected QS lane order/identity")
            dev = self.pointers(offset + DEV.size + 4, n)
            # The driver first writes only this device prefix. Keep all
            # later data visible as metadata, not as an executed sequence.
            before = next((i for i, (t, _) in enumerate(dev) if t in (PATCH, FILE, PROF)), len(dev))
            summary = self.summarize(dev)
            require(summary["declared_fields"].get("TDMCF2S") == slot,
                    "unexpected source-3 slot (not an input)")
            rows.append({
                "i2c_address": f"0x{addr:02x}", "container_device": name,
                "qrd_selector_label_from_round7": qrd, "reset_gpio_from_round7": reset,
                "container_id_is_not_hardware_revision": ident,
                "device_declared": summary,
                "before_first_file_patch_or_profile": self.summarize(dev[:before]),
                "profiles": self.profiles(dev),
                "actual_revision_rail_irq": None, "actual_calibration": None,
                "muted_preload_proven": False, "safe_output_level_proven": False,
            })
        return {
            "schema": "tb371fc-tfa9894-offline-evidence-v1", "scope": "declarations_only",
            "gate": "blocked", "playback_authorized": False, "device_accessed": False,
            "version": "3_01", "declared_profiles": self.nprofiles,
            "declared_livedata": self.nlivedata, "lanes": rows,
            "blockers": [
                "No per-amplifier silicon, power/reset/IRQ and valid stored calibration receipt.",
                "No proof that preload, profile change or failure paths remain muted.",
                "No physical TDM sink/channel mapping or safe total output gain measurement.",
            ],
        }


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    group = ap.add_mutually_exclusive_group(required=True)
    group.add_argument("--archive", type=Path, help="offline SHA-pinned owner stock archive")
    group.add_argument("--container", type=Path, help="offline SHA-pinned standalone QS member")
    args = ap.parse_args()
    try:
        data = archive_member(fixed_bytes(args.archive, ARCHIVE)) if args.archive else fixed_bytes(args.container, QS)
        report = Container(data).describe()
    except OSError:
        ap.error("cannot open or read the ordinary offline input")
    except (ValueError, tarfile.TarError) as exc:
        ap.error(str(exc))
    report["container_sha256"] = QS[1]
    print(json.dumps(report, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
