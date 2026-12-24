#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-only
"""Split an Android boot v2 image; optionally rebuild it with an edited DTS.

usage: dtbswap.py split IMG OUTDIR
       dtbswap.py join OUTDIR NEWDTB OUTIMG CMDLINE_FILE
"""
import struct, sys, subprocess, pathlib

def split(img, out):
    out = pathlib.Path(out); out.mkdir(parents=True, exist_ok=True)
    d = open(img, 'rb').read()
    assert d[:8] == b'ANDROID!'
    ksz, kaddr, rsz, raddr, ssz, saddr, tags, page, ver, oslvl = struct.unpack_from('<10I', d, 8)
    assert ver == 2 and ssz == 0
    cmdline = d[64:64+512].rstrip(b'\0') + d[608:608+1024].rstrip(b'\0')
    rec_sz, rec_off, hdr_sz, dtb_sz, dtb_addr = struct.unpack_from('<IQIIQ', d, 1632)
    pad = lambda n: (n + page - 1) // page * page
    o = page
    k = d[o:o+ksz]; o += pad(ksz)
    r = d[o:o+rsz]; o += pad(rsz) + pad(ssz) + pad(rec_sz)
    t = d[o:o+dtb_sz]
    (out/'kernel').write_bytes(k); (out/'ramdisk').write_bytes(r); (out/'dtb').write_bytes(t)
    (out/'cmdline').write_bytes(cmdline)
    print('kernel', ksz, 'ramdisk', rsz, 'dtb', dtb_sz, 'page', page, 'hdr', hdr_sz)
    print('cmdline', cmdline.decode())

def join(out, newdtb, outimg, cmdfile):
    out = pathlib.Path(out)
    here = pathlib.Path(__file__).resolve().parent
    cmd = pathlib.Path(cmdfile).read_text().strip()
    subprocess.check_call([sys.executable, str(here.parent.parent/'mainline-port/scripts/pack-tb371fc-boot-v2.py'), 'pack', '--kernel', str(out/'kernel'),
                           '--ramdisk', str(out/'ramdisk'), '--dtb', newdtb, '--cmdline', cmd,
                           '--output', outimg])

if sys.argv[1] == 'split': split(sys.argv[2], sys.argv[3])
else: join(*sys.argv[2:6])
