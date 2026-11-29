#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Exercise the actual derived audit guard with bounded file-operation fixtures."""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import re
import subprocess

HERE = Path(__file__).resolve().parent

FIXTURE = r'''
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/types.h>
#include <linux/magic.h>
#define MARKER "GUARD_FIXTURE"
#define AUDIT_PRINTK_INTERVAL "/proc/sys/kernel/printk_ratelimit"
#define AUDIT_PRINTK_BURST "/proc/sys/kernel/printk_ratelimit_burst"
#define AUDIT_PRINTK_OPT_IN "rd.tb371fc.audit-printk-unlimited=1"
#define AUDIT_PRINTK_OPT_KEY "rd.tb371fc.audit-printk-unlimited"
#define getpid() ((pid_t)1)
#define geteuid() ((uid_t)0)
static const char *phase, *line, *compatible;
static unsigned reads, writes, compatible_reads;
static void fail(const char *reason) {
    fprintf(stderr, "FAILED %s reads=%u writes=%u compatible=%u\n",
            reason, reads, writes, compatible_reads);
    exit(2);
}
static void audit_guard_require(bool condition, const char *reason) {
    if (!condition) fail(reason);
}
static size_t audit_guard_read(const char *path, unsigned long magic,
                              char *buffer, size_t capacity) {
    const char *value;
    size_t n;
    if (!strcmp(path, "/proc/cmdline") && magic == PROC_SUPER_MAGIC) {
        value = line; n = strlen(value);
    } else if (!strcmp(path, "/sys/firmware/devicetree/base/compatible") &&
               magic == SYSFS_MAGIC) {
        compatible_reads++;
        value = compatible; n = strlen(value) + 1;
    } else { fail("unexpected-read"); return 0; }
    if (n >= capacity) fail("fixture-capacity");
    memcpy(buffer, value, n);
    return n;
}
static unsigned audit_guard_read_uint(const char *path) {
    reads++;
    if (!strcmp(path, AUDIT_PRINTK_INTERVAL)) return writes ? 0 : 5;
    if (!strcmp(path, AUDIT_PRINTK_BURST)) return 10;
    fail("unexpected-sysctl-read"); return 0;
}
static void audit_guard_set_zero_interval(void) { writes++; }
'''
TAIL = r'''
int main(int argc, char **argv) {
    if (argc != 3) return 3;
    line = argv[1]; compatible = argv[2];
    configure_vm_audit_printk_observation();
    printf("reads=%u writes=%u compatible=%u\n", reads, writes, compatible_reads);
    return 0;
}
'''


def function(source, name):
    match = re.search(r"^static (?:void|bool) " + name + r"\(void\)\n\{.*?^\}",
                      source, re.M | re.S)
    if not match:
        raise ValueError("guard function not found: " + name)
    return match[0]


def main(work):
    if not work.is_absolute() or Path("/work") not in work.parents or work.exists():
        raise ValueError("fresh /work result required")
    spec = importlib.util.spec_from_file_location("loader", HERE / "build_early_init_v4.py")
    loader = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(loader)
    original = (HERE.parent / "early_init.c").read_bytes()
    guard = (HERE / "audit_printk_guard.inc").read_bytes()
    default, unused = loader.derive_source(original, guard, loader.CANDIDATE_POLICY_SIZE)
    if hashlib.sha256(default).hexdigest() != "7badcfe780ff18e906ad03de6e907f038b3c80505a64c631c0579c62850548f5":
        raise ValueError("default V4 source changed")
    portable, changes = loader.derive_source(original, guard, loader.CANDIDATE_POLICY_SIZE,
                                             audit_printk_optional=True)
    work.mkdir(mode=0o700)
    cases = [
        ("absent-native", "", "lenovo,tb371fc", 0, "reads=0 writes=0 compatible=0"),
        ("absent-virt", "", "linux,dummy-virt", 0, "reads=0 writes=0 compatible=0"),
        ("explicit-virt", "rd.tb371fc.audit-printk-unlimited=1", "linux,dummy-virt",
         0, "reads=4 writes=1 compatible=1"),
        ("explicit-native", "rd.tb371fc.audit-printk-unlimited=1", "lenovo,tb371fc",
         2, "FAILED audit-observation-generic-vm-required reads=0 writes=0 compatible=1"),
        ("invalid-value", "rd.tb371fc.audit-printk-unlimited=0", "linux,dummy-virt",
         2, "FAILED audit-observation-invalid-opt-in reads=0 writes=0 compatible=0"),
        ("bare-option", "rd.tb371fc.audit-printk-unlimited", "linux,dummy-virt",
         2, "FAILED audit-observation-invalid-opt-in reads=0 writes=0 compatible=0"),
        ("duplicate", "rd.tb371fc.audit-printk-unlimited=1 rd.tb371fc.audit-printk-unlimited=1",
         "linux,dummy-virt", 2,
         "FAILED audit-observation-unique-opt-in-required reads=0 writes=0 compatible=0"),
    ]
    outcomes = []
    for mode, source in (("required", default), ("optional", portable)):
        text = source.decode()
        code = FIXTURE + "\n\n".join(function(text, name) for name in
                ("audit_guard_check_opt_in", "audit_guard_check_virtual_hardware",
                 "configure_vm_audit_printk_observation")) + TAIL
        path, exe = work / (mode + ".c"), work / mode
        path.write_text(code)
        subprocess.run(["/usr/bin/aarch64-linux-gnu-gcc", "-std=gnu11", "-O2",
                        "-Wall", "-Wextra", "-Werror", str(path), "-o", str(exe)],
                       check=True, capture_output=True, timeout=60)
        selected = cases if mode == "optional" else [
            ("absent-required", "", "linux,dummy-virt", 2,
             "FAILED audit-observation-unique-opt-in-required reads=0 writes=0 compatible=0"),
            cases[2], cases[3], cases[4], cases[6]]
        for name, line, compatible, expected_rc, expected_text in selected:
            child = subprocess.run(["/usr/bin/qemu-aarch64", "-L", "/usr/aarch64-linux-gnu",
                                    str(exe), line, compatible], capture_output=True, text=True, timeout=10)
            passed = child.returncode == expected_rc and expected_text in child.stdout + child.stderr
            outcomes.append({"mode": mode, "case": name, "passed": passed,
                             "exit_code": child.returncode, "stdout": child.stdout, "stderr": child.stderr})
    result = {"passed": all(item["passed"] for item in outcomes), "cases": outcomes,
              "default_source_byte_identical": True,
              "portable_source_sha256": hashlib.sha256(portable).hexdigest(),
              "scope": "actual derived guard functions; file backend fixtures, no policy or hardware test"}
    (work / "result.json").write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    print(json.dumps(result, sort_keys=True), flush=True)
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work", type=Path, required=True)
    raise SystemExit(main(parser.parse_args().work))
