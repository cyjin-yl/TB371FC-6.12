#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Build a new record-logging diagnostic initrd from the sealed kernel02.

The original minimal03 receipt is a fixed historical anchor. The separately
reviewed 4116 restart consumer requalifies that sealed kernel, its sources,
signature/ABI receipts, current tools and current epoch before and after this
construction. The old C/9795 producer are unchanged. Only the new PID1 is
compiled; no kernel is compiled or signed and no full-system guest is run.
"""
from __future__ import annotations
import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
import gzip
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import stat
import sys
import time

B=Path("/build-hwen-ssd-91bf")
INPUTS=B/"minimal-record-inputs01-1c9330"
OLD_HERE=B/"minimal-inputs03-1c9330/repo/scripts/research/system-kernel/research7-rpmh-clock"
OLD_REPO=OLD_HERE.parents[3]
OLD_MINIMAL=B/"fresh-minimal-initrd-03-1c9330/minimal-result.json"
OLD_MINIMAL_ID={"bytes":145827,"sha256":"de7b6850084c5643be192823ce587751e80dcaffe456f5221134bd4724d3fb61"}
OLD_BUILDER_SHA="97951a5fee353e3803bc1349de70062fa2712732e056fd39bc0a2f9e455562f4"
OLD_C_SHA="c4ca75d47bc3dbff2f4365e73ad4d2f6b80977eae1f27596a63928caca03a83d"
C_NAME="fresh_minimal_record_init.c"
C_SHA="ae116c57adc524b9af6e2a0ccc40a3b6993f970085698a96b5e3527ffc2e3781"
RESTART=B/"qualify-restarted-kernel02.py"
RESTART_SHA="4116ca0db386c5f6da4b5ce091e77fd9e5945249b667e11f09b5862b11ce6d88"
KERNEL_SHA="ff6849bfb537b9037d268616b7aabcea254bbd9ca10672068e1e7f1a57a61d68"
TRANSPORT_SOURCE=INPUTS/"run_fresh_minimal_record_transport.py"
TRANSPORT_SHA="f82b1114d5290cbe92efc55aea6a79ce8dc1d29ba4be4cc6edcc30a922b4955e"
TRANSPORT_RESULT=B/"minimal-record-transport-01-1c9330/transport-result.json"
TRANSPORT_ID={"bytes":95829,"sha256":"b627ed1b4e27db7d2dac577af8dedeb8ac2ce373faa3e4db8a23f607c666f6f9"}
SCHEMA="tb371fc-fresh-minimal-record-initrd-v1"
STAT_KEYS=("st_dev","st_ino","st_mode","st_nlink","st_uid","st_gid","st_size","st_mtime_ns","st_ctime_ns")


def require(ok,message):
    if not ok:raise ValueError(message)


def identity(raw):
    return {"bytes":len(raw),"sha256":hashlib.sha256(raw).hexdigest()}


def read_bootstrap(path,wanted):
    require(path.is_absolute() and path.resolve(strict=True)==path,"canonical bootstrap source required")
    before=path.lstat()
    snap={k:getattr(before,k) for k in STAT_KEYS}
    require(stat.S_ISREG(before.st_mode) and before.st_nlink==1 and before.st_uid==0
            and 0<before.st_size<=1024**2,"bounded root-owned ordinary bootstrap source required")
    with path.open("rb") as stream:raw=stream.read(before.st_size+1)
    after=path.lstat()
    require(len(raw)==before.st_size and identity(raw)["sha256"]==wanted and
            {k:getattr(after,k) for k in STAT_KEYS}==snap,"bootstrap source changed")
    return raw,{"identity":identity(raw),"stat":snap}


@contextmanager
def old_namespace():
    previous=list(sys.path)
    try:
        sys.path.insert(0,str(OLD_HERE));yield
    finally:sys.path[:]=previous


def load_context():
    path=OLD_HERE/"build_fresh_minimal_initrd.py"
    raw,before=read_bootstrap(path,OLD_BUILDER_SHA)
    spec=importlib.util.spec_from_file_location("record_initrd_original_algorithms",path)
    m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
    require(read_bootstrap(path,OLD_BUILDER_SHA)==(raw,before),"old algorithms changed during import")
    require(m.C_SHA==OLD_C_SHA and m.REPO==OLD_REPO and
            m.SCHEMA=="tb371fc-fresh-minimal-initrd-v1","old producer/C contract differs")
    with old_namespace():
        m.read_payload(OLD_HERE/"hwen_recipe_support.py",m.SUPPORT_SHA)
        v2=m.load(OLD_HERE/"build_native_display_fresh_hwen_media_v2.py",m.V2_SHA,"record_initrd_media")
        mapped=m.load(OLD_HERE/"map_native_display_inputs_v3.py",m.MAPPER_SHA,"record_initrd_mapped_dt")
        restart=m.load(RESTART,RESTART_SHA,"record_initrd_restart")
    return m,v2,mapped,restart


def validate_current_contract(contract):
    require(contract.get("schema")=="tb371fc-sealed-kernel-after-c2-restart-consumption-v1"
            and contract.get("historical_live_qualification_passed") is False
            and contract.get("historical_process_continuity") is False
            and contract.get("original_producer_reexecuted") is False
            and contract.get("sealed_artifacts_unchanged") is True
            and contract.get("current_consumer_binding_valid") is True
            and contract.get("historical_pure_source_tool_outer_validators_reexecuted") is True
            and contract.get("historical_public_role_bytes_and_full_stat_reverified") is True
            and contract.get("current_tool_bytes_rehashed") is True
            and contract.get("private_key_read") is False and contract.get("guest_executed") is False,
            "explicit sealed-kernel restart consumption contract required")
    require(contract.get("current_epoch") and contract.get("current_tools")
            and contract.get("current_python_mapped_elfs"),"complete current execution binding required")


def validate_anchor(anchor):
    require(anchor.get("schema")=="tb371fc-fresh-minimal-initrd-v1"
            and anchor.get("complete") is True and anchor.get("passed") is True
            and anchor.get("module_count")==84 and anchor.get("kernel_requalified") is True
            and anchor.get("public_inputs_unchanged") is True
            and anchor.get("recipe",{}).get("sha256")==OLD_BUILDER_SHA,
            "original completed minimal03 receipt required")
    require(anchor["negative_sample"]["expected_finit_module_errno"]==129
            and anchor["negative_sample"]["kernel_enforcement_unchanged"] is True
            and len(anchor["dependency_contract"]["load_order"])==6,
            "original signature negative and six-supplier contract required")


def validate_completed(record,anchor,current_contract,producer_sha):
    """Pure new-generation predicate; callers separately pin/recheck every file."""
    validate_anchor(anchor);validate_current_contract(current_contract)
    require(re.fullmatch("[0-9a-f]{64}",producer_sha or ""),"reviewed new producer SHA required")
    require(record.get("schema")==SCHEMA and record.get("complete") is True and
            record.get("passed") is True and record.get("module_count")==84 and
            record.get("sealed_kernel_requalified") is True and
            record.get("public_inputs_unchanged") is True and
            record.get("current_binding_unchanged") is True and
            record.get("recipe",{}).get("sha256")==producer_sha,
            "actual completed new record-initrd producer required")
    require(record.get("historical_live_qualification_passed") is False and
            record.get("historical_process_continuity") is False and
            record.get("original_kernel_producer_reexecuted") is False and
            record.get("kernel_recompiled") is False and record.get("kernel_resigned") is False and
            record.get("private_key_read") is False and record.get("guest_executed") is False and
            record.get("module_signature_runtime_verified") is False and
            record.get("fedora_media_built") is False and record.get("selinux_runtime_qualified") is False and
            record.get("physical_device_modified") is False and record.get("old_boot_acceptance_inherited") is False,
            "new initrd must not inherit a live producer or runtime acceptance")
    require(record.get("anchor_minimal03")=={"path":str(OLD_MINIMAL),"identity":OLD_MINIMAL_ID} and
            record.get("restart_helper")=={"path":str(RESTART),"sha256":RESTART_SHA} and
            record.get("pid1_source")=={"path":str(INPUTS/C_NAME),
               "identity":{"bytes":13368,"sha256":C_SHA}},
            "exact historical anchor/restart helper/new C binding required")
    require(record.get("sealed_kernel_qualification_before")==current_contract and
            record.get("sealed_kernel_qualification_after")==current_contract and
            current_contract["historical_qualification"]==anchor["fresh_kernel_qualification"],
            "producer/current epoch, tools, mapped Python ELFs or sealed kernel changed")
    for key in ("dependency_contract","negative_sample","compiled_payload_header","kernel_image","runtime_dtb"):
        require(record.get(key)==anchor[key],"original sealed payload contract changed: "+key)
    require(record.get("runtime_dt_check")==anchor["runtime_dt_check"],
            "original runtime-DT structure contract changed")
    commands=record.get("commands",[])
    require([r.get("name") for r in commands]==["compile-static-record-pid1","self-test-aarch64-sha256"]
            and all(r.get("child_started") is True and r.get("child_reaped") is True
                    and r.get("exit_code")==0 for r in commands),
            "actual new static PID1 compile and AArch64 self-test required")
    require(record.get("init",{}).get("machine")=="AArch64" and
            record["init"].get("static_without_interpreter") is True and
            record["archive"]["verification"]["regular_files"]["init"]==
                {k:record["init"][k] for k in ("bytes","sha256")},
            "compiled PID1 and verified archive binding differs")
    inputs=record.get("public_inputs")
    require(type(inputs) is dict and inputs and
            inputs[str(INPUTS/C_NAME)]["identity"]==record["pid1_source"]["identity"] and
            inputs[str(OLD_MINIMAL)]["identity"]==OLD_MINIMAL_ID and
            inputs[str(RESTART)]["identity"]["sha256"]==RESTART_SHA and
            inputs[str(OLD_HERE/"fresh_minimal_init.c")]["identity"]["sha256"]==OLD_C_SHA and
            inputs[str(OLD_HERE/"build_fresh_minimal_initrd.py")]["identity"]["sha256"]==OLD_BUILDER_SHA,
            "complete input map must retain the old and new generation identities")
    require(record["transport_regression"]["path"]==str(TRANSPORT_RESULT) and
            inputs[str(TRANSPORT_RESULT)]["identity"]==record["transport_regression"]["identity"] and
            record["transport_regression"]["identity"]==TRANSPORT_ID and
            record["transport_regression"]["test_count"]==17,
            "actual C transport regression binding required")
    return True


def build(args):
    require(Path(__file__).resolve().parent==INPUTS,"fixed new record-initrd source namespace required")
    require(args.work.is_absolute() and args.work.parent==B and
            args.work.name.startswith("fresh-minimal-record-initrd-") and not os.path.lexists(args.work),
            "fresh independent record-initrd output directly under B required")
    require(args.build_result_sha256==KERNEL_SHA,"exact sealed kernel02 receipt required")
    require(args.transport_result_sha256==TRANSPORT_ID["sha256"],"fixed actual completed transport01 receipt required")
    m,v2,mapped,restart=load_context()
    os.umask(0o077);args.work.mkdir(mode=0o700)
    record={"schema":SCHEMA,"complete":False,"passed":False,"started_utc":v2.utc(),"commands":[],
       "guest_executed":False,"module_signature_runtime_verified":False,"fedora_media_built":False,
       "selinux_runtime_qualified":False,"physical_device_modified":False,"old_boot_acceptance_inherited":False,
       "private_key_read":False,"historical_live_qualification_passed":False,
       "historical_process_continuity":False,"original_kernel_producer_reexecuted":False,
       "kernel_recompiled":False,"kernel_resigned":False}
    started=time.monotonic()
    class ConstructionRunner(v2.MediaRunner):
        def checkpoint(self):v2.save(self.work/"minimal-result.json",self.record)
        def check(self):
            super().check();require(time.monotonic()-started<1200,"record-initrd construction deadline reached")
    runner=ConstructionRunner(args.work,record);runner.install()
    runner.env["PATH"]="/usr/lib/llvm-19/bin:/usr/sbin:/usr/bin:/sbin:/bin"
    runner.env["TMPDIR"]=str(B/"tmp")
    tracked={}
    def track(path,wanted=None):
        raw,entry=m.read_payload(path,wanted)
        require(entry["stat"]["st_uid"]==0,"root-owned current public input required")
        require(str(path) not in tracked or tracked[str(path)]==entry,"public input changed")
        tracked[str(path)]=entry;return raw
    try:
        record["recipe"]=identity(track(Path(__file__)))
        record["pid1_source"]={"path":str(INPUTS/C_NAME),"identity":identity(track(INPUTS/C_NAME,C_SHA))}
        for name,wanted in (("build_fresh_minimal_initrd.py",OLD_BUILDER_SHA),
                ("fresh_minimal_init.c",OLD_C_SHA),("build_native_display_fresh_hwen_media_v2.py",m.V2_SHA),
                ("map_native_display_inputs_v3.py",m.MAPPER_SHA),("hwen_recipe_support.py",m.SUPPORT_SHA)):
            track(OLD_HERE/name,wanted)
        track(RESTART,RESTART_SHA);track(TRANSPORT_SOURCE,TRANSPORT_SHA)
        for path,wanted in m.TOOL_IDS.items():track(Path(path),wanted)
        anchor=json.loads(track(OLD_MINIMAL,OLD_MINIMAL_ID));validate_anchor(anchor)
        record["anchor_minimal03"]={"path":str(OLD_MINIMAL),"identity":OLD_MINIMAL_ID}
        record["restart_helper"]={"path":str(RESTART),"sha256":RESTART_SHA}
        candidate=v2.load_fresh_candidate(argparse.Namespace(kernel_work=m.KERNEL,fresh_producer_sha256=m.PRODUCER_SHA),
                  lambda p,w=None:identity(track(p,w)))
        info,contract=restart.qualify(candidate,v2,anchor);validate_current_contract(contract)
        require(contract["historical_qualification"]==anchor["fresh_kernel_qualification"],
                "historical minimal03/kernel02 cohort differs")
        record["sealed_kernel_qualification_before"]=contract
        qualified=v2.module_contract(info,contract["historical_qualification"],m.KERNEL)
        transport=json.loads(track(TRANSPORT_RESULT,TRANSPORT_ID))
        require(transport.get("schema")=="tb371fc-minimal-record-actual-c-transport-regression-v1"
                and transport.get("complete") is True and transport.get("passed") is True
                and transport.get("test_count")==17 and transport.get("public_inputs_unchanged") is True
                and transport.get("current_epoch_unchanged") is True
                and transport.get("current_python_mapped_elfs_unchanged") is True
                and transport.get("recipe",{}).get("sha256")==TRANSPORT_SHA
                and transport.get("initrd_built") is False and transport.get("full_system_guest_executed") is False
                and transport["current_epoch"]==contract["current_epoch"]
                and transport["current_python_mapped_elfs"]==contract["current_python_mapped_elfs"],
                "actual unchanged-epoch C transport regression required")
        require(len(transport.get("tests",[]))==17 and all(t.get("passed") is True for t in transport["tests"])
                and len(transport.get("commands",[]))==19 and all(c.get("child_reaped") is True
                    and c.get("exit_code")==0 for c in transport["commands"])
                and transport["extraction"]["old"]["source"]=={"bytes":12573,"sha256":OLD_C_SHA}
                and transport["extraction"]["new"]["source"]==record["pid1_source"]["identity"],
                "actual old/new C programs and all transport children required")
        for name,old in transport["public_inputs"].items():
            track(Path(name),old["identity"])
            require(tracked[name]==old,"transport input metadata changed")
        record["transport_regression"]={"path":str(TRANSPORT_RESULT),
             "identity":tracked[str(TRANSPORT_RESULT)]["identity"],"test_count":17}
        with old_namespace():
            record["runtime_dt_check"]=mapped.qualify_mapped_runtime_dt(m.DT_INPUTS,OLD_REPO)
        require(record["runtime_dt_check"]==anchor["runtime_dt_check"],"original runtime DT changed")
        for name,wanted in (("base.dtb",mapped.BASE_ID),(mapped.DT_NAME,mapped.DT_ID),
                            ("dt-result.json",mapped.DT_RECEIPT_ID)):
            track(m.DT_INPUTS/"runtime-dt"/name,wanted)
        raw_modules={}
        for name in info["expected_module_paths"]:
            runner.check();m.module_path(name)
            raw_modules[name]=track(m.KERNEL/v2.BUILD_PREFIX/name,qualified[name])
        require(len(raw_modules)==84 and sum(map(len,raw_modules.values()))<192*1024**2,"exact bounded sealed cohort required")
        dep_path=m.KERNEL/v2.BUILD_PREFIX/"modules.dep"
        dep_raw=track(dep_path)
        deps=m.dependency_contract(raw_modules,dep_raw.decode("ascii"))
        require(deps==anchor["dependency_contract"] and len(deps["load_order"])==6,"original six-supplier dependency closure changed")
        record["dependency_contract"]=deps;record["modules_dep"]={"path":str(dep_path),**identity(dep_raw)}
        negative=m.unsigned_module(raw_modules[m.AUTOFS])
        record["negative_sample"]={"source":m.AUTOFS,"signed":identity(raw_modules[m.AUTOFS]),"unsigned":identity(negative),
             "derivation":"remove only appended PKCS7 signature and its fixed trailer",
             "expected_finit_module_errno":129,"kernel_enforcement_unchanged":True}
        require(record["negative_sample"]==anchor["negative_sample"],"original unsigned negative derivative changed")
        header=m.header(raw_modules,negative,deps["load_order"])
        original_header=track(OLD_MINIMAL.parent/"fresh_minimal_payloads.h",anchor["compiled_payload_header"])
        require(header==original_header,"generated payload header differs from minimal03")
        header_path=args.work/"fresh_minimal_payloads.h"
        with header_path.open("xb") as f:f.write(header)
        record["compiled_payload_header"]=identity(track(header_path,anchor["compiled_payload_header"]))
        output=args.work/"init"
        argv=["/usr/lib/llvm-19/bin/clang","--target=aarch64-linux-gnu","-std=c11","-O2","-ffreestanding",
              "-fno-builtin","-fno-stack-protector","-fno-pic","-fno-pie","-nostdlib","-static","-fuse-ld=lld",
              "-Wl,-e,_start,--build-id=none,-z,noexecstack","-Wall","-Wextra","-Werror","-I",str(args.work),
              str(INPUTS/C_NAME),"-o",str(output)]
        runner.run("compile-static-record-pid1",argv,timeout=120)
        init=track(output)
        record["init"]={**identity(init),**m.static_aarch64_elf(init)}
        text=runner.run("self-test-aarch64-sha256",["/usr/bin/qemu-aarch64",str(output),"--self-test"],timeout=120)
        require(text==b'TB371FC_FRESH_MINIMAL_V1 {"phase":"sha256-self-test","passed":true,"value":4}\n',
                "actual AArch64 SHA256 self-test failed")
        files={m.PREFIX+name:raw for name,raw in raw_modules.items()}
        files.update({"init":init,"negative/autofs4-unsigned.ko":negative})
        binding={"schema":SCHEMA,"kernel_build_sha256":KERNEL_SHA,"anchor_minimal03":OLD_MINIMAL_ID,
             "restart_helper_sha256":RESTART_SHA,"diagnostic_pid1_source_sha256":C_SHA,
             "public_certificate":info["artifacts"]["signing-cert.der"],"source_inventory":info["source_inventory"],
             "runtime_dtb":mapped.DT_ID,"module_count":84,"fedora_or_selinux_acceptance_inherited":False}
        files["etc/tb371fc-fresh-minimal.json"]=(json.dumps(binding,sort_keys=True,indent=2)+"\n").encode()
        raw=m.cpio_archive(files);require(len(raw)<256*1024**2,"bounded fresh diagnostic archive required")
        archive_check=m.verify_cpio(raw,files)
        uncompressed=args.work/"initramfs.cpio"
        with uncompressed.open("xb") as f:f.write(raw)
        require(track(uncompressed)==raw,"new uncompressed cpio readback differs")
        compressed=args.work/"initramfs.cpio.gz"
        with compressed.open("xb") as f:
            with gzip.GzipFile(filename="",mode="wb",fileobj=f,mtime=0,compresslevel=6) as z:z.write(raw)
        encoded=track(compressed)
        require(gzip.decompress(encoded)==raw,"new gzip archive readback differs")
        record["archive"]={"uncompressed":identity(raw),"compressed":identity(encoded),"path":str(compressed),
                           "verification":archive_check}
        current_info,current_contract=restart.qualify(candidate,v2,anchor)
        require((current_info,current_contract)==(info,contract),"sealed kernel/current epoch/tools/ELFs changed during construction")
        record["sealed_kernel_qualification_after"]=current_contract
        with old_namespace():
            require(mapped.qualify_mapped_runtime_dt(m.DT_INPUTS,OLD_REPO)==record["runtime_dt_check"],"runtime DT changed")
        for path,wanted in tracked.items():
            runner.check();_,now=m.read_payload(Path(path),wanted["identity"])
            require(now==wanted,"construction input or intermediate changed")
        require([r["name"] for r in record["commands"]]==["compile-static-record-pid1","self-test-aarch64-sha256"]
                and all(r.get("exit_code")==0 and r.get("child_started") is True
                        and r.get("child_reaped") is True for r in record["commands"]),
                "both actual owned construction commands must succeed")
        record.update(complete=True,passed=True,module_count=84,sealed_kernel_requalified=True,
            public_inputs_unchanged=True,public_inputs=tracked,current_binding_unchanged=True,
            kernel_image={"path":str(m.KERNEL/"artifacts/Image"),**info["artifacts"]["Image"]},
            runtime_dtb={"path":str(m.DT_INPUTS/"runtime-dt"/mapped.DT_NAME),**mapped.DT_ID},
            machine_scopes=anchor["machine_scopes"],mandatory_kernel_arguments=["rdinit=/init","module.sig_enforce=1"],
            completion_policy="guest writes all nine original markers then waits; only the owned QMP runner ends the VM")
        validate_completed(record,anchor,contract,record["recipe"]["sha256"])
        runner.check()
    except BaseException as error:
        record.update(complete=False,passed=False,error=repr(error));raise
    finally:
        record["finished_utc"]=v2.utc();record["elapsed_seconds"]=time.monotonic()-started
        runner.close();runner.checkpoint()
    return record


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--build-result-sha256",required=True)
    parser.add_argument("--transport-result-sha256",required=True)
    parser.add_argument("--work",type=Path,required=True)
    build(parser.parse_args())
