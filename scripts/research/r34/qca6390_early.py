"""Opt-in, host-only QCA6390 fix for the TB371FC r38b direct-ABL packer.

After constructing 'new', before enc(), explicitly call:
    add_qca6390(new, header, Path(extracted_debian_package) / "usr/lib/firmware/qca")

r38b inserts hci_uart from wifi-load.paths before switch_root. The early
firmware loader cannot see the Debian root yet. Keep insertion order intact.
This is not a fix for a missing unit BD_ADDR, nor permission to distribute an
image. Never include unit-specific files. Source: Debian firmware-atheros
20250410-2, firmware-nonfree WHENCE (QCA6390), LICENSE.qcom and qca/NOTICE.txt.
"""
from hashlib import sha256
from pathlib import Path
from stat import S_ISREG


# Signed Debian package contents used on this board, not controller NVM reads.
FILES = {
    "htbtfw20.tlv": (210704, "3fbe07f93d170b1483c1c7f71bdfd6c98862281bfc10898b8cd537b700f688ec"),
    "htnv20.bin": (5857, "a4c0cbafc102998805679a2947aa82dd3b0abf1a1c0b372f1630b8ea327e2e8a"),
}
DIR = "lib/firmware/qca"


def add_qca6390(new, header, qca: Path):
    """Append a directory and the exact pair, or leave the entry map unchanged."""
    if "lib" not in new or "lib/firmware" not in new or "TRAILER!!!" in new:
        raise ValueError("expected the unpacked r38b entry map before trailer")
    if any(k == DIR or k.startswith(DIR + "/") for k in new):
        raise ValueError("existing qca firmware tree; do not overwrite")
    paths = new["wifi-load.paths"][1].splitlines()
    if sum(p.endswith(b"/hci_uart.ko") for p in paths) != 1:
        raise ValueError("unexpected Bluetooth insertion list")
    payloads = {}
    for name, (size, digest) in FILES.items():
        path = qca / name
        st = path.lstat()
        if not S_ISREG(st.st_mode) or st.st_size != size:
            raise ValueError(f"wrong file type or size: {name}")
        data = path.read_bytes()
        if len(data) != size or sha256(data).hexdigest() != digest:
            raise ValueError(f"firmware digest mismatch: {name}")
        payloads[f"{DIR}/{name}"] = data

    additions = {DIR: (header(0o40755, len("./" + DIR) + 1), b"")}
    for key, data in payloads.items():
        additions[key] = (header(0o100644, len("./" + key) + 1), data)
    new.update(additions)
