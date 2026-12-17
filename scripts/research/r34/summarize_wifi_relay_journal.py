#!/usr/bin/env python3
"""Offline journal summarizer: no network, systemd, device, or raw-message output."""
import argparse
import json
import re
import sys
import unittest

RELAY = (
    ("relay_registered", r"(?:^|\s)relay registered device(?:\s|$)"),
    ("relay_rx_timeout", r"relay receive deadline expired"),
    ("relay_registration_timeout", r"relay registration deadline expired"),
    ("relay_disconnected", r"\bdisconnected code=\d+"),
    ("relay_reconnect_wait", r"\breconnecting in \d+ms"),
    ("relay_socket_error", r"\bsocket (?:send failed|error)"),
    ("relay_token_rejected", r"relay rejected the device token"),
)
WIFI = (
    ("wifi_wpa_connected", r"\bCTRL-EVENT-CONNECTED\b"),
    ("wifi_wpa_disconnected", r"\bCTRL-EVENT-DISCONNECTED\b"),
    ("wifi_ath11k_recovery", r"\bath11k(?:_pci)?\b.*\b(firmware crashed|firmware crash|recovery|failed to wake)\b"),
    ("wifi_pcie_down", r"\b(qcom-pcie|pcieport)\b.*\b(link down|link never came up)\b"),
)


def classify(row, relay_units):
    msg = row.get("MESSAGE")
    if not isinstance(msg, str):
        return None
    unit = row.get("_SYSTEMD_UNIT")
    if (isinstance(unit, str) and unit in relay_units or
            isinstance(row.get("_SYSTEMD_USER_UNIT"), str) and
            row["_SYSTEMD_USER_UNIT"] in relay_units):
        rules = RELAY
    elif (row.get("_TRANSPORT") == "kernel" or
          row.get("SYSLOG_IDENTIFIER") in ("wpa_supplicant", "NetworkManager", "iwd")):
        rules = WIFI
    else:
        return None
    return next((event for event, pattern in rules if re.search(pattern, msg, re.I)), None)


def timeline(lines, relay_units):
    boot_slots = {}
    count = dropped = 0
    for line in lines:
        count += 1
        try:
            row = json.loads(line)
            clock = int(row["__MONOTONIC_TIMESTAMP"])
            boot = row["_BOOT_ID"]
            if clock < 0 or not isinstance(boot, str) or not re.fullmatch("[0-9a-f]{32}", boot):
                raise ValueError
        except (ValueError, TypeError, KeyError):
            dropped += 1
            continue
        boot_slots.setdefault(boot, len(boot_slots) + 1)
        event = classify(row, relay_units)
        if event:
            yield {"boot": boot_slots[boot], "boot_ms": clock // 1000, "event": event}
    yield {"input_rows": count, "unusable_rows": dropped, "boots_observed": len(boot_slots)}


class TestOffline(unittest.TestCase):
    def test_redaction_and_separate_clocks(self):
        rows = [
            {"MESSAGE": "relay registered device private-slug", "_SYSTEMD_UNIT": "relay.service"},
            {"MESSAGE": "relay receive deadline expired; reconnecting", "_SYSTEMD_UNIT": "relay.service"},
            {"MESSAGE": "CTRL-EVENT-DISCONNECTED bssid=private-peer", "SYSLOG_IDENTIFIER": "wpa_supplicant"},
            {"MESSAGE": "relay registration deadline expired", "_SYSTEMD_UNIT": "wrong.service"},
            {"MESSAGE": "ath11k_pci pci-path recovery", "_TRANSPORT": "kernel"},
        ]
        lines = []
        for i, row in enumerate(rows):
            row.update(_BOOT_ID=("b" if i == 4 else "a") * 32, __MONOTONIC_TIMESTAMP=str(i * 1000))
            lines.append(json.dumps(row))
        out = list(timeline(lines + ["not JSON"], {"relay.service"}))
        self.assertEqual([row.get("event") for row in out[:-1]],
                         ["relay_registered", "relay_rx_timeout",
                          "wifi_wpa_disconnected", "wifi_ath11k_recovery"])
        self.assertEqual(out[-2]["boot"], 2)
        self.assertEqual(out[-1]["unusable_rows"], 1)
        self.assertNotRegex(json.dumps(out), "private|relay.service|pci-path|[ab]{32}")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--relay-unit", action="append", default=[],
                   help="exact verified systemd Relay unit name; repeat as needed")
    p.add_argument("--self-test", action="store_true")
    args = p.parse_args()
    if args.self_test:
        return int(not unittest.TextTestRunner().run(
            unittest.defaultTestLoader.loadTestsFromTestCase(TestOffline)).wasSuccessful())
    if not args.relay_unit or sys.stdin.isatty():
        p.error("pass the confirmed Relay unit and a private offline journal JSONL on stdin")
    for row in timeline(sys.stdin, set(args.relay_unit)):
        print(json.dumps(row, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
