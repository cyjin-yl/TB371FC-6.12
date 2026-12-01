#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""CT102-only, four-public-file HWEN continuation export. Development and tests stay in Docker.

Execution requires five explicit completed build/media/DT and bounded-outer receipt hashes. This script never
copies a directory or a signing key, and never starts a VM. Failed destinations
are retained and cannot be reused.
"""
from __future__ import annotations
import argparse
from contextlib import ExitStack
import hashlib
import json
import os
from pathlib import Path
import re
import selectors
import shutil
import signal
import stat
import subprocess
import time

SOURCE="tb371fc-build-ssd-20261123"
CONSUMER="qemu-tb371fc-dev"
VOLUME=Path("/tank/docker/doescontainer/docker/volumes/qemu-tb371fc-build/_data")
RELATIVE=Path("continue-91bf/hwen-continuation-media-inputs-01")
DESTINATION=VOLUME/RELATIVE
CONSUMER_ROOT=Path("/work")/RELATIVE
REPO="/work/continue-91bf-linux/ktz-sync-repo"
PREP="/work/continue-91bf-linux/hwen-continuation-media-preparation01"
CANDIDATE_RECIPE="/work/continue-91bf-linux/hwen-continuation-preparation01/continue_hwen.py"
CONTINUATION_OUTER_RECIPE="/work/continue-91bf-linux/hwen-continuation-preparation01/run_continuation.py"
MEDIA_RECIPE=PREP+"/build_native_display_hwen_continuation_media.py"
MEDIA_OUTER_RECIPE=PREP+"/run_media.py"
MEDIA_OUTER_ID={'bytes': 42186, 'sha256': '63bde2a6a308fead4749faee9a7ff55a93e9ebb31cc7dea9e277a6566de90c3d'}
KERNEL="/build-hwen-91bf/r7-rpmh-clock-display-hwen-continuation-91bf-01"
MEDIA="/build-hwen-91bf/native-display-hwen-continuation-media-91bf-01"
DTWORK="/build-hwen-91bf/native-display-hwen-dt-91bf-01"
FILES={"image":KERNEL+"/artifacts/Image","initrd":MEDIA+"/initramfs-native-display.img",
       "rootfs":MEDIA+"/fedora45-native-display.ext4",
       "dtb":DTWORK+"/board-model-geni-console-rpmh-cx-hwen-v1.dtb"}
NAMES={"image":"Image","initrd":"initramfs-native-display-hwen-continuation.img",
       "rootfs":"fedora45-native-display-hwen-continuation.ext4","dtb":"board-model-geni-console-rpmh-cx-hwen-v1.dtb"}
RECEIPTS={"kernel-build.json":KERNEL+"/build-result.json",
          "media-result.json":MEDIA+"/media-result.json","runtime-dt.json":DTWORK+"/dt-result.json",
          "continuation-build-wrapper.json":"/build-hwen-91bf/hwen-continuation01-wrapper-result.json",
          "media-wrapper.json":"/build-hwen-91bf/hwen-continuation-media01-wrapper-result.json"}
PINS={"candidate":"9bba36d7f58e1ad94b335416206f32ed62b1ec0a4dea40e43c49013861917b3e",
      "dt":"0e5f3d209c2429460d67ae79ab8d30a598a2430fa72a321ca6a93274b9fb0c98",
      "support":"9a030900a6cfa5903c2801b7465ea716b6032e5880b9f2fc434b607e8fc2a81e",
      "media":"1fa12bd965446c71de7a94537f2a682f5e2b0fd36dd6dd7a8c1b90ac1941582d",
      "continuation_outer":"c704f289544caf167fda77d6bc61bff27541bf8fb99deea48e6b54a42f8df634",
      "media_outer":MEDIA_OUTER_ID["sha256"]}
INSPECT_FORMAT='{"Id":{{json .Id}},"Name":{{json .Name}},"Running":{{json .State.Running}},"Pid":{{json .State.Pid}},"StartedAt":{{json .State.StartedAt}},"Mounts":{{json .Mounts}}}'
SCHEMA="tb371fc-four-public-hwen-continuation-export-v1"
def require(ok,message):
    if not ok:raise ValueError(message)
def sha(raw):return hashlib.sha256(raw).hexdigest()
def stamp(path):
    s=Path(path).lstat()
    return {k:getattr(s,k) for k in ("st_dev","st_ino","st_mode","st_uid","st_gid","st_nlink","st_size","st_mtime_ns","st_ctime_ns")}
def digest(value):
    require(isinstance(value,str) and re.fullmatch("[0-9a-f]{64}",value),"explicit lowercase SHA256 required")
    return value
def mounts_for(rows):
    require(len(rows)==2,"exactly two inspected containers required")
    result={r["Name"].lstrip("/"):r for r in rows}
    require(set(result)=={SOURCE,CONSUMER},"inspected container names differ")
    for row in result.values():
        require(row["Running"] is True and type(row["Pid"]) is int and row["Pid"]>1
                and re.fullmatch("[0-9a-f]{64}",row["Id"]),"running immutable container identities required")
    source,consumer=result[SOURCE],result[CONSUMER]
    for path in FILES.values():
        require(not any(Path(path).is_relative_to(Path(m["Destination"])) for m in source["Mounts"]),
                "source /build path is overridden by a mount")
    def covering(path):
        return [m for m in consumer["Mounts"] if path.is_relative_to(Path(m["Destination"]))]
    for name in (*NAMES.values(),*RECEIPTS,"export-result.json"):
        hits=covering(CONSUMER_ROOT/name)
        require(len(hits)==1 and hits[0]["Destination"]=="/work"
                and hits[0]["Type"]=="volume" and hits[0].get("Name")=="qemu-tb371fc-build"
                and hits[0]["Source"]==str(VOLUME) and hits[0]["RW"] is True,
                "consumer volume mapping differs or is shadowed")
    return result
def fresh_destination():
    require(DESTINATION.parent.is_dir() and DESTINATION.parent.resolve(strict=True)==DESTINATION.parent
            and not DESTINATION.parent.is_symlink(),"canonical pre-existing export parent required")
    require(not os.path.lexists(DESTINATION),"failed/existing export destination cannot be reused")
    require(shutil.disk_usage(DESTINATION.parent).free>=6*1024**3,"six GiB export space required")
    DESTINATION.mkdir(mode=0o700)
def write_new(path,raw):
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
    with os.fdopen(fd,"wb") as f:f.write(raw);f.flush();os.fsync(f.fileno())

WORKER_BODY=r"""
import hashlib,importlib.util,json,os,select,signal,stat,sys
from pathlib import Path

