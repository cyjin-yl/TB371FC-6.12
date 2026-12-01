#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Build an independent minimal diagnostic initrd from qualified kernel02.

The new C2 qualifier is executed in its original container. All 84 signed
modules enter a fresh archive unchanged. The unsigned negative sample is a
separately named derivative of the new autofs4 payload. This does not create a
Fedora root, load a SELinux policy, run a guest or modify a physical device.
"""
from __future__ import annotations
import argparse
from datetime import datetime, timezone
import gzip
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path, PurePosixPath
import re
import stat
import struct
import sys
import time

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[3]
B = Path("/build-hwen-ssd-91bf")
KERNEL = B / "kernel-build02-1c9330"
DT_INPUTS = B / "minimal-inputs03-1c9330"
SCHEMA = "tb371fc-fresh-minimal-initrd-v1"
RELEASE = "6.12.114-tb371fc-research7-rpmh-clock"
PREFIX = "usr/lib/modules/" + RELEASE + "/"
V2_SHA = "86e6995612ad68b29139651e65f70015660f0b00868471ec1aa956f3ab743ca5"
MAPPER_SHA = "5e1b95eb52d5b0798e806e513cce5ab280f21277761f5f87a20de88b9d388635"
SUPPORT_SHA = "9a030900a6cfa5903c2801b7465ea716b6032e5880b9f2fc434b607e8fc2a81e"
C_SHA = "c4ca75d47bc3dbff2f4365e73ad4d2f6b80977eae1f27596a63928caca03a83d"
PRODUCER_SHA = "64350816cc383e910ff84e1d901b4238f340176da24a954326e8b62877f5543c"
AUTOFS = "kernel/fs/autofs/autofs4.ko"
SUPPLIERS = ("kernel/drivers/regulator/qcom-rpmh-regulator.ko",
             "kernel/drivers/interconnect/qcom/qnoc-sm8250.ko",
             "kernel/drivers/clk/qcom/dispcc-sm8250.ko")
SIGNATURE_MAGIC = b"~Module signature appended~\n"
STAT_KEYS = ("st_dev", "st_ino", "st_mode", "st_nlink", "st_uid", "st_gid",
             "st_size", "st_mtime_ns", "st_ctime_ns")
TOOL_IDS = {
 "/usr/lib/llvm-19/bin/clang": {"bytes":132352,"sha256":"0a3c55936ac43954fbe4914e6e73b577ca9e35e75d89ef13d3e28c187f41ca1a"},
 "/usr/lib/llvm-19/bin/lld": {"bytes":5634096,"sha256":"7a2fd87d82662beac4371a1a21067b37cd4b7d43777aa61c089d85c45f772f6e"},
 "/usr/bin/qemu-aarch64": {"bytes":16661520,"sha256":"73cc2584f119f9e74c85c0a8549dbb6fd104ae3897a06a7500797f9e5b4d0943"}}


def require(value, message):
    if not value:
        raise ValueError(message)


def digest(value):
    require(isinstance(value, str) and re.fullmatch("[0-9a-f]{64}", value), "explicit SHA256 required")
    return value


def pid(raw):
    return {"bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()}


def stamp(path):
    st = path.lstat()
    require(stat.S_ISREG(st.st_mode) and st.st_nlink == 1, "ordinary single-link public file required")
    return {k: getattr(st, k) for k in STAT_KEYS}


def read_payload(path, wanted=None, limit=256*1024**2):
    require(path.is_absolute() and path.resolve(strict=True) == path, "canonical public file required")
    before = stamp(path)
    require(0 <= before["st_size"] <= limit, "bounded public input required")
    with path.open("rb") as stream:
        raw = stream.read(before["st_size"] + 1)
    require(len(raw) == before["st_size"] and stamp(path) == before, "public input changed")
    actual = pid(raw)
    if wanted is not None:
        require(actual["sha256"] == (wanted if isinstance(wanted, str) else wanted["sha256"])
                and (isinstance(wanted, str) or actual["bytes"] == wanted["bytes"]), "public pin differs: " + str(path))
    return raw, {"identity": actual, "stat": before}


def load(path, wanted, name):
    read_payload(path, wanted)
    spec = importlib.util.spec_from_file_location(name, path)
    result = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(result)
    read_payload(path, wanted)
    return result


def qualify_in_control(candidate, build_sha, control):
    """Keep the pinned control namespace available for the qualifier's lazy imports."""
    require(control.is_absolute() and control.resolve(strict=True) == control
            and control.is_dir(), "canonical fresh control namespace required")
    previous = list(sys.path)
    try:
        sys.path.insert(0, str(control))
        return candidate.qualify_candidate(build_sha)
    finally:
        sys.path[:] = previous


