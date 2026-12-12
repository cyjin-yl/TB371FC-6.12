#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Owned transport fixtures and real extracted C functions with syscall stubs.

The host executable is authored test code, not a guest. The AArch64 programs
are compiled only: one fixed authored MSM28/header cohort is shared by the
verified 98f baseline, the default-off source and the explicit-on source.
No signed-looking fixture establishes a real bundle or runtime qualification.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import unittest
from unittest import mock

import l3_icc_memory_transport as transport
import test_native_mdss_consumer as mdss_fixture
from test_native_venus_consumer import strip_native_venus_source

HERE = Path(__file__).resolve().parent
INIT = HERE / "mm8013_ktz_consumer_init.c"
BASELINE_COMMIT = "98f336e61974178b51409e2a2293366c8302c6ad"
BASELINE_BYTES = 131926
BASELINE_SHA256 = "7650100bfcc8a61e0dd5c00c696d6642966e8244dd45196c33e8e371470ca67f"
HOST_CC = "cc"
AARCH64_CC = "aarch64-linux-gnu-gcc"
EXTRACT_CALL = "#if CONSUMER_L3_ICC_MEMORY_EXTRACT\n\textract_l3_memory_snapshot();\n\tobserve_l3_provider_census();\n#endif\n"
BLOCK_START = "/* L3 memory snapshot transport: compiled only for the explicit extraction input. */\n"
START_FUNCTION = "__attribute__((noreturn)) void _start(void)"


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


OPEN_RETRY_START = "/* Snapshot-only OPEN retry; successful reads keep this one immutable open. */\n"
OPEN_RETRY_END = "static void extract_l3_memory_snapshot(void)\n"
OPEN_RETRY_BYTES = 997
OPEN_RETRY_SHA256 = "3d2ec8af2f300eeec196a21379b7bb49b26ae6217505da8c6b64124771baa8f6"
OPEN_RETRY_OLD_CALL = "\t/* One open, bounded reads through EOF, then one close, before any envelope. */\n\tlong bytes = adc5_read_all(\"/sys/kernel/debug/interconnect/tb371fc_l3_memory_snapshot\",\n\t\t\t\t  l3_memory_snapshot, sizeof(l3_memory_snapshot));"
OPEN_RETRY_NEW_CALL = "\t/* Bounded OPEN retries only; one successful open is read and closed before output. */\n\tlong bytes = l3_memory_read_snapshot(\"/sys/kernel/debug/interconnect/tb371fc_l3_memory_snapshot\",\n\t\t\t\t\t    l3_memory_snapshot, sizeof(l3_memory_snapshot));"


def source_without_open_retry(text):
    """Undo only this exact opt-in helper and its one call for historical gates."""
    text = strip_native_venus_source(text, retry_history=True)
    if text.count(OPEN_RETRY_START) != 1 or text.count(OPEN_RETRY_END) != 1:
        raise ValueError("snapshot OPEN retry boundary missing or duplicated")
    first, end = text.index(OPEN_RETRY_START), text.index(OPEN_RETRY_END)
    if end <= first:
        raise ValueError("snapshot OPEN retry boundary reordered")
    raw = text[first:end].encode("utf-8")
    if len(raw) != OPEN_RETRY_BYTES or digest(raw) != OPEN_RETRY_SHA256:
        raise ValueError("snapshot OPEN retry function differs")
    if text.count(OPEN_RETRY_NEW_CALL) != 1 or OPEN_RETRY_OLD_CALL in text:
        raise ValueError("snapshot OPEN retry call differs")
    return (text[:first] + text[end:]).replace(OPEN_RETRY_NEW_CALL, OPEN_RETRY_OLD_CALL, 1)


def snapshot(payload=b"", *, failed=0, records=None):
    count = payload.count(b"\n") if records is None else records
    return (b"TB371FC_L3_ICC_MEMORY_SNAPSHOT_V1 committed_records=" +
            str(count).encode("ascii") + b" committed_bytes=" + str(len(payload)).encode("ascii") +
            b" capture_failed=" + str(failed).encode("ascii") + b"\n" + payload)


def snapshot_v2(payload=b"", *, failed=0, records=None, synced_at_open=0):
    count = payload.count(b"\n") if records is None else records
    return (b"TB371FC_L3_ICC_MEMORY_SNAPSHOT_V2 records=" +
            str(count).encode("ascii") + b" bytes=" + str(len(payload)).encode("ascii") +
            b" capture_failed=" + str(failed).encode("ascii") +
            b" synced_at_open=" + str(synced_at_open).encode("ascii") + b"\n" + payload)


def opaque_payload(size=900, records=4):
    """Capacity-only records; deliberately not a claim about ICC phase semantics."""
    prefix = b"TB371FC_L3_ICC_DIAGNOSTIC_V1 "
    base, extra = divmod(size, records)
    return b"".join(prefix + b"x" * (base + (index < extra) - len(prefix) - 1) + b"\n"
                    for index in range(records))


def source_parts(text):
    text = strip_native_venus_source(text)
    guard_start = text.index("#ifndef CONSUMER_L3_ICC_MEMORY_EXTRACT\n")
    guard_end = text.index("#if CONSUMER_NATIVE_MDSS && !CONSUMER_NATIVE_QCE_BWMON\n", guard_start)
    block_start = text.index(BLOCK_START)
    block_end = text.index(START_FUNCTION, block_start)
    guard, block = text[guard_start:guard_end], text[block_start:block_end]
    census_marker = "\n\n/*\n * Post-extraction, read-only census of the fixed full-DT provider set.\n"
    census_call = "\tobserve_l3_provider_census();\n"
    if (text.count(EXTRACT_CALL) != 1 or text.count(census_call) != 1 or
            text.count(census_marker) != 1 or block.count(census_marker) != 1):
        raise ValueError("extractor/census boundary is not unique")
    trailer = "#endif\n\n\n"
    if not block.endswith(trailer):
        raise ValueError("extractor/census closing guard differs")
    census_start = block.index(census_marker)
    census = block[census_start:-len(trailer)]
    if not census or "#endif" in census:
        raise ValueError("census is not the independent tail of the extraction block")
    # The host harness covers the actual extractor, including its OPEN retry. The AArch64
    # method still compiles self.source, the complete actual candidate C.
    extractor_block = block[:census_start] + trailer
    original = text.replace(guard, "", 1).replace(block, "", 1).replace(EXTRACT_CALL, "", 1)
    return guard, extractor_block, original


