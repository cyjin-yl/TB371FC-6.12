#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Review a local stock Android TB371FC Tianma pen trace. Never access hardware."""
import argparse
import json
from pathlib import Path
import re

# Exact device-local image recorded in docs/research/2026-11-23/evidence/novatek-stock-live-20261123.json.
FW = "novatek_ts_tm_fw_6.bin"
SHA256 = "9e8642c6c0d2f27a99d64e318b9fefa41c507356008ead7c15bc4aba18c36574"
LOG_LIMIT = 4 * 1024 * 1024
LINE = re.compile(
    r"\s*(?:<\d+>)?\[\s*(\d{1,12})(?:\.(\d{1,9}))?\]\s+\[NVT-ts\]"
    r"\s+(\w+)\s+\d+:\s*(.*?)\s*"
)
INFO = re.compile(
    r"fw_ver=0x1a, fw_type=0x01, PID=0x6068, ABS_X_MAX=1840, ABS_Y_MAX=2944",
    re.IGNORECASE,
)
REQUEST = re.compile(r"support pen state ([01]), ([01])!")
ACK = re.compile(r"send Cmd 0x7b 0x01 0x0([01]) success, tried [0-4] times", re.IGNORECASE)


def review(trace):
    """Return (generation, reason). Any absent/conflicting stage stays passive."""
    seen_generations = set()
    last_time = (-1, 0)
    selected = downloaded = identified = ready = ack = entered = False
    requested = None

    for line in trace.splitlines():
        row = LINE.fullmatch(line)
        if row is None:
            continue
        sec, frac, func, msg = row.groups()
        stamp = (int(sec), int((frac or "").ljust(9, "0")))
        if stamp < last_time:
            return None, "nonmonotonic_stock_trace"
        last_time = stamp

        if ((func == "update_firmware_request" and msg.startswith("filename is "))
                or (func in ("nvt_ts_suspend", "nvt_ts_resume") and msg == "start")
                or (func == "nvt_ts_work_func" and msg.startswith("Recover for fw reset"))):
            # Do not reuse an ACK across firmware download, PM or WDT.
            selected = func == "update_firmware_request" and msg == f"filename is {FW}"
            downloaded = identified = ready = ack = entered = False
            requested = None
        elif func == "nvt_update_firmware":
            downloaded = selected and bool(re.fullmatch(r"Update firmware success! <\d+ us>", msg))
            identified = ready = ack = entered = False
            requested = None
        elif func == "nvt_get_fw_info" and msg.startswith("fw_ver="):
            identified = downloaded and INFO.fullmatch(msg) is not None
            if not identified:
                requested = None
                ready = ack = entered = False
        elif func == "nvt_support_pen_store" and msg.startswith("support pen state "):
            requested = None
            ready = ack = entered = False
            m = REQUEST.fullmatch(msg)
            if identified and m and m[1] == "1":
                requested = int(m[2])
                seen_generations.add(requested)
        elif func == "nvt_support_pen_store" and msg == "The pen is ready!":
            ready = requested is not None
        elif func == "nvt_support_pen_store" and msg == "The pen is chargering!":
            ready = ack = entered = False
        elif func == "nvt_support_pen_set" and msg.lower().startswith("send cmd 0x7b "):
            # An unrequested, mismatched, disable, or failed command does not
            # count, even if an older accepted enable remains in the ring.
            m = ACK.fullmatch(msg)
            if identified and m:
                seen_generations.add(int(m[1]))
            ack = identified and ready and m is not None and int(m[1]) == requested
            entered = False
        elif func == "nvt_check_stylus_state" and msg == "Enter PEN mode" and ack:
            entered = True

    if len(seen_generations) > 1:
        return None, "conflicting_generation_requests"
    if not identified:
        return None, "no_matching_active_firmware_epoch"
    if not ack:
        return None, "no_ready_request_with_matching_ack"
    if not entered:
        return None, "no_enter_mode_after_ack"
    return requested, "matched_stock_sequence"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("log", type=Path, help="already saved, ordered dmesg with boot timestamps")
    parser.add_argument("--model", required=True, help="model from the same stock session")
    parser.add_argument("--firmware-sha256", required=True, help="same-session stock firmware digest")
    parser.add_argument("--attest-stock-test", action="store_true", help=(
        "operator confirms this exact tablet, unmodified stock pen service, "
        "same boot/SPI firmware, undocked same pen, and witnessed inking in this trace"
    ))
    args = parser.parse_args()

    if args.model != "TB371FC" or args.firmware_sha256.lower() != SHA256:
        generation, reason = None, "stock_identity_mismatch"
    elif not args.attest_stock_test:
        generation, reason = None, "no_stock_test_attestation"
    else:
        try:
            if not args.log.is_file():
                raise ValueError("not a regular log file")
            with args.log.open("rb") as stream:
                buf = stream.read(LOG_LIMIT + 1)
            if len(buf) > LOG_LIMIT:
                raise ValueError("log exceeds review bound")
            generation, reason = review(buf.decode("utf-8"))
        except (OSError, ValueError):
            generation, reason = None, "unreadable_or_oversized_trace"

    print(json.dumps({
        "decision": "passive_only" if generation is None else "candidate_for_manual_review",
        "candidate_generation": generation,
        "reason": reason,
    }, sort_keys=True))
    return 2 if generation is None else 0


if __name__ == "__main__":
    raise SystemExit(main())