def module_path(value):
    p = PurePosixPath(value)
    require(isinstance(value, str) and re.fullmatch(r"kernel/[A-Za-z0-9_./+-]+\.ko", value)
            and str(p) == value and ".." not in p.parts, "canonical staged module path required")
    return value


def unsigned_module(raw):
    require(raw.endswith(SIGNATURE_MAGIC) and len(raw) > len(SIGNATURE_MAGIC)+12, "signed module trailer required")
    footer = raw[-len(SIGNATURE_MAGIC)-12:-len(SIGNATURE_MAGIC)]
    algo, hash_id, kind, signer, key, pad, size = struct.unpack(">BBBBB3sI", footer)
    require((algo, hash_id, kind, signer, key, pad) == (0,0,2,0,0,b"\0\0\0")
            and 0 < size < len(raw)-len(SIGNATURE_MAGIC)-12, "fixed PKCS7 appended signature required")
    prefix = raw[:-len(SIGNATURE_MAGIC)-12-size]
    require(prefix.startswith(b"\x7fELF") and not prefix.endswith(SIGNATURE_MAGIC), "unsigned ELF derivative required")
    return prefix


def elf_modinfo(raw):
    raw = unsigned_module(raw)
    require(len(raw) >= 64 and raw[:7] == b"\x7fELF\x02\x01\x01"
            and struct.unpack_from("<HH",raw,16) == (1,183), "little-endian AArch64 relocatable module required")
    off = struct.unpack_from("<Q",raw,40)[0]
    width, count, names = struct.unpack_from("<HHH",raw,58)
    require(width == 64 and 0 < names < count < 65535 and off+width*count <= len(raw), "bounded ELF section table required")
    def section(i):
        row = struct.unpack_from("<IIQQQQIIQQ",raw,off+i*width)
        require(row[4]+row[5] <= len(raw) or row[1] == 8, "ELF section escapes module")
        return row
    table = section(names)
    strings = raw[table[4]:table[4]+table[5]]
    matches = []
    for i in range(count):
        row = section(i)
        require(row[0] < len(strings), "bad ELF section name")
        end = strings.find(b"\0",row[0])
        require(end >= 0, "unterminated ELF section name")
        if strings[row[0]:end] == b".modinfo":
            require(row[1] == 1, "ordinary modinfo section required")
            matches.append(raw[row[4]:row[4]+row[5]])
    require(len(matches) == 1, "one .modinfo section required")
    fields = {}
    for entry in matches[0].split(b"\0"):
        if not entry:
            continue
        key, sep, value = entry.partition(b"=")
        require(sep, "malformed .modinfo field")
        if key in (b"name", b"depends"):
            fields.setdefault(key.decode("ascii"), []).append(value.decode("ascii"))
    require(len(fields.get("name",[])) == len(fields.get("depends",[])) == 1, "one module name and dependency field required")
    name = fields["name"][0]
    require(re.fullmatch("[A-Za-z0-9_]+",name), "canonical module name required")
    raw_deps = fields["depends"][0].split(",") if fields["depends"][0] else []
    require(all(re.fullmatch("[A-Za-z0-9_-]+",n) for n in raw_deps),
            "canonical module dependency token required")
    # modpost writes dependencies using object basenames (which may contain
    # hyphens); KBUILD_MODNAME and the signed name field use underscores.
    deps = [value.replace("-","_") for value in raw_deps]
    require(len(deps) == len(set(deps)), "duplicate normalized module dependency")
    return name, deps


