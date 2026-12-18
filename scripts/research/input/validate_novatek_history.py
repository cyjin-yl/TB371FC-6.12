#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Execute the actual WDT-history C function with injected operation failures.

Reconstructs the public Novatek sources from the repository patches, verifies
the unchanged R5 core identity, and applies only the new history patch to a
second private copy. The harness extracts both the function and its WDT caller
block verbatim. A separate copy tests direct touch reporting after patch 0026.
Patch 0027 is tested against 0026 on the IRQ and ESD paths. Patch 0028
adds pen-only activity and invalid sample controls against 0027.
No firmware bytes, device access, or installed modules are required.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess


DRIVER = Path("drivers/input/touchscreen/nt36523")
BASE_SHA = "c1bc7a07d67ec332a6154ca9403df7ee971e31efa0798c2cc8a611ed9c5035a0"
BASE_PATCHES = (
    "0013-input-nt36523-preserve-gpio-irq-errors.patch",
    "0018-input-nt36523-use-declared-physical-dimensions.patch",
    "0019-input-nt36523-fail-closed-and-release-resources.patch",
    "0020-input-nt36523-validate-firmware-ranges.patch",
)
NEW_PATCH = "0021-input-nt36523-handle-wdt-history-failures.patch"
CASES = (
    "success", "no-history", "page-error", "read-error", "alloc-error",
    "restore-error", "page-and-restore-error", "read-and-restore-error",
    "alloc-and-restore-error", "no-history-and-restore-error",
    "all-ff", "all-zero",
)

PREAMBLE = r'''
/* Extracted Novatek/Xiaomi C retains its GPL-2.0-or-later license. */
#include <stdint.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdarg.h>
#include <errno.h>
#define FW_HISTORY_SIZE 128
#define DUMMY_BYTES 1
#define GFP_KERNEL 0
struct memory_map { uint32_t FW_HISTORY_ADDR, EVENT_BUF_ADDR; } memory_map;
struct controller { struct memory_map *mmap; void *client; const char *fw_name; } controller;
static struct controller *ts = &controller;
static int page_error, read_error, restore_error, alloc_error, payload_kind;
static unsigned pages, restores, reads, allocs, frees, dumps, reloads;
static char history_text[513], order[32];
static size_t order_len;
static void require(int condition, const char *message) {
    if (!condition) { fprintf(stderr, "%s\n", message); exit(1); }
}
static void op(char c) {
    require(order_len + 1 < sizeof(order), "operation trace overflow");
    order[order_len++] = c; order[order_len] = '\0';
}
static int nvt_set_page(uint32_t address) {
    if (address == memory_map.EVENT_BUF_ADDR) {
        restores++; op('E'); return restore_error;
    }
    require(address == memory_map.FW_HISTORY_ADDR, "wrong history page");
    pages++; op('P'); return page_error;
}
static int CTP_SPI_READ(void *client, uint8_t *buffer, size_t length) {
    require(client == ts->client, "wrong SPI client");
    require(length == FW_HISTORY_SIZE + 1, "wrong history read length");
    require(buffer[0] == (memory_map.FW_HISTORY_ADDR & 0xff), "wrong history offset");
    reads++; op('R');
    for (size_t i = 0; i < FW_HISTORY_SIZE; i++)
        buffer[i + 1] = payload_kind == 1 ? 0xff : payload_kind == 2 ? 0 : (uint8_t)(i ^ 0xa5);
    return read_error;
}
static void *test_alloc(size_t length, int flags) {
    (void)flags;
    require(length == FW_HISTORY_SIZE * 4, "unexpected dump allocation size");
    allocs++; op('A');
    return alloc_error ? NULL : calloc(1, length);
}
static void test_free(void *p) {
    if (p) { frees++; op('F'); }
    free(p);
}
static void test_log(const char *format, ...) {
    va_list args;
    require(!strcmp(format, "%s"), "unexpected successful dump format");
    va_start(args, format);
    const char *text = va_arg(args, const char *);
    require(text != NULL, "null dump printed");
    size_t length = strlen(text);
    require(length < sizeof(history_text), "dump text too long");
    memcpy(history_text, text, length + 1);
    va_end(args);
    dumps++; op('D');
}
#define NVT_ERR(...) ((void)0)
#define NVT_LOG(...) test_log(__VA_ARGS__)
#define kzalloc test_alloc
#define kfree test_free
static int nvt_update_firmware(const char *name) {
    require(name == ts->fw_name, "firmware recovery selection changed");
    reloads++; op('U'); return 0;
}
static int nvt_wdt_fw_recovery(uint8_t *data) { (void)data; return 1; }
'''