def require(ok,message):
    if not ok:raise ValueError(message)
def stamp(path):
    s=Path(path).lstat()
    return {k:getattr(s,k) for k in ("st_dev","st_ino","st_mode","st_uid","st_gid","st_nlink","st_size","st_mtime_ns","st_ctime_ns")}
def check_lease():
    if select.select([sys.stdin],[],[],0)[0]:
        raise InterruptedError("export owner closed the input lease")
def regular(path,expected=None,stream=False,hash_data=True,check=lambda:None):
    check();path=Path(path)
    require(path.resolve(strict=True)==path,"noncanonical payload path")
    before=stamp(path)
    require(stat.S_ISREG(before["st_mode"]) and before["st_nlink"]==1
            and before["st_uid"]==before["st_gid"]==0,"ordinary root-owned single-link file required")
    if expected is not None:
        require(before==expected["stat"],"source/destination stat changed")
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_CLOEXEC)
    try:
        s=os.fstat(fd)
        require(all(getattr(s,k)==v for k,v in before.items()),"opened inode changed")
        result={"path":str(path),"bytes":s.st_size,"stat":before}
        if hash_data:
            digest=hashlib.sha256();count=0
            with os.fdopen(fd,"rb",closefd=False) as f:
                while True:
                    check();chunk=f.read(1024**2)
                    if not chunk:break
                    count+=len(chunk);require(count<=s.st_size,"source grew during read")
                    digest.update(chunk)
                    if stream:sys.stdout.buffer.write(chunk)
            if stream:sys.stdout.buffer.flush()
            require(count==s.st_size,"short source read")
            result["sha256"]=digest.hexdigest()
            if expected is not None:
                require(result["bytes"]==expected["bytes"] and result["sha256"]==expected["sha256"],"payload identity differs")
        require(stamp(path)==before and all(getattr(os.fstat(fd),k)==v for k,v in before.items()),"input changed during read")
        return result
    finally:os.close(fd)
