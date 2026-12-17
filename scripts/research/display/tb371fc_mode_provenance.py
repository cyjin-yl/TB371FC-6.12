#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Verdict on one admitted TB371FC Tianma debug window; no device operations."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import sys
from typing import NamedTuple

SOURCE_HASHES = {
    "drivers/gpu/drm/msm/dsi/dsi_manager.c": (
        "e37aad9caa001a994d04b09d296c47f79c54ee291f0633468ff66e43c9cf690b",
        "f270941c01da82a9783e2f0f6bb2d8ecb89787cbd6d5f7e228f4908b5d419133",
    ),
    "drivers/gpu/drm/bridge/panel.c": (
        "cf5c9a8d046474c3599c8258fdae33fc0b0d369e3e334523a576b4acaa9495d4",
        "12f11a6f6ad54d5f6993cccfeacd34569f76eeb1684bf353713e9480caaf56b0",
    ),
    "drivers/gpu/drm/panel/panel-novatek-nt36523.c": (
        "fcc049d64947c73526d85f6637fda158fd2f7e8312b03f4a8f659432fe8a48bf",
        "ea8ca354a50f250a7367c9a57b77610f456f6702aca68f6582a6d4233e7e0285",
    ),
}

TAG = re.compile(r"\bTB371FC_MODE_(SET|PRE|PANEL) ")
MODE_PAIR = re.compile(r'selected=(?P<selected>".+?) adjusted=(?P<adjusted>".+)$')
MODE_NAME = re.compile(r'"[^"\r\n]{1,32}": ')
SKEW_SCAN = re.compile(r"skew_scan=([0-9]{1,5}),([0-9]{1,5})")
MAX_TRACE = 256 * 1024


class Mode(NamedTuple):
    printed_hz: int
    clock: int
    hdisplay: int
    hstart: int
    hend: int
    htotal: int
    vdisplay: int
    vstart: int
    vend: int
    vtotal: int
    flags: int
    hskew: int
    vscan: int

    def known_tianma_hz(self):
        # Compare the whole timing and flags, not a rounded rate or clock alone.
        for hz, vfp in ((30, 6176), (60, 2076), (120, 26), (144, 26)):
            vstart = 1840 + vfp
            vtotal = vstart + 2 + 182
            clock = 3490 * vtotal * hz // 1000
            if self == Mode(hz, clock, 2944, 3346, 3370, 3490, 1840, vstart,
                            vstart + 2, vtotal, 0, 0, 0):
                return hz
        return None


def parse_mode(raw):
    # Exact Linux 6.12.114 DRM_MODE_FMT plus the explicitly logged skew/vscan.
    match = MODE_NAME.match(raw)
    if not match:
        raise ValueError("invalid DRM mode label")
    values = raw[match.end():].split()
    if len(values) != 13 or any(not re.fullmatch(r"[0-9]{1,9}", x) for x in values[:10]):
        raise ValueError("invalid DRM mode timing field count/value")
    if any(not re.fullmatch(r"0x[0-9a-fA-F]{1,8}", x) for x in values[10:12]):
        raise ValueError("invalid type or flags")
    skew = SKEW_SCAN.fullmatch(values[-1])
    if not skew:
        raise ValueError("missing hskew/vscan")
    # DRM mode names and type bits are presentation metadata, not timing.
    nums = [int(x) for x in values[:10]]
    m = Mode(*nums, int(values[11], 16), int(skew[1]), int(skew[2]))
    if not (m.printed_hz > 0 and m.clock > 0
            and 0 < m.hdisplay <= m.hstart <= m.hend <= m.htotal
            and 0 < m.vdisplay <= m.vstart <= m.vend <= m.vtotal):
        raise ValueError("zero or inconsistent DRM timing")
    return m


def mode_pair(row):
    p = MODE_PAIR.search(row)
    if not p:
        raise ValueError("requested/adjusted pair missing")
    return row[:p.start()].strip(), parse_mode(p["selected"]), parse_mode(p["adjusted"])


def b3_class(hz):
    # Contract comparison only: neither this reader nor the log reads/writes B3.
    if hz == 144:
        return "144"
    if hz in (30, 60, 120):
        return "30/60/120"
    return None