MAIN = r'''
static void configure(const char *name) {
    memory_map.FW_HISTORY_ADDR = 0x240c0;
    memory_map.EVENT_BUF_ADDR = 0x20000;
    controller.mmap = &memory_map; controller.client = &controller;
    controller.fw_name = "fixture-only-never-loaded.bin";
    if (strstr(name, "no-history")) memory_map.FW_HISTORY_ADDR = 0;
    if (strstr(name, "page-")) page_error = -ETIMEDOUT;
    if (strstr(name, "read-")) read_error = -EIO;
    if (strstr(name, "alloc-")) alloc_error = 1;
    if (strstr(name, "restore-error")) restore_error = -EREMOTEIO;
    if (!strcmp(name, "all-ff")) payload_kind = 1;
    if (!strcmp(name, "all-zero")) payload_kind = 2;
}
static void validate_dump(void) {
    char expected[513]; size_t n = 0;
    for (unsigned i = 0; i < FW_HISTORY_SIZE; i++) {
        uint8_t v = payload_kind == 1 ? 0xff : payload_kind == 2 ? 0 : (uint8_t)(i ^ 0xa5);
        int written = snprintf(expected + n, sizeof(expected) - n, "%02X ", v);
        require(written == 3, "fixture formatting failed"); n += (size_t)written;
        if ((i + 1) % 16 == 0) expected[n++] = '\n';
    }
    expected[n] = '\0';
    require(n == 392 && strlen(history_text) == 392, "history text length changed");
    require(!memcmp(history_text, expected, n + 1), "history payload/format changed");
}
int main(int argc, char **argv) {
    require(argc == 3, "mode and case required");
    configure(argv[2]);
    int expected = !memory_map.FW_HISTORY_ADDR ? -EOPNOTSUPP :
                   page_error ? page_error : read_error ? read_error :
                   alloc_error ? -ENOMEM : restore_error;
    bool direct = !strcmp(argv[1], "direct");
    int actual = direct ? (int)nvt_dump_fw_history() : actual_wdt_call();
    if (direct) require(actual == expected, "wrong diagnostic errno");
    require(restores == 1, "event-page restoration must be attempted exactly once");
    require(pages == (memory_map.FW_HISTORY_ADDR != 0), "unexpected history-page call");
    bool can_read = memory_map.FW_HISTORY_ADDR && !page_error;
    bool can_alloc = can_read && !read_error;
    bool can_dump = can_alloc && !alloc_error;
    require(reads == (unsigned)can_read, "read continued after page failure");
    require(allocs == (unsigned)can_alloc, "allocation continued after transfer failure");
    require(dumps == (unsigned)can_dump, "invalid history data printed");
    require(frees == (unsigned)can_dump, "successful allocation not freed exactly once");
    if (can_dump) validate_dump();
    require(reloads == (direct ? 0u : 1u), "diagnostic failure prevented WDT reload");
    require(order[order_len - 1] == (direct ? 'E' : 'U'), "wrong final operation");
    if (!direct) require(order_len > 1 && order[order_len - 2] == 'E', "reload before page restoration");
    printf("{\"mode\":\"%s\",\"case\":\"%s\",\"return\":%d,\"dump_bytes\":%zu,\"operations\":\"%s\"}\n",
           argv[1], argv[2], actual, strlen(history_text), order);
    return 0;
}
'''


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def block(text: str, start: int) -> str:
    """Select a brace-balanced block; these frozen bodies contain no brace literals."""
    first = text.index("{", start)
    depth, position = 1, first + 1
    while depth and position < len(text):
        depth += (text[position] == "{") - (text[position] == "}")
        position += 1
    if depth:
        raise ValueError("unterminated source block")
    return text[start:position]