def closure(graph, roots):
    done, visiting, ordered = set(), set(), []
    def visit(name):
        require(name in graph and name not in visiting, "missing or cyclic dependency")
        if name in done:
            return
        visiting.add(name)
        for dependency in graph[name]:
            visit(dependency)
        visiting.remove(name);done.add(name);ordered.append(name)
    for name in roots:
        visit(name)
    return ordered


def dependency_contract(raw_modules, dep_text):
    names, direct = {}, {}
    for path, raw in raw_modules.items():
        module_path(path)
        name, deps = elf_modinfo(raw)
        require(name == PurePosixPath(path).stem.replace("-","_") and name not in names,
                "module name/path identity differs")
        names[name] = path; direct[path] = deps
    graph = {}
    for path, deps in direct.items():
        require(all(name in names for name in deps), "module dependency missing from 84-cohort")
        graph[path] = [names[name] for name in deps]
    recorded = {}
    for line in dep_text.splitlines():
        path, colon, rest = line.partition(":")
        require(colon and path not in recorded and path in graph, "modules.dep namespace differs")
        deps = rest.split()
        require(len(deps) == len(set(deps)) and all(dep in graph for dep in deps), "modules.dep contains a foreign module")
        recorded[path] = deps
    require(set(recorded) == set(graph), "complete 84-module depmod index required")
    for path in graph:
        require(set(closure(graph,[path])) == set(closure(recorded,[path])),
                "depmod closure differs from signed ELF .modinfo")
    order = closure(graph,SUPPLIERS)
    require(AUTOFS not in order and not graph[AUTOFS], "autofs must remain an independent signature probe")
    return {"source":"signed ELF .modinfo cross-checked against actual new modules.dep",
            "module_count":len(graph),"requested":list(SUPPLIERS),"load_order":order,"graph":graph}


def header(raw_modules, negative, order):
    require(len(raw_modules) == 84 and order and AUTOFS in raw_modules,
            "full qualified cohort and supplier closure required")
    rows = []
    for name, raw in sorted(raw_modules.items()):
        value = pid(raw)
        rows.append("  {%s, %dUL, %s}," % (json.dumps("/"+PREFIX+name),value["bytes"],json.dumps(value["sha256"])))
    bad = pid(negative)
    return ("/* Exact new cohort; generated after the full kernel qualifier. */\n"
        "#define EXPECTED_RELEASE "+json.dumps(RELEASE)+"\n"
        "#define MODULE_COUNT 84\n"
        "static const struct payload_row modules[84]={\n"+"\n".join(rows)+"\n};\n"
        "static const struct payload_row unsigned_autofs={\"/negative/autofs4-unsigned.ko\","
        +str(bad["bytes"])+"UL,"+json.dumps(bad["sha256"])+"};\n"
        "#define AUTOFS_SIGNED_PATH "+json.dumps("/"+PREFIX+AUTOFS)+"\n"
        "#define SUPPLIER_COUNT "+str(len(order))+"\n"
        "static const char *supplier_paths[SUPPLIER_COUNT]={"
        +",".join(json.dumps("/"+PREFIX+x) for x in order)+"};\n").encode()


def cpio_archive(files):
    """One deterministic newc archive, regular files and two explicit devices."""
    entries = {".": (stat.S_IFDIR|0o755,b"",0,0)}
    for name, raw in files.items():
        p = PurePosixPath(name)
        require(not p.is_absolute() and str(p) == name and ".." not in p.parts
                and re.fullmatch(r"[A-Za-z0-9_./+-]+",name), "safe archive member required")
        for parent in p.parents:
            if str(parent) != ".":
                require(str(parent) not in entries or stat.S_ISDIR(entries[str(parent)][0]),
                        "archive parent is a regular file")
                entries.setdefault(str(parent),(stat.S_IFDIR|0o755,b"",0,0))
        require(name not in entries, "file/directory collision")
        entries[name]=(stat.S_IFREG|(0o755 if name=="init" else 0o644),raw,0,0)
    for name in ("dev","proc","sys"):
        entries.setdefault(name,(stat.S_IFDIR|0o755,b"",0,0))
    entries["dev/console"]=(stat.S_IFCHR|0o600,b"",5,1)
    entries["dev/null"]=(stat.S_IFCHR|0o666,b"",1,3)
    out=io.BytesIO()
    for ino,(name,(mode,raw,major,minor)) in enumerate(sorted(entries.items()),1):
        encoded=name.encode()+b"\0"
        fields=(ino,mode,0,0,1,0,len(raw),0,0,major,minor,len(encoded),0)
        out.write(b"070701"+b"".join(("%08x"%n).encode() for n in fields))
        out.write(encoded);out.write(b"\0"*((-out.tell())%4));out.write(raw);out.write(b"\0"*((-out.tell())%4))
    encoded=b"TRAILER!!!\0";fields=(0,0,0,0,1,0,0,0,0,0,0,len(encoded),0)
    out.write(b"070701"+b"".join(("%08x"%n).encode() for n in fields)+encoded)
    out.write(b"\0"*((-out.tell())%512))
    return out.getvalue()


