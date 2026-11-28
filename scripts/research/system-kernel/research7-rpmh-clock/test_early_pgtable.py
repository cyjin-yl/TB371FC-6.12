#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Compile and exercise the actual patched ARM64 early allocator with host stubs.

Without arguments, apply patch 0023 to the exact retained R6 mmu.c fixture.
With --kernel-source, validate and extract the actual newly prepared source.
This checks allocator selection and failure behavior; it is not a guest boot.
"""
from __future__ import annotations

if __name__ == "__main__":
    print('TB371FC_EARLY_PGTABLE_PROGRESS {"phase":"module-entry","event":"start"}', flush=True)

import argparse
from contextlib import contextmanager
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import time
import unittest

BASE_SHA = "b03413247434f6c2abd500036e2aca226f49156ebb726949c25f3a925ab1ca44"
PATCHED_SHA = "916dc632ea8f337dc4ca3a0fe86e692e76cdea1daa1e93a386a0e2ba58997d55"
PATCH_SHA = "1f324128bb37ace6c682c7e152cf6674f019aa5bfdc8f28b82ad724bd38c4702"
PATCH_REL = "mainline-port/backports/linux-6.12/0023-arm64-tb371fc-explicit-memblock-page-tables.patch"
FIXTURE_NAME = "linux-v6.12.114-tb371fc-mmu.c"
OPTIONS = argparse.Namespace(kernel_source=None, cc=None)
COMPILE_TIMEOUT_SECONDS = 300
CASE_TIMEOUT_SECONDS = 30
FIXTURE_PATCH_TIMEOUT_SECONDS = 30
PROGRESS_STARTED = time.monotonic()

PREAMBLE = r'''
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdlib.h>
#include <stdio.h>
#include <stdarg.h>
#include <string.h>
#include <errno.h>
#include <setjmp.h>
typedef uint8_t u8;
typedef uint64_t phys_addr_t;
#define PAGE_SIZE 4096U
#define SZ_8G UINT64_C(0x200000000)
#define PMD_SIZE (UINT64_C(1) << 21)
#define PUD_SIZE (UINT64_C(1) << 30)
#define P4D_SIZE (UINT64_C(1) << 39)
#define PGDIR_SIZE P4D_SIZE
#define DIV_ROUND_UP(value, divisor) (((value) + (divisor) - 1) / (divisor))
#define __aligned(x) __attribute__((aligned(x)))
#define __init
#define __initdata
#define MEMBLOCK_ALLOC_NOLEAKTRACE UINT64_C(0xfffffffffffffffe)
#define early_param(name, fn) \
    static const char *registered_name = name; \
    static int (*registered_parser)(char *) = fn
#define pr_info_once(msg) do { \
    static bool emitted; \
    if (!emitted) { emitted = true; log_count++; log_message = msg; } \
} while (0)
static void *initial_boot_params = (void *)(uintptr_t)1;
static bool compatible = true;
static bool fail_allocation;
static unsigned int memblock_calls, compatibility_calls, root_calls, log_count;
static const char *log_message;
static jmp_buf panic_target;
static bool expect_panic;
static char panic_message[256];
static int of_get_flat_dt_root(void)
{
    assert(initial_boot_params);
    root_calls++;
    return 42;
}
static bool of_flat_dt_is_compatible(int root, const char *name)
{
    assert(root == 42 && strcmp(name, "lenovo,tb371fc") == 0);
    compatibility_calls++;
    return compatible;
}
static phys_addr_t memblock_phys_alloc_range(phys_addr_t size,
        phys_addr_t alignment, phys_addr_t start, phys_addr_t end)
{
    assert(size == PAGE_SIZE && alignment == PAGE_SIZE && start == 0);
    assert(end == MEMBLOCK_ALLOC_NOLEAKTRACE);
    memblock_calls++;
    return fail_allocation ? 0 : UINT64_C(0x300000000) + memblock_calls * PAGE_SIZE;
}
static phys_addr_t __pa_symbol(void *ptr)
{
    return (phys_addr_t)(uintptr_t)ptr;
}
static __attribute__((noreturn)) void panic(const char *fmt, ...)
{
    va_list ap;
    va_start(ap, fmt);
    vsnprintf(panic_message, sizeof(panic_message), fmt, ap);
    va_end(ap);
    if (!expect_panic) {
        fprintf(stderr, "unexpected panic: %s", panic_message);
        abort();
    }
    longjmp(panic_target, 1);
}
'''

HARNESS = r'''
static void check_pool_page(unsigned int i)
{
    phys_addr_t p = early_pgtable_alloc(12);
    assert(p == __pa_symbol(tb371fc_early_pgtable_pool) + i * PAGE_SIZE);
    assert((p % PAGE_SIZE) == 0);
    assert(memblock_calls == 0);
}
static void check_memblock_pages(unsigned int count)
{
    unsigned int i;
    for (i = 0; i < count; ++i)
        assert(early_pgtable_alloc(12) == UINT64_C(0x300000000) + (i + 1) * PAGE_SIZE);
    assert(memblock_calls == count);
    assert(tb371fc_early_pgtable_pool_used == 0);
}
/*
 * Count distinct live table pages for a page-granular linear map.  The three
 * levels are those actually present in the retained 4-KiB/48-bit configuration;
 * this does not count folded P4D pages or reallocate a table shared by banks.
 * Allocation uses the extracted kernel allocator, never a replacement.
 */
static unsigned int map_linear_banks(uint64_t base, bool owner_banks)
{
    const unsigned int shifts[] = {21, 30, 39};
    const uint64_t starts[] = {0, UINT64_C(0x40000000)};
    const uint64_t lengths[] = {UINT64_C(0x3bb00000), UINT64_C(0x1c0000000)};
    uint64_t seen[3][5000];
    unsigned int used[3] = {0}, level, bank, count = 0;
    for (bank = 0; bank < (owner_banks ? 2U : 1U); bank++) {
        uint64_t first = base + (owner_banks ? starts[bank] : 0);
        uint64_t last = first + (owner_banks ? lengths[bank] : SZ_8G) - 1;
        for (level = 0; level < 3; level++) {
            uint64_t key;
            for (key = first >> shifts[level]; key <= last >> shifts[level]; key++) {
                unsigned int i;
                for (i = 0; i < used[level] && seen[level][i] != key; i++)
                    ;
                if (i < used[level])
                    continue;
                assert(used[level] < 5000);
                seen[level][used[level]++] = key;
                check_pool_page(count++);
            }
        }
    }
    return count;
}

int main(int argc, char **argv)
{
    unsigned int i;
    assert(argc >= 2);
    assert(strcmp(registered_name, "tb371fc.early_pgtable") == 0);
    assert(registered_parser == parse_tb371fc_early_pgtable);
    assert(!tb371fc_early_pgtable_memblock);
    assert(TB371FC_EARLY_PGTABLE_POOL_PAGES ==
           (!strcmp(argv[1], "legacy-owner-8g-full") ? 256U : 4110U));

    if (!strcmp(argv[1], "default-board")) {
        for (i = 0; i < TB371FC_EARLY_PGTABLE_POOL_PAGES; ++i)
            check_pool_page(i);
        assert(tb371fc_early_pgtable_pool_used == TB371FC_EARLY_PGTABLE_POOL_PAGES);
        assert(log_count == 0);
        expect_panic = true;
        if (!setjmp(panic_target)) {
            early_pgtable_alloc(12);
            abort();
        }
        assert(strcmp(panic_message,
               "TB371FC embedded early page-table pool exhausted\n") == 0);
        assert(tb371fc_early_pgtable_pool_used == TB371FC_EARLY_PGTABLE_POOL_PAGES && memblock_calls == 0);
    } else if (!strcmp(argv[1], "owner-8g-full")) {
        assert(map_linear_banks(UINT64_C(0xffff000000000000), true) == 4071);
        assert(memblock_calls == 0 && log_count == 0);
    } else if (!strcmp(argv[1], "unaligned-8g-full")) {
        /* Cross both 1-GiB and 512-GiB boundaries with a non-PMD-aligned base. */
        assert(map_linear_banks(UINT64_C(0xffff007ffff01000), false) == 4108);
        assert(memblock_calls == 0 && log_count == 0);
    } else if (!strcmp(argv[1], "legacy-owner-8g-full")) {
        expect_panic = true;
        if (!setjmp(panic_target)) {
            map_linear_banks(UINT64_C(0xffff000000000000), true);
            abort();
        }
        assert(tb371fc_early_pgtable_pool_used == 256 && memblock_calls == 0);
        assert(strcmp(panic_message,
               "TB371FC embedded early page-table pool exhausted\n") == 0);
    } else if (!strcmp(argv[1], "non-board")) {
        compatible = false;
        check_memblock_pages(5000);
        assert(compatibility_calls == 5000 && log_count == 0);
    } else if (!strcmp(argv[1], "no-fdt")) {
        initial_boot_params = NULL;
        check_memblock_pages(5000);
        assert(root_calls == 0 && compatibility_calls == 0 && log_count == 0);
    } else if (!strcmp(argv[1], "explicit-memblock")) {
        assert(registered_parser("memblock") == 0);
        assert(tb371fc_early_pgtable_memblock);
        check_memblock_pages(5000);
        assert(log_count == 1);
        assert(strcmp(log_message,
               "TB371FC early page tables: explicit memblock allocator\n") == 0);
    } else if (!strcmp(argv[1], "invalid")) {
        assert(argc == 3);
        assert(registered_parser(argv[2]) == -EINVAL);
        assert(!tb371fc_early_pgtable_memblock);
        check_pool_page(0);
        assert(log_count == 0);
    } else if (!strcmp(argv[1], "missing")) {
        assert(registered_parser(NULL) == -EINVAL);
        assert(!tb371fc_early_pgtable_memblock);
        check_pool_page(0);
        assert(log_count == 0);
    } else if (!strcmp(argv[1], "allocation-failure")) {
        assert(argc == 3);
        if (!strcmp(argv[2], "explicit"))
            assert(registered_parser("memblock") == 0);
        else if (!strcmp(argv[2], "non-board"))
            compatible = false;
        else {
            assert(!strcmp(argv[2], "no-fdt"));
            initial_boot_params = NULL;
        }
        fail_allocation = true;
        expect_panic = true;
        if (!setjmp(panic_target)) {
            early_pgtable_alloc(12);
            abort();
        }
        assert(strcmp(panic_message, "Failed to allocate page table page\n") == 0);
        assert(memblock_calls == 1 && tb371fc_early_pgtable_pool_used == 0);
    } else if (!strcmp(argv[1], "duplicate-parser-semantics")) {
        /* The launcher, not Linux's early-option parser, rejects duplicates. */
        assert(registered_parser("memblock") == 0);
        assert(registered_parser("invalid") == -EINVAL);
        assert(tb371fc_early_pgtable_memblock);
    } else {
        abort();
    }
    puts("allocator case passed");
    return 0;
}
'''


def progress(phase, event, started, **fields):
    now = time.monotonic()
    print("TB371FC_EARLY_PGTABLE_PROGRESS " + json.dumps({
        "phase": phase, "event": event,
        "elapsed_seconds": round(now - PROGRESS_STARTED, 3),
        "phase_elapsed_seconds": round(now - started, 3), **fields}, sort_keys=True),
        flush=True)


if __name__ == "__main__":
    progress("imports", "ready", PROGRESS_STARTED)


def output_tail(value):
    if value is None:
        return None
    raw = value.encode("utf-8", "replace") if isinstance(value, str) else value
    return raw[-4096:].decode("utf-8", "replace")


@contextmanager
def progress_phase(phase, **fields):
    started = time.monotonic()
    progress(phase, "start", started, **fields)
    state = {}
    try:
        yield state
    except Exception as error:
        result = state.get("result")
        stderr = getattr(error, "stderr", None)
        stdout = getattr(error, "stdout", None)
        progress(phase, "complete", started, **fields,
                 status="timeout" if isinstance(error, subprocess.TimeoutExpired) else "failed",
                 error_type=type(error).__name__, error=str(error)[:1024],
                 returncode=getattr(error, "returncode", getattr(result, "returncode", None)),
                 stderr_tail=output_tail(stderr if stderr is not None else getattr(result, "stderr", None)),
                 stdout_tail=output_tail(stdout if stdout is not None else getattr(result, "stdout", None)))
        raise
    else:
        progress(phase, "complete", started, **fields, status="passed",
                 returncode=getattr(state.get("result"), "returncode", None))


def pin(path, expected):
    raw = path.read_bytes()
    actual = hashlib.sha256(raw).hexdigest()
    if actual != expected:
        raise ValueError(f"source identity differs: {path}: {actual}")
    return raw


def prepared_source(directory):
    here = Path(__file__).resolve().parent
    if OPTIONS.kernel_source:
        return pin(OPTIONS.kernel_source / "arch/arm64/mm/mmu.c", PATCHED_SHA)
    repo = here.parents[3]
    fixture = here / "fixtures" / FIXTURE_NAME
    patch = repo / PATCH_REL
    raw = pin(fixture, BASE_SHA)
    pin(patch, PATCH_SHA)
    target = directory / "arch/arm64/mm/mmu.c"
    target.parent.mkdir(parents=True)
    target.write_bytes(raw)
    with progress_phase("fixture-patch", timeout_seconds=FIXTURE_PATCH_TIMEOUT_SECONDS) as state:
        state["result"] = subprocess.run(["patch", "--batch", "--fuzz=0", "-p1", "-d", str(directory),
                                         "-i", str(patch)], check=True, capture_output=True,
                                        timeout=FIXTURE_PATCH_TIMEOUT_SECONDS)
    return pin(target, PATCHED_SHA)


class EarlyPageTableTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory(prefix="tb371fc-pgtable-")
        cls.addClassCleanup(cls.temp.cleanup)
        directory = Path(cls.temp.name)
        with progress_phase("source-validation", source_mode="kernel-source" if OPTIONS.kernel_source else "fixture"):
            raw = prepared_source(directory)
        source = raw.decode("utf-8")
        start = "#define TB371FC_EARLY_PGTABLE_SPAN SZ_8G"
        end = "\nbool pgattr_change_is_safe("
        if source.count(start) != 1 or source.count(end) != 1:
            raise ValueError("allocator extraction boundaries differ")
        body = source[source.index(start):source.index(end)]
        program = directory / "allocator.c"
        program.write_text(PREAMBLE + body + HARNESS)
        cls.binary = directory / "allocator"
        compiler = OPTIONS.cc or shutil.which("clang") or shutil.which("cc")
        if not compiler:
            raise RuntimeError("a host C compiler is required")
        with progress_phase("compile", compiler=compiler, timeout_seconds=COMPILE_TIMEOUT_SECONDS) as state:
            state["result"] = subprocess.run([compiler, "-std=c11", "-O2", "-Wall", "-Wextra", "-Werror",
                                             "-Wno-unused-parameter", str(program), "-o", str(cls.binary)],
                                            check=True, capture_output=True, timeout=COMPILE_TIMEOUT_SECONDS)
        # One deliberate negative mutation restores the old 256-page limit.
        # All allocator and mapping-case C code stays identical.
        old_limit = body.index("#define TB371FC_EARLY_PGTABLE_POOL_PAGES")
        old_end = body.index("\n\nstatic u8", old_limit)
        legacy_body = (body[:old_limit] +
                       "#define TB371FC_EARLY_PGTABLE_POOL_PAGES 256" +
                       body[old_end:])
        legacy_program = directory / "allocator-legacy-limit.c"
        legacy_program.write_text(PREAMBLE + legacy_body + HARNESS)
        cls.legacy_binary = directory / "allocator-legacy-limit"
        with progress_phase("compile-legacy-limit", compiler=compiler,
                            timeout_seconds=COMPILE_TIMEOUT_SECONDS) as state:
            state["result"] = subprocess.run(
                [compiler, "-std=c11", "-O2", "-Wall", "-Wextra", "-Werror",
                 "-Wno-unused-parameter", str(legacy_program), "-o", str(cls.legacy_binary)],
                check=True, capture_output=True, timeout=COMPILE_TIMEOUT_SECONDS)

    def case(self, *args, legacy=False):
        with progress_phase("case", test=self.id(), arguments=list(args), timeout_seconds=CASE_TIMEOUT_SECONDS) as state:
            result = subprocess.run([str(self.legacy_binary if legacy else self.binary), *args], capture_output=True,
                                    text=True, timeout=CASE_TIMEOUT_SECONDS)
            state["result"] = result
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertEqual(result.stdout, "allocator case passed\n")

    def test_native_default_retains_bounded_pool_and_exhaustion(self):
        self.case("default-board")

    def test_native_pool_maps_observed_owner_banks_at_page_granularity(self):
        self.case("owner-8g-full")

    def test_native_pool_covers_all_live_levels_at_unaligned_boundaries(self):
        self.case("unaligned-8g-full")

    def test_legacy_limit_reproduces_exhaustion_on_same_owner_map(self):
        self.case("legacy-owner-8g-full", legacy=True)

    def test_non_tb371fc_uses_memblock(self):
        self.case("non-board")

    def test_no_fdt_uses_memblock_without_dereference(self):
        self.case("no-fdt")

    def test_exact_opt_in_can_request_5000_table_pages(self):
        self.case("explicit-memblock")

    def test_missing_option_value_keeps_pool(self):
        self.case("missing")

    def test_unknown_and_case_changed_values_keep_pool(self):
        for value in ("", "MEMBLOCK", "pool", "auto", "memblock=1", "memblock ", "1"):
            with self.subTest(value=value):
                self.case("invalid", value)

    def test_allocator_failure_panics_in_all_memblock_paths(self):
        for mode in ("explicit", "non-board", "no-fdt"):
            with self.subTest(mode=mode):
                self.case("allocation-failure", mode)

    def test_duplicate_semantics_require_launcher_rejection(self):
        self.case("duplicate-parser-semantics")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--kernel-source", type=Path,
                        help="test the exact patched Linux source instead of applying the fixture patch")
    parser.add_argument("--cc", help="host C compiler")
    OPTIONS, remaining = parser.parse_known_args()
    unittest.main(argv=[__file__, *remaining])
