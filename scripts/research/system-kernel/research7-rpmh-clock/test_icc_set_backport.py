#!/usr/bin/env python3
"""Check 0029 alone and after 0025. Not a kernel build or L3 boot test."""

import argparse
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory


DRIVER = Path("drivers/interconnect/qcom/icc-rpmh.c")
PATCHES = Path(__file__).resolve().parents[4] / "mainline-port/backports/linux-6.12"
INIT = PATCHES / "0025-interconnect-qcom-bcm-init-atomic-v3.patch"
STATUS = PATCHES / "0029-interconnect-qcom-propagate-rpmh-commit-error.patch"

HARNESS = r"""
#include <errno.h>
#include <stdio.h>

struct bcm_voter { int result; };
struct qcom_icc_provider { struct bcm_voter *voter; };
struct icc_node { struct qcom_icc_provider *provider; };
#define to_qcom_provider(p) (p)

static unsigned calls;
static struct bcm_voter *seen;

static int qcom_icc_bcm_voter_commit(struct bcm_voter *voter)
{
    calls++;
    seen = voter;
    return voter->result;
}

/* ACTUAL_FUNCTION */

int main(void)
{
    struct bcm_voter a = {0}, b = {0};
    struct qcom_icc_provider pa = {&a}, pb = {&b};
    struct icc_node src = {&pa}, dst = {&pb};
    struct {
        struct icc_node *src, *dst;
        struct bcm_voter *expected;
    } cases[] = {
        {&src, NULL, &a},
        {NULL, &dst, &b},
        {&src, &dst, &a},
        {&dst, &dst, &b},
    };
    const int statuses[] = {0, -EIO, -ENOMEM, -ETIMEDOUT, 0};
    for (unsigned i = 0; i < sizeof(cases)/sizeof(cases[0]); ++i) {
        for (unsigned j = 0; j < sizeof(statuses)/sizeof(statuses[0]); ++j) {
            calls = 0;
            seen = NULL;
            cases[i].expected->result = statuses[j];
            int ret = qcom_icc_set(cases[i].src, cases[i].dst);
            int expected = PATCHED ? statuses[j] : 0;
            if (calls != 1 || seen != cases[i].expected || ret != expected) {
                fprintf(stderr, "case=%u injected=%d calls=%u got=%d expected=%d\n",
                        i, statuses[j], calls, ret, expected);
                return 1;
            }
        }
    }
    return 0;
}
"""


def verify(path, blob):
    actual = subprocess.check_output(["git", "hash-object", path], text=True).strip()
    if actual != blob:
        raise ValueError(f"{path}: expected {blob}, got {actual}")


def exercise(root, patched):
    source = (root / DRIVER).read_text()
    start = source.index("int qcom_icc_set(")
    end = source.index("\nEXPORT_SYMBOL_GPL(qcom_icc_set);", start)
    (root / "test.c").write_text(HARNESS.replace("/* ACTUAL_FUNCTION */", source[start:end]))
    for opt in ("-O0", "-O2"):
        subprocess.run(["cc", "-std=c11", "-Wall", "-Wextra", "-Werror", opt,
                        f"-DPATCHED={int(patched)}", "test.c", "-o", "test"],
                       cwd=root, check=True)
        subprocess.run(["./test"], cwd=root, check=True)
        print(f"patched={patched} {opt}: 4 node choices x 5 voter statuses passed", flush=True)


def apply(root, patch):
    for flags in (["--check"], []):
        subprocess.run(["git", "apply", "--whitespace=error-all", *flags, patch],
                       cwd=root, check=True)
    subprocess.run(["git", "diff", "--check"], cwd=root, check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("upstream", type=Path, help="Linux 6.12.114 icc-rpmh.c")
    upstream = parser.parse_args().upstream
    verify(upstream, "adacd6f7d6a8f76217e19a79dcb32de7283feb40")
    verify(INIT, "a90177937d2128a27c9447c6a9ff58bed2bcdf5f")
    verify(STATUS, "d3d8b2a35d883e86d33d0388ed05fd337e709ee5")
    for with_init in (False, True):
        print(f"0025 applied before 0029: {with_init}", flush=True)
        with TemporaryDirectory() as dirname:
            root = Path(dirname)
            (root / DRIVER).parent.mkdir(parents=True)
            (root / DRIVER).write_bytes(upstream.read_bytes())
            subprocess.run(["git", "init", "-q"], cwd=root, check=True)
            subprocess.run(["git", "add", DRIVER], cwd=root, check=True)
            if with_init:
                apply(root, INIT)
            exercise(root, False)  # Negative control: upstream swallows all errors.
            apply(root, STATUS)
            exercise(root, True)


if __name__ == "__main__":
    main()
