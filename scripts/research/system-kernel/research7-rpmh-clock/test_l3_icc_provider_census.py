#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Owned sysfs fixtures for the actual post-extraction census C.

Only the syscall boundary is simulated. Real directory, readlink, attribute,
sampling and record-writing C is compiled and run as a host test executable.
No guest, device, kernel module, sysfs mutation or runtime qualification occurs.
The existing transport suite owns the same-header AArch64 compile-only gate.
"""
import argparse
from collections import OrderedDict
import hashlib
import json
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile
import unittest

import test_l3_icc_memory_transport as existing_transport
from test_native_venus_consumer import strip_native_venus_source

HERE = Path(__file__).resolve().parent
INIT = HERE / "mm8013_ktz_consumer_init.c"
HOST_CC = "cc"
BASE_BYTES = 135067
BASE_SHA = "22cf4fcffa40940a3e99db94c289ded11fb736366c438deb29778119d11c524c"
CENSUS_START = "\n\n/*\n * Post-extraction, read-only census of the fixed full-DT provider set.\n"
CENSUS_CALL = "\tobserve_l3_provider_census();\n"
CENSUS_END = "#endif\n\n\n__attribute__((noreturn)) void _start(void)"
PREFIX = b"TB371FC_L3_ICC_CENSUS_V1 "
PLATFORM = "/sys/bus/platform/devices"
DEVICE_ROOT = "/sys/devices/platform/census"
OF_ROOT = "/sys/firmware/devicetree/base"
DRIVERS = "/sys/bus/platform/drivers"
# Fixed mainline DT identities; these are not derived from the implementation table.
OF_NODES = (
    "/interconnect-qup-virt", "/soc@0/interconnect@1500000",
    "/soc@0/interconnect@1620000", "/soc@0/interconnect@163d000",
    "/soc@0/interconnect@16e0000", "/soc@0/interconnect@1700000",
    "/soc@0/interconnect@1733000", "/soc@0/interconnect@1740000",
    "/soc@0/interconnect@90c0000", "/soc@0/interconnect@9100000",
    "/soc@0/interconnect@9990000", "/soc@0/interconnect@18590000",
    "/soc@0/video-codec@aa00000", "/soc@0/clock-controller@abf0000",
)
DRIVER_NAMES = ("qnoc-sm8250",) * 11 + ("osm-l3", "qcom-venus", "sm8250-videocc")
SCOPE_KEYS = (
    "atomic_snapshot", "managed_flag_observed", "state_callback_proven",
    "icc_global_synced_observed", "pending_set_complete", "snapshot_time_associated",
    "seq0_associated", "icc_cause_proven", "runtime_qualified", "physical_qualified",
)


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def source_parts(text):
    candidate = text
    text = strip_native_venus_source(text)
    if text.count(CENSUS_START) != 1 or text.count(CENSUS_CALL) != 1 or text.count(CENSUS_END) != 1:
        raise ValueError("census source boundary missing or duplicated")
    first, end = text.index(CENSUS_START), text.index(CENSUS_END)
    if end <= first:
        raise ValueError("census source boundary reordered")
    block = text[first:end]
    if "#endif" in block:
        raise ValueError("census must remain within the existing extraction selection")
    baseline = text[:first] + text[end:]
    baseline = baseline.replace(CENSUS_CALL, "", 1)
    baseline = existing_transport.source_without_open_retry(baseline)
    raw = baseline.encode("utf-8")
    if len(raw) != BASE_BYTES or digest(raw) != BASE_SHA:
        raise ValueError("census removals do not exactly restore ff50 C")
    # Historical inversion authenticates the whole candidate, but the host
    # harness must compile its current census, including discovery byte handling.
    candidate_first = candidate.index(CENSUS_START)
    candidate_end = candidate.index("#endif\n", candidate_first)
    actual_block = candidate[candidate_first:candidate_end]
    if not actual_block.startswith(CENSUS_START) or "#endif" in actual_block:
        raise ValueError("actual census candidate slice differs")
    return actual_block, baseline


def response(data=b"", *, open_error=0, io_error=0, close_error=0, fail_after=-1, eintrs=0):
    if isinstance(data, str):
        data = data.encode("ascii")
    return dict(data=data, open_error=open_error, io_error=io_error,
                close_error=close_error, fail_after=fail_after, eintrs=eintrs)


def directory_packets(names, *, packet_bytes=4096):
    """Linux getdents64 wire records, with complete entries in each returned packet."""
    packets, packet = [], bytearray()
    for index, name in enumerate(names):
        encoded = name if isinstance(name, bytes) else name.encode("ascii")
        reclen = (19 + len(encoded) + 1 + 7) & ~7
        if not encoded or reclen > packet_bytes:
            raise ValueError("invalid owned directory entry")
        row = struct.pack("<QqHB", index + 1, index + 1, reclen, 10) + encoded + b"\0"
        row += b"\0" * (reclen - len(row))
        if len(packet) + len(row) > packet_bytes:
            packets.append(bytes(packet))
            packet.clear()
        packet.extend(row)
    if packet:
        packets.append(bytes(packet))
    return b"".join(struct.pack("<I", len(packet)) + packet for packet in packets)


class Sysfs:
    def __init__(self):
        self.items = OrderedDict()

    def put(self, kind, path, *answers):
        self.items[path] = (kind, list(answers or (response(),)))

    def link(self, path, *targets):
        self.put(3, path, *(response(target) for target in targets))

    def file(self, path, data=b"0\n", **errors):
        self.put(2, path, response(data, **errors))

    def directory(self, path, names, **errors):
        self.put(1, path, response(directory_packets([".", "..", *names]), **errors))

    def encode(self):
        wire = bytearray(b"CEN1" + struct.pack("<I", len(self.items)))
        for path, (kind, answers) in self.items.items():
            name = path if isinstance(path, bytes) else path.encode("ascii")
            wire.extend(struct.pack("<III", kind, len(name), len(answers)))
            wire.extend(name)
            for answer in answers:
                body = answer["data"]
                wire.extend(struct.pack("<iiiiII", answer["open_error"], answer["io_error"],
                                        answer["close_error"], answer["fail_after"],
                                        answer["eintrs"], len(body)))
                wire.extend(body)
        return bytes(wire)


def device_path(index):
    return DEVICE_ROOT + "/node-" + str(index)


def owned_sysfs(link_count=0, *, omit=(), unbound=(12,), status=b"dormant\n",
                duplicate_link=False, long_links=False):
    fs = Sysfs()
    entries, node_entries, paths = [], {}, []
    for index, suffix in enumerate(OF_NODES):
        if index in omit:
            continue
        name, path = "node-" + str(index), device_path(index)
        entries.append(name)
        node_entries[index] = ["of_node", "waiting_for_supplier"]
        fs.link(PLATFORM + "/" + name, path)
        fs.link(path + "/of_node", OF_ROOT + suffix)
        if index not in unbound:
            fs.link(path + "/driver", DRIVERS + "/" + DRIVER_NAMES[index])
            node_entries[index].append("driver")
        if index < 12 and index not in unbound:
            fs.file(path + "/state_synced", b"0\n" if index == 0 else b"1\n")
            node_entries[index].append("state_synced")
        # Absent waiting_for_supplier on a bound device is expected and not zero.
        if index in unbound:
            fs.file(path + "/waiting_for_supplier", b"1\n")
    for index in range(link_count):
        leaf = "consumer:platform:consumer-" + format(index, "03d")
        canonical = "/sys/devices/virtual/devlink/platform:node-0--platform:consumer-" + format(index, "03d")
        if long_links:
            canonical += "x" * (480 - len(canonical))
        paths.append(canonical)
        node_entries[0].append(leaf)
        fs.link(device_path(0) + "/" + leaf, canonical)
        fs.link(canonical + "/supplier", device_path(0))
        consumer = device_path(12) if duplicate_link and index == 0 else "/sys/devices/platform/consumer-" + str(index)
        if long_links:
            consumer += "x" * (500 - len(consumer))
        fs.link(canonical + "/consumer", consumer)
        fs.file(canonical + "/status", status)
        fs.file(canonical + "/sync_state_only", b"1\n")
        fs.file(canonical + "/runtime_pm", b"0\n")
        fs.file(canonical + "/auto_remove_on", b"never\n")
        if duplicate_link and index == 0:
            node_entries[12].append("supplier:platform:node-0")
            fs.link(device_path(12) + "/supplier:platform:node-0", canonical)
    fs.directory(PLATFORM, entries)
    for index, names in node_entries.items():
        fs.directory(device_path(index), names)
    return fs, paths


HARNESS_PREFIX = r"""#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include <string.h>
#include <limits.h>

