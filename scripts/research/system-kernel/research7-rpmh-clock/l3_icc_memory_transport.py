#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Finite decoder for the explicit post-complete L3 memory hex transport.

This module accepts retained serial bytes, not paths or executable inputs.
It validates one envelope and the bounded debugfs file format. It never calls
an ICC/runtime validator or associates replayed bytes with a live CPU window.
The returned byte string is the reconstructed file, not a second serial log.
V1 reports retain their original shape. V2 adds only the global sync flag
copied at open under the producer lock, not a timestamp or a CPU association.
"""
import hashlib
import re

MARKER = b"TB371FC_L3_ICC_MEMORY_HEX_V1"
SNAPSHOT_MARKER = b"TB371FC_L3_ICC_MEMORY_SNAPSHOT_V1"
SNAPSHOT_MARKER_V2 = b"TB371FC_L3_ICC_MEMORY_SNAPSHOT_V2"
PAYLOAD_MARKER = b"TB371FC_L3_ICC_DIAGNOSTIC_V1 "
SERIAL_LIMIT = 64 * 1024 * 1024
PHYSICAL_LINE_LIMIT = 1000000
PHYSICAL_RECORD_LIMIT = 1024
WIRE_LIMIT = 960
PAYLOAD_LIMIT = 72 * 1024
HEADER_LIMIT = 95
FILE_LIMIT = PAYLOAD_LIMIT + HEADER_LIMIT
CHUNK_BYTES = 384
CHUNK_LIMIT = 193
RECORD_LIMIT = CHUNK_LIMIT + 2
PROTOCOL_BYTES_LIMIT = RECORD_LIMIT * WIRE_LIMIT
SNAPSHOT_RECORD_LIMIT = 257
SNAPSHOT_LINE_LIMIT = 511

PRINTK_PREFIX = rb"(?:<[0-7]>)?(?:\[[ ]{0,12}[0-9]{1,10}\.[0-9]{1,9}\] )?"
RECORD = re.compile(PRINTK_PREFIX + re.escape(MARKER) + rb" (.+)")
DECIMAL = rb"(0|[1-9][0-9]{0,4})"
BEGIN = re.compile(rb"record=begin bytes=" + DECIMAL + rb" chunks=" + DECIMAL +
                   rb" chunk_bytes=384")
CHUNK = re.compile(rb"record=chunk seq=" + DECIMAL + rb" offset=" + DECIMAL +
                   rb" bytes=" + DECIMAL + rb" data=([0-9a-f]{2,768})")
END = re.compile(rb"record=end bytes=" + DECIMAL + rb" chunks=" + DECIMAL)
ERROR = re.compile(rb"record=error stage=(mount|read_all|empty) "
                   rb"rc=(0|-?[1-9][0-9]{0,18})")
HEADER = re.compile(re.escape(SNAPSHOT_MARKER) +
                    rb" committed_records=" + DECIMAL +
                    rb" committed_bytes=" + DECIMAL + rb" capture_failed=([01])\n")
HEADER_V2 = re.compile(re.escape(SNAPSHOT_MARKER_V2) +
                       rb" records=" + DECIMAL + rb" bytes=" + DECIMAL +
                       rb" capture_failed=([01]) synced_at_open=([01])\n")


def _identity(raw):
    return {"bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()}


class TransportError(ValueError):
    """Closed-label rejection with identities, never original text or hex data."""

    def __init__(self, code, *, line=None, wire=None, stage=None, rc=None):
        self.details = {"code": code}
        if line is not None:
            self.details["physical_lf"] = line
        if wire is not None:
            self.details["record_identity"] = _identity(wire)
        if stage is not None:
            self.details["stage"] = stage
        if rc is not None:
            self.details["rc"] = rc
        super().__init__(code)


def _need(condition, code, *, line=None, wire=None):
    if not condition:
        raise TransportError(code, line=line, wire=wire)


def _physical_lines(raw):
    start, number = 0, 0
    while start < len(raw):
        end = raw.find(b"\n", start)
        end = len(raw) if end < 0 else end + 1
        number += 1
        yield number, raw[start:end]
        start = end


def _snapshot_format(raw):
    _need(0 < len(raw) <= FILE_LIMIT, "snapshot-file-budget")
    newline = raw.find(b"\n")
    _need(0 <= newline < HEADER_LIMIT, "snapshot-header-budget")
    header, payload = raw[:newline + 1], raw[newline + 1:]
    parsed = HEADER.fullmatch(header)
    global_synced_at_open = None
    if parsed is not None:
        records, count, failed = (int(value) for value in parsed.groups())
    else:
        parsed = HEADER_V2.fullmatch(header)
        _need(parsed is not None, "snapshot-header-format")
        records, count, failed, global_synced_at_open = (int(value) for value in parsed.groups())
    _need(records <= SNAPSHOT_RECORD_LIMIT and count <= PAYLOAD_LIMIT,
          "snapshot-header-bounds")
    _need(count == len(payload), "snapshot-payload-byte-count")
    observed = 0
    for _number, wire in _physical_lines(payload):
        observed += 1
        _need(observed <= SNAPSHOT_RECORD_LIMIT and
              len(PAYLOAD_MARKER) < len(wire) <= SNAPSHOT_LINE_LIMIT and
              wire.endswith(b"\n") and wire.startswith(PAYLOAD_MARKER) and b"\x00" not in wire,
              "snapshot-record-format")
    _need(records == observed, "snapshot-payload-record-count")
    result = {
        "header_identity": _identity(header), "payload_identity": _identity(payload),
        "committed_records": records, "committed_bytes": count, "capture_failed": bool(failed),
        "record_limit": SNAPSHOT_RECORD_LIMIT, "record_bytes_limit": SNAPSHOT_LINE_LIMIT,
        "payload_bytes_limit": PAYLOAD_LIMIT, "header_bytes_limit": HEADER_LIMIT,
        "payload_fields_interpreted": False, "request_pairing_checked": False,
    }
    if global_synced_at_open is not None:
        result["global_synced_at_open"] = bool(global_synced_at_open)
    return result


def decode_transport(raw):
    """Return (finite report, exact snapshot bytes); reject incomplete transport.

    A capture_failed=1 committed prefix remains available for inspection.
    Neither this case nor capture_failed=0 can grant capture/runtime qualification.
    """
    _need(type(raw) is bytes and len(raw) <= SERIAL_LIMIT, "serial-input-budget")
    state, total, chunks = "absent", None, None
    recovered = bytearray()
    next_chunk = selected = protocol_bytes = tail_cr = scanned = 0
    largest_wire = 0
    begin_row = end_row = first_chunk = last_chunk = None
    for number, wire in _physical_lines(raw):
        scanned = number
        _need(number <= PHYSICAL_LINE_LIMIT, "serial-physical-line-budget")
        if MARKER not in wire:
            continue
        selected += 1
        _need(selected <= RECORD_LIMIT, "transport-record-budget", line=number, wire=wire)
        _need(len(wire) <= PHYSICAL_RECORD_LIMIT and wire.endswith(b"\n"),
              "transport-physical-record", line=number, wire=wire)
        body = wire[:-1]
        if body.endswith(b"\r"):
            tail_cr += 1
            body = body[:-1]
        _need(wire.count(MARKER) == 1 and all(32 <= byte < 127 for byte in body),
              "transport-record-ascii", line=number, wire=wire)
        parsed = RECORD.fullmatch(body)
        _need(parsed is not None, "transport-record-prefix", line=number, wire=wire)
        fields = parsed[1]
        wire_bytes = len(MARKER) + 1 + len(fields) + 1
        _need(wire_bytes <= WIRE_LIMIT, "transport-wire-budget", line=number, wire=wire)
        protocol_bytes += wire_bytes
        _need(protocol_bytes <= PROTOCOL_BYTES_LIMIT, "transport-total-wire-budget")
        largest_wire = max(largest_wire, wire_bytes)
        row = {"physical_lf": number, **_identity(wire)}
        _need(state != "ended", "transport-record-after-end", line=number, wire=wire)
        error = ERROR.fullmatch(fields)
        if error is not None:
            rc = int(error[2])
            _need(-(2**63) <= rc < 2**63, "transport-error-range", line=number, wire=wire)
            _need(state == "absent", "transport-error-after-begin", line=number, wire=wire)
            raise TransportError("extractor-reported-error", line=number, wire=wire,
                                 stage=error[1].decode("ascii"), rc=rc)
        match = BEGIN.fullmatch(fields)
        if match is not None:
            _need(state == "absent", "transport-duplicate-begin", line=number, wire=wire)
            total, chunks = int(match[1]), int(match[2])
            _need(1 <= total <= FILE_LIMIT and
                  chunks == (total + CHUNK_BYTES - 1) // CHUNK_BYTES and
                  1 <= chunks <= CHUNK_LIMIT, "transport-begin-bounds", line=number, wire=wire)
            state, begin_row = "chunks", row
            continue
        match = CHUNK.fullmatch(fields)
        if match is not None:
            _need(state == "chunks", "transport-chunk-without-begin", line=number, wire=wire)
            seq, offset, count = (int(match[index]) for index in (1, 2, 3))
            _need(seq == next_chunk and seq < chunks and offset == len(recovered) and
                  offset == seq * CHUNK_BYTES, "transport-chunk-order", line=number, wire=wire)
            expected = min(CHUNK_BYTES, total - offset)
            _need(count == expected and 1 <= count <= CHUNK_BYTES and len(match[4]) == 2 * count,
                  "transport-chunk-size", line=number, wire=wire)
            recovered.extend(bytes.fromhex(match[4].decode("ascii")))
            _need(len(recovered) <= FILE_LIMIT, "transport-reconstructed-byte-budget")
            first_chunk = row if first_chunk is None else first_chunk
            last_chunk = row
            next_chunk += 1
            continue
        match = END.fullmatch(fields)
        if match is not None:
            _need(state == "chunks" and next_chunk == chunks and len(recovered) == total and
                  (int(match[1]), int(match[2])) == (total, chunks),
                  "transport-end-incomplete", line=number, wire=wire)
            state, end_row = "ended", row
            continue
        raise TransportError("transport-record-format", line=number, wire=wire)
    _need(state == "ended", "transport-missing-envelope-or-end")
    snapshot = bytes(recovered)
    header = _snapshot_format(snapshot)
    report = {
        "schema": "tb371fc-l3-memory-hex-transport-v1",
        "transport_complete": True, "snapshot_format_valid": True, "qualified": False,
        "status": ("transport-complete-capture-failed-prefix" if header["capture_failed"]
                   else "transport-complete-capture-scope-unqualified"),
        "serial_identity": {**_identity(raw), "physical_lines": scanned,
                            "ends_with_newline": raw.endswith(b"\n")},
        "snapshot_identity": _identity(snapshot), "snapshot": header,
        "records": selected, "chunks": next_chunk, "chunk_bytes_limit": CHUNK_BYTES,
        "chunks_limit": CHUNK_LIMIT, "records_limit": RECORD_LIMIT,
        "protocol_bytes": protocol_bytes, "protocol_bytes_limit": PROTOCOL_BYTES_LIMIT,
        "largest_wire_record_bytes": largest_wire, "wire_record_bytes_limit": WIRE_LIMIT,
        "physical_record_bytes_limit": PHYSICAL_RECORD_LIMIT,
        "begin": begin_row, "first_chunk": first_chunk, "last_chunk": last_chunk, "end": end_row,
        "tail_cr_removed_only_for_matching": tail_cr,
        "snapshot_timestamp_available": False, "live_seq0_associated": False,
        "source_or_binary_identity_authenticated": False, "icc_causality_proven": False,
        "complete_capture_proven": False, "runtime_qualified": False, "physical_qualified": False,
        "raw_snapshot_or_serial_in_report": False,
    }
    return report, snapshot