def real_function(text, name):
    match = re.search(r"^static [^\n]*\b" + re.escape(name) + r"\([^;\n]*\)\n\{", text, re.M)
    if match is None:
        raise ValueError("actual function not found: " + name)
    end = text.index("\n}\n", match.end()) + 3
    return text[match.start():end] + "\n"


HARNESS_PREFIX = r"""#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>
#include <time.h>

typedef unsigned char u8;
typedef unsigned long usize;
#define AT_FDCWD (-100)
#define O_RDONLY 0
#define CONSUMER_L3_ICC_MEMORY_EXTRACT 1
static long console_fd = 23;
static char adc5_line[1024];
static usize adc5_line_used;
static const char *mode;
static unsigned char source_bytes[78000], output_bytes[188224];
static usize source_size, source_at, output_size;
static unsigned mount_calls, open_calls, read_calls, close_calls, write_calls, sleep_calls;
static unsigned read_eintrs, write_eintrs, eof_reads, extra_reads, accepted_writes;
static usize max_write;
static int opened, closed, partial_returned, first_write_after_close;

static __attribute__((noreturn)) void die(const char *message)
{
	fputs(message, stderr);
	fputc('\n', stderr);
	exit(91);
}
#define CHECK(test) do { if (!(test)) die(#test); } while (0)

static long test_syscall5(long number, long a, long b, long c, long d, long e)
{
	if (number == 40) {
		mount_calls++;
		CHECK(mount_calls == 1 && open_calls == 0 && write_calls == 0);
		CHECK(!strcmp((const char *)a, "debugfs"));
		CHECK(!strcmp((const char *)b, "/sys/kernel/debug"));
		CHECK(!strcmp((const char *)c, "debugfs") && d == 1 && e == 0);
		return !strcmp(mode, "mount_error") ? -16 : 0;
	}
	if (number == 56) {
		open_calls++;
		CHECK(mount_calls == 1 && open_calls <= 8 && !opened);
		CHECK(read_calls == 0 && close_calls == 0 && write_calls == 0);
		CHECK(sleep_calls + 1 == open_calls);
		CHECK(a == AT_FDCWD && c == O_RDONLY && d == 0 && e == 0);
		CHECK(!strcmp((const char *)b, "/sys/kernel/debug/interconnect/tb371fc_l3_memory_snapshot"));
		if (!strcmp(mode, "open_eagain_exhausted") ||
		    (!strcmp(mode, "open_eagain_seven") && open_calls <= 7) ||
		    ((!strcmp(mode, "open_eagain_once") ||
		      !strcmp(mode, "open_eagain_then_error") ||
		      !strcmp(mode, "retry_read_eagain_partial")) && open_calls == 1) ||
		    !strcmp(mode, "sleep_eintr") || !strcmp(mode, "sleep_error") ||
		    !strcmp(mode, "sleep_positive")) return -11;
		if (!strcmp(mode, "open_error") || !strcmp(mode, "open_eagain_then_error")) return -2;
		if (!strcmp(mode, "open_eintr")) return -4;
		opened = 1;
		return 47;
	}
	if (number == 101) {
		sleep_calls++;
		CHECK(mount_calls == 1 && !opened && read_calls == 0 && close_calls == 0);
		CHECK(write_calls == 0 && sleep_calls == open_calls && sleep_calls <= 7);
		CHECK(b == 0 && c == 0 && d == 0 && e == 0);
		const struct timespec *pause = (const struct timespec *)a;
		CHECK(pause->tv_sec == 0 && pause->tv_nsec == 1000000);
		if (!strcmp(mode, "sleep_eintr")) return -4;
		if (!strcmp(mode, "sleep_error")) return -5;
		if (!strcmp(mode, "sleep_positive")) return 1;
		return 0;
	}
	if (number == 63) {
		read_calls++;
		CHECK(opened && !closed && a == 47 && c > 0 && d == 0 && e == 0);
		if (!strcmp(mode, "read_eintr_budget") ||
		    (!strcmp(mode, "read_eintr") && read_calls <= 3)) {
			read_eintrs++;
			return -4;
		}
		if (!strcmp(mode, "read_error")) return -5;
		int partial_failure = !strcmp(mode, "read_eagain_partial") ||
			!strcmp(mode, "retry_read_eagain_partial") ||
			!strcmp(mode, "read_eagain_close_error");
		if (partial_failure && read_calls > 1) return -11;
		if (source_at == 73823 && c == 1) extra_reads++;
		usize count = source_size - source_at;
		if (count > (usize)c) count = (usize)c;
		if ((!strcmp(mode, "short_reads") || partial_failure) && count > 97) count = 97;
		if (!count) { eof_reads++; return 0; }
		memcpy((void *)b, source_bytes + source_at, count);
		source_at += count;
		return (long)count;
	}
	if (number == 57) {
		close_calls++;
		CHECK(opened && !closed && a == 47 && close_calls == 1);
		closed = 1;
		if (!strcmp(mode, "close_eagain")) return -11;
		return !strcmp(mode, "close_error") || !strcmp(mode, "read_eagain_close_error") ? -5 : 0;
	}
	if (number == 64) {
		write_calls++;
		CHECK(a == console_fd && c > 0 && c <= 960 && !partial_returned);
		CHECK(!opened || close_calls == 1);
		if (write_calls == 1) first_write_after_close = opened && closed;
		if ((usize)c > max_write) max_write = (usize)c;
		if (!strcmp(mode, "write_eintr_budget") ||
		    (!strcmp(mode, "write_eintr") && write_calls <= 3)) {
			write_eintrs++;
			return -4;
		}
		usize count = (usize)c;
		if (!strcmp(mode, "short_write") && write_calls == 2) {
			count /= 2;
			partial_returned = 1;
		}
		CHECK(output_size + count <= sizeof(output_bytes));
		memcpy(output_bytes + output_size, (const void *)b, count);
		output_size += count;
		if (!partial_returned) accepted_writes++;
		return (long)count;
	}
	die("unexpected syscall");
}
#define S1(n, a) test_syscall5(n, (long)(a), 0, 0, 0, 0)
#define S2(n, a, b) test_syscall5(n, (long)(a), (long)(b), 0, 0, 0)
#define S3(n, a, b, c) test_syscall5(n, (long)(a), (long)(b), (long)(c), 0, 0)
#define S4(n, a, b, c, d) test_syscall5(n, (long)(a), (long)(b), (long)(c), (long)(d), 0)
#define S5(n, a, b, c, d, e) test_syscall5(n, (long)(a), (long)(b), (long)(c), (long)(d), (long)(e))
static __attribute__((noreturn)) void adc5_output_failure(void)
{
	die("unexpected original ADC builder overflow");
}

"""
HARNESS_SUFFIX = r"""
int main(int argc, char **argv)
{
	CHECK(argc == 4);
	mode = argv[1];
	FILE *input = fopen(argv[2], "rb");
	CHECK(input != NULL);
	source_size = fread(source_bytes, 1, sizeof(source_bytes), input);
	CHECK(!ferror(input) && fgetc(input) == EOF && fclose(input) == 0);
	extract_l3_memory_snapshot();
	FILE *output = fopen(argv[3], "wb");
	CHECK(output != NULL);
	CHECK(fwrite(output_bytes, 1, output_size, output) == output_size && fclose(output) == 0);
	printf("{\"mount_calls\":%u,\"open_calls\":%u,\"read_calls\":%u,"
	       "\"close_calls\":%u,\"write_calls\":%u,\"read_eintrs\":%u,"
	       "\"write_eintrs\":%u,\"eof_reads\":%u,\"extra_reads\":%u,"
	       "\"accepted_writes\":%u,\"max_write\":%lu,\"output_bytes\":%lu,"
	       "\"first_write_after_close\":%d,\"partial_returned\":%d,"
	       "\"sleep_calls\":%u,\"source_at\":%lu}\n",
	       mount_calls, open_calls, read_calls, close_calls, write_calls,
	       read_eintrs, write_eintrs, eof_reads, extra_reads, accepted_writes,
	       max_write, output_size, first_write_after_close, partial_returned,
	       sleep_calls, source_at);
	return 0;
}
"""


class MemoryTransportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temporary = tempfile.TemporaryDirectory(prefix="tb371fc-l3-memory-")
        cls.addClassCleanup(cls.temporary.cleanup)
        cls.root = Path(cls.temporary.name)
        cls.source_raw = INIT.read_bytes()
        cls.source = cls.source_raw.decode("utf-8")
        cls.guard, cls.block, cls.baseline = source_parts(cls.source)
        if (len(cls.baseline.encode("utf-8")) != BASELINE_BYTES or
                digest(cls.baseline.encode("utf-8")) != BASELINE_SHA256):
            raise AssertionError("three insertions no longer restore the fixed 98f baseline")
        compiler = shutil.which(HOST_CC)
        if compiler is None:
            raise AssertionError("host C compiler is required, not an optional test")
        functions = ("protocol_record_write", "open_path", "adc5_append", "adc5_unsigned",
                     "adc5_field", "adc5_integer", "adc5_signed")
        actual = "".join(real_function(cls.source, name) for name in functions)
        harness = HARNESS_PREFIX + actual + cls.block + HARNESS_SUFFIX
        cpath = cls.root / "actual-functions.c"
        cpath.write_text(harness)
        cls.host_binary = cls.root / "actual-functions"
        result = subprocess.run([compiler, "-std=c11", "-O2", "-Wall", "-Wextra", "-Werror",
                                 str(cpath), "-o", str(cls.host_binary)],
                                capture_output=True, text=True, timeout=60)
        if result.returncode != 0:
            raise AssertionError("actual C fixture did not compile:\n" + result.stderr[-4096:])
        cls.sequence = 0

    def run_c(self, raw, mode="success"):
        type(self).sequence += 1
        directory = self.root / ("case-" + str(type(self).sequence))
        directory.mkdir()
        source, output = directory / "snapshot.bin", directory / "records.bin"
        source.write_bytes(raw)
        result = subprocess.run([str(self.host_binary), mode, str(source), str(output)],
                                capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr[-4096:])
        self.assertEqual(result.stderr, "")
        self.assertEqual(source.read_bytes(), raw)
        wire = output.read_bytes()
        stats = json.loads(result.stdout)
        self.assertEqual(stats["output_bytes"], len(wire))
        self.assertLessEqual(stats["max_write"], 960)
        self.assertEqual(INIT.read_bytes(), self.source_raw)
        return wire, stats

    def decoded(self, raw, mode="success"):
        wire, stats = self.run_c(raw, mode)
        report, recovered = transport.decode_transport(wire)
        self.assertEqual(recovered, raw)
        self.assertEqual(report["snapshot_identity"], {"bytes": len(raw), "sha256": digest(raw)})
        self.assertTrue(report["transport_complete"])
        self.assertTrue(report["snapshot_format_valid"])
        for name in ("qualified", "live_seq0_associated", "snapshot_timestamp_available",
                     "source_or_binary_identity_authenticated", "icc_causality_proven",
                     "complete_capture_proven", "runtime_qualified", "physical_qualified",
                     "raw_snapshot_or_serial_in_report"):
            self.assertFalse(report[name])
        self.assertFalse(report["snapshot"]["payload_fields_interpreted"])
        self.assertFalse(report["snapshot"]["request_pairing_checked"])
        self.assertLessEqual(len(json.dumps(report, sort_keys=True, indent=2).encode("ascii")),
                             16 * 1024)
        self.assertNotIn(transport.PAYLOAD_MARKER, wire)
        return wire, stats, report

    def test_default_off_same_native_cohort_aarch64_elf_and_explicit_on_compile(self):
        compiler = shutil.which(AARCH64_CC)
        self.assertIsNotNone(compiler, "AArch64 compiler is required, never skipped")
        owned = self.root / "same-header-cohort"
        owned.mkdir()
        bundle = owned / "authored-format-only"
        bundle.mkdir()
        inputs = mdss_fixture.input_fixture(bundle)
        headers = mdss_fixture.compile_headers(*inputs)
        header_paths = []
        for name, raw in headers.items():
            path = owned / name
            path.write_bytes(raw)
            header_paths.extend(("-include", str(path)))
        common = [
            "-DCONSUMER_PDC_LEGACY=1", "-DCONSUMER_LLCC_REFERENCE=1",
            "-DCONSUMER_ADC5_MULTI_EVENTS=1", "-DCONSUMER_ADC5_28_INVENTORY=1",
            "-DCONSUMER_TSENS_REFERENCE=1", "-DCONSUMER_CPUFREQ_REFERENCE=1",
            "-DCONSUMER_UFS_REFERENCE=1", "-DCONSUMER_USB_REFERENCE=1",
            "-DCONSUMER_NATIVE_QCE_BWMON=1", "-DCONSUMER_NATIVE_MDSS=1",
            *header_paths,
            "-DCONSUMER_TSENS_REFERENCE_VERSION=0x20030000",
            "-DCONSUMER_TSENS_REFERENCE_TEMPERATURE=25000",
            "-DCONSUMER_TSENS_REFERENCE_BOOT_MASK=0xffff",
            '-DCONSUMER_PROFILE="' + mdss_fixture.consumer.CPUFREQ_PROFILE + '"',
            '-DCONSUMER_MODEL="' + mdss_fixture.consumer.CPUFREQ_MODEL + '"',
            "-Os", "-std=c11", "-Wall", "-Wextra", "-Werror", "-ffreestanding", "-fno-builtin",
            "-fno-stack-protector", "-fno-pie", "-nostdlib", "-static", "-no-pie",
            "-Wl,--build-id=none", "-Wl,-e,_start",
        ]
        binaries = {}
        for name, text, extra in (
                ("baseline", self.baseline, []), ("default", self.source, []),
                ("extract", self.source, ["-DCONSUMER_L3_ICC_MEMORY_EXTRACT=1"])):
            target = owned / name
            target.mkdir()
            # Keep the source basename equal: ELF STT_FILE is part of the comparison.
            cpath, elf = target / INIT.name, target / "init"
            cpath.write_text(text)
            result = subprocess.run([compiler, *common, *extra, str(cpath), "-o", str(elf)],
                                    capture_output=True, text=True, timeout=120)
            self.assertEqual(result.returncode, 0, result.stderr[-4096:])
            raw = elf.read_bytes()
            mdss_fixture.consumer.native_qbw_elf(raw)
            self.assertEqual(cpath.read_text(), text)
            binaries[name] = raw
        self.assertEqual(binaries["baseline"], binaries["default"])
        self.assertNotEqual(binaries["default"], binaries["extract"])
        self.assertNotIn(transport.MARKER, binaries["default"])
        self.assertIn(transport.MARKER, binaries["extract"])
        for name, raw in headers.items():
            self.assertEqual((owned / name).read_bytes(), raw)
        self.assertEqual(INIT.read_bytes(), self.source_raw)
        before = self.source.index('adc5_integer("transitions", 6); adc5_integer("feedback", 18); adc5_end();')
        call = self.source.index(EXTRACT_CALL, before)
        self.assertLess(before, call)
        self.assertEqual(self.source[call + len(EXTRACT_CALL):].lstrip().splitlines()[0], "poweroff();")
        # These AArch64 files are never executed.
        # This receipt describes compilation of an authored cohort, not a real bundle.
        print("TB371FC_L3_MEMORY_TRANSPORT_COMPILE_V1 " + json.dumps({
            "baseline_source": {"bytes": BASELINE_BYTES, "sha256": BASELINE_SHA256},
            "candidate_source": {"bytes": len(self.source_raw), "sha256": digest(self.source_raw)},
            "headers": {name: {"bytes": len(raw), "sha256": digest(raw)}
                        for name, raw in headers.items()},
            "elf": {name: {"bytes": len(raw), "sha256": digest(raw)}
                    for name, raw in binaries.items()},
            "default_off_exactly_equal": True, "authored_header_cohort": True,
            "aarch64_program_executed": False, "real_bundle_qualified": False,
            "guest_or_capture_qualified": False,
        }, sort_keys=True))

    def test_real_c_header_only_and_failed_prefix_roundtrips(self):
        for raw in (snapshot(), snapshot(failed=1), snapshot(opaque_payload(900, 4), failed=1)):
            with self.subTest(snapshot=digest(raw)):
                _, stats, report = self.decoded(raw)
                self.assertEqual((stats["mount_calls"], stats["open_calls"], stats["close_calls"]), (1, 1, 1))
                self.assertEqual(stats["eof_reads"], 1)
                self.assertEqual(stats["first_write_after_close"], 1)
                self.assertEqual(report["snapshot"]["committed_records"], raw.count(b"\n") - 1)
                if b"capture_failed=1\n" in raw:
                    self.assertEqual(report["status"], "transport-complete-capture-failed-prefix")
                    self.assertTrue(report["snapshot"]["capture_failed"])
                else:
                    self.assertEqual(report["snapshot"]["committed_bytes"], 0)

    def test_real_c_maximum_snapshot_and_record_budgets(self):
        payload = opaque_payload(73728, 257)
        raw = snapshot(payload)
        self.assertEqual(len(raw), 73823)
        wire, stats, report = self.decoded(raw)
        self.assertEqual((stats["read_calls"], stats["extra_reads"], stats["eof_reads"]), (2, 1, 1))
        self.assertEqual((report["chunks"], report["records"]), (193, 195))
        self.assertEqual(stats["accepted_writes"], 195)
        self.assertLessEqual(stats["max_write"], 847)
        self.assertEqual(len(wire), 162894)
        self.assertEqual(report["protocol_bytes"], 162894)
        self.assertEqual(report["snapshot"]["committed_records"], 257)
        self.assertEqual(report["snapshot"]["committed_bytes"], 73728)
        self.assertEqual(len(raw.split(b"\n", 1)[0]) + 1, 95)
        self.assertTrue(all(len(line) + 1 <= 960 for line in wire.split(b"\n")[:-1]))

    def test_real_c_single_fd_eintr_short_reads_and_eof(self):
        raw = snapshot(opaque_payload(900, 4))
        for mode in ("short_reads", "read_eintr", "write_eintr"):
            with self.subTest(mode=mode):
                _, stats, _ = self.decoded(raw, mode)
                self.assertEqual((stats["open_calls"], stats["close_calls"], stats["eof_reads"]), (1, 1, 1))
                self.assertEqual(stats["first_write_after_close"], 1)
                self.assertEqual(stats["partial_returned"], 0)
                if mode == "short_reads":
                    self.assertGreater(stats["read_calls"], 2)
                if mode == "read_eintr":
                    self.assertEqual((stats["read_eintrs"], stats["read_calls"]), (3, 5))
                if mode == "write_eintr":
                    self.assertEqual(stats["write_eintrs"], 3)
                    self.assertEqual(stats["write_calls"], stats["accepted_writes"] + 3)

    def test_real_c_mount_open_read_close_failures_are_not_envelopes(self):
        raw = snapshot(opaque_payload(900, 4))
        for mode, stage, rc, opens, closes, eof in (
                ("mount_error", "mount", -16, 0, 0, 0),
                ("open_error", "read_all", -2, 1, 0, 0),
                ("read_error", "read_all", -5, 1, 1, 0),
                ("close_error", "read_all", -5, 1, 1, 1),
                ("success", "empty", 0, 1, 1, 1)):
            with self.subTest(mode=mode, stage=stage):
                wire, stats = self.run_c(b"" if stage == "empty" else raw, mode)
                self.assertEqual((stats["mount_calls"], stats["open_calls"], stats["close_calls"],
                                  stats["eof_reads"]), (1, opens, closes, eof))
                self.assertEqual(stats["write_calls"], 1)
                self.assertNotIn(b"record=begin", wire)
                self.assertNotIn(b"record=end", wire)
                with self.assertRaises(transport.TransportError) as caught:
                    transport.decode_transport(wire)
                self.assertEqual(caught.exception.details["code"], "extractor-reported-error")
                self.assertEqual((caught.exception.details["stage"], caught.exception.details["rc"]), (stage, rc))

    def test_real_c_capacity_and_read_call_budgets_close_without_success(self):
        maximum = snapshot(opaque_payload(73728, 257))
        for raw, mode, reads, extra in (
                (maximum + b"x", "success", 2, 1),
                (maximum, "short_reads", 256, 0),
                (snapshot(), "read_eintr_budget", 256, 0)):
            with self.subTest(mode=mode, bytes=len(raw)):
                wire, stats = self.run_c(raw, mode)
                self.assertEqual((stats["read_calls"], stats["extra_reads"], stats["close_calls"]),
                                 (reads, extra, 1))
                self.assertEqual(stats["eof_reads"], 0)
                self.assertNotIn(b"record=begin", wire)
                self.assertNotIn(b"record=end", wire)
                with self.assertRaises(transport.TransportError) as caught:
                    transport.decode_transport(wire)
                self.assertEqual((caught.exception.details["stage"], caught.exception.details["rc"]),
                                 ("read_all", -7))

    def test_real_c_writer_exhaustion_and_short_write_never_resume_tail(self):
        raw = snapshot(opaque_payload(900, 4))
        for mode in ("write_eintr_budget", "short_write"):
            with self.subTest(mode=mode):
                wire, stats = self.run_c(raw, mode)
                self.assertEqual((stats["open_calls"], stats["close_calls"], stats["eof_reads"]), (1, 1, 1))
                self.assertEqual(stats["first_write_after_close"], 1)
                self.assertNotIn(b"record=end", wire)
                if mode == "write_eintr_budget":
                    self.assertEqual((stats["write_calls"], stats["write_eintrs"], len(wire)), (128, 128, 0))
                else:
                    self.assertEqual((stats["write_calls"], stats["accepted_writes"], stats["partial_returned"]),
                                     (2, 1, 1))
                    self.assertFalse(wire.endswith(b"\n"))
                with self.assertRaises(transport.TransportError):
                    transport.decode_transport(wire)

    def test_decoder_rejects_missing_duplicate_order_size_and_trailer(self):
        wire, _ = self.run_c(snapshot(opaque_payload(900, 4)))
        lines = wire.splitlines(keepends=True)
        self.assertGreaterEqual(len(lines), 5)
        mutations = (
            lines[:1] + lines[2:],
            lines[:2] + lines[1:],
            [lines[0], lines[2], lines[1], *lines[3:]],
            [lines[0], lines[1].replace(b"offset=0 ", b"offset=1 ", 1), *lines[2:]],
            [lines[0], lines[1].replace(b"bytes=384 ", b"bytes=383 ", 1), *lines[2:]],
            lines[:-1],
            lines + [lines[-1]],
            [lines[0], lines[0], *lines[1:]],
            lines[1:],
            [lines[0], *lines[1:-1], lines[-1].replace(b"chunks=3", b"chunks=2")],
        )
        for rows in mutations:
            with self.subTest(mutated=digest(b"".join(rows))):
                with self.assertRaises(transport.TransportError):
                    transport.decode_transport(b"".join(rows))
        with self.assertRaisesRegex(transport.TransportError, "transport-begin-bounds"):
            transport.decode_transport(
                b"TB371FC_L3_ICC_MEMORY_HEX_V1 record=begin bytes=73824 chunks=193 chunk_bytes=384\n")

    def test_decoder_prefix_controls_physical_and_wire_budgets(self):
        raw = snapshot(opaque_payload(900, 4))
        wire, _ = self.run_c(raw)
        lines = wire.splitlines(keepends=True)
        prefixed = b"".join(b"<6>[    12.000000001] " + line[:-1] + b"\r\n" for line in lines)
        report, recovered = transport.decode_transport(prefixed)
        self.assertEqual(recovered, raw)
        self.assertEqual(report["tail_cr_removed_only_for_matching"], len(lines))
        self.assertEqual(report["serial_identity"]["sha256"], digest(prefixed))
        front, sep, data = lines[1].partition(b" data=")
        self.assertTrue(sep)
        invalid = (
            b"\t" + wire,
            lines[0][:-1] + b"\r\r\n" + b"".join(lines[1:]),
            lines[0][:-1] + b"\x00\n" + b"".join(lines[1:]),
            lines[0][:-1] + b" " + transport.MARKER + b"\n" + b"".join(lines[1:]),
            lines[0] + front + sep + data.upper() + b"".join(lines[2:]),
            lines[0] + front + sep + data[:-2] + b"\n" + b"".join(lines[2:]),
            wire[:-1],
            b"x" * 1024 + transport.MARKER + b"\n",
        )
        for damaged in invalid:
            with self.subTest(damaged=digest(damaged)):
                with self.assertRaises(transport.TransportError):
                    transport.decode_transport(damaged)
        for name, value, error in (
                ("RECORD_LIMIT", 2, "transport-record-budget"),
                ("WIRE_LIMIT", 64, "transport-wire-budget"),
                ("PHYSICAL_LINE_LIMIT", 2, "serial-physical-line-budget"),
                ("SERIAL_LIMIT", len(wire) - 1, "serial-input-budget")):
            with self.subTest(limit=name), mock.patch.object(transport, name, value):
                with self.assertRaisesRegex(transport.TransportError, error):
                    transport.decode_transport(wire)
        for wrong in ("text", bytearray(wire), None):
            with self.assertRaisesRegex(transport.TransportError, "serial-input-budget"):
                transport.decode_transport(wrong)

    def test_decoder_snapshot_format_does_not_invent_icc_pairing(self):
        payload = b"TB371FC_L3_ICC_DIAGNOSTIC_V1 opaque-not-a-phase\xff\n"
        _, _, report = self.decoded(snapshot(payload))
        self.assertFalse(report["snapshot"]["payload_fields_interpreted"])
        self.assertFalse(report["snapshot"]["request_pairing_checked"])
        bad = (
            b"",
            b"not-a-header\n",
            b"x" * 95 + b"\n",
            snapshot().replace(b"committed_records=0", b"committed_records=00"),
            snapshot().replace(b"committed_bytes=0", b"committed_bytes=1"),
            snapshot().replace(b"capture_failed=0", b"capture_failed=2"),
            snapshot(b"TB371FC_L3_ICC_DIAGNOSTIC_V1 x\n", records=0),
            snapshot(b"TB371FC_L3_ICC_DIAGNOSTIC_V1 x", records=1),
            snapshot(b"TB371FC_L3_ICC_DIAGNOSTIC_V1 \x00\n"),
            snapshot(b"TB371FC_L3_ICC_DIAGNOSTIC_V1 " + b"x" * 512 + b"\n"),
            snapshot(b"other-marker\n"),
            snapshot(b"TB371FC_L3_ICC_DIAGNOSTIC_V1 x\n" * 258),
        )
        for damaged in bad:
            with self.subTest(snapshot=digest(damaged)):
                wire, _ = self.run_c(damaged)
                with self.assertRaises(transport.TransportError):
                    transport.decode_transport(wire)

    def test_reports_and_errors_contain_identities_without_raw_payload(self):
        secret = b"private-authored-fixture-do-not-emit"
        raw = snapshot(b"TB371FC_L3_ICC_DIAGNOSTIC_V1 " + secret + b"\n")
        _, _, report = self.decoded(raw)
        rendered = json.dumps(report, sort_keys=True).encode("ascii")
        self.assertNotIn(secret, rendered)
        self.assertNotIn(secret.hex().encode("ascii"), rendered)
        self.assertNotIn(transport.PAYLOAD_MARKER, rendered)
        damaged = transport.MARKER + b" malformed=" + secret + b"\n"
        with self.assertRaises(transport.TransportError) as caught:
            transport.decode_transport(damaged)
        error = json.dumps(caught.exception.details, sort_keys=True).encode("ascii")
        self.assertNotIn(secret, error)
        self.assertEqual(caught.exception.details["record_identity"],
                         {"bytes": len(damaged), "sha256": digest(damaged)})
        self.assertLessEqual(len(error), 512)

    def test_v1_dictionary_is_unchanged_and_v2_adds_only_the_open_flag(self):
        # A valid committed before-prefix can predate a later global transition.
        # The transport does not pair it or assign it to any CPU trace window.
        prefix = (
            b"TB371FC_L3_ICC_DIAGNOSTIC_V1 phase=before units=kBps "
            b"call=1 src=10000 dst=10001 request_dev=cpu0 request_tag=0 "
            b"request_enabled=1 request_peak=0 raw_peak=0 maximum_dev=- "
            b"maximum_tag=0 scanned=1 enabled=1 scan_complete=1 "
            b"init_peak=2147483647 synced=0 aggregate_peak=2147483647\n")
        for payload, failed in ((b"", 0), (prefix, 1)):
            legacy = snapshot(payload, failed=failed)
            with self.subTest(version=1, failed=failed):
                _, _, original = self.decoded(legacy)
                header = legacy.split(b"\n", 1)[0] + b"\n"
                expected = {
                    "header_identity": {"bytes": len(header), "sha256": digest(header)},
                    "payload_identity": {"bytes": len(payload), "sha256": digest(payload)},
                    "committed_records": payload.count(b"\n"), "committed_bytes": len(payload),
                    "capture_failed": bool(failed), "record_limit": 257, "record_bytes_limit": 511,
                    "payload_bytes_limit": 73728, "header_bytes_limit": 95,
                    "payload_fields_interpreted": False, "request_pairing_checked": False,
                }
                self.assertEqual(original["snapshot"], expected)
                self.assertNotIn("global_synced_at_open", original["snapshot"])
            for value in (0, 1):
                with self.subTest(version=2, failed=failed, flag=value):
                    raw = snapshot_v2(payload, failed=failed, synced_at_open=value)
                    _, stats, report = self.decoded(raw)
                    header = raw.split(b"\n", 1)[0] + b"\n"
                    self.assertEqual(report["snapshot"], {
                        **expected,
                        "header_identity": {"bytes": len(header), "sha256": digest(header)},
                        "global_synced_at_open": bool(value),
                    })
                    self.assertIs(report["snapshot"]["global_synced_at_open"], bool(value))
                    self.assertEqual(report["status"], original["status"])
                    self.assertEqual((stats["open_calls"], stats["close_calls"],
                                      stats["eof_reads"], stats["first_write_after_close"]),
                                     (1, 1, 1, 1))
                    self.assertFalse(report["live_seq0_associated"])
                    self.assertFalse(report["icc_causality_proven"])
                    self.assertFalse(report["complete_capture_proven"])

    def test_v2_maximum_uses_the_existing_c_capacity_chunk_and_record_limits(self):
        raw = snapshot_v2(opaque_payload(73728, 257), failed=1, synced_at_open=1)
        self.assertEqual(len(raw), 73820)
        self.assertEqual(len(raw.split(b"\n", 1)[0]) + 1, 92)
        wire, stats, report = self.decoded(raw)
        self.assertEqual((transport.HEADER_LIMIT, transport.FILE_LIMIT,
                          transport.CHUNK_BYTES, transport.CHUNK_LIMIT,
                          transport.RECORD_LIMIT), (95, 73823, 384, 193, 195))
        self.assertEqual((report["chunks"], report["records"], stats["accepted_writes"]), (193, 195, 195))
        self.assertLessEqual(stats["max_write"], 847)
        self.assertTrue(all(len(line) + 1 <= 960 for line in wire.split(b"\n")[:-1]))
        self.assertEqual((stats["open_calls"], stats["close_calls"], stats["eof_reads"],
                          stats["first_write_after_close"]), (1, 1, 1, 1))
        self.assertEqual(report["snapshot"]["committed_records"], 257)
        self.assertEqual(report["snapshot"]["committed_bytes"], 73728)
        self.assertIs(report["snapshot"]["global_synced_at_open"], True)
        self.assertIs(report["snapshot"]["capture_failed"], True)
        self.assertEqual(report["status"], "transport-complete-capture-failed-prefix")

    def test_v2_rejects_flags_duplicate_fields_bounds_counts_and_truncation(self):
        empty = snapshot_v2()
        prefix = b"TB371FC_L3_ICC_DIAGNOSTIC_V1 phase=budget_exhausted limit=128 complete=0\n"
        one = snapshot_v2(prefix)
        cases = [
            ("flag-out-of-range", empty.replace(b"synced_at_open=0", b"synced_at_open=2"),
             "snapshot-header-format"),
            ("flag-negative", empty.replace(b"synced_at_open=0", b"synced_at_open=-1"),
             "snapshot-header-format"),
            ("flag-noncanonical", empty.replace(b"synced_at_open=0", b"synced_at_open=00"),
             "snapshot-header-format"),
            ("flag-bool-text", empty.replace(b"synced_at_open=0", b"synced_at_open=True"),
             "snapshot-header-format"),
            ("missing-flag", empty.replace(b" synced_at_open=0", b""), "snapshot-header-format"),
            ("duplicate-flag", empty.replace(b"capture_failed=0", b"synced_at_open=0"),
             "snapshot-header-format"),
            ("unknown-field", empty[:-1] + b" x=1\n", "snapshot-header-format"),
            ("record-noncanonical", empty.replace(b"records=0", b"records=00"), "snapshot-header-format"),
            ("record-bound", empty.replace(b"records=0", b"records=258"), "snapshot-header-bounds"),
            ("byte-bound", empty.replace(b"bytes=0", b"bytes=73729"), "snapshot-header-bounds"),
            ("byte-count", empty.replace(b"bytes=0", b"bytes=1"), "snapshot-payload-byte-count"),
            ("record-count", one.replace(b"records=1", b"records=0"), "snapshot-payload-record-count"),
            ("missing-header-lf", empty[:-1], "snapshot-header-budget"),
            ("truncated-prefix", one[:-1], "snapshot-payload-byte-count"),
            ("unsupported-version", empty.replace(b"SNAPSHOT_V2", b"SNAPSHOT_V3"),
             "snapshot-header-format"),
        ]
        for name, raw, label in cases:
            with self.subTest(case=name):
                wire, stats = self.run_c(raw)
                self.assertEqual((stats["open_calls"], stats["close_calls"], stats["eof_reads"]),
                                 (1, 1, 1))
                self.assertIn(b"record=end ", wire)
                with self.assertRaises(transport.TransportError) as caught:
                    transport.decode_transport(wire)
                self.assertEqual(caught.exception.details["code"], label)
                self.assertNotIn(raw, json.dumps(caught.exception.details).encode("ascii"))

    def test_source_macro_rejects_non_boolean_and_missing_prerequisites(self):
        compiler = shutil.which(HOST_CC)
        for value, extra in (("2", []), ("1", []),
                             ("1", ["-DCONSUMER_CPUFREQ_REFERENCE=1",
                                    "-DCONSUMER_NATIVE_MDSS=1"])):
            with self.subTest(value=value, extra=extra):
                result = subprocess.run([compiler, "-E", "-P",
                                         "-DCONSUMER_L3_ICC_MEMORY_EXTRACT=" + value,
                                         *extra, str(INIT)],
                                        capture_output=True, text=True, timeout=30)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("L3 memory extraction", result.stderr)

    def test_real_c_open_eagain_retry_uses_one_successful_immutable_open(self):
        restored = source_without_open_retry(self.source)
        self.assertEqual((len(restored.encode("utf-8")), digest(restored.encode("utf-8"))),
                         (154686, "d5e8ff4633837b499376ecd179ccba22c8b18d20646742884b7c1ca8244b7342"))
        self.assertEqual(real_function(self.source, "adc5_read_all"),
                         real_function(restored, "adc5_read_all"))
        for damaged in (self.source.replace(OPEN_RETRY_START, "", 1),
                        self.source.replace(OPEN_RETRY_START, OPEN_RETRY_START * 2, 1),
                        self.source.replace("attempt < 8U", "attempt < 9U", 1),
                        self.source.replace(OPEN_RETRY_NEW_CALL, OPEN_RETRY_OLD_CALL, 1)):
            with self.subTest(source=digest(damaged.encode("utf-8"))):
                with self.assertRaises(ValueError):
                    source_without_open_retry(damaged)
        raw = snapshot(opaque_payload(900, 4))
        for mode, opens, sleeps in (("open_eagain_once", 2, 1), ("open_eagain_seven", 8, 7)):
            with self.subTest(mode=mode):
                wire, stats, report = self.decoded(raw, mode)
                self.assertEqual((stats["mount_calls"], stats["open_calls"], stats["sleep_calls"],
                                  stats["read_calls"], stats["close_calls"], stats["eof_reads"]),
                                 (1, opens, sleeps, 2, 1, 1))
                self.assertEqual(stats["source_at"], len(raw))
                self.assertEqual(stats["first_write_after_close"], 1)
                self.assertEqual(stats["accepted_writes"], report["records"])
                self.assertTrue(wire.startswith(transport.MARKER + b" record=begin "))
                self.assertEqual(wire.count(transport.MARKER + b" record=end "), 1)

    def test_real_c_open_retry_exhaustion_and_other_errors_stop_without_reads(self):
        raw = snapshot(opaque_payload(900, 4))
        for mode, rc, opens, sleeps in (
                ("open_eagain_exhausted", -11, 8, 7),
                ("open_error", -2, 1, 0),
                ("open_eintr", -4, 1, 0),
                ("open_eagain_then_error", -2, 2, 1),
                ("sleep_eintr", -4, 1, 1),
                ("sleep_error", -5, 1, 1),
                ("sleep_positive", -22, 1, 1)):
            with self.subTest(mode=mode):
                wire, stats = self.run_c(raw, mode)
                self.assertEqual((stats["mount_calls"], stats["open_calls"], stats["sleep_calls"],
                                  stats["read_calls"], stats["close_calls"], stats["source_at"]),
                                 (1, opens, sleeps, 0, 0, 0))
                self.assertEqual((stats["write_calls"], stats["accepted_writes"]), (1, 1))
                self.assertEqual(wire, transport.MARKER + b" record=error stage=read_all rc=" +
                                 str(rc).encode("ascii") + b"\n")
                with self.assertRaises(transport.TransportError) as caught:
                    transport.decode_transport(wire)
                self.assertEqual(caught.exception.details["code"], "extractor-reported-error")
                self.assertEqual((caught.exception.details["stage"], caught.exception.details["rc"]),
                                 ("read_all", rc))

    def test_real_c_read_and_close_eagain_never_reopen_or_replay_partial_bytes(self):
        raw = snapshot(opaque_payload(900, 4))
        for mode, opens, sleeps, eof, consumed in (
                ("read_eagain_partial", 1, 0, 0, 97),
                ("retry_read_eagain_partial", 2, 1, 0, 97),
                ("close_eagain", 1, 0, 1, len(raw)),
                ("read_eagain_close_error", 1, 0, 0, 97)):
            with self.subTest(mode=mode):
                wire, stats = self.run_c(raw, mode)
                self.assertEqual((stats["open_calls"], stats["sleep_calls"], stats["read_calls"],
                                  stats["close_calls"], stats["eof_reads"], stats["source_at"]),
                                 (opens, sleeps, 2, 1, eof, consumed))
                self.assertEqual(stats["first_write_after_close"], 1)
                self.assertEqual((stats["write_calls"], stats["accepted_writes"]), (1, 1))
                self.assertEqual(wire,
                                 transport.MARKER + b" record=error stage=read_all rc=-11\n")
                with self.assertRaises(transport.TransportError) as caught:
                    transport.decode_transport(wire)
                self.assertEqual((caught.exception.details["stage"], caught.exception.details["rc"]),
                                 ("read_all", -11))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cc", default=HOST_CC)
    parser.add_argument("--aarch64-cc", default=AARCH64_CC)
    args, remaining = parser.parse_known_args()
    HOST_CC, AARCH64_CC = args.cc, args.aarch64_cc
    unittest.main(argv=[__file__, *remaining], verbosity=2)