def small(path,wanted):
    p=Path(path);before=stamp(p)
    require(before["st_size"]<=512*1024,"receipt too large")
    info=regular(p,check=check_lease)
    raw=p.read_bytes()
    require(stamp(p)==before and hashlib.sha256(raw).hexdigest()==wanted==info["sha256"],"receipt pin differs")
    return json.loads(raw),{"path":str(p),**info,"raw_utf8":raw.decode("utf8")}
def load(path,wanted,name):
    require(hashlib.sha256(Path(path).read_bytes()).hexdigest()==wanted,"qualification recipe pin differs")
    spec=importlib.util.spec_from_file_location(name,path);module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    require(hashlib.sha256(Path(path).read_bytes()).hexdigest()==wanted,"qualification recipe changed")
    return module
def admit(packet):
    here=Path(REPO)/"scripts/research/system-kernel/research7-rpmh-clock"
    require(hashlib.sha256((here/"hwen_recipe_support.py").read_bytes()).hexdigest()==PINS["support"],"support pin differs")
    sys.path.insert(0,str(here))
    c=load(Path(CANDIDATE_RECIPE),PINS["candidate"],"export_continuation_candidate")
    d=load(here/"derive_native_hwen_dtb.py",PINS["dt"],"export_dt")
    m=load(Path(MEDIA_RECIPE),PINS["media"],"export_continuation_media")
    outer_source=regular(MEDIA_OUTER_RECIPE,check=check_lease)
    outer_recipe_id={k:outer_source[k] for k in ("path","bytes","sha256")}
    require({k:outer_source[k] for k in ("bytes","sha256")}==MEDIA_OUTER_ID
            and outer_source["sha256"]==PINS["media_outer"],"media outer source pin differs")
    continuation_source=regular(CONTINUATION_OUTER_RECIPE,check=check_lease)
    require({k:continuation_source[k] for k in ("bytes","sha256")}==m.CONTINUATION_OUTER_ID
            and continuation_source["sha256"]==PINS["continuation_outer"],
            "continuation outer source pin differs")
    receipts={}
    for name,path in RECEIPTS.items():
        unused,receipts[name]=small(path,packet[name])
    build,contract=c.qualify_candidate(Path(REPO),Path(KERNEL),packet["kernel-build.json"])
    dt,path=d.qualify_runtime_dtb(Path(REPO),Path(DTWORK),packet["runtime-dt.json"])
    media=json.loads(receipts["media-result.json"]["raw_utf8"])
    require(media.get("complete") is True and media.get("passed") is True,"completed media required")
    m.validate_final(media)
    require(media["recipe"]["sha256"]==PINS["media"] and media["support_recipe"]["sha256"]==PINS["support"]
            and media["source_algorithms"]["sha256"]==m.MEDIA_HELPER_SHA
            and media["source_whitelist"]["sha256"]==m.WHITELIST_SHA,"media recipe/helper lineage differs")
    build_id={"path":RECEIPTS["kernel-build.json"],"bytes":receipts["kernel-build.json"]["bytes"],"sha256":packet["kernel-build.json"]}
    dt_id={"path":RECEIPTS["runtime-dt.json"],"bytes":receipts["runtime-dt.json"]["bytes"],"sha256":packet["runtime-dt.json"]}
    continuation_id={"path":RECEIPTS["continuation-build-wrapper.json"],
                     "bytes":receipts["continuation-build-wrapper.json"]["bytes"],
                     "sha256":packet["continuation-build-wrapper.json"]}
    require(contract["continuation_outer"]==continuation_id
            and media["continuation_outer"]==continuation_id,
            "media and continuation candidate must share the completed bounded outer")
    require(media["runtime_dt_binding"]==m.media_binding(build,build_id,dt,dt_id,continuation_id),
            "paired continuation receipt contract differs")
    media_id={"path":RECEIPTS["media-result.json"],"bytes":receipts["media-result.json"]["bytes"],
              "sha256":packet["media-result.json"]}
    media_outer=json.loads(receipts["media-wrapper.json"]["raw_utf8"])
    m.validate_media_outer(media,media_outer,media_id,outer_recipe_id)
    require(str(path)==FILES["dtb"] and packet["runtime-dt.json"]==m.DT_RECEIPT_SHA,"runtime DT receipt/path differs")
    files={}
    for key,p in FILES.items():
        wanted=media[key]
        require(wanted["path"]==p,"media output path differs")
        actual=regular(p,expected=wanted,check=check_lease)
        files[key]=actual
    require(files["image"]["sha256"]==build["artifacts"]["Image"]["sha256"]
            and files["dtb"]["sha256"]==m.RUNTIME_DTB_ID["sha256"],"candidate/runtime artifact differs")
    return {"files":files,"receipts":receipts,"qualified":True,
            "qualification":{"continuation_outer":continuation_id,
                "media_outer":{"path":RECEIPTS["media-wrapper.json"],
                               "bytes":receipts["media-wrapper.json"]["bytes"],
                               "sha256":packet["media-wrapper.json"]},
                "media_outer_recipe":outer_recipe_id,"both_bounded_outers_qualified":True}}