def harness(text: str) -> str:
    match = re.search(r"^static (?:u?int32_t|int) nvt_dump_fw_history\(void\)\s*\{", text, re.M)
    if not match:
        raise ValueError("history function not found")
    function = block(text, match.start())
    start = text.index("if (nvt_wdt_fw_recovery(point_data)) {")
    caller = block(text, start)
    wrapper = ("\nstatic int actual_wdt_call(void) {\n"
               "int32_t ret = 0; uint8_t point_data[8] = {0}; point_data[1] = 0xFD;\n" +
               caller + "\nXFER_ERROR: return ret;\n}\n")
    return PREAMBLE + function + wrapper + MAIN


def reconstruct(repo: Path, before: Path, after: Path) -> dict:
    first = repo / "mainline-port/patches/0002-input-touchscreen-add-nt36523-spi-pen.patch"
    before.mkdir()
    files = []
    for chunk in first.read_text().split("diff --git ")[1:]:
        header, *lines = chunk.splitlines()
        relative = Path(header.split(" b/", 1)[1])
        if not relative.is_relative_to(DRIVER):
            continue
        if "--- /dev/null" not in lines or ".." in relative.parts:
            raise ValueError("unexpected original driver patch")
        payload = "\n".join(s[1:] for s in lines if s.startswith("+") and not s.startswith("+++")) + "\n"
        target = before / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(payload)
        files.append(str(relative))
    if len(files) != 6:
        raise ValueError("original driver file set changed")
    backports = repo / "mainline-port/backports/linux-6.12"
    sources = [first]
    for name in BASE_PATCHES:
        patch = backports / name
        subprocess.run(["git", "apply", "--check", str(patch)], cwd=before, check=True)
        subprocess.run(["git", "apply", str(patch)], cwd=before, check=True)
        sources.append(patch)
    original = before / DRIVER / "nt36xxx.c"
    if sha(original) != BASE_SHA:
        raise ValueError("reconstructed R5 core differs from frozen input")
    shutil.copytree(before, after)
    patch = backports / NEW_PATCH
    subprocess.run(["git", "apply", "--check", str(patch)], cwd=after, check=True)
    subprocess.run(["git", "apply", str(patch)], cwd=after, check=True)
    sources.append(patch)
    return {"patches": [{"path": str(p.relative_to(repo)), "sha256": sha(p)} for p in sources],
            "baseline_nt36xxx_sha256": sha(original),
            "patched_nt36xxx_sha256": sha(after / DRIVER / "nt36xxx.c")}