def verify_cpio(raw, files):
    at=0;regular={};seen=set();devices={}
    while True:
        require(raw[at:at+6] == b"070701" and at+110 <= len(raw), "invalid newc header")
        fields=[int(raw[at+6+i*8:at+14+i*8],16) for i in range(13)]
        ino,mode,uid,gid,links,mtime,size,devmaj,devmin,rmaj,rmin,nsize,check=fields
        require(nsize>1 and at+110+nsize<=len(raw), "invalid newc name")
        encoded=raw[at+110:at+110+nsize]
        require(encoded[-1:] == b"\0" and b"\0" not in encoded[:-1], "invalid newc name termination")
        name=encoded[:-1].decode("ascii");at=(at+110+nsize+3)&~3
        require(at+size<=len(raw) and uid==gid==mtime==devmaj==devmin==check==0 and links==1,
                "unexpected archive metadata")
        payload=raw[at:at+size];at=(at+size+3)&~3
        if name=="TRAILER!!!":
            require(not size and not any(raw[at:]), "invalid archive trailer")
            break
        require(name not in seen, "duplicate archive entry");seen.add(name)
        if stat.S_ISREG(mode):
            require(name in files and payload==files[name] and
                    stat.S_IMODE(mode)==(0o755 if name=="init" else 0o644), "archive payload differs")
            regular[name]=pid(payload)
        elif stat.S_ISCHR(mode):
            require(not size, "device with content")
            devices[name]=(rmaj,rmin,stat.S_IMODE(mode))
        else:
            require(stat.S_ISDIR(mode) and not size and stat.S_IMODE(mode)==0o755, "unexpected archive object")
    require(set(regular)==set(files) and devices=={"dev/console":(5,1,0o600),"dev/null":(1,3,0o666)},
            "archive closure differs")
    return {"regular_files":regular,"device_nodes":devices,"entries":len(seen)}


def static_aarch64_elf(raw):
    require(len(raw)>=64 and raw[:7]==b"\x7fELF\x02\x01\x01" and
            struct.unpack_from("<HH",raw,16)==(2,183), "static AArch64 executable required")
    off=struct.unpack_from("<Q",raw,32)[0]
    width,count=struct.unpack_from("<HH",raw,54)
    require(width==56 and off+width*count<=len(raw), "bounded program headers required")
    require(not any(struct.unpack_from("<I",raw,off+i*width)[0] in (2,3) for i in range(count)),
            "no dynamic segment or interpreter allowed")
    return {"machine":"AArch64","static_without_interpreter":True}


