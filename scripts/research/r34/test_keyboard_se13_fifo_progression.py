#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Test the exact 51-op delta, without a kernel build or device I/O."""
import hashlib
from pathlib import Path
import subprocess
import sys
import tempfile

FILE = Path("drivers/i2c/busses/i2c-qcom-geni.c")
PATCH = Path(__file__).resolve().with_name("keyboard-se13-fifo-progression.patch")
BASE = "c611f9a60dbc04820fef28cae0b02dc5d555eb1e5d81f83c696b2b35f7c25c6d"
HEAD = r"""
#include <assert.h>
#include <stdbool.h>
#include <stdio.h>
#include <string.h>
typedef unsigned int u32;
#define __iomem
enum { I2C_M_RD=1, I2C_M_TEN=16, GENI_FW_REVISION_RO=0, GENI_IF_DISABLE_RO=1,
       GENI_OUTPUT_CTRL, SE_GENI_M_CMD0, SE_GENI_M_IRQ_STATUS, SE_GENI_STATUS,
       SE_GENI_IOS, SE_I2C_RX_TRANS_LEN, SE_GENI_RX_FIFO_STATUS };
#define RX_FIFO_WC_MSK 0x1ffffffU
struct device {const char *name;};
struct i2c_msg {unsigned addr,len,flags;};
struct geni_se {struct device *dev; unsigned char *base;};
struct geni_i2c_dev {struct geni_se se; int lock; u32 cur_rd;};
static unsigned char regs[9];
static bool board;
static int last_read,warnings,locked;
static char log_msg[256];
#define dev_name(d) ((d)->name)
#define of_machine_is_compatible(s) (board && !strcmp(s,"lenovo,tb371fc"))
#define spin_lock_irqsave(lock,flags) do {assert(!locked); ++*(lock); ++locked; (flags)=42;} while (0)
#define spin_unlock_irqrestore(lock,flags) do {assert(locked && *(lock)==1 && (flags)==42); --*(lock); --locked;} while (0)
#define dev_warn(d, ...) do {assert((d) && !locked); ++warnings; snprintf(log_msg,sizeof(log_msg),__VA_ARGS__);} while (0)
static u32 geni_se_get_qup_hw_version(const struct geni_se *se) {
    assert(locked && se->base==regs && !last_read);
    return 0x10010000;
}
static u32 readl_relaxed(unsigned char *p) {
    assert(locked && p-regs == last_read && last_read < 9);
    ++last_read;
    return *p;
}
"""
TAIL = r"""
int main(void) {
    struct device dev={"a94000.i2c"};
    struct geni_i2c_dev d={.se={&dev,regs},.cur_rd=0};
    struct i2c_msg m={0x60,1,I2C_M_RD};
    struct tb371fc_cover_fifo_snapshot before,last;
    board=true;
    assert(tb371fc_cover_probe_read(&d,&m));
    assert(!tb371fc_cover_probe_read(&d,NULL));
    m.flags|=I2C_M_TEN; assert(!tb371fc_cover_probe_read(&d,&m)); m.flags=0;
    assert(!tb371fc_cover_probe_read(&d,&m)); m.flags=I2C_M_RD;
    m.addr=0x61; assert(!tb371fc_cover_probe_read(&d,&m)); m.addr=0x60;
    m.len=2; assert(!tb371fc_cover_probe_read(&d,&m)); m.len=1;
    dev.name="a90000.i2c"; assert(!tb371fc_cover_probe_read(&d,&m)); dev.name="a94000.i2c";
    board=false; assert(!tb371fc_cover_probe_read(&d,&m)); board=true;

    regs[GENI_FW_REVISION_RO]=5;
    regs[SE_I2C_RX_TRANS_LEN]=1;
    tb371fc_cover_fifo_snapshot(&d,&before);
    assert(before.hw==0x10010000 && before.fw==5 && before.len==1);
    assert(before.fifo==0 && before.received==0 && last_read==9 && !locked && !warnings);
    last_read=0;
    regs[SE_GENI_RX_FIFO_STATUS]=1;
    regs[SE_GENI_M_IRQ_STATUS]=0x80;
    d.cur_rd=1;
    tb371fc_cover_fifo_snapshot(&d,&last);
    assert(last.irq==0x80 && last.fifo==1 && last.received==1 && !warnings);
    tb371fc_cover_fifo_trace(&dev,"before-abort",&last);
    assert(strstr(log_msg,"rx_words=1 received=1") && warnings==1);
}
"""


def main():
    raw = (Path(sys.argv[1]) / FILE).read_bytes()
    if hashlib.sha256(raw).hexdigest() != BASE:
        raise ValueError("expected exact prepared GENI51 source")
    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d)
        target = tmp / FILE
        target.parent.mkdir(parents=True)
        target.write_bytes(raw)
        subprocess.run(["git", "apply", "--whitespace=error", str(PATCH)], cwd=tmp, check=True)
        text = target.read_text()
        helper = text[text.index("struct tb371fc_cover_fifo_snapshot {"):
                      text.index("static void tb371fc_cover_timeout")]
        rx = text[text.index("static int geni_i2c_rx_one_msg("):
                  text.index("static int geni_i2c_tx_one_msg(")]
        steps = ["writel_relaxed(len,", "tb371fc_cover_fifo_snapshot(gi2c, &before);",
                 "geni_se_setup_m_cmd(se, I2C_READ", "wait_for_completion_timeout",
                 "tb371fc_cover_fifo_snapshot(gi2c, &last);",
                 "geni_i2c_abort_xfer(gi2c);", 'tb371fc_cover_fifo_trace(se->dev, "before-issue"']
        if sorted(map(rx.index, steps)) != list(map(rx.index, steps)):
            raise ValueError("probe snapshots moved out of the original phases")
        if any(x in helper for x in ("SE_GENI_RX_FIFOn", "writel", "msleep", "udelay")):
            raise ValueError("snapshot adds data access, a write or a delay")
        (tmp / "probe.c").write_text(HEAD + helper + TAIL)
        subprocess.run(["cc", "-Wall", "-Wextra", "-Werror", "probe.c", "-o", "probe"],
                       cwd=tmp, check=True)
        subprocess.run(["./probe"], cwd=tmp, check=True)
    print("GENI51 phases, eight mock scope cases and two read-only snapshots passed")


if __name__ == "__main__":
    main()