def check_mt(repo, work, after, compiler, env):
    """Run Novatek probe, touch and suspend fragments with input-core spies."""
    patch = repo / "mainline-port/backports/linux-6.12/0026-input-nt36523-direct-mt.patch"
    tree = work / "touch"
    shutil.copytree(after, tree, ignore=shutil.ignore_patterns("history-harness"))
    subprocess.run(["git", "apply", "--check", str(patch)], cwd=tree, check=True)
    subprocess.run(["git", "apply", str(patch)], cwd=tree, check=True)
    driver = tree / DRIVER / "nt36xxx.c"
    src = driver.read_text()
    start = src.index("input_set_abs_params(ts->input_dev, ABS_MT_PRESSURE,")
    probe = src[src.rindex("ts->max_button_num);", 0, start) + len("ts->max_button_num);"):
                src.index("#if TOUCH_KEY_NUM > 0", start)]
    decl = src[src.index("uint32_t position = 0;"):src.index("uint8_t pen_format_id = 0;")]
    start = src.index("for (i = 0; i < ts->max_touch_num;", src.index("if (nvt_fw_recovery(point_data))"))
    report = src[start:src.index("if (ts->pen_support && ts->pen_input_dev_enable &&", start)]
    start = src.index("/* release all touches */")
    suspend = src[start:src.index("msleep(50);", start)]
    c, exe = tree / "direct.c", tree / "direct"
    c.write_text(r'''
/* Extracted Novatek/Xiaomi code retains its GPL-2.0-or-later license. */
#include <stdint.h>
#include <stdbool.h>
#include <assert.h>
#define MT_PROTOCOL_B 1
#define TOUCH_MAX_FINGER_NUM 10
#define TOUCH_FORCE_NUM 1000
enum { ABS_MT_POSITION_X, ABS_MT_POSITION_Y, ABS_MT_PRESSURE, ABS_MT_TOUCH_MAJOR };
enum { INPUT_MT_DIRECT = 2 };
static struct {
    int max_touch_num;
    uint32_t abs_x_max, abs_y_max, super_resolution;
} board = {10, 1840, 2944, 10}, *ts = &board;
static unsigned limit[4], values[10][4], slot, active, snapshot, frames, syncs;
static int resolution, init_ret, attempts;
#define input_set_abs_params(d,a,l,h,f,r) (limit[a] = (h))
#define nvt_set_abs_resolution(d,x,y) (resolution = limit[x] && limit[y])
#define input_mt_init_slots(d,n,f) init_slots(n,f)
#define input_mt_slot(d,i) (slot = (i))
#define input_mt_report_slot_state(d,t,on) do { if (on) active |= 1u << slot; else active &= ~(1u << slot); } while (0)
#define input_report_abs(d,a,v) (values[slot][a] = (v))
#define input_mt_sync_frame(d) do { assert(frames == syncs); snapshot = active; ++frames; } while (0)
#define input_sync(d) do { ++syncs; assert(frames == syncs); } while (0)

static int init_slots(int n, int flags) {
    assert(n == 10 && flags == INPUT_MT_DIRECT && resolution);
    assert(limit[0] == 18400 && limit[1] == 29440 && limit[2] == 1000);
    ++attempts;
    return init_ret;
}
static int probe(void) {
    int ret;
''' + probe + r'''
    return 0;
err_input_register_device_failed:
    return ret;
}
static void report(unsigned mask) {
    uint8_t point_data[109] = {0};
    for (unsigned j = 0; j < 2; ++j) {
        if (!(mask & (1u << j))) continue;
        unsigned k = 1 + 6*j;
        point_data[k] = ((j+1) << 3) | 1;
        point_data[k+2] = 10+j;
        point_data[k+4] = 20+j;
        point_data[99+j] = 30+j;
    }
''' + decl + report + r'''
    assert(snapshot == mask);
    for (unsigned j = 0; j < 2; ++j) {
        if (mask & (1u << j)) {
            assert(values[j][0] == 10+j && values[j][1] == 20+j);
            assert(values[j][2] == 30+j);
        } else assert(!values[j][2]);
    }
}
static void suspend_touch(void) {
    int i;
''' + suspend + r'''
}
int main(void) {
    init_ret = -12;
    assert(probe() == -12);
    init_ret = 0;
    assert(probe() == 0 && attempts == 2);
    report(0); report(1); report(3); report(2); report(0); report(2);
    suspend_touch();
    assert(!snapshot && !values[1][2] && frames == 7 && syncs == 7);
    return 0;
}
''')
    subprocess.run([compiler, "-std=c11", "-Wall", "-Werror", "-O1", "-no-pie",
                    "-fsanitize=address,undefined", "-fno-sanitize-recover=all",
                    str(c), "-o", str(exe)], check=True, timeout=60)
    subprocess.run([str(exe)], check=True, env=env, timeout=15)
    return {"scope": "host_driver_calls_with_mock_input_core", "frames": 7,
            "patch_sha256": sha(patch), "driver_sha256": sha(driver), "harness_sha256": sha(c)}


