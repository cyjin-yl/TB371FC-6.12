#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Owned complete fixtures for the fixed 7079 C census wire contract.

These are authored serial fixtures, not retained guest evidence. The fixture
builder spells out the C record order and fields independently of the decoder's
schemas. It never imports a producer, reads a device or compiles/runs a guest.
Use the same unittest entry point normally or with Python -O.
"""
from collections import Counter
import copy
import hashlib
import json
import unittest
from unittest import mock

import l3_icc_provider_census as census

MARKER = b"TB371FC_L3_ICC_CENSUS_V1 "
OF = "/sys/firmware/devicetree/base"
DEVICE = "/sys/devices/platform/census/node-"
DRIVER = "/sys/bus/platform/drivers/"
NODES = (
    "/interconnect-qup-virt", "/soc@0/interconnect@1500000",
    "/soc@0/interconnect@1620000", "/soc@0/interconnect@163d000",
    "/soc@0/interconnect@16e0000", "/soc@0/interconnect@1700000",
    "/soc@0/interconnect@1733000", "/soc@0/interconnect@1740000",
    "/soc@0/interconnect@90c0000", "/soc@0/interconnect@9100000",
    "/soc@0/interconnect@9990000", "/soc@0/interconnect@18590000",
    "/soc@0/video-codec@aa00000", "/soc@0/clock-controller@abf0000",
)
DRIVERS = ("qnoc-sm8250",) * 11 + ("osm-l3", "qcom-venus", "sm8250-videocc")
STATUS_LENGTHS = {0: 12, 1: 8, 2: 10, 3: 17, 4: 7, 5: 19, 6: 8, -1: 1}
SCOPE = ("atomic_snapshot", "managed_flag_observed", "state_callback_proven",
         "icc_global_synced_observed", "pending_set_complete", "snapshot_time_associated",
         "seq0_associated", "icc_cause_proven", "runtime_qualified", "physical_qualified")


def row(record_type, **fields):
    return {"record": record_type, **fields}


def encoded(rows):
    return b"".join(MARKER + " ".join(str(key) + "=" + str(value) for key, value in record.items()).encode("ascii") +
                    b"\n" for record in rows)


def picked(rows, kind, index=None, part=None):
    found = [record for record in rows if record["record"] == kind and
             (index is None or record.get("index") == index) and
             (part is None or record.get("kind") == part)]
    if len(found) != 1:
        raise ValueError("owned fixture selection is ambiguous")
    return found[0]


def fixture(statuses=(), *, capped=False, missing=(), long_paths=False):
    statuses = tuple(statuses)
    unique = len(statuses)
    if unique > 128 or (capped and unique != 128) or (unique and 0 in missing):
        raise ValueError("invalid authored fixture request")
    references = unique + int(capped)
    device = [DEVICE + str(index) for index in range(14)]
    if long_paths:
        device = [value + "x" * (400 - len(value)) for value in device]
    rows = [row("begin", targets=14, link_limit=128, sample_limit=16, record_limit=165,
                byte_limit=131072, post_extract_call=1, platform_open_rc=0, platform_read_rc=0,
                platform_close_rc=0, platform_eof=1, platform_entries=14 - len(missing), platform_errors=0)]
    for index in range(14):
        exists = index not in missing
        bound = exists and index != 12
        directory = exists and (not capped or index == 0)
        of_rc = 1 if exists else -125
        driver_rc = 1 if bound else (-2 if exists else -125)
        driver_path = DRIVER + DRIVERS[index] if bound else "unavailable"
        of_path = OF + NODES[index] if exists else "unavailable"
        before_driver = after_driver = driver_path
        # Long but canonical unexpected driver targets exercise retained identities.
        # They intentionally do not turn into expected-driver matches.
        if long_paths and bound:
            before_driver = "/sys/bus/platform/drivers/" + "a" * (511 - len(DRIVER))
            after_driver = "/sys/bus/platform/drivers/" + "b" * (511 - len(DRIVER))
        rows.append(row(
            "node", index=index, matches=int(exists), expected_of=OF + NODES[index], expected_driver=DRIVERS[index],
            of_before_matches=int(exists), of_after_matches=int(exists), of_link_equal=int(exists),
            driver_before_matches=int(bound and not long_paths),
            driver_after_matches=int(bound and not long_paths), driver_link_equal=int(bound and not long_paths),
            link_open_rc=0 if directory else -125,
            link_read_rc=(1 if capped and index == 0 else 0) if directory else -125,
            link_close_rc=0 if directory else -125, link_eof=int(directory and not (capped and index == 0)),
            link_entries=(4 + references if index == 0 else 4) if directory else 0,
            link_references=references if directory and index == 0 else 0, link_errors=0))
        state_rc = (2 if index < 12 and bound else -2) if exists else -125
        state = (0 if index == 0 else 1) if state_rc == 2 else -1
        wait_rc = (2 if not bound else -2) if exists else -125
        waiting = 1 if wait_rc == 2 else -1
        rows.append(row("node_attributes", index=index,
                        state_before_rc=state_rc, state_before=state, state_after_rc=state_rc, state_after=state,
                        waiting_before_rc=wait_rc, waiting_before=waiting,
                        waiting_after_rc=wait_rc, waiting_after=waiting))
        for part, rc, path in (
                ("first_match", of_rc, device[index] if exists else "unavailable"),
                ("of_before", of_rc, of_path), ("of_after", of_rc, of_path),
                ("driver_before", driver_rc, before_driver), ("driver_after", driver_rc, after_driver)):
            rows.append(row("node_path", index=index, kind=part, rc=rc, path=path))
    counts = Counter(statuses)
    nonactive_ids = [index for index, state in enumerate(statuses) if state != 4]
    selected = nonactive_ids if len(nonactive_ids) <= 16 else nonactive_ids[:8] + nonactive_ids[-8:]
    rows.append(row(
        "links", unique=unique, limit_hit=int(capped), status_not_tracked=counts[0],
        status_dormant=counts[1], status_available=counts[2], status_probing=counts[3],
        status_active=counts[4], status_unbinding=counts[5], status_unknown=counts[6],
        status_unparsed=counts[-1], attribute_errors=counts[-1], endpoint_errors=0, relation_errors=0,
        nonactive=len(nonactive_ids), samples=len(selected), omitted=len(nonactive_ids) - len(selected)))
    for index in selected:
        rows.append(row(
            "link_sample", index=index, origin_supplier_mask=1, origin_consumer_mask=0, relation_errors=0,
            status_rc=STATUS_LENGTHS[statuses[index]], status=statuses[index],
            sync_only_rc=2, sync_only=1, runtime_pm_rc=2, runtime_pm=0, auto_remove_rc=6, auto_remove=0))
        link_path = "/sys/devices/virtual/devlink/platform:node-0--platform:consumer-" + str(index)
        consumer = "/sys/devices/platform/consumer-" + str(index)
        if long_paths:
            link_path += "x" * (480 - len(link_path))
            consumer += "x" * (500 - len(consumer))
        for part, value in (("devlink", link_path), ("supplier", device[0]), ("consumer", consumer)):
            rows.append(row("link_path", index=index, kind=part, rc=1, path=value))
    end = row("end", records=len(rows) + 1, collection_finished=1)
    end.update({key: 0 for key in SCOPE})
    rows.append(end)
    return rows


class CensusDecodeTests(unittest.TestCase):
    def decode(self, rows):
        raw = encoded(rows)
        before = hashlib.sha256(raw).hexdigest()
        report = census.decode_census(raw)
        self.assertEqual(report["serial_identity"]["sha256"], before)
        self.assertEqual(report["serial_identity"]["bytes"], len(raw))
        self.assertEqual(report["records"], len(rows))
        self.assertTrue(report["protocol_complete"])
        self.assertTrue(report["observation_consistent"])
        self.assertIs(report["qualified"], False)
        self.assertEqual(set(report["scope"]), set(SCOPE))
        for value in report["scope"].values():
            self.assertIs(value, False)
        self.assertIs(report["driver_probe_succeeded_inferred"], False)
        self.assertIs(report["sysfs_reread"], False)
        self.assertIs(report["source_or_binary_identity_authenticated"], False)
        self.assertIs(report["nonactive_is_a_blocker_set"], False)
        self.assertEqual(hashlib.sha256(raw).hexdigest(), before)
        return report

    def rejected(self, rows_or_bytes, code=None):
        raw = encoded(rows_or_bytes) if isinstance(rows_or_bytes, list) else rows_or_bytes
        with self.assertRaises(census.CensusError) as caught:
            census.decode_census(raw)
        if code is not None:
            self.assertEqual(caught.exception.details["code"], code)
        details = json.dumps(caught.exception.details, sort_keys=True)
        self.assertLessEqual(len(details.encode("ascii")), 512)
        self.assertNotIn("raw", caught.exception.details)
        self.assertEqual(str(caught.exception), caught.exception.details["code"])
        return caught.exception

    def test_complete_c_schema_keeps_unbound_missing_and_true_zero_distinct(self):
        report = self.decode(fixture((0, 1, -1), missing=(13,)))
        self.assertEqual(report["records"], 113)
        node0, venus, videocc = report["nodes"][0], report["nodes"][12], report["nodes"][13]
        self.assertEqual(node0["state_synced"]["before"],
                         {"rc": 2, "value": 0, "interpretation": "parsed_value"})
        self.assertEqual(venus["state_synced"]["before"],
                         {"rc": -2, "value": -1, "interpretation": "missing"})
        self.assertEqual(venus["waiting_for_supplier"]["before"]["value"], 1)
        self.assertEqual(venus["paths"]["driver_before"]["rc"], -2)
        self.assertEqual(videocc["state_synced"]["before"]["interpretation"], "not_observed")
        self.assertEqual(videocc["producer_match_count"], 0)
        self.assertEqual(report["output_link_samples"][0]["attributes"]["status"]["value"], 0)
        self.assertEqual(report["output_link_samples"][2]["attributes"]["status"]["interpretation"],
                         "invalid_format")
        self.assertEqual(report["sample_verification"]["attribute_error_count"], 1)
        self.assertTrue(report["sample_verification"]["all_unique_link_details_output"])

    def test_maximum_165_records_preserve_samples_without_claiming_hidden_fields(self):
        report = self.decode(fixture((1,) * 128, long_paths=True))
        self.assertEqual(report["records"], 165)
        samples = report["output_link_samples"]
        self.assertEqual([sample["index"] for sample in samples], list(range(8)) + list(range(120, 128)))
        verification = report["sample_verification"]
        self.assertEqual(verification["omitted_nonactive_count"], 112)
        self.assertEqual(verification["unreported_unique_link_count"], 112)
        self.assertFalse(verification["all_nonactive_details_output"])
        self.assertFalse(verification["hidden_link_fields_independently_verified"])
        self.assertFalse(verification["first_last_selection_fully_verified"])
        self.assertEqual(report["producer_link_summary"]["status_dormant"], 128)
        self.assertEqual(verification["nonactive_status_counts"][1], 16)
        compact = json.dumps(report, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("ascii")
        self.assertLessEqual(len(compact), 128 * 1024)
        self.assertLessEqual(report["protocol_bytes"], 128 * 1024)
        self.assertLessEqual(report["largest_wire_record_bytes"], 960)
        # All node records are verified, including middle nodes absent from link samples.
        broken = fixture((1,) * 128)
        picked(broken, "node", 7)["driver_link_equal"] = 0
        self.rejected(broken, "census-comparison-bits")

    def test_printk_prefix_crlf_physical_positions_and_scan_through_eof(self):
        raw = encoded(fixture((1, 4, 3)))
        lines = raw.splitlines(keepends=True)
        prefixed = b"unrelated\n" + b"".join(b"<6>[    12.000000001] " + line[:-1] + b"\r\n" for line in lines)
        prefixed += b"unrelated final fragment"
        report = census.decode_census(prefixed)
        self.assertEqual(report["tail_cr_removed_only_for_matching"], len(lines))
        self.assertEqual(report["begin"]["physical_lf"], 2)
        self.assertEqual(report["end"]["physical_lf"], len(lines) + 1)
        self.assertEqual(report["serial_identity"]["physical_lines"], len(lines) + 2)
        self.assertFalse(report["serial_identity"]["ends_with_newline"])
        self.assertEqual(report["begin"]["sha256"],
                         hashlib.sha256(b"<6>[    12.000000001] " + lines[0][:-1] + b"\r\n").hexdigest())
        self.rejected(prefixed + b"\n" + lines[0], "census-record-after-end")
        for bad in (b"\t" + raw, b"prefix " + raw,
                    lines[0][:-1] + b"\r\r\n" + b"".join(lines[1:]),
                    lines[0][:-1] + b"\x00\n" + b"".join(lines[1:]),
                    raw[:-1]):
            with self.subTest(identity=hashlib.sha256(bad).hexdigest()):
                self.rejected(bad)

    def test_order_duplicate_fields_truncation_and_missing_groups_are_rejected(self):
        original = fixture((1, 2))
        variants = (
            original[1:], original[:-1], original[:3] + original[4:],
            original[:3] + [original[3]] + original[3:],
            [original[0], original[2], original[1], *original[3:]],
            original + [original[-1]],
        )
        for changed in variants:
            with self.subTest(records=len(changed)):
                self.rejected(changed)
        raw = encoded(original)
        self.rejected(raw.replace(b"index=0 matches=", b"index=0 index=0 matches=", 1),
                      "census-field-set-or-order")
        self.rejected(raw.replace(b"index=0 matches=", b"extra=0 index=0 matches=", 1),
                      "census-field-set-or-order")
        bad = copy.deepcopy(original)
        picked(bad, "node_path", 0, "of_before")["kind"] = "of_after"
        self.rejected(bad, "census-record-order")
        bad = copy.deepcopy(original)
        picked(bad, "link_path", 0, "consumer")["index"] = 1
        self.rejected(bad, "census-record-order")

    def test_integer_enums_lengths_identities_and_comparison_bits_are_strict(self):
        cases = (
            ("node", 0, "matches", "-0", "census-integer-format"),
            ("node", 0, "matches", "01", "census-integer-format"),
            ("node", 0, "matches", True, "census-integer-format"),
            ("node", 0, "matches", 2**32, "census-unsigned-range"),
            ("node_attributes", 0, "state_before_rc", -(2**63) - 1, "census-signed-range"),
            ("node_attributes", 0, "state_before_rc", 3, "census-attribute-value-length"),
            ("node_attributes", 0, "state_before", 2, "census-attribute-range"),
            ("node", 0, "expected_driver", "wrong", "census-target-identity"),
            ("node", 0, "of_link_equal", 0, "census-comparison-bits"),
            ("link_sample", 0, "status", 7, "census-attribute-range"),
            ("link_sample", 0, "status_rc", 7, "census-attribute-value-length"),
            ("end", None, "seq0_associated", 1, "census-scope-escalation"),
        )
        for kind, index, field, value, code in cases:
            with self.subTest(field=field, value=value):
                changed = fixture((1,))
                picked(changed, kind, index)[field] = value
                self.rejected(changed, code)
        changed = fixture((1,))
        picked(changed, "node_path", 0, "of_after")["path"] += "/../other"
        self.rejected(changed, "census-path-canonical")
        changed = fixture((1,))
        picked(changed, "node_path", 12, "driver_before")["path"] = "/sys/not-observed"
        self.rejected(changed, "census-error-path-not-unavailable")
        changed = fixture((1,), missing=(13,))
        picked(changed, "node_attributes", 13)["state_before_rc"] = -2
        self.rejected(changed, "census-unobserved-attribute")

    def test_partial_collection_and_limit_conditions_are_not_global_sync(self):
        capped = self.decode(fixture((1,) * 128, capped=True))
        self.assertEqual(capped["producer_link_summary"]["limit_hit"], 1)
        self.assertEqual(capped["nodes"][0]["link_directory"]["read_rc"], 1)
        self.assertEqual(capped["nodes"][1]["link_directory"]["open_rc"], -125)
        self.assertFalse(capped["scope"]["pending_set_complete"])
        changed = fixture((1,) * 128, capped=True)
        picked(changed, "node", 0)["link_references"] = 128
        self.rejected(changed, "census-link-limit-count")
        changed = fixture((1,) * 128, capped=True)
        picked(changed, "node", 1).update(link_open_rc=0, link_read_rc=0, link_close_rc=0, link_eof=1)
        self.rejected(changed, "census-link-limit-continuation")
        changed = fixture((1,))
        picked(changed, "node", 0)["link_read_rc"] = -5
        picked(changed, "node", 0)["link_eof"] = 0
        picked(changed, "node", 0)["link_close_rc"] = -9
        report = self.decode(changed)
        self.assertEqual(report["nodes"][0]["link_directory"]["read_rc"], -5)
        self.assertEqual(report["nodes"][0]["link_directory"]["close_rc"], -9)
        changed = fixture(())
        picked(changed, "begin")["platform_close_rc"] = -5
        report = self.decode(changed)
        self.assertTrue(report["platform_directory"]["eof"])
        self.assertEqual(report["platform_directory"]["close_rc"], -5)
        changed = fixture(())
        picked(changed, "node", 0).update(link_read_rc=-5, link_eof=1)
        self.rejected(changed, "census-directory-eof")

    def test_sample_origin_counts_errors_and_middle_gap_cannot_be_fabricated(self):
        cases = (
            ("links", None, "nonactive", 0, "census-link-summary-counts"),
            ("links", None, "attribute_errors", 1, "census-sample-error-counts"),
            ("link_sample", 0, "origin_supplier_mask", 0, "census-origin-mask"),
            ("link_sample", 0, "origin_consumer_mask", 2, "census-origin-mask"),
            ("link_sample", 0, "relation_errors", 1, "census-sample-error-counts"),
        )
        for kind, index, key, value, code in cases:
            with self.subTest(field=key):
                changed = fixture((1,))
                picked(changed, kind, index)[key] = value
                self.rejected(changed, code)
        changed = fixture((1, 1))
        picked(changed, "link_path", 1, "devlink")["path"] = picked(changed, "link_path", 0, "devlink")["path"]
        self.rejected(changed, "census-sample-devlink-identity")
        changed = fixture((1,))
        picked(changed, "link_path", 0, "supplier")["path"] = DEVICE + "7"
        self.rejected(changed, "census-relation-count")
        changed = fixture((1,) * 128)
        # Shift the last eight IDs earlier, preserving strict order and path grouping.
        # This leaves too few positions for the producer's 112 omitted nonactive links.
        for record in changed:
            if record["record"] in ("link_sample", "link_path") and record["index"] >= 120:
                record["index"] -= 100
        self.rejected(changed, "census-first-last-sample-gap")
        changed = fixture((1,))
        picked(changed, "link_sample", 0).update(status=4, status_rc=7)
        self.rejected(changed, "census-active-in-nonactive-sample")

    def test_input_wire_and_report_budgets_fail_with_only_identity_details(self):
        valid = encoded(fixture((1,)))
        for invalid in (None, "serial", bytearray(valid), {}):
            with self.subTest(type=type(invalid).__name__):
                self.rejected(invalid, "census-serial-budget")
        with mock.patch.object(census, "SERIAL_LIMIT", len(valid) - 1):
            self.rejected(valid, "census-serial-budget")
        with mock.patch.object(census, "PHYSICAL_LINE_LIMIT", 100):
            self.rejected(valid, "census-physical-line-budget")
        with mock.patch.object(census, "PROTOCOL_LIMIT", len(valid) - 1):
            self.rejected(valid, "census-total-wire-budget")
        with mock.patch.object(census, "REPORT_LIMIT", 128):
            self.rejected(valid, "census-report-budget")
        secret = b"owned-private-like-string-not-to-echo"
        bad = MARKER + b"record=" + secret + b"\n"
        error = self.rejected(bad, "census-record-kind")
        rendered = json.dumps(error.details).encode("ascii")
        self.assertNotIn(secret, rendered)
        self.assertEqual(error.details["record_identity"],
                         {"bytes": len(bad), "sha256": hashlib.sha256(bad).hexdigest()})
        self.assertEqual(error.details["physical_lf"], 1)
        self.rejected(MARKER + b"record=begin " + b"x" * 1024 + b"\n", "census-physical-record")
        too_wide = MARKER + b"record=begin " + b"x" * 930 + b"\n"
        self.assertGreater(len(too_wide), 960)
        self.assertLessEqual(len(too_wide), 1024)
        self.rejected(too_wide, "census-wire-budget")


if __name__ == "__main__":
    unittest.main(verbosity=2)