def work(mode,packet):
    if mode=="source-admit":
        require(set(packet)==set(RECEIPTS),"five explicit receipt pins required")
        return admit(packet)
    if mode=="source-copy":
        require(set(packet)=={"key","expected"} and packet["key"] in FILES,"only four public payloads may be copied")
        require(packet["expected"].get("path")==FILES[packet["key"]],"foreign source identity path")
        return regular(FILES[packet["key"]],expected=packet["expected"],stream=True,check=check_lease)
    if mode=="source-final":
        require(set(packet)=={"files","receipts"} and set(packet["files"])==set(FILES)
                and set(packet["receipts"])==set(RECEIPTS),"final source set differs")
        files={key:regular(path,expected=packet["files"][key],hash_data=False,check=check_lease) for key,path in FILES.items()}
        receipts={}
        for name,path in RECEIPTS.items():
            unused,row=small(path,packet["receipts"][name]["sha256"])
            require(row["stat"]==packet["receipts"][name]["stat"],"source receipt stat changed")
            receipts[name]={k:row[k] for k in ("bytes","sha256","stat")}
        return {"files":files,"receipts":receipts}
    require(mode=="consumer-verify","unknown export worker mode")
    require(set(packet)=={"files","receipts"} and set(packet["files"])==set(FILES)
            and set(packet["receipts"])==set(RECEIPTS),"consumer input set differs")
    root=Path(CONSUMER_ROOT)
    require(root.resolve(strict=True)==root and not root.is_symlink(),"consumer directory aliases")
    require(set(os.listdir(root))==set(NAMES.values())|set(RECEIPTS)|{"export-result.json"},"consumer namespace differs")
    files={}
    for key,name in NAMES.items():
        files[key]=regular(root/name,expected=packet["files"][key],check=check_lease)
    receipts={}
    for name,wanted in packet["receipts"].items():
        unused,row=small(root/name,wanted["sha256"])
        receipts[name]={k:row[k] for k in ("bytes","sha256","stat")}
    return {"files":files,"receipts":receipts}
def worker_main():
    mode,packet=sys.argv[1],json.loads(sys.argv[2])
    pid=os.getpid()
    try:os.setsid()
    except PermissionError:require(os.getpgrp()==pid,"worker does not own its process group")
    start=int(Path("/proc/self/stat").read_text().rsplit(") ",1)[1].split()[19])
    token={"pid":pid,"starttime_ticks":start}
    signal.alarm(30)
    print("HWEN_START "+json.dumps(token),file=sys.stderr,flush=True)
    require(sys.stdin.buffer.readline(16)==b"GO\n","no export ownership handshake")
    signal.alarm(1800)
    result=work(mode,packet)
    if mode!="source-copy":print(json.dumps(result,separators=(",",":")),flush=True)
    print("HWEN_DONE "+json.dumps(dict(token,mode=mode,result=result if mode=="source-copy" else None)),file=sys.stderr,flush=True)
    signal.alarm(0)
if __name__=="__main__":worker_main()
"""

def worker_program():
    constants={"REPO":REPO,"KERNEL":KERNEL,"DTWORK":DTWORK,"FILES":FILES,"NAMES":NAMES,
               "RECEIPTS":RECEIPTS,"PINS":PINS,"CONSUMER_ROOT":str(CONSUMER_ROOT),
               "CANDIDATE_RECIPE":CANDIDATE_RECIPE,"CONTINUATION_OUTER_RECIPE":CONTINUATION_OUTER_RECIPE,
               "MEDIA_RECIPE":MEDIA_RECIPE,"MEDIA_OUTER_RECIPE":MEDIA_OUTER_RECIPE,
               "MEDIA_OUTER_ID":MEDIA_OUTER_ID}
    return "\n".join(k+"="+repr(v) for k,v in constants.items())+"\n"+WORKER_BODY

KILL_WORKER=r"""import json,os,signal,sys
from pathlib import Path
pid,start=map(int,sys.argv[1:])
if pid<=1:raise RuntimeError("invalid owned worker PID")
p=Path("/proc")/str(pid)/"stat"
if p.exists():
 f=p.read_text().rsplit(") ",1)[1].split()
 if int(f[19])!=start or int(f[2])!=pid or int(f[3])!=pid:raise RuntimeError("owned worker identity changed")
 try:os.killpg(pid,signal.SIGKILL)
 except ProcessLookupError:pass
