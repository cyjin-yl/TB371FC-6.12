#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Compile and exercise the exact patched Linux qcom_icc_bcm_init().

Only GitHub Actions' ordinary cloud runner should execute this test. The caller
supplies a hash-verified, fixed upstream icc-rpmh.c and its patched copy.
No QEMU, kernel image, firmware, network, host hardware or private data is used.
The extracted C function is compiled verbatim with strictly scoped test stubs.
"""
import argparse
import hashlib
from pathlib import Path
import subprocess
import tempfile

BASE_BLOB = "adacd6f7d6a8f76217e19a79dcb32de7283feb40"
PATCH_BLOB = "a90177937d2128a27c9447c6a9ff58bed2bcdf5f"
FUNCTION = "\nint qcom_icc_bcm_init("

C_PREFIX = r"""
#include <stdint.h>
#include <stddef.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <errno.h>

typedef uint32_t u32;
struct bcm_db {
    uint32_t unit;
    uint16_t width;
    uint8_t vcd;
    uint8_t reserved;
};
struct list_head { struct list_head *next, *prev; };
struct qcom_icc_bcm;
struct qcom_icc_node {
    struct qcom_icc_bcm *bcms[3];
    size_t num_bcms;
};
struct qcom_icc_bcm {
    const char *name;
    u32 addr;
    uint64_t vote_scale;
    u32 enable_mask;
    struct bcm_db aux_data;
    struct list_head list;
    struct list_head ws_list;
    size_t num_nodes;
    struct qcom_icc_node *nodes[2];
};
struct device { int unused; };
#define le32_to_cpu(x) (x)
#define le16_to_cpu(x) (x)
#define INIT_LIST_HEAD(h) do { (h)->next = (h); (h)->prev = (h); } while (0)
#define ERR_PTR(err) ((const void *)(intptr_t)(err))
#define IS_ERR(p) ((uintptr_t)(p) >= (uintptr_t)-4095)
#define PTR_ERR(p) ((long)(intptr_t)(p))
#define dev_err(dev, fmt, ...) ((void)(dev))

static u32 fake_addr;
static int fake_error;
static size_t fake_length;
static struct bcm_db fake_data;
static unsigned addr_calls, aux_calls;

