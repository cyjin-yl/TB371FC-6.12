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


def timeline(lines, relay_units, health=()):
    boot_slots = {}
    count = dropped = ambiguous = 0
    last_clock = {}
    first_clock = {}
    invocations = {}
    unit_slots = {}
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
        if clock < last_clock.get(boot, -1):
            ambiguous += 1
            continue
        first_clock.setdefault(boot, clock)
        last_clock[boot] = clock
        event = classify(row, relay_units)
        if not event:
            continue
        out = {"boot": boot_slots[boot], "boot_ms": clock // 1000, "event": event}
        if event.startswith("relay_"):
            # Do not pool system and user units even if their names match.
            field = "_SYSTEMD_USER_UNIT" if isinstance(row.get("_SYSTEMD_USER_UNIT"), str) and row["_SYSTEMD_USER_UNIT"] in relay_units else "_SYSTEMD_UNIT"
            uid = row.get("_UID")
            if field == "_SYSTEMD_USER_UNIT" and (not isinstance(uid, str) or not uid.isdecimal()):
                ambiguous += 1
                continue
            service = (field, row[field], uid if field == "_SYSTEMD_USER_UNIT" else None)
            unit_slots.setdefault(service, len(unit_slots) + 1)
            out["service"] = unit_slots[service]
            invocation = row.get("_SYSTEMD_INVOCATION_ID")
            key = (boot, service)
            if isinstance(invocation, str) and re.fullmatch("[0-9a-f]{32}", invocation):
                previous = invocations.get(key)
                if previous and previous[0] != invocation:
                    if clock <= previous[1]:
                        ambiguous += 1
                        continue
                    yield {**out, "event": "relay_new_service_invocation"}
                invocations[key] = (invocation, clock)
        yield out
    # Observations are emitted separately; never compare different boot clocks.
    labels = {"power_present", "power_absent", "carrier_up", "carrier_down",
              "relay_request_ok", "relay_request_failed"}
    health_events = {}
    conflicts = set()
    for line in health:
        try:
            item = json.loads(line)
            if not isinstance(item, dict) or item.keys() != {"boot_id", "monotonic_us", "event"}:
                raise ValueError
            boot, clock, label = item["boot_id"], item["monotonic_us"], item["event"]
            if (type(boot) is not str or type(clock) is not int or type(label) is not str or
                    boot not in first_clock or not first_clock[boot] <= clock <= last_clock[boot] or
                    label not in labels):
                raise ValueError
        except (ValueError, TypeError, KeyError):
            ambiguous += 1
            continue
        key = (boot, clock, label.split("_")[0])
        if key in health_events and health_events[key] != label:
            conflicts.add(key)
        health_events[key] = label
    for (boot, clock, kind), label in health_events.items():
        if (boot, clock, kind) in conflicts:
            ambiguous += 1
            continue
        yield {"boot": boot_slots[boot], "boot_ms": clock // 1000, "observation": label}
    yield {"input_rows": count, "unusable_rows": dropped,
           "ambiguous_rows": ambiguous, "boots_observed": len(boot_slots)}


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

    def test_transport_reconnect_is_not_service_invocation(self):
        def row(clock, invocation, event, **meta):
            return json.dumps(dict(_BOOT_ID="a" * 32, __MONOTONIC_TIMESTAMP=clock,
                                   _SYSTEMD_INVOCATION_ID=invocation * 32,
                                   MESSAGE=event, **meta))
        system = {"_SYSTEMD_UNIT": "relay.service"}
        user = {"_SYSTEMD_USER_UNIT": "relay.service", "_UID": "1000"}
        rows = [row(1000, "b", "relay registered device hidden", **system),
                row(2000, "b", "relay receive deadline expired", **system),
                row(3000, "b", "relay registered device hidden", **system),
                row(4000, "c", "relay registered device hidden", **user),
                row(4000, "d", "relay registered device hidden", **user),
                row(3500, "e", "relay registered device hidden", **system),
                row(5000, "f", "relay registered device hidden", **system)]
        out = list(timeline(rows, {"relay.service"}))
        self.assertEqual(out[-1]["ambiguous_rows"], 2)
        self.assertEqual([x["service"] for x in out[:-1]], [1, 1, 1, 2, 1, 1])
        self.assertEqual([x["boot_ms"] for x in out if
                          x.get("event") == "relay_new_service_invocation"], [5])
        self.assertNotIn("hidden", json.dumps(out))

    def test_health_joins_exact_covered_boot_only(self):
        rows = [json.dumps(dict(_BOOT_ID="a" * 32, __MONOTONIC_TIMESTAMP=clock))
                for clock in (1000, 3000)]
        samples = [json.dumps(dict(boot_id=boot * 32, monotonic_us=clock, event=event))
                   for boot, clock, event in (
                       ("a", 2000, "carrier_up"), ("b", 2000, "carrier_down"),
                       ("a", 9000, "carrier_down"), ("a", 2000, "power_present"),
                       ("a", 2000, "power_absent"))]
        out = list(timeline(rows, {"relay.service"}, samples))
        self.assertEqual(out[0], {"boot": 1, "boot_ms": 2, "observation": "carrier_up"})
        self.assertEqual(out[1]["ambiguous_rows"], 3)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--relay-unit", action="append", default=[],
                   help="exact verified systemd Relay unit name; repeat as needed")
    p.add_argument("--health", type=argparse.FileType("r"),
                   help="private JSONL with exact boot_id, monotonic_us and allowlisted event")
    p.add_argument("--self-test", action="store_true")
    args = p.parse_args()
    if args.self_test:
        return int(not unittest.TextTestRunner().run(
            unittest.defaultTestLoader.loadTestsFromTestCase(TestOffline)).wasSuccessful())
    if not args.relay_unit or sys.stdin.isatty():
        p.error("pass the confirmed Relay unit and a private offline journal JSONL on stdin")
    for row in timeline(sys.stdin, set(args.relay_unit), args.health or ()):
        print(json.dumps(row, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