typedef unsigned char u8;
typedef unsigned short u16;
typedef unsigned int u32;
typedef unsigned long usize;
#define AT_FDCWD (-100)
#define O_RDONLY 0
#define CONSUMER_ADC5_MULTI_EVENTS 1
static long console_fd = 23;
static char adc5_line[1024];
static usize adc5_line_used;
#define ITEM_LIMIT 2048
#define FD_LIMIT 4096
#define POOL_LIMIT (2U * 1024U * 1024U)
struct answer {
	int32_t open_error, io_error, close_error, fail_after;
	uint32_t eintrs, bytes, offset;
};
struct item {
	uint32_t kind, count, hits;
	char path[512];
	struct answer answer[3];
};
struct handle {
	struct item *item;
	struct answer *answer;
	uint32_t at, calls;
	int live;
};
static struct item items[ITEM_LIMIT];
static struct handle handles[FD_LIMIT];
static u8 pool[POOL_LIMIT], wire[128U * 1024U];
static uint32_t item_count, pool_used, next_fd = 50, live_fds, opened, closed;
static uint32_t getdents_calls, attribute_reads, readlink_calls, writes, accepted, max_write;
static usize wire_used;
static int output_started, partial_returned;
static const char *mode;

static __attribute__((noreturn)) void die(const char *message)
{
	fputs(message, stderr); fputc('\n', stderr); exit(91);
}
#define CHECK(value) do { if (!(value)) die(#value); } while (0)
static uint32_t read_u32(FILE *f)
{
	u8 bytes[4];
	CHECK(fread(bytes, 1, 4, f) == 4);
	return (uint32_t)bytes[0] | (uint32_t)bytes[1] << 8 |
	       (uint32_t)bytes[2] << 16 | (uint32_t)bytes[3] << 24;
}
static void load_plan(const char *path)
{
	FILE *f = fopen(path, "rb");
	u8 magic[4];
	CHECK(f != NULL && fread(magic, 1, 4, f) == 4 && !memcmp(magic, "CEN1", 4));
	item_count = read_u32(f); CHECK(item_count <= ITEM_LIMIT);
	for (uint32_t i = 0; i < item_count; i++) {
		struct item *item = &items[i];
		item->kind = read_u32(f);
		uint32_t n = read_u32(f);
		item->count = read_u32(f);
		CHECK(item->kind >= 1 && item->kind <= 3 && n > 0 && n < sizeof(item->path));
		CHECK(item->count > 0 && item->count <= 3);
		CHECK(fread(item->path, 1, n, f) == n); item->path[n] = 0;
		CHECK(strlen(item->path) == n);
		for (uint32_t j = 0; j < i; j++) CHECK(strcmp(item->path, items[j].path) != 0);
		for (uint32_t j = 0; j < item->count; j++) {
			struct answer *a = &item->answer[j];
			a->open_error = (int32_t)read_u32(f);
			a->io_error = (int32_t)read_u32(f);
			a->close_error = (int32_t)read_u32(f);
			a->fail_after = (int32_t)read_u32(f);
			a->eintrs = read_u32(f); a->bytes = read_u32(f);
			CHECK(a->open_error <= 0 && a->io_error <= 0 && a->close_error <= 0);
			CHECK(a->bytes <= POOL_LIMIT - pool_used);
			a->offset = pool_used;
			CHECK(fread(pool + pool_used, 1, a->bytes, f) == a->bytes);
			pool_used += a->bytes;
		}
	}
	CHECK(fgetc(f) == EOF && !ferror(f) && fclose(f) == 0);
}
static struct item *find_item(const char *path)
{
	for (uint32_t i = 0; i < item_count; i++)
		if (!strcmp(items[i].path, path)) return &items[i];
	return NULL;
}
static struct answer *next_answer(struct item *item)
{
	uint32_t which = item->hits++;
	if (which >= item->count) which = item->count - 1;
	return &item->answer[which];
}
static struct handle *get_handle(long fd)
{
	CHECK(fd >= 50 && fd < (long)next_fd && handles[fd].live);
	return &handles[fd];
}
static long test_syscall5(long number, long a, long b, long c, long d, long e)
{
	if (number == 56) {
		CHECK(!output_started && a == AT_FDCWD && d == 0 && e == 0);
		struct item *item = find_item((const char *)b);
		CHECK(c == 0 || c == (040000 | 02000000));
		if (!item) return -2;
		CHECK((item->kind == 1 && c == (040000 | 02000000)) ||
		      (item->kind == 2 && c == 0));
		struct answer *answer = next_answer(item);
		if (answer->open_error) return answer->open_error;
		CHECK(next_fd < FD_LIMIT);
		struct handle *h = &handles[next_fd];
		h->item = item; h->answer = answer; h->live = 1;
		live_fds++; opened++;
		return (long)next_fd++;
	}
	if (number == 61 || number == 63) {
		CHECK(!output_started && d == 0 && e == 0 && c > 0);
		struct handle *h = get_handle(a);
		struct answer *answer = h->answer;
		CHECK((number == 61 && h->item->kind == 1) || (number == 63 && h->item->kind == 2));
		if (number == 61) getdents_calls++; else attribute_reads++;
		uint32_t call = h->calls++;
		if (call < answer->eintrs) return -4;
		if (answer->io_error && answer->fail_after >= 0 &&
		    call - answer->eintrs >= (uint32_t)answer->fail_after) return answer->io_error;
		if (h->at == answer->bytes) return 0;
		CHECK(h->at < answer->bytes);
		const u8 *bytes = pool + answer->offset + h->at;
		uint32_t n;
		if (number == 61) {
			CHECK(answer->bytes - h->at >= 4);
			n = (uint32_t)bytes[0] | (uint32_t)bytes[1] << 8 |
			    (uint32_t)bytes[2] << 16 | (uint32_t)bytes[3] << 24;
			CHECK(n > 0 && n <= (uint32_t)c && n <= answer->bytes - h->at - 4);
			h->at += 4; bytes += 4;
		} else {
			n = answer->bytes - h->at;
			if (n > (uint32_t)c) n = (uint32_t)c;
			/* Real read_all must handle fragmentation before the final EOF. */
			if (n > 7) n = 7;
		}
		memcpy((void *)b, bytes, n); h->at += n;
		return (long)n;
	}
	if (number == 57) {
		CHECK(!output_started && b == 0 && c == 0 && d == 0 && e == 0);
		struct handle *h = get_handle(a);
		h->live = 0; live_fds--; closed++;
		return h->answer->close_error;
	}
	if (number == 78) {
		CHECK(!output_started && a == AT_FDCWD && d == 512 && e == 0);
		readlink_calls++;
		struct item *item = find_item((const char *)b);
		if (!item) return -2;
		CHECK(item->kind == 3);
		struct answer *answer = next_answer(item);
		if (answer->io_error) return answer->io_error;
		uint32_t n = answer->bytes;
		if (n > (uint32_t)d) n = (uint32_t)d;
		memcpy((void *)c, pool + answer->offset, n);
		return (long)n;
	}
	if (number == 64) {
		CHECK(a == console_fd && c > 0 && c <= 960 && d == 0 && e == 0);
		CHECK(live_fds == 0 && !partial_returned);
		output_started = 1; writes++;
		if ((uint32_t)c > max_write) max_write = (uint32_t)c;
		if (!strcmp(mode, "write_eintr_budget") ||
		    (!strcmp(mode, "write_eintr") && writes <= 3)) return -4;
		uint32_t n = (uint32_t)c;
		if (!strcmp(mode, "short_write") && writes == 2) {
			n /= 2; partial_returned = 1;
		}
		CHECK(n <= sizeof(wire) - wire_used);
		memcpy(wire + wire_used, (const void *)b, n); wire_used += n;
		if (!partial_returned) accepted++;
		return (long)n;
	}
	die("unexpected census syscall or write interface");
}
#define S1(n, a) test_syscall5(n, (long)(a), 0, 0, 0, 0)
#define S3(n, a, b, c) test_syscall5(n, (long)(a), (long)(b), (long)(c), 0, 0)
#define S4(n, a, b, c, d) test_syscall5(n, (long)(a), (long)(b), (long)(c), (long)(d), 0)
static __attribute__((noreturn)) void adc5_output_failure(void)
{
	die("original ADC builder was invoked as an unexpected failure");
}
"""
HARNESS_SUFFIX = r"""
int main(int argc, char **argv)
{
	CHECK(argc == 4);
	mode = argv[1];
	load_plan(argv[2]);
	observe_l3_provider_census();
	CHECK(live_fds == 0 && opened == closed);
	FILE *f = fopen(argv[3], "wb");
	CHECK(f != NULL && fwrite(wire, 1, wire_used, f) == wire_used && fclose(f) == 0);
	printf("{\"opened\":%u,\"closed\":%u,\"live_fds\":%u,\"getdents\":%u,"
	       "\"attribute_reads\":%u,\"readlinks\":%u,\"writes\":%u,"
	       "\"accepted\":%u,\"max_write\":%u,\"bytes\":%lu,\"partial\":%d}\n",
	       opened, closed, live_fds, getdents_calls, attribute_reads, readlink_calls,
	       writes, accepted, max_write, wire_used, partial_returned);
	return 0;
}
"""


def records(raw):
    if not raw or not raw.endswith(b"\n"):
        raise ValueError("owned census wire is incomplete")
    rows = []
    text_keys = {"record", "kind", "path", "expected_of", "expected_driver"}
    for line in raw.splitlines(keepends=True):
        if not line.startswith(PREFIX) or len(line) > 960:
            raise ValueError("unexpected census record prefix or size")
        if any(byte < 32 or byte >= 127 for byte in line[:-1]):
            raise ValueError("unexpected census control byte")
        row = {}
        for token in line[len(PREFIX):-1].decode("ascii").split(" "):
            key, separator, value = token.partition("=")
            if not separator or not key or not value or key in row or "=" in value:
                raise ValueError("invalid owned census field")
            if key not in text_keys:
                number = int(value)
                if str(number) != value:
                    raise ValueError("noncanonical census integer")
                value = number
            row[key] = value
        rows.append(row)
    return rows


def one(rows, record, index=None, kind=None):
    found = [row for row in rows if row["record"] == record and
             (index is None or row.get("index") == index) and
             (kind is None or row.get("kind") == kind)]
    if len(found) != 1:
        raise ValueError("expected exactly one owned record")
    return found[0]


class ProviderCensusTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory(prefix="tb371fc-provider-census-")
        cls.addClassCleanup(cls.temp.cleanup)
        cls.root = Path(cls.temp.name)
        cls.source_raw = INIT.read_bytes()
        cls.source = cls.source_raw.decode("utf-8")
        cls.block, cls.baseline = source_parts(cls.source)
        compiler = shutil.which(HOST_CC)
        if compiler is None:
            raise AssertionError("host C compiler is required; never skip")
        # Reuse exact existing getdents64 structs/flags and helper bodies.
        begin = cls.source.index("#define ADC5_PATH_CAP 512\n")
        end = cls.source.index("struct adc5_identity {", begin)
        directory_types = cls.source[begin:end]
        helpers = ("protocol_record_write", "length", "equal", "open_path", "adc5_append",
                   "adc5_unsigned", "adc5_field", "adc5_integer", "adc5_signed", "adc5_copy",
                   "adc5_path", "adc5_prefix", "adc5_normalize", "adc5_read_all",
                   "adc5_read_link", "adc5_target", "adc5_dir_open", "adc5_dir_next")
        actual = "".join(existing_transport.real_function(cls.source, name) for name in helpers)
        program = HARNESS_PREFIX + directory_types + actual + cls.block + HARNESS_SUFFIX
        cls.cfile, cls.binary = cls.root / "actual-census.c", cls.root / "actual-census"
        cls.cfile.write_text(program)
        cls.program = program
        built = subprocess.run([compiler, "-std=c11", "-O2", "-Wall", "-Wextra", "-Werror",
                                str(cls.cfile), "-o", str(cls.binary)],
                               capture_output=True, text=True, timeout=60)
        if built.returncode:
            raise AssertionError("actual census C harness failed to compile:\n" + built.stderr[-4096:])
        cls.sequence = 0

    def run_c(self, fs, mode="success", complete=True):
        type(self).sequence += 1
        directory = self.root / ("case-" + str(type(self).sequence))
        directory.mkdir()
        plan, output = directory / "sysfs-plan.bin", directory / "records.bin"
        encoded = fs.encode()
        plan.write_bytes(encoded)
        result = subprocess.run([str(self.binary), mode, str(plan), str(output)],
                                capture_output=True, text=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stderr[-4096:])
        self.assertEqual(result.stderr, "")
        stats, wire = json.loads(result.stdout), output.read_bytes()
        self.assertEqual(stats["bytes"], len(wire))
        self.assertEqual(stats["live_fds"], 0)
        self.assertEqual(stats["opened"], stats["closed"])
        self.assertLessEqual(stats["max_write"], 960)
        self.assertLessEqual(len(wire), 128 * 1024)
        self.assertEqual(plan.read_bytes(), encoded)
        self.assertEqual(self.cfile.read_text(), self.program)
        self.assertEqual(INIT.read_bytes(), self.source_raw)
        if not complete:
            return wire, stats, []
        rows = records(wire)
        self.assertEqual(rows[0]["record"], "begin")
        self.assertEqual(rows[-1]["record"], "end")
        self.assertEqual(rows[-1]["records"], len(rows))
        self.assertEqual(stats["accepted"], len(rows))
        self.assertLessEqual(len(rows), 165)
        for name in SCOPE_KEYS:
            self.assertEqual(rows[-1][name], 0, name)
        self.assertEqual(len([row for row in rows if row["record"] == "node"]), 14)
        return wire, stats, rows

    def test_source_removal_restores_fixed_ff50_and_rejects_ambiguous_boundaries(self):
        self.assertEqual((len(self.baseline.encode("utf-8")), digest(self.baseline.encode("utf-8"))),
                         (BASE_BYTES, BASE_SHA))
        self.assertNotIn("observe_l3_provider_census", self.baseline)
        self.assertIn("extract_l3_memory_snapshot", self.baseline)
        for mutated in (
                self.source.replace(CENSUS_START, "\n", 1),
                self.source.replace(CENSUS_CALL, "", 1),
                self.source.replace(CENSUS_CALL, CENSUS_CALL * 2, 1),
                self.source + CENSUS_START,
                self.source.replace("#define O_RDONLY 0", "#define O_RDONLY 1", 1)):
            with self.subTest(source_sha=digest(mutated.encode("utf-8"))):
                with self.assertRaises(ValueError):
                    source_parts(mutated)
        # The legacy harness omits only the census host block, never its actual
        # candidate source passed to the existing AArch64 compile-only method.
        _, old_block, old_baseline = existing_transport.source_parts(self.source)
        self.assertNotIn("observe_l3_provider_census", old_block)
        self.assertEqual(digest(old_baseline.encode("utf-8")), existing_transport.BASELINE_SHA256)

    def test_unbound_missing_zero_and_ambiguous_devices_are_distinct(self):
        fs, _ = owned_sysfs(omit=(13,))
        _, _, rows = self.run_c(fs)
        self.assertEqual(one(rows, "begin")["platform_eof"], 1)
        self.assertEqual(one(rows, "node", 12)["matches"], 1)
        unbound = one(rows, "node_attributes", 12)
        self.assertEqual((unbound["state_before_rc"], unbound["state_before"]), (-2, -1))
        self.assertEqual((unbound["waiting_before_rc"], unbound["waiting_before"]), (2, 1))
        self.assertEqual(one(rows, "node_path", 12, "driver_before")["rc"], -2)
        self.assertEqual(one(rows, "node", 12)["driver_link_equal"], 0)
        zero = one(rows, "node_attributes", 0)
        self.assertEqual((zero["state_before_rc"], zero["state_before"]), (2, 0))
        self.assertEqual((zero["waiting_before_rc"], zero["waiting_before"]), (-2, -1))
        self.assertEqual(one(rows, "node", 13)["matches"], 0)
        self.assertEqual(one(rows, "node_attributes", 13)["state_before_rc"], -125)
        self.assertEqual(one(rows, "node_path", 13, "first_match")["path"], "unavailable")
        # Two distinct platform entries with the same OF node are not silently
        # qualified as the first match, even with a valid driver's symlink.
        fs, _ = owned_sysfs()
        alias = DEVICE_ROOT + "/alias-zero"
        fs.link(PLATFORM + "/alias-zero", alias)
        fs.link(alias + "/of_node", OF_ROOT + OF_NODES[0])
        fs.link(alias + "/driver", DRIVERS + "/qnoc-sm8250")
        fs.directory(PLATFORM, ["node-" + str(i) for i in range(14)] + ["alias-zero"])
        _, _, rows = self.run_c(fs)
        self.assertEqual(one(rows, "node", 0)["matches"], 2)
        self.assertEqual(one(rows, "node_attributes", 0)["state_before_rc"], -125)
        self.assertEqual(one(rows, "node", 0)["link_open_rc"], -125)
        self.assertEqual(one(rows, "node", 13)["driver_before_matches"], 1)
        self.assertEqual(one(rows, "node_attributes", 13)["state_before_rc"], -2)

    def test_identity_changes_are_observed_without_claiming_atomic_binding(self):
        fs, paths = owned_sysfs(1)
        # OF is read at discovery, before and after; driver only before/after.
        fs.link(device_path(0) + "/of_node", OF_ROOT + OF_NODES[0],
                OF_ROOT + OF_NODES[0], OF_ROOT + "/soc@0/not-the-same-node")
        fs.link(device_path(0) + "/driver", DRIVERS + "/qnoc-sm8250", DRIVERS + "/other-driver")
        fs.put(2, device_path(0) + "/state_synced", response(b"0\n"), response(b"1\n"))
        fs.link(paths[0] + "/supplier", "/sys/devices/platform/wrong-supplier")
        _, _, rows = self.run_c(fs)
        node = one(rows, "node", 0)
        self.assertEqual((node["of_before_matches"], node["of_after_matches"], node["of_link_equal"]), (1, 0, 0))
        self.assertEqual((node["driver_before_matches"], node["driver_after_matches"],
                          node["driver_link_equal"]), (1, 0, 0))
        attrs = one(rows, "node_attributes", 0)
        self.assertEqual((attrs["state_before"], attrs["state_after"]), (0, 1))
        self.assertEqual(one(rows, "links")["relation_errors"], 1)
        self.assertEqual(one(rows, "link_sample", 0)["relation_errors"], 1)
        self.assertEqual(one(rows, "node_path", 0, "of_after")["path"],
                         OF_ROOT + "/soc@0/not-the-same-node")
        self.assertEqual(one(rows, "link_path", 0, "supplier")["path"],
                         "/sys/devices/platform/wrong-supplier")

    def test_unique_limit_and_first_eight_last_eight_do_not_hide_omissions(self):
        for count, capped in ((128, 0), (129, 1)):
            with self.subTest(unique_input=count):
                fs, _ = owned_sysfs(count, duplicate_link=not capped)
                _, _, rows = self.run_c(fs)
                summary = one(rows, "links")
                self.assertEqual((summary["unique"], summary["limit_hit"], summary["nonactive"],
                                  summary["samples"], summary["omitted"]), (128, capped, 128, 16, 112))
                self.assertEqual([row["index"] for row in rows if row["record"] == "link_sample"],
                                 list(range(8)) + list(range(120, 128)))
                self.assertEqual(one(rows, "node", 0)["link_eof"], 0 if capped else 1)
                if not capped:
                    self.assertEqual(one(rows, "link_sample", 0)["origin_supplier_mask"], 1)
                    self.assertEqual(one(rows, "link_sample", 0)["origin_consumer_mask"], 1 << 12)
                    self.assertEqual(one(rows, "node", 12)["link_references"], 1)
                else:
                    self.assertEqual(one(rows, "node", 12)["link_open_rc"], -125)
                self.assertEqual(len(rows), 165)
        fs, paths = owned_sysfs(25)
        for index in range(0, 25, 2):
            fs.file(paths[index] + "/status", b"active\n")
        fs.file(paths[1] + "/status", b"not tracked\n")
        _, _, rows = self.run_c(fs)
        summary = one(rows, "links")
        self.assertEqual((summary["status_active"], summary["status_not_tracked"],
                          summary["nonactive"], summary["omitted"]), (13, 1, 12, 0))
        self.assertEqual([row["index"] for row in rows if row["record"] == "link_sample"],
                         list(range(1, 25, 2)))
        self.assertEqual(one(rows, "link_sample", 1)["status"], 0)

    def test_partial_getdents_eof_error_and_close_preserve_incomplete_observations(self):
        for mode in ("error-after-prefix", "eintr", "eintr-budget", "bad-dirent", "open-error", "close-error"):
            with self.subTest(mode=mode):
                fs, _ = owned_sysfs()
                names = ["node-" + str(i) for i in range(14)]
                if mode == "error-after-prefix":
                    packet = directory_packets([".", "..", "node-0"])
                    fs.put(1, PLATFORM, response(packet, io_error=-5, fail_after=1))
                elif mode == "eintr":
                    fs.directory(PLATFORM, names, eintrs=3)
                elif mode == "eintr-budget":
                    fs.directory(PLATFORM, names, eintrs=64)
                elif mode == "bad-dirent":
                    malformed = struct.pack("<QqHB", 1, 1, 19, 10) + b"x\0"
                    fs.put(1, PLATFORM, response(struct.pack("<I", len(malformed)) + malformed))
                elif mode == "open-error":
                    fs.directory(PLATFORM, names, open_error=-13)
                else:
                    fs.directory(PLATFORM, names, close_error=-5)
                _, stats, rows = self.run_c(fs)
                begin = one(rows, "begin")
                if mode == "error-after-prefix":
                    self.assertEqual((begin["platform_read_rc"], begin["platform_eof"]), (-5, 0))
                    self.assertEqual(one(rows, "node", 0)["matches"], 1)
                    self.assertEqual(one(rows, "node", 1)["matches"], 0)
                elif mode == "eintr":
                    self.assertEqual((begin["platform_read_rc"], begin["platform_close_rc"]), (0, 0))
                    self.assertEqual(one(rows, "node", 13)["matches"], 1)
                elif mode == "eintr-budget":
                    self.assertEqual((begin["platform_read_rc"], begin["platform_eof"]), (-7, 0))
                    self.assertEqual(stats["getdents"], 64)
                elif mode == "bad-dirent":
                    self.assertEqual((begin["platform_read_rc"], begin["platform_eof"]), (-22, 0))
                elif mode == "open-error":
                    self.assertEqual((begin["platform_open_rc"], begin["platform_read_rc"],
                                      begin["platform_close_rc"]), (-13, -125, -125))
                    self.assertEqual(stats["opened"], 0)
                else:
                    self.assertEqual((begin["platform_read_rc"], begin["platform_close_rc"]), (0, -5))
                    self.assertEqual(begin["platform_eof"], 1)
        # A partial selected link directory keeps its real prefix and close result.
        fs, paths = owned_sysfs(3)
        fs.put(1, device_path(0), response(directory_packets(["consumer:platform:consumer-000"]),
                                         io_error=-5, fail_after=1, close_error=-9))
        _, _, rows = self.run_c(fs)
        self.assertEqual(one(rows, "links")["unique"], 1)
        self.assertEqual(one(rows, "node", 0)["link_read_rc"], -5)
        self.assertEqual(one(rows, "node", 0)["link_close_rc"], -9)
        self.assertEqual(one(rows, "link_path", 0, "devlink")["path"], paths[0])

    def test_attribute_error_capacity_and_exact_tokens_never_become_zero(self):
        variants = (
            (response(b"0\n", close_error=-5), -5),
            (response(b"0\n", io_error=-5, fail_after=0), -5),
            (response(b"00\n"), 3), (response(b"0"), 1),
            (response(b"0\n\n"), 3), (response(b"\x00\n"), 2),
            (response(b"x" * 32), -7), (response(b""), 0),
        )
        for answer, expected_rc in variants:
            with self.subTest(answer=repr(answer)):
                fs, _ = owned_sysfs(1)
                fs.put(2, device_path(0) + "/state_synced", answer)
                _, _, rows = self.run_c(fs)
                a = one(rows, "node_attributes", 0)
                self.assertEqual((a["state_before_rc"], a["state_before"]), (expected_rc, -1))
                self.assertEqual((a["state_after_rc"], a["state_after"]), (expected_rc, -1))
        fs, paths = owned_sysfs(1)
        fs.file(paths[0] + "/status", b"active\nextra")
        fs.file(paths[0] + "/sync_state_only", b"2\n")
        fs.file(paths[0] + "/runtime_pm", b"1\n")
        fs.file(paths[0] + "/auto_remove_on", b"consumer unbind\n")
        _, _, rows = self.run_c(fs)
        link = one(rows, "link_sample", 0)
        self.assertEqual((link["status"], link["sync_only"], link["runtime_pm"], link["auto_remove"]),
                         (-1, -1, 1, 1))
        self.assertEqual(one(rows, "links")["attribute_errors"], 2)

    def test_long_identities_output_limits_and_partial_writes_stop_without_end(self):
        fs, _ = owned_sysfs(128, long_links=True)
        wire, stats, rows = self.run_c(fs)
        self.assertEqual(len(rows), 165)
        self.assertGreater(stats["max_write"], 550)
        self.assertLessEqual(stats["max_write"], 960)
        self.assertLessEqual(len(wire), 128 * 1024)
        self.assertEqual(one(rows, "links")["endpoint_errors"], 0)
        self.assertEqual(one(rows, "links")["status_dormant"], 128)
        self.assertEqual(len([row for row in rows if row["record"] == "link_path"]), 48)
        plain, _ = owned_sysfs(1)
        for mode in ("write_eintr", "write_eintr_budget", "short_write"):
            with self.subTest(mode=mode):
                complete = mode == "write_eintr"
                raw, stats, _ = self.run_c(plain, mode=mode, complete=complete)
                if complete:
                    self.assertEqual(stats["writes"], stats["accepted"] + 3)
                elif mode == "write_eintr_budget":
                    self.assertEqual((stats["writes"], stats["accepted"], len(raw)), (128, 0, 0))
                else:
                    self.assertEqual((stats["writes"], stats["accepted"], stats["partial"]), (2, 1, 1))
                    self.assertFalse(raw.endswith(b"\n"))
                if not complete:
                    self.assertNotIn(PREFIX + b"record=end", raw)

    def test_out_of_scope_or_disappeared_links_remain_errors_not_invented_endpoints(self):
        fs, paths = owned_sysfs(3)
        fs.link(device_path(0) + "/consumer:platform:consumer-000", "/tmp/not-a-devlink")
        fs.items.pop(device_path(0) + "/consumer:platform:consumer-001")
        fs.link(paths[2] + "/consumer", "/sys/devices/" + "x" * 512)
        _, _, rows = self.run_c(fs)
        node, summary = one(rows, "node", 0), one(rows, "links")
        self.assertEqual((node["link_references"], node["link_errors"], node["link_eof"]), (3, 2, 1))
        self.assertEqual((summary["unique"], summary["endpoint_errors"]), (1, 1))
        endpoint = one(rows, "link_path", 0, "consumer")
        self.assertEqual((endpoint["rc"], endpoint["path"]), (-7, "unavailable"))
        self.assertEqual(summary["limit_hit"], 0)


    def test_discovery_classifies_bounded_path_bytes_before_output_filtering(self):
        import l3_icc_provider_census as decoder
        fs, _ = owned_sysfs()
        names = [b"owned unused space", b"owned=unused", b"owned-\xff"]
        for index, name in enumerate(names):
            path = DEVICE_ROOT.encode("ascii") + b"/" + name
            fs.link(PLATFORM.encode("ascii") + b"/" + name,
                    b"../../../devices/platform/census/" + name)
            if index:
                fs.link(path + b"/of_node",
                        b"../../../firmware/devicetree/base/authored-" + name)
            # The first name deliberately has no of_node: real -ENOENT is a non-target.
        fs.directory(PLATFORM, ["node-" + str(i) for i in range(14)] + names)
        wire, _, rows = self.run_c(fs)
        begin = one(rows, "begin")
        self.assertEqual((begin["platform_errors"], begin["platform_eof"],
                          begin["platform_entries"]), (0, 1, 17))
        self.assertEqual([one(rows, "node", i)["matches"] for i in range(14)], [1] * 14)
        for name in names:
            self.assertNotIn(name, wire)
        decoded = decoder.decode_census(wire)
        self.assertTrue(decoded["protocol_complete"])
        self.assertFalse(decoded["qualified"])

        # An opaque directory name can resolve to a printable second matching
        # device. It must be counted rather than hidden as an unprintable entry.
        fs, _ = owned_sysfs()
        alias = b"owned alias=\xff"
        path = DEVICE_ROOT + "/alias-zero"
        fs.link(PLATFORM.encode("ascii") + b"/" + alias, path)
        fs.link(path + "/of_node", OF_ROOT + OF_NODES[0])
        fs.directory(PLATFORM, ["node-" + str(i) for i in range(14)] + [alias])
        wire, _, rows = self.run_c(fs)
        self.assertEqual((one(rows, "begin")["platform_errors"],
                          one(rows, "node", 0)["matches"]), (0, 2))
        self.assertEqual(one(rows, "node_path", 0, "of_before")["rc"], -125)
        self.assertEqual(one(rows, "node", 0)["link_open_rc"], -125)
        self.assertFalse(decoder.decode_census(wire)["qualified"])

        # Link collection intentionally retains its existing token policy.
        fs, _ = owned_sysfs()
        fs.directory(device_path(0), ["of_node", "consumer:platform:owned space"])
        _, _, rows = self.run_c(fs)
        self.assertEqual(one(rows, "begin")["platform_errors"], 0)
        self.assertEqual((one(rows, "node", 0)["link_errors"],
                          one(rows, "node", 0)["link_references"]), (1, 0))

    def test_discovery_unrepresentable_match_stops_incomplete_without_bad_tokens(self):
        import l3_icc_provider_census as decoder
        for leading_match in (False, True):
            with self.subTest(leading_match=leading_match):
                fs, _ = owned_sysfs()
                name = b"owned matched space"
                path = DEVICE_ROOT.encode("ascii") + b"/" + name
                fs.link(PLATFORM.encode("ascii") + b"/" + name, path)
                fs.link(path + b"/of_node", OF_ROOT + OF_NODES[0])
                names = (["node-0"] if leading_match else []) + [name, "node-13"]
                fs.directory(PLATFORM, names)
                wire, stats, rows = self.run_c(fs)
                begin = one(rows, "begin")
                self.assertEqual((begin["platform_errors"], begin["platform_read_rc"],
                                  begin["platform_eof"], begin["platform_close_rc"]), (1, -22, 0, 0))
                self.assertEqual(one(rows, "node", 0)["matches"], int(leading_match))
                self.assertEqual(one(rows, "node", 13)["matches"], 0)
                first = one(rows, "node_path", 0, "first_match")
                self.assertEqual(first["rc"], 1 if leading_match else -125)
                self.assertNotIn(name, wire)
                self.assertEqual(stats["opened"], stats["closed"])
                decoded = decoder.decode_census(wire)
                self.assertFalse(decoded["platform_directory"]["eof"])
                self.assertFalse(decoded["qualified"])
                self.assertTrue(all(value is False for value in decoded["scope"].values()))

    def test_discovery_raw_link_errors_root_bounds_and_dirent_termination_are_finite(self):
        import l3_icc_provider_census as decoder
        path = DEVICE_ROOT + "/owned"
        cases = (
            ("missing-of", None, None, 0),
            ("of-error", None, response(io_error=-5), 1),
            ("platform-error", response(io_error=-13), None, 1),
            ("embedded-nul", response(path.encode("ascii") + b"\0ignored"), None, 1),
            ("root-escape", response(b"../../../../../outside"), None, 1),
            ("full-readlink", response(b"x" * 512), None, 1),
            ("normalized-capacity", response(b"x" * 500), None, 1),
            ("readlink-eintr-budget", response(io_error=-4), None, 1),
        )
        for label, target, of_target, errors in cases:
            with self.subTest(case=label):
                fs = Sysfs()
                fs.directory(PLATFORM, ["owned"])
                fs.put(3, PLATFORM + "/owned", response(path) if target is None else target)
                if of_target is not None:
                    fs.put(3, path + "/of_node", of_target)
                wire, stats, rows = self.run_c(fs)
                begin = one(rows, "begin")
                self.assertEqual((begin["platform_errors"], begin["platform_read_rc"],
                                  begin["platform_eof"], begin["platform_close_rc"]), (errors, 0, 1, 0))
                self.assertEqual(sum(one(rows, "node", i)["matches"] for i in range(14)), 0)
                if label == "readlink-eintr-budget":
                    self.assertEqual(stats["readlinks"], 64)
                self.assertFalse(decoder.decode_census(wire)["qualified"])

        # readlink bytes are not NUL-terminated by the syscall; the bounded helper
        # adds its own terminator. A getdents name, in contrast, requires one.
        fs = Sysfs()
        unterminated = struct.pack("<QqHB", 1, 1, 40, 10) + b"x" * 21
        fs.put(1, PLATFORM, response(struct.pack("<I", len(unterminated)) + unterminated,
                                    close_error=-9))
        wire, stats, rows = self.run_c(fs)
        begin = one(rows, "begin")
        self.assertEqual((begin["platform_entries"], begin["platform_errors"],
                          begin["platform_read_rc"], begin["platform_eof"],
                          begin["platform_close_rc"]), (0, 0, -7, 0, -9))
        self.assertEqual((stats["getdents"], stats["readlinks"]), (1, 0))
        self.assertFalse(decoder.decode_census(wire)["qualified"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cc", default=HOST_CC)
    args, remaining = parser.parse_known_args()
    HOST_CC = args.cc
    unittest.main(argv=[__file__, *remaining], verbosity=2)