def check_recovery(repo, work, compiler, env):
    """Compare the IRQ and ESD paths before and after releasing stale input."""
    patch = repo / "mainline-port/backports/linux-6.12/0027-input-nt36523-release-before-recovery.patch"
    pen_patch = patch.with_name("0028-input-nt36523-refresh-esd-on-pen.patch")
    tree = work / "recovery"
    driver = tree / DRIVER / "nt36xxx.c"
    driver.parent.mkdir(parents=True)
    shutil.copyfile(work / "touch" / DRIVER / driver.name, driver)
    results = {"scope": "host_irq_and_esd_with_mock_io", "patch_sha256": sha(patch)}
    header = (work / "touch" / DRIVER / "nt36xxx.h").read_text()
    constants = "\n".join(re.findall(
        r"^#define PEN_(?:PRESSURE_MAX|DISTANCE_MAX|TILT_MAX|TILT_MIN) .+$", header, re.M))
    results["pen_patch_sha256"] = sha(pen_patch)
    for version, current in (("before", None), ("after", patch), ("pen", pen_patch)):
        if current:
            subprocess.run(["git", "apply", "--check", str(current)], cwd=tree, check=True)
            subprocess.run(["git", "apply", str(current)], cwd=tree, check=True)
        src = driver.read_text()
        functions = ["static void release_pen_event(", "static uint8_t nvt_fw_recovery(",
                     "void nvt_esd_check_enable(", "static void nvt_esd_check_func(",
                     "static uint8_t nvt_wdt_fw_recovery(", "static irqreturn_t nvt_ts_work_func("]
        if version != "before":
            functions[1:1] = ["static void nvt_release_touches(", "static void nvt_recover_firmware("]
        bodies = "\n".join(block(src, src.index(name)) for name in functions)
        start = src.index("/* release all touches */" if version == "before" else
                          "nvt_release_touches();", src.index("static int32_t nvt_ts_suspend(struct device *dev)\n{"))
        suspend = src[start:src.index("if (ts->irq_wake_enabled)", start)]
        start = src.index("int x_max, y_max;")
        probe = src[start:src.index("sprintf(ts->pen_phys", start)]
        c, exe = tree / (version + ".c"), tree / version
        c.write_text(r'''
/* Extracted Novatek/Xiaomi code retains its GPL-2.0-or-later license. */
#include <assert.h>
#include <stdio.h>
#include <stdbool.h>
#include <stdint.h>
#include <string.h>
#define MT_PROTOCOL_B 1
#define TOUCH_MAX_FINGER_NUM 10
#define TOUCH_FORCE_NUM 1000
#define NVT_TOUCH_WDT_RECOVERY 1
#define NVT_TOUCH_ESD_PROTECT 1
#define NVT_TOUCH_ESD_CHECK_PERIOD 1500
#define POINT_DATA_LEN 108
#define LEGACY_POINT_DATA_LEN 65
#define PEN_DATA_LEN 14
#define DUMMY_BYTES 1
#define NVT_ERR(...) ((void)0)
#define NVT_LOG(...) ((void)0)
#define IRQ_HANDLED 1
typedef int irqreturn_t;
struct work_struct;
enum { TOUCH = 1, PEN };
enum { ABS_MT_POSITION_X, ABS_MT_POSITION_Y, ABS_MT_PRESSURE, ABS_MT_TOUCH_MAJOR };
enum { ABS_X, ABS_Y, ABS_PRESSURE, ABS_TILT_X, ABS_TILT_Y, ABS_DISTANCE,
       BTN_TOUCH, BTN_TOOL_PEN, BTN_STYLUS, BTN_STYLUS2 };
static struct {
    int max_touch_num, input_dev, pen_input_dev, pen_support, pen_input_dev_enable;
    int pen_is_charge, wgp_stylus, dev_pm_suspend, stylus_resol_double;
    uint32_t abs_x_max, abs_y_max, super_resolution;
} board = {10, TOUCH, PEN, 1, 1, 0, 0, 0, 0, 1840, 2944, 10}, *ts = &board;
''' + constants + r'''
#if !BEFORE
static int limits[6];
#define input_set_abs_params(d,a,l,h,f,r) (limits[a] = (h))
#define input_abs_get_max(d,a) (limits[a])
#define nvt_set_abs_resolution(d,x,y) ((void)0)
static void register_axes(void) {
''' + probe + r'''
}
#endif
static uint8_t packet[109], recovery_cnt, esd_check, esd_retry;
static unsigned jiffies, irq_timer, frames, syncs[3], history, reloads, stale;
static int axes[10][4], pen[10], slot, mask, locked, refresh, spi_error, fw_error;
#define mutex_lock(m) do { assert(!locked); locked = 1; if (refresh) irq_timer = jiffies; } while (0)
#define mutex_unlock(m) do { assert(locked); locked = 0; } while (0)
#define jiffies_to_msecs(n) (n)
#define queue_delayed_work(...) ((void)0)
#define wait_for_completion_timeout(...) 1
#define CTP_SPI_READ(c,p,n) (memcpy(p, packet, n), spi_error)
#define nvt_dump_fw_history() (++history, -5)
#define input_mt_slot(d,i) (slot = (i))
#define input_mt_report_slot_state(d,t,on) do { if (on) mask |= 1 << slot; else mask &= ~(1 << slot); } while (0)
#define input_mt_sync_frame(d) (++frames)
#define input_sync(d) (++syncs[d])
#define input_report_key(d,a,v) do { assert((d) == PEN); pen[a] = (v); } while (0)
static void input_report_abs(int dev, int axis, int value) {
    if (dev == PEN) pen[axis] = value;
    else { assert(dev == TOUCH); axes[slot][axis] = value; }
}
static void check_input(bool down) {
    assert(mask == (down ? 0x202 : 0));
    for (int i = 0; i < 10; i++) {
        bool pressed = mask & (1 << i);
        assert(axes[i][ABS_MT_PRESSURE] == (pressed ? 7 : 0));
        assert(axes[i][ABS_MT_TOUCH_MAJOR] == (pressed ? 4 : 0));
        assert(!!pen[i] == (down && ts->pen_support));
    }
    assert(frames == syncs[TOUCH]);
}
static int reload(void) {
    assert(locked);
    check_input(BEFORE);
    stale += (mask != 0);
    ++reloads;
    return fw_error;
}
#define nvt_update_firmware(name) reload()
/* The unmodified vendor IRQ parses a battery byte without consuming it. */
#pragma GCC diagnostic push
#pragma GCC diagnostic ignored "-Wunused-but-set-variable"
''' + bodies + r'''
#pragma GCC diagnostic pop
#define msleep(ms) assert((ms) == 50 && !mask && pen[BTN_TOUCH])
static void suspend_input(void) {
#if BEFORE
    unsigned i;
#endif
''' + suspend + r'''
}
static void irq(void) {
    assert(nvt_ts_work_func(0, NULL) == IRQ_HANDLED && !locked);
}
static void press(void) {
    memset(packet, 0, sizeof(packet));
    for (int i = 1; i <= 9; i += 8) {
        int k = 1 + 6*i;
        packet[k] = ((i+1) << 3) | 1;
        packet[k+2] = 12; packet[k+4] = 14; packet[k+5] = 4;
        packet[99+i] = 7;
    }
    memset(packet+66, 1, 11);
    packet[77] = 3;
    irq();
    check_input(true);
}
static void recover(int marker) {
    press();
    unsigned count = reloads, dumps = history;
    memset(packet+1, marker, 6);
    if (marker == 0x77) {
        irq();  /* Arm, then reach the boundary without expiring. */
        jiffies += NVT_TOUCH_ESD_CHECK_PERIOD;
        nvt_esd_check_func(NULL);
        if (!BEFORE) {
            refresh = 1;  /* An IRQ won the lock while the worker waited. */
            ++jiffies;
            nvt_esd_check_func(NULL);
            refresh = 0;
            jiffies += NVT_TOUCH_ESD_CHECK_PERIOD;
        }
        ++jiffies;
    } else {
        /* Keep slots 1 and 9 and the pen live through the first ten packets. */
        for (int i = 0; i < 10; i++) irq();
    }
    assert(reloads == count);
    check_input(true);
    unsigned touch = syncs[TOUCH], stylus = syncs[PEN];
    if (marker == 0x77) nvt_esd_check_func(NULL);
    else irq();
    assert(!locked && reloads == count+1 && history == dumps+(marker == 0xfd));
    assert(syncs[TOUCH] == touch+!BEFORE);
    assert(syncs[PEN] == stylus+(!BEFORE && ts->pen_support));
    check_input(BEFORE);
    press();
}
#if !BEFORE
static void put16(int pos, int value) {
    packet[pos] = value >> 8;
    packet[pos+1] = value;
}
static void arm_pen(bool hover) {
    memset(packet, 0, sizeof(packet));
    memset(packet+1, 0x77, 6);
    irq();
    assert(esd_check && irq_timer == jiffies);
    memset(packet, 0, sizeof(packet));
    packet[66] = 1;
    /* The existing WGP decoder subtracts one at the upper boundary. */
    put16(67, limits[ABS_X] + ts->wgp_stylus);
    put16(69, limits[ABS_Y] + ts->wgp_stylus);
    put16(71, hover ? 0 : PEN_PRESSURE_MAX);
    packet[73] = (uint8_t)PEN_TILT_MIN;
    packet[74] = PEN_TILT_MAX;
    packet[76] = hover;
}
static unsigned pen_stream(bool hover) {
    arm_pen(hover);
    unsigned count = reloads;
    for (int i = 1; i <= 4; i++) {
        jiffies += NVT_TOUCH_ESD_CHECK_PERIOD/2;
        irq();
        assert(!mask && pen[BTN_TOOL_PEN] && pen[BTN_TOUCH] == !hover);
        assert(pen[ABS_X] == limits[ABS_X] && pen[ABS_Y] == limits[ABS_Y]);
        if (i % 2 == 0) nvt_esd_check_func(NULL);
    }
    unsigned interrupted = reloads-count;
    assert(interrupted == !PEN_TIMER);
    if (PEN_TIMER) {
        assert(pen[BTN_TOOL_PEN] && pen[BTN_TOUCH] == !hover);
        jiffies += NVT_TOUCH_ESD_CHECK_PERIOD+1;
        nvt_esd_check_func(NULL);
        assert(reloads == count+1 && !pen[BTN_TOOL_PEN]);
    }
    return interrupted;
}
static unsigned pen_timeouts(void) {
    unsigned count = reloads;
    for (int i = 0; i < 14; i++) {
        arm_pen(false);
        switch (i) {
        case 0: packet[66] = 0xff; break;
        case 1: packet[66] = 0xf0; break;
        case 2: packet[66] = 0x42; break;
        case 3: put16(71, 0); packet[77] = 3; break;
        case 4: ts->pen_support = ts->pen_input_dev = 0; break;
        case 5: ts->pen_input_dev_enable = 0; break;
        case 6: ts->pen_is_charge = 1; break;
        case 7: put16(67, limits[ABS_X]+1+ts->wgp_stylus); break;
        case 8: put16(69, limits[ABS_Y]+1+ts->wgp_stylus); break;
        case 9: put16(71, PEN_PRESSURE_MAX+1); break;
        case 10: put16(75, PEN_DISTANCE_MAX+1); break;
        case 11: packet[73] = (uint8_t)(PEN_TILT_MIN-1); break;
        case 12: packet[74] = PEN_TILT_MAX+1; break;
        case 13: spi_error = -5; break;
        }
        jiffies += NVT_TOUCH_ESD_CHECK_PERIOD+1;
        irq();
        assert(irq_timer != jiffies);
        ts->pen_input_dev = PEN;
        ts->pen_support = ts->pen_input_dev_enable = 1;
        ts->pen_is_charge = spi_error = 0;
        nvt_esd_check_func(NULL);
        assert(reloads == count+i+1);
    }
    return reloads-count;
}
static void pen_checks(void) {
    ts->pen_input_dev = PEN;
    ts->pen_support = 1;
    unsigned interrupted = 0, controls = 0;
    for (int mode = 0; mode < 4; mode++) {
        ts->super_resolution = mode == 3 ? 10 : 1;
        ts->wgp_stylus = mode == 1;
        ts->stylus_resol_double = mode == 2;
        register_axes();
        interrupted += pen_stream(false);
        interrupted += pen_stream(true);
        controls += pen_timeouts();
    }
    printf(" %u %u", interrupted, controls);
}
#endif
int main(void) {
    press();
    spi_error = -5;
    memset(packet, 0, sizeof(packet));
    irq();
    assert(!reloads && frames == 1 && syncs[PEN] == 1);
    check_input(true);
    spi_error = 0;
    recover(0xfd);
    fw_error = -5;
    recover(0xfe);
    recover(0x77);
    suspend_input();
    check_input(false);
    ts->pen_input_dev = ts->pen_support = 0;
    fw_error = 0;
    recover(0x77);
    printf("%u %u", reloads, stale);
#if !BEFORE
    pen_checks();
#endif
    return 0;
}
''')
        subprocess.run([compiler, "-std=c11", "-Wall", "-Werror", "-O1", "-no-pie",
                        "-fsanitize=address,undefined", "-fno-sanitize-recover=all",
                        "-DBEFORE=" + str(int(version == "before")),
                        "-DPEN_TIMER=" + str(int(version == "pen")), str(c), "-o", str(exe)],
                       check=True, timeout=60)
        output = subprocess.check_output([str(exe)], env=env, timeout=15, text=True)
        reloads, stale, *counts = map(int, output.split())
        if (reloads, stale) != (4, 4 if version == "before" else 0):
            raise RuntimeError("unexpected recovery state: " + output)
        results[version] = {"driver_sha256": sha(driver), "harness_sha256": sha(c),
                            "reloads": reloads, "reloads_with_stale_contacts": stale}
        if version != "before":
            if counts != [8 if version == "after" else 0, 56]:
                raise RuntimeError("unexpected pen recovery state: " + output)
            results[version].update(pen_stream_interruptions=counts[0], pen_timeout_controls=counts[1])
    return results


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, default=Path(__file__).resolve().parents[3])
    parser.add_argument("--work", type=Path, required=True)
    parser.add_argument("--cc", default="gcc")
    args = parser.parse_args()
    repo, work = args.repo.resolve(), args.work.resolve()
    if work == repo or repo.is_relative_to(work):
        raise SystemExit("work must not contain the repository")
    work.mkdir(mode=0o700, parents=True, exist_ok=False)
    before, after = work / "baseline", work / "patched"
    record = {"schema_version": 1, "started_at_utc": datetime.now(timezone.utc).isoformat(),
              "evidence_class": "host_actual_c_fault_injection", "physical_hardware_tested": False,
              "firmware_loaded": False, "module_loaded": False, "passed": False,
              "runner_sha256": sha(Path(__file__)), "runs": []}
    try:
        record.update(reconstruct(repo, before, after))
        compiler = shutil.which(args.cc)
        if not compiler:
            raise ValueError("compiler not found")
        record["compiler"] = subprocess.check_output([compiler, "--version"], text=True)
        env = dict(os.environ, ASAN_OPTIONS="detect_leaks=1:halt_on_error=1", UBSAN_OPTIONS="halt_on_error=1")
        for name, source in (("baseline", before), ("patched", after)):
            c = work / (name + ".c")
            c.write_text(harness((source / DRIVER / "nt36xxx.c").read_text()))
            binary = work / name / "history-harness"
            command = [compiler, "-std=c11", "-O1", "-g", "-Wall", "-Wextra", "-Werror",
                       "-fsanitize=address,undefined", "-fno-sanitize-recover=all", "-fno-omit-frame-pointer",
                       "-no-pie", str(c), "-o", str(binary)]
            compile_result = subprocess.run(command, capture_output=True, text=True, timeout=60)
            (work / (name + "-compile.log")).write_text(compile_result.stdout + compile_result.stderr)
            record[name + "_compile"] = {"command": command, "exit_code": compile_result.returncode,
                                        "source_sha256": sha(c)}
            if compile_result.returncode:
                raise RuntimeError(name + " harness compilation failed")
            cases = [(mode, case) for mode in ("direct", "wdt") for case in CASES] if name == "patched" else [
                ("direct", "success"), ("direct", "page-error"), ("direct", "read-error"), ("direct", "alloc-error")]
            for mode, case in cases:
                result = subprocess.run([str(binary), mode, case], capture_output=True, text=True, timeout=15, env=env)
                stem = name + "-" + mode + "-" + case
                (work / (stem + ".stdout")).write_text(result.stdout)
                (work / (stem + ".stderr")).write_text(result.stderr)
                expected_failure = name == "baseline" and case != "success"
                entry = {"source": name, "mode": mode, "case": case, "exit_code": result.returncode,
                         "expected_failure": expected_failure, "stdout": result.stdout,
                         "stderr_sha256": sha(work / (stem + ".stderr"))}
                record["runs"].append(entry)
                if expected_failure:
                    marker = "null pointer" if case == "alloc-error" else "wrong diagnostic errno"
                    if result.returncode == 0 or marker not in result.stderr:
                        raise RuntimeError("baseline defect not reproduced: " + case)
                elif result.returncode:
                    raise RuntimeError("regression failed: " + stem)
        record["direct_touch"] = check_mt(repo, work, after, compiler, env)
        record["recovery"] = check_recovery(repo, work, compiler, env)
        record["patched_checks_passed"] = 2 * len(CASES)
        record["baseline_defects_reproduced"] = 3
        record["passed"] = True
    except Exception as exc:
        record["error"] = str(exc)
    finally:
        record["finished_at_utc"] = datetime.now(timezone.utc).isoformat()
        (work / "result.json").write_text(json.dumps(record, indent=2, sort_keys=True) + "\n")
        print(json.dumps(record, sort_keys=True))
    if not record["passed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
