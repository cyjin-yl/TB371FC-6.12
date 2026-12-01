#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Run the actual old/new C emitter against a bounded kmsg syscall model.

The extracted C is compiled as static AArch64 and executed with pinned QEMU-user.
The model supplies one open-file-description bucket with ten records, no time
advance and silent successful returns after exhaustion. It is not a measurement
of the previous guest's internal file descriptor or ratelimit counters. No
kernel, initrd, module, full-system VM, policy or physical device is built/run.
"""
from __future__ import annotations
import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import sys
import time

B=Path("/build-hwen-ssd-91bf")
INPUTS=B/"minimal-record-inputs01-1c9330"
OLD_HERE=B/"minimal-inputs03-1c9330/repo/scripts/research/system-kernel/research7-rpmh-clock"
KERNEL_SOURCE=B/"reconstructed-hwen02-1c9330/linux"
NEW_C_SHA="ae116c57adc524b9af6e2a0ccc40a3b6993f970085698a96b5e3527ffc2e3781"
OLD_C_SHA="c4ca75d47bc3dbff2f4365e73ad4d2f6b80977eae1f27596a63928caca03a83d"
OLD_BUILDER_SHA="97951a5fee353e3803bc1349de70062fa2712732e056fd39bc0a2f9e455562f4"
RESTART=B/"qualify-restarted-kernel02.py"
RESTART_SHA="4116ca0db386c5f6da4b5ce091e77fd9e5945249b667e11f09b5862b11ce6d88"
LEDGER_SOURCE=B/"run-fresh-minimal-guest-pdc-llcc-spmi-reference01.py"
LEDGER_SHA="07a3f340705317fa5cc93e8cadb3b01b2c8906c3b14e299b9e3cdcf0f958394f"
SCHEMA="tb371fc-minimal-record-actual-c-transport-regression-v1"
CONSTANTS={
 "include/uapi/asm-generic/unistd.h":(31240,"aec51e459e2b113bcf8e16c99be09d5384fe3f4fa4a16100dfe0e71dbc0e172a"),
 "include/uapi/asm-generic/fcntl.h":(5594,"0908276bc4c3da9314d4986bd07c19f9ce8f403f602d40a8be0599249db95515"),
 "include/uapi/linux/fcntl.h":(5848,"7986f796768373c01ae19564fa4c1c7fec1dc239eff53d42577384d6a2ea0016"),
 "include/linux/ratelimit_types.h":(1360,"7e146f60954a64cfe30bc83be3944f95969ba35a7871a4c801f966beaf719fe5"),
 "include/linux/ratelimit.h":(1761,"5ae053b31e2925090f16138d2fa5722a974d8cfe1fbf00839de6c97a4601c340"),
 "kernel/printk/printk.c":(134170,"282ff1280e0e1a38fac54d8784400c460a2c44710a99026c9acb6977327c2467"),
}
PHASES=[("pid1",1),("kernel-identity",1),("machine-tb371fc",1),
 ("signature-enforcement",1),("module-sha256",84),("early-suppliers",6),
 ("unsigned-module-rejection",-129),("signed-module-live",1),("passed-tb371fc",84)]

STUB=r'''
/* This adapter models only the syscall boundary used by the exact emitter. */
static long mode, opened_fd, active_fd, fcntl_calls, close_calls, last_closed=-1;
static long kmsg_calls, rate_count, stored_count, dropped, interrupted;
static long stdout_calls, violations;
static unsigned long stdout_used;
static unsigned char stdout_bytes[4096];
static unsigned char attempts[32][256], records[32][256];
static unsigned long attempt_sizes[32], record_sizes[32];

static void copy_bytes(unsigned char *dst,const char *src,unsigned long n)
{
    for(unsigned long i=0;i<n;++i)dst[i]=(unsigned char)src[i];
}
static long hook3(long nr,long a,long b,long c)
{
    if(nr==25) {
        ++fcntl_calls;
        if(a!=opened_fd||a<0||a>2||b!=1030||c!=3){++violations;return -22;}
        if(mode==6)return -24;
        if(mode==7&&fcntl_calls==1)return -4;
        active_fd=9;
        return 9;
    }
    if(nr!=64||c<0||c>256){++violations;return -22;}
    const char *value=(const char *)b;
    unsigned long n=(unsigned long)c;
    if(a==active_fd&&active_fd>=0) {
        if(kmsg_calls>=32){++violations;return -7;}
        copy_bytes(attempts[kmsg_calls],value,n);attempt_sizes[kmsg_calls]=n;
        ++kmsg_calls;
        ++rate_count;
        if(rate_count>10){++dropped;return c;}
        /* Model interruption after rate admission, before any record is emitted. */
        if((mode==1&&kmsg_calls==1)||(mode==2&&kmsg_calls<=2)){
            ++interrupted;return -4;
        }
        if(mode==4)return 0;
        if(mode==5)return -5;
        unsigned long take=mode==3?n/2:n;
        if(stored_count>=32){++violations;return -7;}
        copy_bytes(records[stored_count],value,take);
        record_sizes[stored_count++]=take;
        return (long)take;
    }
    if(a==1) {
        ++stdout_calls;
        if(mode!=8)return -9;
        if(stdout_calls==1)return -4;
        unsigned long take=n<7?n:7;
        if(stdout_used+take>sizeof(stdout_bytes)){++violations;return -7;}
        copy_bytes(stdout_bytes+stdout_used,value,take);stdout_used+=take;
        return (long)take;
    }
    ++violations;return -9;
}
long hook1(long nr,long fd)
{
    if(nr!=57||fd!=opened_fd||fd<0||fd>2){++violations;return -22;}
    ++close_calls;last_closed=fd;
    if(active_fd==fd)active_fd=-1;
    /* The owned original low fd is released even when close returns EINTR. */
    if(close_calls!=1)++violations;
    return mode==9?-4:0;
}
#define S3(n,a,b,c) hook3((n),(long)(a),(long)(b),(long)(c))
#define S1(n,a) hook1((n),(long)(a))
'''

REPORT=r'''
static void real_write(const char *p,unsigned long n)
{
    while(n) {
        long rc=syscall6(64,1,(long)p,(long)n,0,0,0);
        if(rc==-4)continue;
        if(rc<=0)syscall6(93,98,0,0,0,0,0);
        p+=rc;n-=(unsigned long)rc;
    }
}
static void report_hex(const char *tag,const unsigned char *bytes,unsigned long n)
{
    const char hex[]="0123456789abcdef";
    char line[8208];char *out=append(line,tag);
    for(unsigned long i=0;i<n;++i){*out++=hex[bytes[i]>>4];*out++=hex[bytes[i]&15];}
    *out++='\n';real_write(line,(unsigned long)(out-line));
}
static long number(const char *p)
{
    long sign=1,value=0;if(*p=='-'){sign=-1;++p;}
    if(!*p)return -1000;
    while(*p){if(*p<'0'||*p>'9')return -1000;value=value*10+*p++-'0';}
    return sign*value;
}
int harness_main(long argc,char **argv)
{
    if(argc!=3)return 97;
    mode=number(argv[1]);opened_fd=number(argv[2]);active_fd=opened_fd;
    if(mode<0||mode>9||opened_fd< -13||opened_fd>7)return 96;
    /* SETUP */
    static const char *phases[]={"pid1","kernel-identity","machine-tb371fc",
        "signature-enforcement","module-sha256","early-suppliers",
        "unsigned-module-rejection","signed-module-live","passed-tb371fc"};
    static const long values[]={1,1,1,1,84,6,-129,1,84};
    unsigned count=(mode==3||mode==4||mode==5)?1:9;
    for(unsigned i=0;i<count;++i)event(phases[i],1,values[i]);
    char line[512];char *out=append(line,"META");
    long metadata[]={mode,opened_fd,kmsg,active_fd,fcntl_calls,close_calls,last_closed,
        kmsg_calls,rate_count,stored_count,dropped,interrupted,stdout_calls,
        (long)stdout_used,violations};
    for(unsigned i=0;i<sizeof(metadata)/sizeof(metadata[0]);++i){
        *out++=' ';out=decimal(out,metadata[i]);
    }
    *out++='\n';real_write(line,(unsigned long)(out-line));
    for(long i=0;i<kmsg_calls;++i)report_hex("ATTEMPT ",attempts[i],attempt_sizes[i]);
    for(long i=0;i<stored_count;++i)report_hex("RECORD ",records[i],record_sizes[i]);
    report_hex("STDOUT ",stdout_bytes,stdout_used);
    return violations?95:0;
}
__asm__(".global _start\n"
        ".type _start,%function\n"
        "_start:\n"
        "mov x29,xzr\n"
        "mov x30,xzr\n"
        "ldr x0,[sp]\n"
        "add x1,sp,#8\n"
        "bl harness_main\n"
        "mov x8,#93\n"
        "svc #0\n");
'''


def require(ok,message):
    if not ok:raise ValueError(message)


def fragment(source,start,end):
    require(source.count(start)==source.count(end)==1,"unique actual C boundaries required")
    left=source.index(start);right=source.index(end,left)
    require(right>left,"ordered actual C boundaries required")
    return source[left:right]


def harness_source(source,is_new):
    types=source[:source.index("struct payload_row")]
    syscall=fragment(source,"static long syscall6(","#define S0")
    memory=fragment(source,"void *memset(","static usize length(")
    emitter=fragment(source,"static long kmsg=-1;","static void sleep_ms(")
    require(("static void own_kmsg(" in emitter)==is_new,"actual old/new emitter generation differs")
    setup="own_kmsg(opened_fd);" if is_new else "kmsg=opened_fd;"
    # These are the unchanged bytes from the input C, not a reimplementation.
    text=types+syscall+memory+STUB+emitter+REPORT.replace("/* SETUP */",setup)
    return text,{"types":types,"syscall":syscall,"memory":memory,"emitter":emitter}


def parse_output(raw):
    lines=raw.decode("ascii").splitlines()
    require(lines and lines[0].startswith("META "),"actual harness metadata required")
    keys=("mode","opened_fd","kmsg","active_fd","fcntl_calls","close_calls","last_closed",
          "kmsg_calls","rate_count","stored_count","dropped","interrupted",
          "stdout_calls","stdout_used","violations")
    values=[int(v) for v in lines.pop(0)[5:].split()]
    require(len(values)==len(keys),"exact harness metadata fields required")
    result=dict(zip(keys,values));result["attempts"]=[];result["records"]=[]
    stdout=None
    for line in lines:
        kind,sep,encoded=line.partition(" ")
        require(sep and kind in ("ATTEMPT","RECORD","STDOUT")
             and re.fullmatch("(?:[0-9a-f]{2})*",encoded),"bounded harness record syntax differs")
        value=bytes.fromhex(encoded)
        if kind=="STDOUT":
            require(stdout is None,"one stdout capture required");stdout=value
        else:result["attempts" if kind=="ATTEMPT" else "records"].append(value)
    require(stdout is not None and len(stdout)==result["stdout_used"],"stdout capture size differs")
    require(len(result["attempts"])==result["kmsg_calls"] and
            len(result["records"])==result["stored_count"] and result["violations"]==0,
            "actual syscall capture count/contract differs")
    result["stdout"]=stdout
    return result


def body(phase,value):
    return ('TB371FC_FRESH_MINIMAL_V1 {"phase":"'+phase+
            '","passed":true,"value":'+str(value)+'}\n').encode()


def ledger_observation(ledger_module,records):
    ledger=ledger_module.MarkerLedger("tb371fc",6)
    for raw in records:
        message=raw[3:] if raw.startswith(b"<6>") else raw
        # A captured full record is sufficient. A partial record is not completed
        # synthetically by this test; it remains missing from the actual ledger.
        if message.endswith(b"\n"):ledger.feed(message)
    return {"complete":ledger.complete,"markers":ledger.rows,"duplicates":ledger.duplicates}


def assert_case(label,observed,ledger_module):
    expected=[body(*row) for row in PHASES]
    full=[b"<6>"+row for row in expected]
    gate=ledger_observation(ledger_module,observed["records"])
    require(observed["violations"]==0,label+": unexpected syscall")
    if label=="old-burst-fd0":
        require(observed["kmsg_calls"]==18 and observed["stored_count"]==10
                and observed["dropped"]==8 and observed["records"]==sum(
                    ([b"<6>",value] for value in expected[:5]),[]),
                "old actual C must reproduce five markers plus five empty priority records")
        require(not gate["complete"] and len(gate["markers"])==5,"old actual C unexpectedly completed")
    elif label=="new-eintr-after-admission":
        require(observed["kmsg_calls"]==10 and observed["rate_count"]==10
                and observed["interrupted"]==1 and observed["dropped"]==0
                and observed["attempts"][:2]==[full[0],full[0]]
                and observed["records"]==full and gate["complete"],
                "EINTR must retry the identical whole record")
    elif label=="new-two-eintr-budget-exhausted":
        require(observed["kmsg_calls"]==11 and observed["rate_count"]==11
                and observed["interrupted"]==2 and observed["dropped"]==1
                and observed["attempts"][:3]==[full[0]]*3
                and observed["records"]==full[:8]
                and not gate["complete"] and len(gate["markers"])==8,
                "full successful syscall returns after exhaustion must not imply ledger success")
    elif label in ("new-short","new-zero","new-error"):
        require(observed["kmsg_calls"]==1 and observed["attempts"]==[full[0]],
                "short/zero/error must not retry a full record or append a suffix")
        wanted=[full[0][:len(full[0])//2]] if label=="new-short" else []
        require(observed["records"]==wanted and not gate["complete"] and not gate["markers"],
                "short/zero/error must not become an accepted complete marker")
    elif label.startswith("new-dup-failure"):
        require(observed["kmsg"]==-1 and observed["fcntl_calls"]==1
                and observed["close_calls"]==1 and observed["last_closed"]==observed["opened_fd"]
                and observed["kmsg_calls"]==0 and not gate["complete"],
                "dup failure must close only the newly opened low fd and disable kmsg")
    elif label=="new-open-failure":
        require(observed["kmsg"]==-1 and observed["fcntl_calls"]==observed["close_calls"]==0
                and observed["kmsg_calls"]==0 and not gate["complete"],
                "failed open must not duplicate or close any descriptor")
    else:
        require(observed["kmsg_calls"]==observed["rate_count"]==9 and
                observed["stored_count"]==9 and observed["dropped"]==0 and
                observed["records"]==full and gate["complete"] and len(gate["markers"])==9,
                label+": nine full records must fit the unchanged ten-record bucket")
        if label=="new-stdout-partial":
            require(observed["stdout"]==b"".join(expected) and observed["stdout_calls"]>9,
                    "stdout stream must preserve partial-write and EINTR behavior without priority prefixes")
        else:require(observed["stdout"]==b"",label+": stdout must be unavailable")
        if observed["opened_fd"] in (0,1,2):
            expected_fcntls=2 if label=="new-dup-eintr" else 1
            require(observed["kmsg"]==9 and observed["fcntl_calls"]==expected_fcntls
                    and observed["close_calls"]==1 and observed["last_closed"]==observed["opened_fd"],
                    "low fd ownership transfer differs")
        else:
            require(observed["kmsg"]==observed["opened_fd"]==7 and
                    observed["fcntl_calls"]==observed["close_calls"]==0,
                    "an already private descriptor must remain unchanged")
    return gate


CASES=[
 ("old-burst-fd0","old",0,0),
 ("new-burst-fd0","new",0,0),("new-burst-fd1","new",0,1),
 ("new-burst-fd2","new",0,2),("new-burst-fd7","new",0,7),
 ("new-eintr-after-admission","new",1,0),
 ("new-two-eintr-budget-exhausted","new",2,0),
 ("new-short","new",3,0),("new-zero","new",4,0),("new-error","new",5,0),
 ("new-dup-failure-fd0","new",6,0),("new-dup-failure-fd1","new",6,1),
 ("new-dup-failure-fd2","new",6,2),("new-open-failure","new",0,-13),
 ("new-dup-eintr","new",7,1),("new-close-eintr","new",9,2),
 ("new-stdout-partial","new",8,0),
]


def run(args):
    require(Path(__file__).resolve().parent==INPUTS and args.work.parent==B
            and args.work.name.startswith("minimal-record-transport-")
            and not os.path.lexists(args.work),"independent fixed input/output namespace required")
    raw=(OLD_HERE/"build_fresh_minimal_initrd.py").read_bytes()
    require(hashlib.sha256(raw).hexdigest()==OLD_BUILDER_SHA,"old algorithm pin differs")
    spec=importlib.util.spec_from_file_location("record_transport_old_algorithms",OLD_HERE/"build_fresh_minimal_initrd.py")
    m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
    sys.path.insert(0,str(OLD_HERE))
    m.read_payload(OLD_HERE/"hwen_recipe_support.py",m.SUPPORT_SHA)
    v2=m.load(OLD_HERE/"build_native_display_fresh_hwen_media_v2.py",m.V2_SHA,"record_transport_owned_runner")
    restart=m.load(RESTART,RESTART_SHA,"record_transport_current_epoch")
    ledger_module=m.load(LEDGER_SOURCE,LEDGER_SHA,"record_transport_original_ledger")
    os.umask(0o077);args.work.mkdir(mode=0o700)
    record={"schema":SCHEMA,"complete":False,"passed":False,"commands":[],"tests":[],
       "started_utc":v2.utc(),"full_system_guest_executed":False,"initrd_built":False,
       "kernel_recompiled":False,"kernel_resigned":False,"private_key_read":False,
       "prior_guest_internal_fd_or_ratelimit_counter_observed":False,
       "model_scope":"Same-description ten-record burst without time advance; over-budget writes return full length without emission."}
    started=time.monotonic()
    class TestRunner(v2.MediaRunner):
        def checkpoint(self):v2.save(self.work/"transport-result.json",self.record)
        def check(self):
            super().check();require(time.monotonic()-started<600,"transport regression deadline reached")
    runner=TestRunner(args.work,record);runner.install()
    runner.env["PATH"]="/usr/lib/llvm-19/bin:/usr/sbin:/usr/bin:/sbin:/bin"
    runner.env["TMPDIR"]=str(B/"tmp")
    tracked={}
    def track(path,wanted=None):
        raw,entry=m.read_payload(path,wanted)
        require(str(path) not in tracked or tracked[str(path)]==entry,"regression input changed")
        tracked[str(path)]=entry;return raw
    try:
        record["recipe"]=m.pid(track(Path(__file__)))
        for path,wanted in ((OLD_HERE/"build_fresh_minimal_initrd.py",OLD_BUILDER_SHA),
             (OLD_HERE/"hwen_recipe_support.py",m.SUPPORT_SHA),
             (OLD_HERE/"build_native_display_fresh_hwen_media_v2.py",m.V2_SHA),
             (RESTART,RESTART_SHA),(LEDGER_SOURCE,LEDGER_SHA)):
            track(path,wanted)
        for path,wanted in m.TOOL_IDS.items():track(Path(path),wanted)
        host=json.loads(track(restart.HOST,restart.HOST_SHA))
        before_epoch=restart.validate_host_snapshot(host,restart.live_epoch())
        before_python=restart.loaded_python_elfs()
        record["current_epoch"]=before_epoch;record["current_python_mapped_elfs"]=before_python
        headers={name:track(KERNEL_SOURCE/name,{"bytes":size,"sha256":sha}).decode()
                 for name,(size,sha) in CONSTANTS.items()}
        require("#define __NR3264_fcntl 25" in headers["include/uapi/asm-generic/unistd.h"]
                and "#define __NR_fcntl __NR3264_fcntl" in headers["include/uapi/asm-generic/unistd.h"]
                and re.search(r"#define F_LINUX_SPECIFIC_BASE\s+1024\b",headers["include/uapi/asm-generic/fcntl.h"])
                and re.search(r"#define F_DUPFD_CLOEXEC\s+\(F_LINUX_SPECIFIC_BASE \+ 6\)",headers["include/uapi/linux/fcntl.h"]),
                "sealed AArch64 fcntl/F_DUPFD_CLOEXEC constants differ")
        payload_header=track(B/"fresh-minimal-initrd-03-1c9330/fresh_minimal_payloads.h",
            {"bytes":16557,"sha256":"999b5fa8bd907b7fce4cd53043481e754b3044322b3644c2e988bcd79b122fa6"})
        require(b"#define SUPPLIER_COUNT 6\n" in payload_header,"actual minimal03 supplier count differs")
        old=track(OLD_HERE/"fresh_minimal_init.c",OLD_C_SHA).decode()
        new=track(INPUTS/"fresh_minimal_record_init.c",NEW_C_SHA).decode()
        record["extraction"]={}
        binaries={}
        for name,source,is_new in (("old",old,False),("new",new,True)):
            text,fragments=harness_source(source,is_new)
            path=args.work/(name+"-actual-emitter.c")
            with path.open("x") as f:f.write(text)
            record["extraction"][name]={"source":m.pid(source.encode()),"generated_harness":m.pid(text.encode()),
                 "unchanged_fragments":{k:m.pid(v.encode()) for k,v in fragments.items()}}
            binary=args.work/(name+"-actual-emitter")
            runner.run("compile-"+name,["/usr/lib/llvm-19/bin/clang","--target=aarch64-linux-gnu",
                "-std=c11","-O2","-ffreestanding","-fno-builtin","-fno-stack-protector","-fno-pic",
                "-fno-pie","-nostdlib","-static","-fuse-ld=lld",
                "-Wl,-e,_start,--build-id=none,-z,noexecstack","-Wall","-Wextra","-Werror",
                str(path),"-o",str(binary)],timeout=120)
            binary_raw,_=m.read_payload(binary,limit=1024**2)
            record["extraction"][name]["binary"]={**m.pid(binary_raw),**m.static_aarch64_elf(binary_raw)}
            binaries[name]=binary
        for label,variant,mode,fd in CASES:
            raw=runner.run(label,["/usr/bin/qemu-aarch64",str(binaries[variant]),str(mode),str(fd)],
                           timeout=30,output_limit=1024**2)
            observed=parse_output(raw);gate=assert_case(label,observed,ledger_module)
            encoded={k:([v.hex() for v in value] if isinstance(value,list) else
                       value.hex() if isinstance(value,bytes) else value)
                     for k,value in observed.items()}
            record["tests"].append({"name":label,"passed":True,"actual_syscalls":encoded,"ledger":gate})
            runner.checkpoint();print("TRANSPORT_CASE",label,"PASS",flush=True)
        require(len(record["tests"])==17 and all(x["passed"] for x in record["tests"]),
                "all actual C transport cases required")
        require(restart.validate_host_snapshot(host,restart.live_epoch())==before_epoch
                and restart.loaded_python_elfs()==before_python,"regression current epoch/ELF binding changed")
        for path,wanted in tracked.items():
            runner.check();_,now=m.read_payload(Path(path),wanted["identity"])
            require(now==wanted,"regression public input changed")
        require(len(record["commands"])==19 and all(c.get("exit_code")==0 and
                c.get("child_reaped") is True for c in record["commands"]),"all actual children must exit and be reaped")
        record.update(complete=True,passed=True,test_count=17,public_inputs=tracked,
                      public_inputs_unchanged=True,current_epoch_unchanged=True,
                      current_python_mapped_elfs_unchanged=True,
                      full_system_guest_qualification=False,
                      interpretation="Actual old C reproduces five markers under the explicit ten-record model; actual new C emits nine whole records when stdout is unavailable. This is transport regression, not guest signature or supplier acceptance.")
    except BaseException as error:
        record["error"]=repr(error);raise
    finally:
        record["finished_utc"]=v2.utc();runner.close();runner.checkpoint()
    return record


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work",type=Path,required=True)
    run(parser.parse_args())