def build(args):
    require(args.repo==REPO and REPO.resolve(strict=True)==REPO, "executed recipe repository required")
    require(args.work.is_absolute() and args.work.parent==B
            and args.work.name.startswith("fresh-minimal-initrd-") and not os.path.lexists(args.work),
            "fresh diagnostic output directly under B required")
    digest(args.build_result_sha256)
    read_payload(HERE/"hwen_recipe_support.py",SUPPORT_SHA)
    v2=load(HERE/"build_native_display_fresh_hwen_media_v2.py",V2_SHA,"fresh_minimal_v2_kernel_algorithms")
    mapped=load(HERE/"map_native_display_inputs_v3.py",MAPPER_SHA,"fresh_minimal_mapped_dt")
    os.umask(0o077);args.work.mkdir(mode=0o700)
    record={"schema":SCHEMA,"complete":False,"passed":False,"started_utc":datetime.now(timezone.utc).isoformat(),
            "commands":[],"guest_executed":False,"module_signature_runtime_verified":False,
            "fedora_media_built":False,"selinux_runtime_qualified":False,"physical_device_modified":False,
            "old_boot_acceptance_inherited":False,"private_key_read":False}
    start=time.monotonic()
    class DiagnosticRunner(v2.MediaRunner):
        def checkpoint(self):
            v2.save(self.work/"minimal-result.json",self.record)
        def check(self):
            super().check()
            require(time.monotonic()-start<1200,"minimal construction deadline reached")
    runner=DiagnosticRunner(args.work,record)
    runner.env["PATH"]="/usr/lib/llvm-19/bin:/usr/sbin:/usr/bin:/sbin:/bin"
    runner.env["TMPDIR"]=str(B/"tmp")
    runner.install()
    tracked={}
    def track(path,wanted=None):
        _,value=read_payload(path,wanted)
        if str(path) in tracked:
            require(tracked[str(path)]==value,"public input changed")
        tracked[str(path)]=value
        return value["identity"]
    try:
        record["recipe"]=track(Path(__file__))
        for name,wanted in (("fresh_minimal_init.c",C_SHA),
                            ("build_native_display_fresh_hwen_media_v2.py",V2_SHA),
                            ("map_native_display_inputs_v3.py",MAPPER_SHA),
                            ("hwen_recipe_support.py",SUPPORT_SHA)):
            track(HERE/name,wanted)
        for path,wanted in TOOL_IDS.items():
            track(Path(path),wanted)
        kernel_args=argparse.Namespace(kernel_work=KERNEL,fresh_producer_sha256=PRODUCER_SHA)
        candidate=v2.load_fresh_candidate(kernel_args,track)
        info,contract=qualify_in_control(candidate,args.build_result_sha256,v2.FRESH_CONTROL)
        qualified=v2.module_contract(info,contract,KERNEL)
        record["fresh_kernel_qualification"]=contract
        record["runtime_dt_check"]=mapped.qualify_mapped_runtime_dt(DT_INPUTS,REPO)
        for name,wanted in (("base.dtb",mapped.BASE_ID),(mapped.DT_NAME,mapped.DT_ID),
                            ("dt-result.json",mapped.DT_RECEIPT_ID)):
            track(DT_INPUTS/"runtime-dt"/name,wanted)
        raw_modules={}
        for name in info["expected_module_paths"]:
            runner.check();module_path(name)
            path=KERNEL/v2.BUILD_PREFIX/name
            raw,value=read_payload(path,qualified[name],limit=32*1024**2)
            tracked[str(path)]=value;raw_modules[name]=raw
        require(len(raw_modules)==84 and sum(map(len,raw_modules.values()))<192*1024**2,"bounded exact cohort required")
        dep_path=KERNEL/v2.BUILD_PREFIX/"modules.dep"
        dep_raw,dep_id=read_payload(dep_path,limit=1024**2);tracked[str(dep_path)]=dep_id
        deps=dependency_contract(raw_modules,dep_raw.decode("ascii"))
        record["dependency_contract"]=deps;record["modules_dep"]={"path":str(dep_path),**dep_id["identity"]}
        negative=unsigned_module(raw_modules[AUTOFS])
        require(negative!=raw_modules[AUTOFS],"independent unsigned negative required")
        record["negative_sample"]={"source":AUTOFS,"signed":pid(raw_modules[AUTOFS]),"unsigned":pid(negative),
                                   "derivation":"remove only appended PKCS7 signature and its fixed trailer",
                                   "expected_finit_module_errno":129,"kernel_enforcement_unchanged":True}
        header_raw=header(raw_modules,negative,deps["load_order"])
        header_path=args.work/"fresh_minimal_payloads.h"
        with header_path.open("xb") as stream:stream.write(header_raw)
        record["compiled_payload_header"]=pid(header_raw)
        output=args.work/"init"
        argv=["/usr/lib/llvm-19/bin/clang","--target=aarch64-linux-gnu","-std=c11","-O2","-ffreestanding",
              "-fno-builtin","-fno-stack-protector","-fno-pic","-fno-pie","-nostdlib","-static","-fuse-ld=lld",
              "-Wl,-e,_start,--build-id=none,-z,noexecstack","-Wall","-Wextra","-Werror","-I",str(args.work),
              str(HERE/"fresh_minimal_init.c"),"-o",str(output)]
        runner.run("compile-static-pid1",argv,timeout=120)
        init,init_id=read_payload(output,limit=1024**2)
        record["init"]={**init_id["identity"],**static_aarch64_elf(init)}
        text=runner.run("self-test-aarch64-sha256",["/usr/bin/qemu-aarch64",str(output),"--self-test"],timeout=120)
        require(text==b'TB371FC_FRESH_MINIMAL_V1 {"phase":"sha256-self-test","passed":true,"value":4}\n',
                "actual AArch64 SHA256 self-test failed")
        files={PREFIX+name:raw for name,raw in raw_modules.items()}
        files.update({"init":init,"negative/autofs4-unsigned.ko":negative})
        binding={"schema":SCHEMA,"kernel_build_sha256":args.build_result_sha256,
                 "public_certificate":info["artifacts"]["signing-cert.der"],
                 "source_inventory":info["source_inventory"],"runtime_dtb":mapped.DT_ID,
                 "module_count":84,"fedora_or_selinux_acceptance_inherited":False}
        files["etc/tb371fc-fresh-minimal.json"]=(json.dumps(binding,sort_keys=True,indent=2)+"\n").encode()
        raw=cpio_archive(files)
        require(len(raw)<256*1024**2,"bounded diagnostic archive required")
        archive_check=verify_cpio(raw,files)
        uncompressed=args.work/"initramfs.cpio"
        with uncompressed.open("xb") as stream:stream.write(raw)
        compressed=args.work/"initramfs.cpio.gz"
        with compressed.open("xb") as stream:
            with gzip.GzipFile(filename="",mode="wb",fileobj=stream,mtime=0,compresslevel=6) as z:z.write(raw)
        encoded,_=read_payload(compressed,limit=256*1024**2)
        require(gzip.decompress(encoded)==raw,"new gzip archive readback differs")
        record["archive"]={"uncompressed":pid(raw),"compressed":pid(encoded),"path":str(compressed),
                           "verification":archive_check}
        require(qualify_in_control(candidate,args.build_result_sha256,v2.FRESH_CONTROL)==(info,contract),"kernel changed during packaging")
        require(mapped.qualify_mapped_runtime_dt(DT_INPUTS,REPO)==record["runtime_dt_check"],"runtime DT changed")
        for path,wanted in tracked.items():
            runner.check()
            _,actual=read_payload(Path(path),wanted["identity"])
            require(actual==wanted,"public input changed during construction")
        require([row["name"] for row in record["commands"]]==["compile-static-pid1","self-test-aarch64-sha256"]
                and all(row.get("exit_code")==0 and row.get("child_reaped") is True for row in record["commands"]),
                "both actual child commands must succeed")
        record.update(complete=True,passed=True,module_count=84,kernel_requalified=True,
                      public_inputs_unchanged=True,public_inputs=tracked,
                      kernel_image={"path":str(KERNEL/"artifacts/Image"),**info["artifacts"]["Image"]},
                      runtime_dtb={"path":str(DT_INPUTS/"runtime-dt"/mapped.DT_NAME),**mapped.DT_ID},
                      machine_scopes=["virt-kernel-module-diagnostic","tb371fc-board-model-early-supplier-diagnostic"],
                      mandatory_kernel_arguments=["rdinit=/init","module.sig_enforce=1"],
                      completion_policy="guest writes a machine-specific marker then waits; the owned QMP runner ends that VM")
        runner.check()
    except BaseException as error:
        record.update(complete=False,passed=False,error=repr(error))
        raise
    finally:
        record.update(finished_utc=datetime.now(timezone.utc).isoformat(),elapsed_seconds=time.monotonic()-start)
        runner.close();v2.save(args.work/"minimal-result.json",record)
    return record


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo",type=Path,default=REPO)
    parser.add_argument("--build-result-sha256",required=True)
    parser.add_argument("--work",type=Path,required=True)
    build(parser.parse_args())


if __name__=="__main__":
    main()