print(json.dumps({"owned_worker_stop_requested":True,"pid":pid}))
"""

class Runner:
    def __init__(self,record,directory=None):
        self.record=record;self.directory=directory;self.cancelled=None;self.deadline=time.monotonic()+7200
    def check(self):
        require(self.cancelled is None,"export interrupted")
        require(time.monotonic()<self.deadline,"total export deadline exceeded")
        if self.directory is not None:
            require(shutil.disk_usage(self.directory).free>=1024**3,"one GiB export floor reached")
    def checkpoint(self):
        if self.directory is None:return
        p=self.directory/"export-result.json";tmp=self.directory/".export-result.json.writing"
        write_new(tmp,(json.dumps(self.record,sort_keys=True,indent=2)+"\n").encode())
        os.replace(tmp,p)
    def _wait_client(self,proc,row,timeout):
        attempt={"called":"Popen.wait","timeout_seconds":timeout}
        row.setdefault("wait_calls",[]).append(attempt)
        try:
            code=proc.wait(timeout=timeout)
        except BaseException as error:
            attempt["error"]=repr(error)
            raise
        attempt["returned_exit_code"]=code
        row.update(exit_code=code,child_reaped=True)

    def _signal_client(self,proc,row,number):
        event={"signal":number}
        row.setdefault("signal_events",[]).append(event)
        if proc.returncode is not None:
            event["result"]="skipped-already-reaped"
            return
        try:
            os.killpg(proc.pid,number)
            event["result"]="sent"
        except ProcessLookupError:
            event["result"]="process-group-gone"

    def _finish_client(self,proc,row,*,kill_only=False):
        errors=[]
        try:
            self._signal_client(proc,row,signal.SIGKILL if kill_only else signal.SIGTERM)
        except BaseException as error:
            errors.append(repr(error))
        try:
            self._wait_client(proc,row,1 if kill_only or proc.returncode is not None else 10)
        except subprocess.TimeoutExpired as error:
            if kill_only:
                errors.append(repr(error))
            else:
                try:
                    self._signal_client(proc,row,signal.SIGKILL)
                except BaseException as signal_error:
                    errors.append(repr(signal_error))
                try:
                    self._wait_client(proc,row,1)
                except BaseException as wait_error:
                    errors.append(repr(wait_error))
        except BaseException as error:
            errors.append(repr(error))
        if errors:
            row["cleanup_error"]="; ".join(errors)
        if row.get("child_reaped") is not True:
            row.update(exit_code=None,child_reaped=False)
            row.setdefault("cleanup_error","owned client was not reaped within bounded waits")

    def remote_stop(self,container,token,row):
        argv=["docker","exec",container,"python3","-B","-c",KILL_WORKER,
              str(token["pid"]),str(token["starttime_ticks"])]
        proc=None
        cleanup={"child_started":False,"child_reaped":False,"exit_code":None}
        row["remote_cleanup"]=cleanup
        try:
            proc=subprocess.Popen(argv,stdout=subprocess.PIPE,stderr=subprocess.PIPE,start_new_session=True)
            cleanup.update(pid=proc.pid,child_started=True)
            out,err=proc.communicate(timeout=15)
            self._wait_client(proc,cleanup,1)
            cleanup.update(stdout=out[:4096].decode(errors="replace"),
                           stderr=err[:4096].decode(errors="replace"))
        except BaseException as error:
            row["remote_cleanup_error"]=repr(error)
            if proc is not None:
                self._finish_client(proc,cleanup,kill_only=True)
        finally:
            if proc is not None:
                for stream in (proc.stdout,proc.stderr):
                    if stream is not None:
                        try:stream.close()
                        except BaseException as error:cleanup.setdefault("cleanup_error",repr(error))
    def run(self,name,argv,*,container=None,copy_name=None,limit=1024**2,timeout=1900):
        self.check()
        require(not any(r["name"]==name for r in self.record["commands"]),"duplicate export phase")
        require(copy_name is None or (self.directory is not None and copy_name in NAMES.values()),"only four exclusive outputs")
        row={"name":name,"argv_sha256":sha(json.dumps(argv,separators=(",",":")).encode()),
             "container":container,"copy_name":copy_name,"child_started":False,"child_reaped":False,"exit_code":None}
        self.record["commands"].append(row);self.checkpoint()
        proc=None;token=None;done=None;go=False;buf={"stdout":bytearray(),"stderr":bytearray()}
        output=self.directory/copy_name if copy_name is not None else None
        try:
            with ExitStack() as stack:
                out=subprocess.PIPE
                if output is not None:
                    fd=os.open(output,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
                    out=stack.enter_context(os.fdopen(fd,"wb"))
                proc=subprocess.Popen(argv,stdin=subprocess.PIPE if container is not None else subprocess.DEVNULL,
                        stdout=out,stderr=subprocess.PIPE,start_new_session=True)
                try:
                    row.update(pid=proc.pid,child_started=True);self.checkpoint()
                    deadline=min(self.deadline,time.monotonic()+timeout)
                    with selectors.DefaultSelector() as poller:
                        poller.register(proc.stderr,selectors.EVENT_READ,"stderr")
                        if output is None:poller.register(proc.stdout,selectors.EVENT_READ,"stdout")
                        while poller.get_map() or proc.poll() is None:
                            self.check()
                            require(time.monotonic()<deadline,"export phase deadline exceeded")
                            if output is not None:require(os.fstat(out.fileno()).st_size<=limit,"copy exceeded expected size")
                            events=poller.select(.1) if poller.get_map() else []
                            if not events and not poller.get_map():time.sleep(.05)
                            for key,unused in events:
                                chunk=os.read(key.fd,65536)
                                if not chunk:poller.unregister(key.fileobj);continue
                                field=key.data;cap=65536 if field=="stderr" else limit
                                kept=chunk[:max(0,cap-len(buf[field]))];buf[field].extend(kept)
                                require(len(kept)==len(chunk),"export command output limit exceeded")
                            if container is not None:
                                lines=bytes(buf["stderr"]).split(b"\n")[:-1]
                                starts=[json.loads(x[len(b"HWEN_START "):]) for x in lines if x.startswith(b"HWEN_START ")]
                                ends=[json.loads(x[len(b"HWEN_DONE "):]) for x in lines if x.startswith(b"HWEN_DONE ")]
                                require(len(starts)<=1 and len(ends)<=1,"duplicate worker markers")
                                if starts and not go:
                                    token=starts[0]
                                    require(set(token)=={"pid","starttime_ticks"} and type(token["pid"]) is int
                                            and token["pid"]>1 and type(token["starttime_ticks"]) is int
                                            and token["starttime_ticks"]>=0,"invalid owned worker identity")
                                    row["remote_start"]=token;self.checkpoint()
                                    proc.stdin.write(b"GO\n");proc.stdin.flush();go=True;row["remote_work_authorized"]=True
                                if ends:done=ends[0]
                        self._wait_client(proc,row,1);self.check()
                    require(proc.returncode==0,"export command failed")
                    if container is not None:
                        require(done is not None and done.get("mode")==argv[-2]
                                and all(done[k]==token[k] for k in token),"remote completion unobserved")
                        row["remote_completion"]=done
                    if output is not None:
                        require(os.fstat(out.fileno()).st_size==limit,"partial payload copy")
                        out.flush();os.fsync(out.fileno())
                except BaseException:
                    row["termination_requested"]=True
                    if proc.stdin is not None:
                        try:proc.stdin.close()
                        except BaseException as close_error:row["stdin_close_error"]=repr(close_error)
                    if container is not None and token is not None:self.remote_stop(container,token,row)
                    self._finish_client(proc,row)
                    raise
                finally:
                    for stream in (proc.stdin,proc.stdout,proc.stderr):
                        if stream is not None:stream.close()
        except BaseException as e:
            row["error"]=repr(e);raise
        finally:
            row["stderr"]=bytes(buf["stderr"]).decode(errors="replace")
            row["stdout_identity"]={"bytes":len(buf["stdout"]),"sha256":sha(buf["stdout"])} if output is None else None
            row["remote_completion_observed"]=done is not None
            if output is not None and output.exists():row["destination_stat"]=stamp(output)
            self.checkpoint()
        return done["result"] if output is not None else bytes(buf["stdout"])

def remote(runner,container,mode,packet,*,copy_name=None,limit=1024**2):
    argv=["docker","exec","-i",container,"python3","-B","-c",worker_program(),mode,
          json.dumps(packet,separators=(",",":"))]
    return runner.run(mode+("-"+packet["key"] if mode=="source-copy" else ""),argv,
                      container=container,copy_name=copy_name,limit=limit)

def verify_completed_phases(record):
    names=["inspect-before","source-admit",*[("source-copy-"+k) for k in FILES],
           "consumer-verify","source-final","inspect-after"]
    require([r["name"] for r in record["commands"]]==names and all(
        r["child_started"] is True and r["child_reaped"] is True and type(r["exit_code"]) is int
        and r["exit_code"]==0 and "error" not in r
        and (r.get("container") is None or (r.get("remote_completion_observed") is True
                                           and r.get("remote_work_authorized") is True))
        for r in record["commands"]),"export phases incomplete")


def terminal_outcome(runner,started):
    pending=set(signal.sigpending()) & {signal.SIGINT,signal.SIGTERM,signal.SIGHUP}
    if runner.cancelled is None and pending:
        runner.cancelled=min(map(int,pending))
    runner.record.update(elapsed_seconds=time.monotonic()-started,cancelled_signal=runner.cancelled)
    if runner.cancelled is not None:
        runner.record.update(complete=False,passed=False)
        runner.record.setdefault("error","export cancelled before terminal receipt seal")
    if time.monotonic()>=runner.deadline:
        runner.record.update(complete=False,passed=False)
        runner.record.setdefault("error","export deadline expired before terminal receipt seal")

def publish_terminal(runner,started,terminal):
    """Publish once after the final cancellation/deadline decision."""
    require(not terminal["sealed"],"terminal export state is already sealed")
    watched={signal.SIGINT,signal.SIGTERM,signal.SIGHUP}
    previous_mask=signal.pthread_sigmask(signal.SIG_BLOCK,watched)
    try:
        terminal_outcome(runner,started)
        require(runner.directory is not None,"no owned export directory was admitted")
        target=runner.directory/"export-result.json"
        before=stamp(target)
        require(stat.S_ISREG(before["st_mode"]) and before["st_nlink"]==1
                and before["st_size"]<=8*1024**2,"bounded owned incomplete receipt required")
        initial=json.loads(target.read_bytes())
        require(stamp(target)==before and initial.get("complete") is False
                and initial.get("passed") is False,"existing receipt must remain incomplete until seal")
        for number in range(1,4):
            state=(runner.record["complete"],runner.record["passed"],
                   runner.cancelled,runner.record.get("error"))
            draft=runner.directory/(".export-result.json.terminal-draft-%02d"%number)
            raw=(json.dumps(runner.record,sort_keys=True,indent=2)+"\n").encode()
            write_new(draft,raw)
            require(stamp(target)==before,"owned incomplete export receipt changed")
            terminal_outcome(runner,started)
            decided=(runner.record["complete"],runner.record["passed"],
                     runner.cancelled,runner.record.get("error"))
            if decided!=state:
                continue
            terminal["sealed"]=True
            os.replace(draft,target)
            terminal["published"]=True
            break
        require(terminal["published"],"terminal export state did not stabilize")
    except BaseException as error:
        runner.record.update(complete=False,passed=False,receipt_write_error=repr(error))
        terminal["sealed"]=True
    finally:
        signal.pthread_sigmask(signal.SIG_SETMASK,previous_mask)
    return terminal["published"]

def export(args):
    require(os.geteuid()==0,"CT root orchestration required")
    os.umask(0o077)
    required={"kernel-build.json":digest(args.build_result_sha256),
              "media-result.json":digest(args.media_result_sha256),"runtime-dt.json":digest(args.dt_result_sha256),
              "continuation-build-wrapper.json":digest(args.continuation_outer_sha256),
              "media-wrapper.json":digest(args.media_outer_sha256)}
    own=Path(__file__);own_stat=stamp(own)
    require(sha(own.read_bytes())==digest(args.recipe_sha256),"export recipe pin differs")
    record={"schema":SCHEMA,"complete":False,"passed":False,"commands":[],"receipt_pins":required,
        "recipe":{"path":str(own),"sha256":args.recipe_sha256},"source_payload_paths":FILES,
        "destination":str(DESTINATION),"consumer_root":str(CONSUMER_ROOT),
        "private_key_read_or_exported":False,"whole_directory_copied":False,"guest_executed":False}
    runner=Runner(record);started=time.monotonic()
    terminal={"sealed":False,"published":False}
    old={}
    def cancel(n,unused):
        if terminal["sealed"]:return
        if runner.cancelled is None:runner.cancelled=n
    for n in (signal.SIGINT,signal.SIGTERM,signal.SIGHUP):old[n]=signal.signal(n,cancel)
    try:
        initial=mounts_for([json.loads(x) for x in runner.run("inspect-before",
                 ["docker","inspect","--format",INSPECT_FORMAT,SOURCE,CONSUMER],timeout=30).splitlines()])
        record["containers_before"]=initial
        fresh_destination();runner.directory=DESTINATION;runner.checkpoint()
        source,consumer=initial[SOURCE]["Id"],initial[CONSUMER]["Id"]
        admitted=json.loads(remote(runner,source,"source-admit",required))
        require(admitted.get("qualified") is True and set(admitted["files"])==set(FILES)
                and set(admitted["receipts"])==set(RECEIPTS),"source admission set differs")
        require(admitted["qualification"]["both_bounded_outers_qualified"] is True,
                "joint bounded-outer admission missing")
        record["qualification"]=admitted["qualification"]
        before=admitted["files"];record["source_before"]=before
        receipt_ids={}
        for name,row in admitted["receipts"].items():
            raw=row["raw_utf8"].encode("utf8")
            require(len(raw)<=512*1024 and len(raw)==row["bytes"] and sha(raw)==required[name],"receipt transport differs")
            write_new(DESTINATION/name,raw)
            receipt_ids[name]={k:row[k] for k in ("bytes","sha256","stat")}
        record["receipt_identities"]=receipt_ids;runner.checkpoint()
        received={}
        for key in FILES:
            result=remote(runner,source,"source-copy",{"key":key,"expected":before[key]},
                          copy_name=NAMES[key],limit=before[key]["bytes"])
            require(result==before[key],"source copy identity/stat differs")
            path=DESTINATION/NAMES[key]
            received[key]={"path":str(path),"bytes":before[key]["bytes"],"sha256":before[key]["sha256"],"stat":stamp(path)}
        verified=json.loads(remote(runner,consumer,"consumer-verify",{"files":received,"receipts":receipt_ids}))
        record["consumer_verified"]=verified
        final=json.loads(remote(runner,source,"source-final",{"files":before,"receipts":receipt_ids}))
        record["source_final"]=final
        for key in FILES:
            require(final["files"][key]["stat"]==before[key]["stat"],"source final stat differs")
            require(verified["files"][key]["stat"]==received[key]["stat"]
                    and verified["files"][key]["sha256"]==before[key]["sha256"],"consumer mapping/hash/stat differs")
        last=mounts_for([json.loads(x) for x in runner.run("inspect-after",
                  ["docker","inspect","--format",INSPECT_FORMAT,source,consumer],timeout=30).splitlines()])
        require(last==initial,"container identity/mounts changed during export")
        record["containers_after"]=last
        require(stamp(own)==own_stat and sha(own.read_bytes())==args.recipe_sha256,"export recipe changed")
        verify_completed_phases(record)
        require(set(os.listdir(DESTINATION))==set(NAMES.values())|set(RECEIPTS)|{"export-result.json"},"export path set differs")
        runner.check();record.update(complete=True,passed=True,source_final_stats_equal=True,
            consumer_namespace_full_hashes_verified=True,exclusive_four_payload_copies=True)
    except BaseException as e:
        record.update(complete=False,passed=False,error=repr(e));raise
    finally:
        publish_terminal(runner,started,terminal)
        for n,handler in old.items():signal.signal(n,handler)
        print(json.dumps(record if runner.directory is None else
              {"complete":record["complete"],"destination":str(DESTINATION),"error":record.get("error"),
               "terminal_receipt_published":terminal["published"],
               "receipt_write_error":record.get("receipt_write_error")}),flush=True)
    require(terminal["published"] and record["passed"],"export did not publish a successful terminal receipt")
    return record

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("build-result-sha256","media-result-sha256","dt-result-sha256",
                 "continuation-outer-sha256","media-outer-sha256","recipe-sha256"):
        p.add_argument("--"+name,required=True)
    export(p.parse_args())
if __name__=="__main__":main()
