#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Check the exact diagnostic helper on host mocks, not a live controller."""
import hashlib
from pathlib import Path
import subprocess
import sys
import tempfile

FILE = Path('drivers/i2c/busses/i2c-qcom-geni.c')
PATCH = Path(__file__).resolve().with_name('keyboard-se13-timeout-status.patch')
SHA = '5725e0024085b484c2a7201c451be4dc63f9514de5cb9f9aa107a4007e624df1'
HEAD = r'''
#include <assert.h>
#include <stdbool.h>
#include <stdio.h>
#include <string.h>
typedef unsigned int u32;
#define __iomem
struct device {const char *name;};
struct i2c_msg {unsigned addr,len,flags;};
struct geni_i2c_dev {
    struct {struct device *dev; unsigned char *base;} se;
    int lock,err;
};
enum { I2C_M_RD=1, SE_GENI_M_CMD0, SE_GENI_M_IRQ_STATUS, SE_GENI_M_IRQ_EN,
       SE_GENI_STATUS, SE_GENI_IOS, SE_GENI_CLK_SEL, GENI_SER_M_CLK_CFG,
       SE_I2C_SCL_COUNTERS, SE_GENI_DMA_MODE_EN };
static unsigned char base[32];
static bool board;
static int reads, locked, warnings;
static char log_msg[500];
#define dev_name(d) ((d)->name)
#define of_machine_is_compatible(x) (board && !strcmp(x,"lenovo,tb371fc"))
#define spin_lock_irqsave(lock,flags) do {assert(!locked); ++*(lock); ++locked; (flags)=42;} while (0)
#define spin_unlock_irqrestore(lock,flags) do {assert(locked==1 && *(lock)==1 && (flags)==42); --*(lock); --locked;} while (0)
#define dev_warn(dev, ...) do { assert((dev) && !locked); ++warnings; snprintf(log_msg,sizeof(log_msg),__VA_ARGS__); } while (0)
static u32 readl_relaxed(unsigned char *p) {
    assert(locked && p-base==reads+2);
    ++reads;
    return 1+(u32)(p-base);
}
'''
TAIL = r'''
static void run(const struct i2c_msg *msg, const char *devname,
                bool match, const char *transport, bool expect) {
    struct device dev={devname};
    struct geni_i2c_dev gi={.se={&dev,base},.err=-6};
    reads=locked=warnings=0;
    board=match;
    tb371fc_cover_timeout(&gi,msg,transport);
    assert(!locked && !gi.lock && gi.err==-6);
    assert(reads==(expect?9:0) && warnings==expect);
    if (expect) assert(strstr(log_msg,transport) && strstr(log_msg,"prior_err=-6"));
}
int main(void) {
    const struct i2c_msg ok={0x60,1,I2C_M_RD};
    const struct i2c_msg wr={0x60,1,0};
    const struct i2c_msg longrd={0x60,2,I2C_M_RD};
    const struct i2c_msg other={0x61,1,I2C_M_RD};
    run(&ok,"a94000.i2c",true,"fifo",true);
    run(&ok,"a94000.i2c",true,"gpi",true);
    run(&ok,"a94000.i2c",false,"fifo",false);
    run(&ok,"a90000.i2c",true,"fifo",false);
    run(&wr,"a94000.i2c",true,"fifo",false);
    run(&longrd,"a94000.i2c",true,"fifo",false);
    run(&other,"a94000.i2c",true,"fifo",false);
    run(NULL,"a94000.i2c",true,"fifo",false);
}
'''


def main():
    data = (Path(sys.argv[1]) / FILE).read_bytes()
    if hashlib.sha256(data).hexdigest() != SHA:
        raise ValueError('unexpected source identity')
    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d)
        target = tmp / FILE
        target.parent.mkdir(parents=True)
        target.write_bytes(data)
        subprocess.run(['git', 'apply', '--whitespace=error', str(PATCH)], cwd=tmp, check=True)
        text = target.read_text()
        helper = text[text.index('static void tb371fc_cover_timeout'):
                      text.index('static void geni_i2c_err_misc')]
        for marker, tail in [('(gi2c, cur, "fifo");', 'geni_i2c_abort_xfer(gi2c);'),
                             ('(gi2c, &msgs[i], "gpi");', 'gi2c->err = -ETIMEDOUT;')]:
            needle = 'tb371fc_cover_timeout' + marker
            if text.count(needle) != 1 or text.split(needle)[1].strip().splitlines()[0] != tail:
                raise ValueError('timeout observes wrong phase')
        (tmp/'harness.c').write_text(HEAD + helper + TAIL)
        subprocess.run(['cc','-Wall','-Wextra','-Werror','harness.c','-o','probe'],
                       cwd=tmp, check=True)
        subprocess.run(['./probe'],cwd=tmp,check=True)
    print('8 host mock cases passed; existing FIFO/GPI timeout ordering unchanged')


if __name__=='__main__':
    main()