def evaluate(lines, active=None):
    out = {
        "verdict": "inconclusive",
        "adjusted_at_host_entry": False,
        "two_host_copies_ok": None,
        "new_atomic_mode_before_panel": False,
        "panel_selector_origin": None,
        "startup_selector_hz": None,
        "requested_exact_table_hz": None,
        "adjusted_exact_table_hz": None,
        "same_b3_class": None,
        "independent_active_readback": None if active is None else active._asdict(),
    }
    rows = {"SET": [], "PRE": [], "PANEL": []}
    for i, line in enumerate(lines):
        hits = list(TAG.finditer(line))
        if not hits:
            continue
        if len(hits) != 1 or len(line) > 2048:
            out["reason"] = "invalid or merged diagnostic line"
            return out
        hit = hits[0]
        rows[hit[1]].append((i, line[hit.end():].strip()))
    if any(len(v) > 1 for v in rows.values()):
        out["reason"] = "ambiguous window: repeated/mixed commit or prepare markers"
        return out

    try:
        selected = adjusted = None
        if rows["SET"]:
            _, row = rows["SET"][0]
            meta, selected, adjusted = mode_pair(row)
            p = re.fullmatch(
                r"master=(-?\d{1,2}) peer=(-?\d{1,2}) host_rc=(-?\d{1,5}) peer_rc=(-?\d{1,5})",
                meta,
            )
            if not p:
                raise ValueError("host copy receipts missing")
            master, peer, host_rc, peer_rc = map(int, p.groups())
            out.update(adjusted_at_host_entry=True, master=master, peer=peer,
                       host_rc=host_rc, peer_rc=peer_rc,
                       requested_exact_table_hz=selected.known_tianma_hz(),
                       adjusted_exact_table_hz=adjusted.known_tianma_hz())
            out["two_host_copies_ok"] = {master, peer} == {0, 1} and host_rc == peer_rc == 0

        if rows["PANEL"]:
            _, row = rows["PANEL"][0]
            p = re.fullmatch(r"origin=probe hz=(30|60|120|144) links=(0|1|2)", row)
            if not p:
                raise ValueError("non-probe panel origin or missing selector")
            startup, panel_links = map(int, p.groups())
            out.update(panel_selector_origin="probe", startup_selector_hz=startup, panel_links=panel_links)
            cc = b3_class(out["adjusted_exact_table_hz"])
            if cc is not None:
                out["same_b3_class"] = cc == b3_class(startup)

        if rows["PRE"] and rows["PRE"][0][1] != "source=missing":
            meta, next_selected, next_adjusted = mode_pair(rows["PRE"][0][1])
            p = re.fullmatch(r"source=new-crtc active=([01]) enable=([01])", meta)
            if not p:
                raise ValueError("pre-prepare record is not new atomic CRTC state")
            out["new_atomic_mode_before_panel"] = bool(
                rows["SET"] and rows["PANEL"]
                and rows["SET"][0][0] < rows["PRE"][0][0] < rows["PANEL"][0][0]
                and p.groups() == ("1", "1")
                and (selected, adjusted) == (next_selected, next_adjusted)
            )
    except ValueError as error:
        out["reason"] = str(error)
        return out

    if out["two_host_copies_ok"] is False:
        out["verdict"] = "host-copy-failure-or-missing-link"
        out["reason"] = "no proof that both hosts copied adjusted mode"
    elif not all(rows.values()):
        out["reason"] = "missing mode-set, pre-prepare or panel marker"
    elif not out["new_atomic_mode_before_panel"]:
        out["reason"] = "new active state missing, different, or out of order"
    elif out.get("panel_links") != 2:
        out["reason"] = "panel does not describe a dual-link prepare"
    else:
        out["verdict"] = "host-and-bridge-proven-panel-probe-only"
        out["reason"] = "two mode copies and ordered new CRTC evidence; panel still uses its probe cache"
    return out


def verify_tree(root, kind):
    index = 0 if kind == "reference" else 1
    for source, hashes in SOURCE_HASHES.items():
        observed = sha256((root / source).read_bytes()).hexdigest()
        if observed != hashes[index]:
            raise ValueError(f"{source}: SHA-256 {observed} != pinned {hashes[index]}")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("receipt", type=Path, nargs="?",
                        help="bounded, ordered debug records from exactly one admitted capture window")
    parser.add_argument("--source-tree", type=Path,
                        help="hash-check three source files, without applying any patch")
    parser.add_argument("--tree-kind", choices=("reference", "diagnostic"), default="diagnostic")
    parser.add_argument("--active-mode", help="separate DRM_MODE_FMT timing plus skew_scan; never substitutes for trace")
    args = parser.parse_args(argv)
    if args.receipt is None and args.source_tree is None:
        parser.error("receipt and/or --source-tree required")
    if args.active_mode and args.receipt is None:
        parser.error("--active-mode requires a receipt")
    try:
        if args.source_tree is not None:
            verify_tree(args.source_tree, args.tree_kind)
        if args.receipt is None:
            print("source file hashes verified; no runtime inference")
            return 0
        with args.receipt.open("rb") as source:
            payload = source.read(MAX_TRACE + 1)
        if len(payload) > MAX_TRACE:
            raise ValueError("receipt too large; select a single capture window")
        active = parse_mode(args.active_mode) if args.active_mode else None
        verdict = evaluate(payload.decode("utf-8").splitlines(), active=active)
    except (OSError, ValueError) as error:
        print(f"not admitted: {error}", file=sys.stderr)
        return 2
    print(json.dumps(verdict, indent=2, sort_keys=True))
    return 0 if verdict["verdict"] == "host-and-bridge-proven-panel-probe-only" else 2


if __name__ == "__main__":
    sys.exit(main())