u32 cmd_db_read_addr(const char *id)
{
    (void)id;
    addr_calls++;
    return fake_addr;
}
const void *cmd_db_read_aux_data(const char *id, size_t *length)
{
    (void)id;
    aux_calls++;
    if (fake_error)
        return ERR_PTR(fake_error);
    *length = fake_length;
    return &fake_data;
}
"""

C_SUFFIX = r"""
static void require_true(int ok, const char *what)
{
    if (!ok) {
        fprintf(stderr, "FAIL: %s\n", what);
        exit(4);
    }
}
static void reset(struct qcom_icc_bcm *bcm,
                  struct qcom_icc_node nodes[2], size_t count, u32 mask)
{
    memset(bcm, 0, sizeof(*bcm));
    memset(nodes, 0, sizeof(*nodes) * 2);
    memset(&fake_data, 0, sizeof(fake_data));
    bcm->name = "bcm-test";
    bcm->num_nodes = count;
    bcm->nodes[0] = &nodes[0];
    bcm->nodes[1] = &nodes[1];
    bcm->enable_mask = mask;
    fake_addr = 0x410;
    fake_error = 0;
    fake_length = sizeof(fake_data);
    fake_data.unit = 1024;
    fake_data.width = 16;
    fake_data.vcd = 2;
    fake_data.reserved = 7;
    addr_calls = 0;
    aux_calls = 0;
}
static void untouched(struct qcom_icc_bcm *bcm,
                      struct qcom_icc_node nodes[2], const char *what)
{
    require_true(bcm->addr == 0, what);
    require_true(bcm->vote_scale == 0, "failed init: vote scale unchanged");
    require_true(bcm->list.next == NULL && bcm->ws_list.next == NULL,
                 "failed init: lists unchanged");
    require_true(nodes[0].num_bcms == 0 && nodes[1].num_bcms == 0,
                 "failed init: no node linked");
}
static void success(struct qcom_icc_bcm *bcm,
                    struct qcom_icc_node nodes[2], size_t count)
{
    require_true(bcm->addr == 0x410, "valid init: address published");
    require_true(bcm->vote_scale == 1000, "valid init: vote scale");
    require_true(bcm->list.next == &bcm->list &&
                 bcm->ws_list.next == &bcm->ws_list, "valid init: lists");
    require_true(bcm->aux_data.unit == fake_data.unit &&
                 bcm->aux_data.width == fake_data.width &&
                 bcm->aux_data.vcd == fake_data.vcd &&
                 bcm->aux_data.reserved == fake_data.reserved,
                 "valid init: aux data");
    for (size_t i = 0; i < count; i++) {
        require_true(nodes[i].num_bcms == 1 && nodes[i].bcms[0] == bcm,
                     "valid init: node association");
    }
}
int main(void)
{
    struct qcom_icc_bcm bcm;
    struct qcom_icc_node nodes[2];
    struct device dev = { 0 };
    require_true(sizeof(struct bcm_db) == 8, "BCM AUX record is 8 bytes");

    reset(&bcm, nodes, 2, 0);
    fake_addr = 0;
    require_true(qcom_icc_bcm_init(&bcm, &dev) == -EINVAL,
                 "missing address must fail");
    untouched(&bcm, nodes, "missing address must not publish state");
    require_true(aux_calls == 0, "missing address skips aux");
    fake_addr = 0x410;
    require_true(qcom_icc_bcm_init(&bcm, &dev) == 0,
                 "missing address can recover on retry");
    success(&bcm, nodes, 2);

    reset(&bcm, nodes, 2, 0);
    fake_error = -EIO;
    require_true(qcom_icc_bcm_init(&bcm, &dev) == -EIO,
                 "aux error returns original errno");
    untouched(&bcm, nodes, "aux failure must not publish state");
    fake_error = 0;
    require_true(qcom_icc_bcm_init(&bcm, &dev) == 0,
                 "aux error can recover on retry");
    success(&bcm, nodes, 2);
    require_true(addr_calls == 2 && aux_calls == 2,
                 "retry repeats both queries");

    const size_t short_lengths[] = { 0, 1, 7 };
    for (size_t i = 0; i < sizeof(short_lengths)/sizeof(short_lengths[0]); i++) {
        reset(&bcm, nodes, 2, 0);
        fake_length = short_lengths[i];
        require_true(qcom_icc_bcm_init(&bcm, &dev) == -EINVAL,
                     "short aux must fail");
        untouched(&bcm, nodes, "short aux must not publish");
        fake_length = sizeof(fake_data);
        require_true(qcom_icc_bcm_init(&bcm, &dev) == 0,
                     "short aux can recover on retry");
        success(&bcm, nodes, 2);
    }

    reset(&bcm, nodes, 2, 0);
    fake_data.unit = 0;
    require_true(qcom_icc_bcm_init(&bcm, &dev) == -EINVAL,
                 "regular BCM zero divisor must fail");
    untouched(&bcm, nodes, "zero divisor must not publish");
    fake_data.unit = 16;
    require_true(qcom_icc_bcm_init(&bcm, &dev) == 0,
                 "regular BCM can recover after unit supplied");
    success(&bcm, nodes, 2);

    reset(&bcm, nodes, 2, 1);
    fake_data.unit = 0;
    require_true(qcom_icc_bcm_init(&bcm, &dev) == 0,
                 "masked BCM may carry zero unused unit");
    success(&bcm, nodes, 2);

    reset(&bcm, nodes, 2, 0);
    fake_length = sizeof(fake_data) + 4;
    bcm.vote_scale = 2345;
    require_true(qcom_icc_bcm_init(&bcm, &dev) == 0,
                 "larger AUX record remains compatible");
    require_true(bcm.vote_scale == 2345, "existing vote scale is retained");
    unsigned prev_addr_calls = addr_calls, prev_aux_calls = aux_calls;
    fake_addr = 0;
    fake_error = -EIO;
    require_true(qcom_icc_bcm_init(&bcm, &dev) == 0,
                 "duplicate init is idempotent");
    require_true(addr_calls == prev_addr_calls && aux_calls == prev_aux_calls,
                 "duplicate init does not requery");
    require_true(nodes[0].num_bcms == 1 && nodes[1].num_bcms == 1,
                 "duplicate init does not duplicate node links");
    puts("PASS: fixed-source BCM init actual C negative/retry/idempotency cases");
    return 0;
}
"""


def git_blob(data: bytes) -> str:
    return hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()


def extract_function(source: str) -> tuple[str, str, str]:
    if source.count(FUNCTION) != 1:
        raise RuntimeError("expected exactly one BCM initializer")
    start = source.index(FUNCTION) + 1
    opening = source.index("{", start)
    depth = 0
    for i in range(opening, len(source)):
        if source[i] == "{":
            depth += 1
        elif source[i] == "}":
            depth -= 1
            if depth == 0:
                return source[:start], source[start:i + 1], source[i + 1:]
    raise RuntimeError("unclosed BCM initializer")


def check():
    p = argparse.ArgumentParser()
    p.add_argument("--base", type=Path, required=True)
    p.add_argument("--patched", type=Path, required=True)
    p.add_argument("--patch", type=Path, required=True)
    args = p.parse_args()

    original_raw = args.base.read_bytes()
    patched_raw = args.patched.read_bytes()
    patch_raw = args.patch.read_bytes()
    if git_blob(original_raw) != BASE_BLOB:
        raise RuntimeError("wrong fixed Linux 6.12.114 upstream source")
    if git_blob(patch_raw) != PATCH_BLOB or len(patch_raw) != 1211:
        raise RuntimeError("wrong exact authored BCM patch")
    before = extract_function(original_raw.decode("utf-8"))
    after = extract_function(patched_raw.decode("utf-8"))
    if before[0] != after[0] or before[2] != after[2]:
        raise RuntimeError("patch changed source outside qcom_icc_bcm_init")
    if before[1] == after[1]:
        raise RuntimeError("patch did not change the BCM initializer")

    test_c = C_PREFIX + "\n" + after[1] + "\n" + C_SUFFIX
    with tempfile.TemporaryDirectory(prefix="bcm-init-cloud-") as td:
        root = Path(td)
        harness = root / "bcm_init_actual.c"
        harness.write_text(test_c, encoding="utf-8")
        for opt in ("0", "2"):
            binary = root / ("bcm_init_O" + opt)
            subprocess.run(
                ["cc", "-std=gnu11", "-O" + opt, "-Wall", "-Wextra",
                 "-Werror", "-Wno-sign-compare", "-fsanitize=undefined",
                 "-fno-sanitize-recover=all", str(harness), "-o", str(binary)],
                check=True, timeout=120,
            )
            subprocess.run([str(binary)], check=True, timeout=30)
        print("PASS: pinned source, exact patch, function-only change; O0/O2 C execution")


if __name__ == "__main__":
    check()
