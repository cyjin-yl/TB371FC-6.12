#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Read standalone native QCE probe records; never load a module or run a guest.

Successful userspace vectors and an actually reaped worker do not independently
prove the QEMU descriptor/DMA/IRQ chain, signed inputs, or full-DT ICC closure.
"""
import argparse
import hashlib
import hmac
import json
import os
from pathlib import Path
import re
import stat
import sys

MARKER = b"TB371FC_QCE_NATIVE_HASH_V1 "
MAX_SERIAL = 1024 * 1024
MAX_RECORDS = 128
MAX_LINE = 1024
MAX_REPORT = 256 * 1024
PREFIX = re.compile(rb"(?:\[[ \t]*[0-9]+\.[0-9]+\][ \t]+)?")
TOKEN = re.compile(r"([a-z_]+)=([A-Za-z0-9_./()+:@-]+)")
CASES = (
    ("sha256_abc", "sha256-qce", b"abc", None,
     "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"),
    ("hmac_jefe", "hmac-sha256-qce", b"what do ya want for nothing?", b"Jefe",
     "5bdcc146bf60754e6a042426089575c75a003f089d2739839dec58b964ec3843"),
    ("hmac_long_key", "hmac-sha256-qce",
     b"Test Using Larger Than Block-Size Key - Hash Key First", b"\xaa" * 131,
     "60e431591ee0b67f0d8a26aacbf5b77f8e0bc6213728c5140546040f0ee37f54"),
)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def identity(raw):
    return {"bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest(),
            "line_count": raw.count(b"\n") + bool(raw and not raw.endswith(b"\n"))}


def read_snapshot(path):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        before = os.fstat(stream.fileno())
        require(stat.S_ISREG(before.st_mode) and 0 < before.st_size <= MAX_SERIAL,
                "serial must be one bounded regular file")
        raw = stream.read(MAX_SERIAL + 1)
        after = os.fstat(stream.fileno())
    require(all(getattr(before, key) == getattr(after, key) for key in
                ("st_dev", "st_ino", "st_size", "st_mtime_ns", "st_ctime_ns")) and
            len(raw) == after.st_size and len(raw) <= MAX_SERIAL,
            "serial changed during snapshot read")
    return raw


def read_records(raw):
    require(type(raw) is bytes and 0 < len(raw) <= MAX_SERIAL,
            "bounded original serial bytes required")
    require(raw.endswith(b"\n"), "serial snapshot has an incomplete final line")
    records = []
    for number, body in enumerate(raw.split(b"\n")[:-1], 1):
        if MARKER not in body:
            continue
        require(len(body) + 1 <= MAX_LINE and body.count(MARKER) == 1,
                "probe line is too long or has repeated markers")
        if body.endswith(b"\r"):
            body = body[:-1]
        offset = body.index(MARKER)
        require(PREFIX.fullmatch(body[:offset]) is not None,
                "probe marker has an unrecognized line prefix")
        payload = body[offset + len(MARKER):]
        try:
            text = payload.decode("ascii")
        except UnicodeDecodeError as exc:
            raise ValueError("probe payload is not ASCII") from exc
        fields = {}
        for token in text.split(" "):
            match = TOKEN.fullmatch(token)
            require(match is not None and match[1] not in fields,
                    "probe payload has malformed or duplicate fields")
            fields[match[1]] = match[2]
        require("record" in fields, "probe record kind missing")
        require(len(records) < MAX_RECORDS, "probe record count exceeded")
        records.append({"physical_line": number, "payload": identity(payload),
                        "fields": fields})
    require(records, "no native QCE probe records found")
    return records


def integer(value, low, high, label):
    require(type(value) is str and re.fullmatch(r"-?(?:0|[1-9][0-9]*)", value) is not None,
            label + " is not a canonical integer")
    number = int(value)
    require(str(number) == value and low <= number <= high,
            label + " is out of range or noncanonical")
    return number


def validate_success(records):
    position = 0

    def take(kind, keys):
        nonlocal position
        require(position < len(records), "incomplete native QCE probe at " + kind)
        item = records[position]
        position += 1
        fields = item["fields"]
        require(set(fields) == {"record", *keys} and fields["record"] == kind,
                "unexpected record or field inventory at " + kind)
        return fields

    def exact(fields, values, label):
        require(all(fields.get(key) == str(value) for key, value in values.items()),
                label + " differs")

    first = take("start", ("parent_pid", "cases", "required_outer_qemu_timeout_seconds",
                           "local_deadline_enforced"))
    parent = integer(first["parent_pid"], 1, (1 << 31) - 1, "parent pid")
    exact(first, {"cases": 3, "required_outer_qemu_timeout_seconds": 600,
                  "local_deadline_enforced": 0}, "probe policy")
    worker = take("worker", ("pid", "parent_pid"))
    child = integer(worker["pid"], 1, (1 << 31) - 1, "worker pid")
    require(child != parent and worker["parent_pid"] == str(parent),
            "worker/parent process identity differs")
    exact(take("phase", ("stage",)), {"stage": "identity"}, "identity phase")
    exact(take("module", ("name", "state", "driver", "device", "of")), {
        "name": "qcrypto", "state": "live", "driver": "qcrypto",
        "device": "1dfa000.crypto", "of": "/soc@0/crypto@1dfa000",
    }, "observed module/device identity")
    for index, name in enumerate(("sha256", "hmac(sha256)")):
        exact(take("algorithm", ("index", "driver", "name", "module", "type",
                                  "async", "digest_bytes", "block_bytes")), {
            "index": index, "driver": CASES[index][1], "name": name,
            "module": "qcrypto", "type": "ahash", "async": 1,
            "digest_bytes": 32, "block_bytes": 64,
        }, "observed exact algorithm identity")
    outcomes, calls, last_time = [], [], 0
    for index, (name, driver, message, key, public_digest) in enumerate(CASES):
        exact(take("case", ("index", "driver", "key_bytes", "message_bytes",
                            "salg_feature", "salg_mask", "send_flags")), {
            "index": index, "driver": driver, "key_bytes": len(key) if key else 0,
            "message_bytes": len(message), "salg_feature": 4096,
            "salg_mask": 4096, "send_flags": 0,
        }, "exact driver-only one-shot case")
        expected = (hashlib.sha256(message).hexdigest() if key is None else
                    hmac.new(key, message, hashlib.sha256).hexdigest())
        require(expected == public_digest, "independent public-vector oracle differs")
        descriptors = {}

        def syscall(stage, expected_return):
            nonlocal last_time
            begin = take("syscall_begin", ("case", "stage", "at_ns"))
            exact(begin, {"case": index, "stage": stage}, "syscall begin")
            at = integer(begin["at_ns"], 0, (1 << 64) - 1, "begin monotonic ns")
            require(at >= last_time, "syscall time moved backwards")
            end = take("syscall_end", ("case", "stage", "rc", "errno", "elapsed_ns"))
            exact(end, {"case": index, "stage": stage, "errno": 0}, "syscall end")
            rc = integer(end["rc"], -(1 << 63), (1 << 63) - 1, "syscall result")
            elapsed = integer(end["elapsed_ns"], 0, (1 << 64) - 1 - at, "elapsed ns")
            last_time = at + elapsed
            require((0 <= rc < (1 << 31)) if expected_return is None else rc == expected_return,
                    "native syscall did not return the complete required result: " + stage)
            calls.append({"case": index, "stage": stage, "rc": rc, "errno": 0,
                          "at_ns": at, "elapsed_ns": elapsed})
            return rc

        descriptors["transform"] = syscall("socket", None)
        syscall("bind", 0)
        if key is not None:
            syscall("setkey", 0)
        descriptors["operation"] = syscall("accept", None)
        require(descriptors["operation"] != descriptors["transform"],
                "accepted socket reused a still-open transform descriptor")
        syscall("send", len(message))
        syscall("recv", 32)
        digest = take("digest", ("case", "actual", "expected", "match"))
        exact(digest, {"case": index, "actual": expected, "expected": expected, "match": 1},
              "complete 32-byte native digest")
        syscall("close_operation", 0)
        syscall("close_transform", 0)
        outcomes.append({"case": name, "driver": driver, "key_bytes": len(key) if key else 0,
                         "message_bytes": len(message), "digest": expected, "matches": True,
                         "descriptors": descriptors})
    exact(take("worker_end", ("exit_code",)), {"exit_code": 0}, "worker declaration")
    process = take("process", ("pid", "wait_result", "wait_status", "exited",
                               "exit_code", "signal", "wait_eintr_retries"))
    exact(process, {"pid": child, "wait_result": child, "wait_status": 0,
                    "exited": 1, "exit_code": 0, "signal": 0}, "actual wait4 result")
    retries = integer(process["wait_eintr_retries"], 0, (1 << 32) - 1, "wait EINTR retries")
    exact(take("end", ("exit_code",)), {"exit_code": 0}, "parent exit declaration")
    require(position == len(records), "extra or second probe invocation records")
    require(len(records) == 61 and len(calls) == 23, "complete probe inventory differs")
    return {"cases": outcomes, "syscalls": calls,
            "worker": {"parent_pid": parent, "pid": child, "wait_status": 0,
                       "exit_code": 0, "waited_and_reaped": True,
                       "wait_eintr_retries": retries},
            "worker_reaped_success": True, "userspace_vectors_completed": True,
            "verification_completed": True}


def inspect_probe(raw):
    report = {
        "schema": "tb371fc-qce-native-hash-probe-review-v1",
        "verification_completed": False, "userspace_vectors_completed": False,
        "worker_reaped_success": False, "serial": identity(raw),
        "records": [], "declared_failures": [], "error": None,
        "physical_hardware_tested": False, "full_dt_qualified": False,
        "qemu_dma_trace_verified": False, "qemu_irq_delivery_verified": False,
        "signed_module_bytes_independently_verified": False,
        "parent_process_exit_observed": False, "external_manifest_linked": False,
        "local_deadline_enforced": False, "required_outer_qemu_timeout_seconds": 600,
        "limits": [
            "The fixed C probe reports real syscalls and wait4; this parser does not execute them.",
            "Exact driver-name and DRIVER_ONLY binds do not alone prove DMA/IRQ completion.",
            "Digest results need separately bound same-run QEMU trace and signed input evidence.",
            "The parent end marker declares its exit; actual worker wait4 is a separate observation.",
            "AF_ALG crypto_wait_req may block in the kernel; SO_RCVTIMEO or signals are not a hard deadline.",
            "The outer QEMU 600-second limit remains required and is not enforced by this parser.",
        ],
    }
    try:
        records = read_records(raw)
        report["records"] = records
        report["declared_failures"] = [row for row in records if row["fields"]["record"] == "failure"]
        report.update(validate_success(records))
    except ValueError as exc:
        report["error"] = str(exc)
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--serial", type=Path, required=True)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args(argv)
    try:
        raw = read_snapshot(args.serial)
        report = inspect_probe(raw)
        require(read_snapshot(args.serial) == raw, "serial changed before report publication")
        report["retained_serial_bytes_verified"] = True
    except (ValueError, OSError) as exc:
        report = {"schema": "tb371fc-qce-native-hash-probe-review-v1",
                  "verification_completed": False, "userspace_vectors_completed": False,
                  "worker_reaped_success": False, "retained_serial_bytes_verified": False,
                  "error": str(exc), "physical_hardware_tested": False,
                  "full_dt_qualified": False, "qemu_dma_trace_verified": False,
                  "qemu_irq_delivery_verified": False,
                  "signed_module_bytes_independently_verified": False,
                  "parent_process_exit_observed": False, "external_manifest_linked": False,
                  "local_deadline_enforced": False, "required_outer_qemu_timeout_seconds": 600}
    encoded = (json.dumps(report, indent=2, sort_keys=True) + "\n").encode("ascii")
    require(len(encoded) <= MAX_REPORT, "finite probe report exceeds budget")
    if args.output:
        fd = os.open(args.output, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o644)
        with os.fdopen(fd, "wb") as stream:
            stream.write(encoded)
    sys.stdout.write(encoded.decode("ascii"))
    return 0 if report["verification_completed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
