#!/usr/bin/env python3
"""Unbound new-SSD tool qualification; five exact public queries, never compile."""
from pathlib import Path
import argparse,datetime,errno,hashlib,importlib.util,json,math,os,re,selectors,shutil,signal,stat,subprocess,sys,time,traceback
sys.dont_write_bytecode=True
ROOT=Path("/build-hwen-ssd-91bf")
PUBLIC=ROOT/"control/public-inputs"
SELF=ROOT/"control/qualify_tools.py"
WORK=ROOT/"tool-qualification01"
RESULT=WORK/"result.json"
OWNED=ROOT/"control/owned_tree.py"
OWNED_ID={"bytes":13904,"sha256":"5769e81824199956c3cda9d1f6be15a47e97191fabe124dbc648b5e1b378edd6"}
MISSING=Path("/work/research5-services/target-sysroot")
ENV={"PATH":"/usr/lib/llvm-19/bin:/usr/sbin:/usr/bin:/sbin:/bin","LC_ALL":"C","TZ":"UTC","PYTHONDONTWRITEBYTECODE":"1"}
KEYS=("st_dev","st_ino","st_mode","st_uid","st_gid","st_nlink","st_size","st_mtime_ns","st_ctime_ns")
QUERIES=[
 ("clang-version",["clang","--version"]),
 ("ld-lld-version",["ld.lld","--version"]),
 ("pahole-version",["pahole","--version"]),
 ("main-cc-include",["clang","--sysroot=/work/research5-services/target-sysroot","-print-file-name=include"]),
 ("compat-cc-include",["clang","--sysroot=/work/research5-services/target-sysroot","--target=arm-linux-gnueabi","-print-file-name=include"])]
HISTORICAL={"clang":"Debian clang version 19.1.7 (3+b1)",
 "ld.lld":"Debian LLD 19.1.7 (compatible with GNU linkers)","pahole":"v1.30"}
BUDGET=600
QUERY_SECONDS=45
OUTPUT_LIMIT=65536
BINARY_LIMIT=256*1024**2
TOTAL_BINARY_READ_LIMIT=512*1024**2

def require(ok,message):
 if not ok:raise ValueError(message)

def utc():return datetime.datetime.now(datetime.timezone.utc).isoformat()

def stamp(path):
 s=Path(path).lstat();return {k:getattr(s,k) for k in KEYS}

def write_new(path,raw):
 fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
 with os.fdopen(fd,"wb") as stream:stream.write(raw);stream.flush();os.fsync(stream.fileno())

def identity(raw,path):
 return {"path":str(path),"bytes":len(raw),"sha256":hashlib.sha256(raw).hexdigest(),"stat":stamp(path)}

class Controller:
 def __init__(self):
  self.deadline_ns=time.monotonic_ns()+BUDGET*10**9
  self.cancelled=None;self.terminal_sealed=False;self.handlers={};self.binary_bytes_read=0
 def install(self):
  def latch(number,unused):
   if not self.terminal_sealed and self.cancelled is None:self.cancelled=number
  self.handlers={n:signal.signal(n,latch) for n in (signal.SIGINT,signal.SIGTERM,signal.SIGHUP)}
 def close(self):
  for n,handler in self.handlers.items():signal.signal(n,handler)
 def check(self):
  require(self.cancelled is None,"probe cancelled")
  require(time.monotonic_ns()<self.deadline_ns,"600 second probe deadline exceeded")

def allowed(path):
 return any(path==base or path.is_relative_to(base) for base in (Path("/usr"),Path("/bin"),Path("/lib")))

def public_resolve(path,kind):
 path=Path(path)
 require(path.is_absolute() and allowed(path),"only /usr /bin /lib tool resources are admitted")
 pending=list(path.parts[1:]);current=Path("/");links=[];seen=set()
 while pending:
  candidate=current/pending.pop(0)
  require(allowed(candidate),"system path left the public allowlist")
  before=stamp(candidate)
  if stat.S_ISLNK(before["st_mode"]):
   require(str(candidate) not in seen and len(links)<40,"system symlink cycle or depth limit")
   seen.add(str(candidate));target=os.readlink(candidate)
   require(stamp(candidate)==before,"system symlink changed during readlink")
   links.append({"path":str(candidate),"target":target,"stat":before})
   target_path=Path(os.path.normpath(target if os.path.isabs(target) else str(candidate.parent/target)))
   require(allowed(target_path),"system symlink target left public roots")
   pending=list(target_path.parts[1:])+pending;current=Path("/")
  else:
   require(not pending or stat.S_ISDIR(before["st_mode"]),"non-directory system path component")
   current=candidate
 before=stamp(current)
 require((stat.S_ISREG(before["st_mode"]) and before["st_mode"]&0o111) if kind=="executable"
         else stat.S_ISDIR(before["st_mode"]),"system resource type differs")
 return {"requested_path":str(path),"canonical_path":str(current),"symlink_chain":links,"stat":before}

def hash_executable(c,path,expected_stat):
 before=stamp(path)
 require(before==expected_stat and 0<before["st_size"]<=BINARY_LIMIT,"ordinary executable size/stat differs")
 require(c.binary_bytes_read+before["st_size"]<=TOTAL_BINARY_READ_LIMIT,"512 MiB total executable read bound")
 digest=hashlib.sha256();fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_CLOEXEC)
 try:
  require({k:getattr(os.fstat(fd),k) for k in KEYS}==before,"opened executable identity changed")
  count=0
  while True:
   c.check();chunk=os.read(fd,1024**2)
   if not chunk:break
   count+=len(chunk);c.binary_bytes_read+=len(chunk)
   require(count<=before["st_size"] and c.binary_bytes_read<=TOTAL_BINARY_READ_LIMIT,"executable grew during bounded hash")
   digest.update(chunk)
  require(count==before["st_size"] and stamp(path)==before
          and {k:getattr(os.fstat(fd),k) for k in KEYS}==before,"executable changed while hashing")
 finally:os.close(fd)
 return {"bytes":count,"sha256":digest.hexdigest()}

def tool_snapshot(c):
 rows={}
 for name in ("clang","ld.lld","pahole"):
  c.check();selected=shutil.which(name,path=ENV["PATH"])
  require(type(selected) is str,"required tool missing from exact PATH")
  row=public_resolve(Path(selected),"executable")
  row.update(name=name,selected_path=selected,PATH=ENV["PATH"])
  row.update(hash_executable(c,Path(row["canonical_path"]),row["stat"]))
  require(public_resolve(Path(selected),"executable")=={k:row[k] for k in ("requested_path","canonical_path","symlink_chain","stat")},
          "tool resolution changed while hashing")
  rows[name]=row
 return rows

def stop_owned(proc,tree,row):
 row["forced_cleanup"]=True
 for number,grace in ((signal.SIGTERM,2),(signal.SIGKILL,1)):
  end=time.monotonic()+grace;sent=set()
  while True:
   tree.signal_current(number,sent);tree.reap_adopted()
   if not tree.root_reaped and tree.root_waitable():
    tree.wait_root(proc,min(1.0,max(.001,end-time.monotonic())))
   if not tree.scan() or time.monotonic()>=end:break
   time.sleep(min(.05,max(0,end-time.monotonic())))
  if not tree.scan():break
 if not tree.root_reaped:tree.wait_root(proc,1)
 tree.reap_adopted()
 row["cleanup_process_tree"]=tree.evidence()

def query(c,record,OwnedTree,name,argv,tool):
 c.check()
 row={"name":name,"argv":argv,"resolved_executable":tool["canonical_path"],
      "started_utc":utc(),"timeout_seconds":QUERY_SECONDS,"output_limit_bytes":OUTPUT_LIMIT,
      "child_started":False,"child_reaped":False,"exit_code":None,"forced_cleanup":False}
 record["commands"].append(row)
 query_started=time.monotonic()
 tree=OwnedTree();proc=None;buffers={"stdout":bytearray(),"stderr":bytearray()};tree.enable()
 try:
  deadline=min(time.monotonic()+QUERY_SECONDS,c.deadline_ns/10**9)
  proc=subprocess.Popen(argv,executable=tool["canonical_path"],cwd=ROOT,env=ENV,stdin=subprocess.DEVNULL,
                        stdout=subprocess.PIPE,stderr=subprocess.PIPE,start_new_session=True)
  try:
   tree.attach(proc);row.update(pid=proc.pid,child_started=True)
   with selectors.DefaultSelector() as poller:
    for key,stream in (("stdout",proc.stdout),("stderr",proc.stderr)):
     poller.register(stream,selectors.EVENT_READ,data=key)
    while True:
     c.check();require(time.monotonic()<deadline,"45 second tool query deadline exceeded")
     tree.scan()
     if tree.root_waitable():
      require(not [x for x in tree.scan() if x["pid"]!=proc.pid],"query exited with an owned descendant")
     else:tree.reap_adopted()
     if not poller.get_map() and tree.root_waitable():break
     if poller.get_map():
      for key,unused in poller.select(min(.1,max(0,deadline-time.monotonic()))):
       size=OUTPUT_LIMIT-sum(map(len,buffers.values()))
       chunk=os.read(key.fd,min(16384,size+1))
       if not chunk:poller.unregister(key.fileobj);continue
       buffers[key.data].extend(chunk[:size])
       require(len(chunk)<=size,"query output exceeded the combined 64 KiB cap")
     else:time.sleep(min(.02,max(0,deadline-time.monotonic())))
   require(tree.wait_root(proc,1),"normal bounded query wait failed")
   c.check()
   require(proc.returncode==0 and not tree.scan(),"query failed or owned descendants remained")
  except BaseException:
   try:stop_owned(proc,tree,row)
   except BaseException as cleanup_error:row["cleanup_error"]=repr(cleanup_error)
   raise
  finally:
   for stream in (proc.stdout,proc.stderr):stream.close()
   try:row["process_tree"]=tree.evidence()
   except BaseException as error:row["process_tree_error"]=repr(error)
   row.update(exit_code=proc.returncode,child_reaped=tree.root_reaped)
   if tree.root_reaped:
    try:os.waitpid(proc.pid,os.WNOHANG);row["already_reaped_ECHILD"]=False
    except ChildProcessError:row["already_reaped_ECHILD"]=True
   else:row["already_reaped_ECHILD"]=False
 except BaseException as error:
  row["error"]=repr(error);raise
 finally:
  try:tree.close()
  except BaseException as error:row["tree_close_error"]=repr(error)
  row["finished_utc"]=utc();row["elapsed_seconds"]=time.monotonic()-query_started
  for stream,b in buffers.items():
   raw=bytes(b);path=WORK/(name+"."+stream)
   write_new(path,raw)
   row[stream]={"path":str(path),"bytes":len(raw),"sha256":hashlib.sha256(raw).hexdigest(),
                "text":raw.decode("utf-8",errors="replace")}
 require(row["child_reaped"] is True and row["already_reaped_ECHILD"] is True
         and not row["forced_cleanup"] and "error" not in row and "tree_close_error" not in row
         and row["process_tree"]["remaining_owned"]==[] and row["process_tree"]["open_owned_pidfd_count"]==0
         and row["process_tree"]["pidfd_errors"]==[] and row["process_tree"]["scan_errors"]==[],
         "query actual ownership/FD closure failed")
 life=row["process_tree"]["pidfd_lifecycle"]
 require(life["owned_opened"]==life["owned_closed"]==row["process_tree"]["historical_node_count"]
         and life["retired_on_poll_exit"]+life["retired_after_actual_wait"]==life["owned_closed"]
         and life["closed_at_finalization"]==0,"query pidfd retirement accounting differs")
 return bytes(buffers["stdout"]).decode("utf-8",errors="strict")

def publish_producer(record, runner, started):
    """Same private-draft publication order as reviewed outer03; no success rewrite."""
    watched = {signal.SIGINT, signal.SIGTERM, signal.SIGHUP}
    old_mask = signal.pthread_sigmask(signal.SIG_BLOCK, watched)
    target = WORK / "result.json"
    published = False
    def outcome():
        pending = set(signal.sigpending()) & watched
        if runner.cancelled is None and pending:
            runner.cancelled = min(map(int, pending))
        record.update(finished_utc=utc(), elapsed_seconds=time.monotonic()-started,
                      cancelled_signal=runner.cancelled)
        if runner.cancelled is not None or time.monotonic_ns() >= runner.deadline_ns:
            record.update(complete=False, passed=False)
            record.setdefault("error", "cancelled or deadline expired before producer seal")
    try:
        before = stamp(target)
        outcome()
        for number in range(1, 4):
            state = (record["complete"], record["passed"], runner.cancelled, record.get("error"))
            draft = target.with_name(target.name + ".terminal-draft-%02d" % number)
            raw = (json.dumps(record, sort_keys=True, indent=2) + "\n").encode()
            fd = os.open(draft, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
            with os.fdopen(fd, "wb") as stream:
                stream.write(raw); stream.flush(); os.fsync(stream.fileno())
            require(stamp(target) == before, "owned producer checkpoint changed")
            outcome()
            if state != (record["complete"], record["passed"], runner.cancelled, record.get("error")):
                continue
            runner.terminal_sealed = True
            os.replace(draft, target)
            published = True
            break
        require(published, "producer terminal state did not stabilize")
    except BaseException as error:
        record.update(complete=False, passed=False, receipt_write_error=repr(error))
        runner.terminal_sealed = True
    finally:
        signal.pthread_sigmask(signal.SIG_SETMASK, old_mask)
    return published

# New SSD admission: historical semantics and current tool resources are separate.
SCHEMA="tb371fc-hwen-ssd-tools-qualification-v1"
BINDING=None
HISTORY_IDS={
 "admission":{"bytes":47278,"sha256":"8a25cbd8e1b7e1db394176dfffdc77aba87f071894611a8e7db29f39d32af5e7"},
 "parent":{"bytes":10237,"sha256":"5e06d4d4a90a4b3c4c40767425e65bb3d475e1ec5330bdea53a758576e2aae23"},
 "root_review":{"bytes":6476,"sha256":"f862ce2150e8c769d67a94db1de5209a00cea1db57419e8aa6587bbeca603701"},
 "validator_source":{"bytes":138935,"sha256":"8227b6566f4c8c56d38aa9657f5b6e70099f30b7c2fef47266643ebfc041c11c"}}
SOURCE_PAIR={
 "source_inventory":{"bytes":17407395,"sha256":"7a6c83e1e86291a0377a0cf6d5d9725a97fa0221d4c96c957bb4d6c8a50a6105"},
 "config":{"bytes":223595,"sha256":"db7c3c966f87f03a21664282ec2dd284ec53a2d8c5612df97b3e3090e1109381"}}
ROLE_IDS={
 "bpf_makefile":{"bytes":1999,"sha256":"ae1e87573e14afaf6cf62cbd2c56ed1f2361ad510fae63249c3a6bded873e1fd"},
 "compiler_sources":{"bytes":402982,"sha256":"7381cf5be1f4a310fa7cb11ce79da45cf23180f43efd2147c390cdf7b50e64ab"},
 "configuration":SOURCE_PAIR["config"],
 "difference_host":{"bytes":32866,"sha256":"05fa842d6cab361c0dda14fff297c4efa05179c66062206d4a6254f8d3f1e524"},
 "difference_stream":{"bytes":2136347,"sha256":"f72b1431b73f9a22964b2a171c6dabd1dfc5398361f63bb62e07e2a685625ff3"},
 "difference_terminal":{"bytes":58169,"sha256":"3b7eb0b99e76ea61049da0b12902c28318dec92be3a73f54ff5949ccf0efbb41"},
 "partial_host":{"bytes":6339,"sha256":"51735a8ce1ef61d185751b78b08953b63ab3b848e1da646dad0d71aa4cbdb3b2"},
 "partial_scan":{"bytes":2822526,"sha256":"b56b790121f73faf4781f0f2e7c4ad3ae2e4fc6639df9f19c039da76860faef6"},
 "root_kbuild":{"bytes":2573,"sha256":"339b9ec44fce768d901a27e9e697f8bb5c924508cfd2c578c9fe03c50c3c32cd"},
 "source_inventory":SOURCE_PAIR["source_inventory"],
 "tools_probe":{"bytes":29202,"sha256":"33d94ff8c4acf9e00eda0f3012c2fe9e10972b5cafb3a63ecedd43bbe3362bbe"}}
MATCHED_SAMPLES=["samples/"+x+"/Makefile" for x in
 ("auxdisplay","binderfs","cgroup","connector","fanotify","hidraw","landlock",
  "mei","pfsm","seccomp","timers","uhid","vfs","watch_queue","watchdog")]
RESOURCE_POLICY={
 "precreate_disk_admission_bytes":32*1024**3,
 "running_disk_floor_bytes":12*1024**3,
 "new_container_memory_limit_bytes":12*1024**3,
 "container_memory_limit_is_new_policy":True,
 "rootfs_read_only":True,
 "single_writable_bind_target":str(ROOT)}
STABLE_ROOT_KEYS=("st_dev","st_ino","st_mode","st_uid","st_gid")
HISTORY_PATHS={
 "admission":PUBLIC/"compiler-admission-result.json",
 "parent":PUBLIC/"compiler-admission-parent-result.json",
 "root_review":PUBLIC/"compiler-admission-root-review.json",
 "validator_source":PUBLIC/"historical-compiler-validator.py"}
PROVISION_PATH=PUBLIC/"provision-result.json"
BINDING_KEYS={"instance","container_name","ct_root","ssd_root_identity","provision_receipt"}

def id_only(row):
 require(type(row) is dict and type(row.get("bytes")) is int and row["bytes"]>0
         and type(row.get("sha256")) is str and re.fullmatch("[0-9a-f]{64}",row["sha256"]),
         "positive integer size and complete SHA256 required")
 return {k:row[k] for k in ("bytes","sha256")}

def stat_contract(row,kind=None):
 require(type(row) is dict and set(row)==set(KEYS)
         and all(type(row[k]) is int and row[k]>=0 for k in KEYS),"exact nine integer stat fields required")
 if kind=="file":require(stat.S_ISREG(row["st_mode"]) and row["st_nlink"]==1,"single-link ordinary file required")
 if kind=="directory":require(stat.S_ISDIR(row["st_mode"]),"ordinary directory required")
 if kind=="symlink":require(stat.S_ISLNK(row["st_mode"]),"symlink metadata required")
 return row

def descriptor_contract(row,path=None):
 wanted=id_only(row)
 require(type(row.get("path")) is str and Path(row["path"]).is_absolute()
         and str(Path(row["path"]))==row["path"],"canonical-form absolute descriptor path required")
 if path is not None:require(row["path"]==str(path),"fixed descriptor path differs")
 stat_contract(row["stat"],"file")
 require(row["stat"]["st_size"]==wanted["bytes"],"descriptor size/stat differs")
 return wanted

def require_bound():
 require(type(BINDING) is dict and set(BINDING)==BINDING_KEYS,
         "new SSD instance and completed provisioning remain explicitly unbound")
 v=BINDING["instance"]
 require(type(v) is dict and set(v)=={"Id","Pid","StartedAt","Image"}
         and type(v["Id"]) is str and re.fullmatch("[0-9a-f]{64}",v["Id"])
         and type(v["Pid"]) is int and v["Pid"]>0
         and type(v["StartedAt"]) is str and v["StartedAt"].endswith("Z")
         and type(v["Image"]) is str and re.fullmatch("sha256:[0-9a-f]{64}",v["Image"]),
         "complete reviewed new instance required")
 require(type(BINDING["container_name"]) is str and re.fullmatch("[A-Za-z0-9_.-]+",BINDING["container_name"]),
         "explicit reviewed container name required")
 p=BINDING["ct_root"]
 require(type(p) is str and p.startswith("/tank/hot/") and str(Path(p))==p
         and ".." not in Path(p).parts,"explicit canonical-form SSD backing root required")
 root=BINDING["ssd_root_identity"]
 require(type(root) is dict and set(root)==set(STABLE_ROOT_KEYS)
         and all(type(root[k]) is int and root[k]>=0 for k in STABLE_ROOT_KEYS)
         and stat.S_ISDIR(root["st_mode"]),"new namespace root identity required")
 id_only(BINDING["provision_receipt"])
 return BINDING

def completed_record(record,schema,budget):
 require(type(record) is dict and record.get("schema")==schema
         and record.get("complete") is True and record.get("passed") is True
         and record.get("cancelled_signal") is None
         and not record.get("error") and not record.get("receipt_write_error"),
         "completed qualified record required: "+schema)
 t=record.get("elapsed_seconds")
 require(type(t) in (int,float) and math.isfinite(t) and 0<=t<budget,
         "finite actual completion inside its budget required")

PRESERVED_PROVISION_INSTANCES = {'tb371fc-build-ssd-20261123': {'Id': 'c1b39497c162b3d43f2dad1f85ccc8627f88f91df7a4d76def482143178176d9', 'Name': '/tb371fc-build-ssd-20261123', 'Running': True, 'StartedAt': '2026-11-25T18:00:08.385204118Z', 'Pid': 2043602, 'Image': 'sha256:ec92d6b34c6a7e6372d87dc9ef2fd6e8ca8125353fe7d033c676f51cf923a13b'}, 'tb371fc-build-20261123': {'Id': '1b1381050decaa1cb54724e4cdd719b9bb5740898c374b5092b645c3e7b6c1a1', 'Name': '/tb371fc-build-20261123', 'Running': True, 'StartedAt': '2026-11-25T18:03:17.129124046Z', 'Pid': 2053325, 'Image': 'sha256:ec92d6b34c6a7e6372d87dc9ef2fd6e8ca8125353fe7d033c676f51cf923a13b'}, 'tb371fc-recovery-ssd-20261130-91bf-01': {'Id': '0b35623e1138a8a2f50cd3e26d652e0a93e9a5f22854167fc048c4f84bc2a6f0', 'Name': '/tb371fc-recovery-ssd-20261130-91bf-01', 'Running': True, 'StartedAt': '2026-11-30T19:23:50.164161393Z', 'Pid': 1861213, 'Image': 'sha256:ec92d6b34c6a7e6372d87dc9ef2fd6e8ca8125353fe7d033c676f51cf923a13b'}}

def validate_provision(record,descriptor):
 """Pure metadata; does not inspect Docker, read tools or create anything."""
 binding=require_bound()
 require(id_only(descriptor)==binding["provision_receipt"],"explicit completed provision identity differs")
 descriptor_contract(descriptor,PROVISION_PATH)
 completed_record(record,"tb371fc-hwen-ssd-provision-v1",600)
 require(record.get("host_budget_seconds")==600
         and record.get("new_memory_limit_bytes")==RESOURCE_POLICY["new_container_memory_limit_bytes"]
         and record.get("memory_limit_is_new_policy") is True
         and record.get("precreate_disk_floor_bytes")==RESOURCE_POLICY["precreate_disk_admission_bytes"]
         and record.get("running_disk_floor_bytes")==RESOURCE_POLICY["running_disk_floor_bytes"]
         and record.get("container_work_paths_confined_to_new_ssd_bind") is True
         and record.get("old_instance_metadata_unchanged") is True
         and record.get("old_instances_before")==record.get("old_instances_after")
         and type(record.get("old_instances_before")) is dict
         and set(record["old_instances_before"])==set(PRESERVED_PROVISION_INSTANCES),
         "reviewed provisioning policy or prior-instance preservation differs")
 for name,wanted in PRESERVED_PROVISION_INSTANCES.items():
  actual=record["old_instances_before"][name]
  require(type(actual) is dict and actual.get("Running") is True
          and type(actual.get("Pid")) is int
          and {k:actual.get(k) for k in wanted}==wanted,
          "exact preserved C1/D1/failed-01 instance differs: "+name)
 for key in ("source_construction_started","download_started","build_started","old_instances_modified","automatic_retry_permitted"):
  require(record.get(key) is False,"provisioning scope differs: "+key)
 require(record.get("full_tool_qualification_pending") is True,"provision must not preclaim live tool qualification")
 labels=("old-instances-before","immutable-image","new-name-absence","ssd-mount-admission",
         "ssd-parent-admission","exclusive-ssd-root-creation","create-new-container","start-new-container",
         "new-instance-admission","new-container-readonly-metadata","old-instances-after","new-instance-after")
 commands=record.get("commands")
 require(type(commands) is list and [r.get("label") for r in commands]==list(labels),"exact provisioning command closure differs")
 for row in commands:
  require(row.get("child_started") is True and row.get("child_reaped") is True
          and row.get("already_reaped_ECHILD") is True and row.get("exit_code")==0
          and row.get("forced_cleanup") is False and not row.get("cleanup_errors")
          and not row.get("error"),"provisioning client did not finish cleanly")
 instance=record["new_instance"];after=record["new_instance_after"]
 require({k:instance.get(k) for k in binding["instance"]}==binding["instance"]
         and {k:after.get(k) for k in binding["instance"]}==binding["instance"]
         and record["new_container_id"]==binding["instance"]["Id"]
         and instance.get("Name")=="/"+binding["container_name"]
         and instance.get("Running") is True and after.get("Running") is True
         and record["image"]["Id"]==binding["instance"]["Image"],"new instance identity differs")
 mounts=instance.get("Mounts")
 require(type(mounts) is list and len(mounts)==1 and mounts==after.get("Mounts"),"sole SSD mount differs")
 mount=mounts[0]
 require(mount.get("Type")=="bind" and mount.get("Source")==binding["ct_root"]
         and mount.get("Destination")==str(ROOT) and mount.get("RW") is True,"explicit SSD bind differs")
 hc=instance["HostConfig"]
 require(hc.get("ReadonlyRootfs") is True
         and hc.get("Memory")==12*1024**3 and hc.get("MemorySwap")==12*1024**3
         and hc.get("NetworkMode")=="bridge" and hc.get("Privileged") is False
         and hc.get("RestartPolicy",{}).get("Name")=="no","container resources or isolation differ")
 meta=record["new_container_metadata"];creation=record["root_creation"]
 require(meta.get("schema")=="tb371fc-hwen-ssd-container-metadata-v1"
         and meta.get("root")==str(ROOT) and creation.get("root")==binding["ct_root"]
         and meta.get("root_stat")==creation.get("root_stat"),"container/backing root projection differs")
 root=stat_contract(meta["root_stat"],"directory")
 require({k:root[k] for k in STABLE_ROOT_KEYS}==binding["ssd_root_identity"],"reviewed SSD root identity differs")
 require(meta.get("path_environment")==ENV["PATH"]
         and meta.get("temporary_environment")=={k:str(ROOT/"tmp") for k in ("TMPDIR","TMP","TEMP")}
         and meta.get("tool_presence_passed") is True and meta.get("missing_tools")==[]
         and meta.get("full_tool_qualification_pending") is True
         and meta.get("tool_hashes_or_versions_verified") is False
         and meta.get("source_or_seed_payload_opened") is False
         and type(meta.get("available_bytes")) is int and meta["available_bytes"]>=12*1024**3
         and meta.get("running_disk_floor_bytes")==12*1024**3,"tool presence or SSD scope differs")
 mount_rows=meta.get("mounts")
 require(type(mount_rows) is list and len(mount_rows)==2
         and {r.get("mountpoint") for r in mount_rows}=={"/",str(ROOT)}
         and "ro" in next(r["options"] for r in mount_rows if r["mountpoint"]=="/")
         and "rw" in next(r["options"] for r in mount_rows if r["mountpoint"]==str(ROOT)),
         "actual root/bind mount metadata differs")
 return {"instance":dict(binding["instance"]),"ssd_root_identity":dict(binding["ssd_root_identity"]),
         "resource_policy":dict(RESOURCE_POLICY)}

def read_embedded(row,wanted,label):
 require(type(row) is dict and set(row)=={"identity","raw_utf8"} and id_only(row["identity"])==wanted
         and type(row["raw_utf8"]) is str,"embedded fixed raw evidence required: "+label)
 raw=row["raw_utf8"].encode("utf-8")
 require(len(raw)==wanted["bytes"] and hashlib.sha256(raw).hexdigest()==wanted["sha256"],
         "original raw evidence bytes differ: "+label)
 return json.loads(raw)

def validate_historical_source_coverage(packet):
 """Reuses exact accepted historical evidence; never executes its old live gate."""
 require(type(packet) is dict and set(packet)==set(HISTORY_IDS),"exact four historical evidence roles required")
 a=read_embedded(packet["admission"],HISTORY_IDS["admission"],"compiler admission")
 p=read_embedded(packet["parent"],HISTORY_IDS["parent"],"actual admission parent")
 review=read_embedded(packet["root_review"],HISTORY_IDS["root_review"],"independent raw joint review")
 require(packet["validator_source"]==HISTORY_IDS["validator_source"],"exact historical validator source identity required")
 completed_record(a,"tb371fc-hwen-compiler-only-admission-v1",225)
 completed_record(p,"tb371fc-hwen-compiler-only-admission-execution-v1",300)
 require(a["source_before"]==a["source_after"] and a["source_before_after_equal"] is True
         and a["evidence_before"]==a["evidence_after"] and a["evidence_before_after_equal"] is True,
         "historical before/after evidence differs")
 require(a["audit"]=={"forbidden_calls":0,"forbidden_opens":0,"spawn_attempts":0,"writes":0}
         and a["allowed_readonly_fd_wraps"]==22 and a["no_children_before_ECHILD"] is True
         and a["no_children_after_ECHILD"] is True,"historical bounded admission scope differs")
 for key in ("actual_complete_source_inventory_performed","tool_binary_bytes_rehashed_by_body",
             "baseline_qualifier_invoked","compiler_query_or_build_invoked","private_key_or_media_read",
             "production_claim_or_work_created","production_json_created","recovery_resolver_invoked"):
  require(a.get(key) is False,"historical no-action boundary differs: "+key)
 require(p["source_before"]==p["source_after"] and p["source_before_after_equal"] is True
         and p["actual_child_already_reaped_ECHILD"] is True and p["body_pid_absent"] is True
         and p["only_one_owned_child"] is True and p["child_timeout_seconds"]==240
         and id_only(p["body_result"])==HISTORY_IDS["admission"]
         and id_only(p["compiler_source"])==HISTORY_IDS["validator_source"],
         "actual historical parent/source/body closure differs")
 require(len(p["commands"])==1,"one actual historical admission child required")
 child=p["commands"][0]
 require(child["name"]=="compiler-admission" and child["child_started"] is True
         and child["child_reaped"] is True and child["exit_code"]==0
         and not child.get("error") and not child.get("cleanup_error")
         and child["pid"]==a["pid"] and id_only(child["log"])==HISTORY_IDS["admission"],
         "actual historical child outcome differs")
 for key in ("production_gates_bound","production_sources_replaced","recovery_or_build_launched"):
  require(p.get(key) is False,"historical parent did not remain restricted")
 c=a["validated_closure_metadata"]
 require(c["schema"]=="tb371fc-hwen-compiler-sysroot-closure-v2"
         and c["complete"] is True and c["passed"] is True
         and c["decision"]=="retain-exact-original-cc-argument"
         and c["cc_argument"]=="CC=clang --sysroot=/work/research5-services/target-sysroot"
         and c["source_inventory"]==SOURCE_PAIR["source_inventory"] and c["config"]==SOURCE_PAIR["config"]
         and c["toolchain"]==HISTORICAL and c["kernel_targets"]==
         ["Image","modules","qcom/sm8250-lenovo-tb371fc-display-hwen-test-6.12.dtb","modules_install"],
         "historical source/config/target contract differs")
 for key in ("missing_sysroot_recreated","private_key_read","target_headers_from_missing_sysroot",
             "target_libraries_from_missing_sysroot","target_userprogs_reachable"):
  require(c.get(key) is False,"historical exclusion differs: "+key)
 require(c["missing_sysroot_path"]==str(MISSING),"historical missing sysroot path differs")
 evidence=c["evidence"]
 require(set(evidence)==set(ROLE_IDS) and evidence==a["evidence_before"]==a["compiler_admission"]["evidence"],
         "exact eleven historical evidence roles required")
 for role,wanted in ROLE_IDS.items():
  require(id_only(evidence[role])==wanted,"historical evidence identity differs: "+role)
  descriptor_contract(evidence[role])
 v=c["coverage"]
 require(v==a["compiler_admission"]["coverage"]==review["compiler_coverage"]
         and v["inventory_entries"]==92484 and v["regular_construction_files"]==3165
         and v["prior_regular"]==1701 and v["new_regular"]==1464
         and v["regular_construction_files"]==v["prior_regular"]+v["new_regular"]
         and v["matched_files"]==MATCHED_SAMPLES and v["remaining_unread_paths"]==[]
         and v["same_basename_symlinks"]==[] and v["partial01_remains_failed"] is True
         and v["global_final_source_stat_claimed"] is False,"historical full construction-set coverage differs")
 scope=c["source_scope"]
 require(scope==a["compiler_admission"]["source_scope"]==review["compiler_scope"]
         and scope["configuration"]==SOURCE_PAIR["config"]
         and scope["samples"]=="disabled-by-CONFIG_SAMPLES"
         and scope["bpf_preload"]=="disabled-by-CONFIG_BPF_PRELOAD"
         and scope["compat_vdso"]=="enabled-and-separately-resource-probed"
         and scope["actual_translation_unit_execution_count_claimed"] is False,
         "historical conditional reachability differs")
 require(review["schema"]=="tb371fc-hwen-compiler-only-root-raw-review-v1"
         and review["complete"] is True and review["passed"] is True
         and review["actual_body_exit_zero_wait_reap_ECHILD_and_absent"] is True
         and review["all_source_and_evidence_full_stat_pairs_equal"] is True
         and review["evidence_role_count"]==11 and review["admission_source"]==HISTORY_IDS["validator_source"]
         and review["whole_recovery_or_build_qualified"] is False,"fixed independent raw review differs")
 return {**SOURCE_PAIR,"cc_literal":c["cc_argument"],"image_modules_sysroot_dependency_excluded":True,
         "old_namespace_recreated":False,"evidence_domain":"historical-source-coverage",
         "historical_receipts":dict(HISTORY_IDS),"historical_evidence_roles":dict(ROLE_IDS),
         "coverage":v,"source_scope":scope,"historical_namespace_stats_are_current":False,
         "current_source_factory_must_match_source_inventory_and_config":True,
         "current_source_inventory_performed":False,"old_compiler_admission_executed_again":False}

def process_query_contract(row,name,argv,tool):
 require(row.get("name")==name and row.get("argv")==argv
         and row.get("resolved_executable")==tool["canonical_path"] and row.get("timeout_seconds")==45
         and row.get("output_limit_bytes")==65536 and row.get("child_started") is True
         and row.get("child_reaped") is True and row.get("already_reaped_ECHILD") is True
         and row.get("exit_code")==0 and row.get("forced_cleanup") is False
         and not row.get("error") and not row.get("cleanup_error")
         and not row.get("tree_close_error"),"actual bounded tool query did not pass")
 elapsed=row.get("elapsed_seconds")
 require(type(elapsed) in (int,float) and math.isfinite(elapsed) and 0<=elapsed<45,"query elapsed bound differs")
 tree=row["process_tree"];life=tree["pidfd_lifecycle"]
 require(tree["remaining_owned"]==[] and tree["open_owned_pidfd_count"]==0
         and tree["pidfd_errors"]==[] and tree["scan_errors"]==[]
         and type(tree["historical_node_count"]) is int and tree["historical_node_count"]>=1
         and all(type(life[k]) is int and life[k]>=0 for k in
                 ("owned_opened","owned_closed","retired_on_poll_exit","retired_after_actual_wait","closed_at_finalization"))
         and life["owned_opened"]==life["owned_closed"]==tree["historical_node_count"]
         and life["retired_on_poll_exit"]+life["retired_after_actual_wait"]==life["owned_closed"]
         and life["closed_at_finalization"]==0,"actual pidfd/reap accounting differs")
 for stream in ("stdout","stderr"):
  output=row[stream]
  require(type(output["bytes"]) is int and 0<=output["bytes"]<=65536
          and re.fullmatch("[0-9a-f]{64}",output["sha256"]) and type(output["text"]) is str,
          "bounded query output descriptor differs")
 require(row["stdout"]["bytes"]+row["stderr"]["bytes"]<=65536,"combined tool query output limit differs")
 raw=row["stdout"]["text"].encode()
 require(len(raw)==row["stdout"]["bytes"] and hashlib.sha256(raw).hexdigest()==row["stdout"]["sha256"],
         "exact UTF-8 query stdout differs")

def pure_resource(row,kind):
 require(type(row) is dict and type(row.get("requested_path")) is str
         and type(row.get("canonical_path")) is str
         and Path(row["requested_path"]).is_absolute() and allowed(Path(row["requested_path"]))
         and Path(row["canonical_path"]).is_absolute() and allowed(Path(row["canonical_path"])),
         "explicit public system resource paths required")
 stat_contract(row["stat"],"file" if kind=="executable" else "directory")
 if kind=="executable":
  require(row["stat"]["st_mode"]&0o111 and id_only(row)["bytes"]==row["stat"]["st_size"],"executable metadata differs")
 links=row.get("symlink_chain")
 require(type(links) is list and len(links)<40 and len({x["path"] for x in links})==len(links),
         "bounded unique link chain required")
 for link in links:
  require(set(link)=={"path","target","stat"} and type(link["path"]) is str
          and Path(link["path"]).is_absolute() and allowed(Path(link["path"]))
          and type(link["target"]) is str and link["target"],"recorded public symlink differs")
  stat_contract(link["stat"],"symlink")

def validate_tools_qualification(record,descriptor):
 """Pure validation; caller also admits the separately pinned host envelope."""
 require_bound();descriptor_contract(descriptor,RESULT)
 return validate_tool_record(record)

def validate_tool_record(record):
 """Pure worker-body contract, also checked before terminal publication."""
 require_bound()
 completed_record(record,SCHEMA,BUDGET)
 require(record["worker_budget_seconds"]==BUDGET and record["query_seconds"]==45
         and record["combined_query_output_limit_bytes"]==OUTPUT_LIMIT
         and record["single_executable_limit_bytes"]==BINARY_LIMIT
         and record["total_executable_content_read_limit_bytes"]==TOTAL_BINARY_READ_LIMIT
         and record["exact_env"]==ENV,"fixed live query resource policy differs")
 p=read_embedded(record["provision_raw"],BINDING["provision_receipt"],"new provision")
 provision=validate_provision(p,record["provision_receipt"])
 require(record["instance"]==provision["instance"] and record["ssd_root_identity"]==provision["ssd_root_identity"]
         and record["resource_policy"]==provision["resource_policy"],"new-instance domain differs")
 coverage=validate_historical_source_coverage(record["historical_source_evidence"])
 require(record["source_coverage"]==coverage,"derived historical coverage projection differs")
 require(record["source_inputs_before"]==record["source_inputs_after"]
         and record["source_identities_before_after_equal"] is True
         and record["tool_identities_before_after_equal"] is True
         and record["include_directory_metadata_stable"] is True,"live before/after closure differs")
 expected_paths={str(SELF),str(OWNED),str(PROVISION_PATH),*(str(p) for p in HISTORY_PATHS.values())}
 require(set(record["source_inputs_before"])==expected_paths,"exact new seven-source closure differs")
 for path,row in record["source_inputs_before"].items():descriptor_contract(row,path)
 require(id_only(record["source_inputs_before"][str(OWNED)])==OWNED_ID
         and id_only(record["source_inputs_before"][str(PROVISION_PATH)])==BINDING["provision_receipt"],
         "owned process helper or completed provision byte identity differs")
 for role,path in HISTORY_PATHS.items():
  require(id_only(record["source_inputs_before"][str(path)])==HISTORY_IDS[role],"historical public source copy differs")
 require(id_only(record["recipe"])==id_only(record["source_inputs_before"][str(SELF)]),"recipe/source closure differs")
 tools=record["resolved_tools_before"]
 require(type(tools) is dict and set(tools)=={"clang","ld.lld","pahole"}
         and tools==record["resolved_tools_after"],"three current executable identities changed")
 for name,tool in tools.items():
  pure_resource(tool,"executable")
  require(tool["name"]==name and tool["PATH"]==ENV["PATH"] and tool["selected_path"]==tool["requested_path"],
          "actual exact PATH selection differs")
 require(type(record["total_executable_content_bytes_read"]) is int
         and record["total_executable_content_bytes_read"]==2*sum(t["bytes"] for t in tools.values())
         and record["total_executable_content_bytes_read"]<=TOTAL_BINARY_READ_LIMIT,
         "two complete current executable snapshots required")
 commands=record["commands"]
 require(type(commands) is list and len(commands)==5 and record["query_count"]==5,"exact five real queries required")
 for row,(name,argv) in zip(commands,QUERIES):process_query_contract(row,name,argv,tools[argv[0]])
 require(record["current_version_first_lines"]==HISTORICAL,"new actual version policy differs")
 for row,(name,argv) in zip(commands[:3],QUERIES[:3]):
  require(row["stdout"]["text"].splitlines()[0]==HISTORICAL[argv[0]],"actual version stdout differs")
 includes=record["include_directories"];after=record["include_directories_after"]
 require(set(includes)==set(after)=={"main-cc-include","compat-cc-include"},"both ordinary and compatibility resource lookups required")
 for row,(name,argv) in zip(commands[3:],QUERIES[3:]):
  resource=includes[name];pure_resource(resource,"directory")
  require(resource["lookup_argv"]==argv and row["stdout"]["text"].splitlines()==[resource["stdout_path"]]
          and resource["stdout_path"]==resource["requested_path"]==resource["canonical_path"]
          and resource["symlink_chain"]==[] and resource["include_file_contents_read"] is False
          and after[name]=={k:resource[k] for k in ("requested_path","canonical_path","symlink_chain","stat")},
          "new namespace resource-directory evidence differs")
 require(includes["main-cc-include"]["canonical_path"]==includes["compat-cc-include"]["canonical_path"]
         and includes["main-cc-include"]["stat"]==includes["compat-cc-include"]["stat"],
         "ordinary and compatibility queries did not resolve the same actual resource directory")
 missing=record["missing_sysroot_stat"]
 require(missing["path"]==str(MISSING) and missing["errno"]==errno.ENOENT and missing["observation"]=="ENOENT"
         and record["missing_sysroot_stat_after"]==missing,"missing sysroot absence did not remain stable")
 for key in ("compile_or_make_executed","include_file_contents_read","private_key_read","old_initramfs_read",
             "missing_sysroot_recreated","automatic_retry_permitted","old_compiler_admission_executed_again",
             "current_source_inventory_performed","old_namespace_stats_reused_as_current"):
  require(record.get(key) is False,"scope boundary differs: "+key)
 require(record["new_live_tool_evidence_domain"]=="new-ssd-instance"
         and record["host_envelope_qualification_required"] is True
         and record["host_envelope_verified_by_worker"] is False,
         "worker must not invent host/Docker inspection evidence")
 return {"instance":provision["instance"],"provision_receipt":record["provision_receipt"],
         "versions":dict(record["current_version_first_lines"]),"tools":tools,"include_directories":includes,
         "sysroot":{"path":str(MISSING),"absent":True,"alias_created":False},"source_coverage":coverage}


def validate_tools_host_qualification(host, tools, host_id, tools_id):
 """Pure joint proof; no Docker call, filesystem read or historical gate execution."""
 proof=validate_tools_qualification(tools,tools_id)
 descriptor_contract(host_id,ROOT/"control/public-inputs/tools-host-result.json")
 completed_record(host,"tb371fc-hwen-ssd-tools-qualification-host-v1",900)
 require(host.get("host_budget_seconds")==900 and host.get("worker_budget_seconds")==600
         and host.get("worker_client_timeout_seconds")==720 and host.get("new_query_count_expected")==5
         and type(host.get("ended_utc")) is str and host["ended_utc"]
         and host.get("remote_state_unknown") is False and host.get("probe_execution_requested") is True
         and host.get("five_query_worker_and_host_jointly_qualified") is True
         and host.get("fixed_instance_before_after_equal") is True
         and host.get("source_before_after_equal") is True,"actual host completion/scope differs")
 for key in ("automatic_retry_permitted","historical_compiler_admission_executed","source_factory_or_build_executed","D1_or_rootfs_accessed"):
  require(host.get(key) is False,"host scope differs: "+key)
 require(host["instance"]==proof["instance"] and host["worker_result"]==tools_id
         and host["qualification"]==proof,"worker receipt and host's qualified projection differ")
 before=host["instance_before"];after=host["instance_after"]
 require(before==after and {k:before.get(k) for k in proof["instance"]}==proof["instance"]
         and before.get("Name")=="/"+BINDING["container_name"] and before.get("Running") is True
         and before.get("ReadonlyRootfs") is True and before.get("Memory")==12*1024**3
         and before.get("MemorySwap")==12*1024**3 and before.get("NetworkMode")=="bridge"
         and before.get("Privileged") is False and before.get("RestartPolicy",{}).get("Name")=="no",
         "actual immutable instance or runtime isolation differs")
 mounts=before["Mounts"]
 require(len(mounts)==1 and mounts[0].get("Type")=="bind" and mounts[0].get("RW") is True
         and mounts[0].get("Source")==BINDING["ct_root"] and mounts[0].get("Destination")==str(ROOT),
         "actual sole SSD bind differs")
 expected_sources={"host":None,"qualify_tools.py":id_only(tools["recipe"]),"owned_tree.py":OWNED_ID,
   "provision-result.json":id_only(tools["provision_receipt"]),
   "compiler-admission-result.json":HISTORY_IDS["admission"],
   "compiler-admission-parent-result.json":HISTORY_IDS["parent"],
   "compiler-admission-root-review.json":HISTORY_IDS["root_review"],
   "historical-compiler-validator.py":HISTORY_IDS["validator_source"]}
 sources=host["source_before"]
 require(sources==host["source_after"] and set(sources)==set(expected_sources),"eight host public inputs changed")
 for name,wanted in expected_sources.items():
  got=descriptor_contract(sources[name])
  if wanted is not None:require(got==wanted,"host input identity differs: "+name)
 rows=host["commands"]
 labels=["new-instance-before","single-five-query-qualification","new-instance-after"]
 require(type(rows) is list and [r.get("label") for r in rows]==labels,"exact three actual host clients required")
 for row in rows:
  require(row.get("child_started") is True and row.get("child_reaped") is True
          and row.get("already_reaped_ECHILD") is True and type(row.get("exit_code")) is int and row["exit_code"]==0
          and row.get("forced_cleanup") is False and not row.get("error") and not row.get("cleanup_errors")
          and not row.get("remote_state_requires_inspection"),"actual host client exit/wait/reap differs")
  raw=row["stdout"].encode("utf-8")
  require(len(raw)==row["stdout_bytes"] and hashlib.sha256(raw).hexdigest()==row["stdout_sha256"],
          "actual host stdout bytes differ")
 require([json.loads(line) for line in rows[0]["stdout"].splitlines()]==[before,before]
         and [json.loads(line) for line in rows[2]["stdout"].splitlines()]==[after,after],
         "actual ID/name inspect stdout and projections differ")
 packet=json.loads(rows[1]["stdout"])
 require(packet.get("schema")=="tb371fc-hwen-ssd-tools-inline-capture-v1"
         and packet["body_started"] is True and packet["body_exit_code"]==0
         and packet["capture_errors"]=={} and packet["error"] is None
         and packet["source_before"]==packet["source_after"]
         and {k:packet["files"]["result.json"][k] for k in ("path","bytes","sha256","stat")}==tools_id,
         "actual worker inline capture and current raw identity differ")
 return {"instance":proof["instance"],"tool_qualification":tools_id,"host_qualification":host_id,
         "provision_receipt":proof["provision_receipt"],"host_actual_clients":3,
         "fixed_instance_before_after_equal":True,"five_query_worker_and_host_jointly_qualified":True,
         "historical_source_coverage_reexecuted":False}

def source_snapshot(c,recipe_sha):
 rows={}
 expected={str(OWNED):OWNED_ID,str(PROVISION_PATH):BINDING["provision_receipt"],
           **{str(path):HISTORY_IDS[role] for role,path in HISTORY_PATHS.items()},
           str(SELF):{"bytes":None,"sha256":recipe_sha}}
 for path,wanted in expected.items():
  c.check();p=Path(path);before=stamp(p)
  require(p.resolve(strict=True)==p and stat.S_ISREG(before["st_mode"]) and before["st_nlink"]==1
          and 0<before["st_size"]<=1024**2,"bounded canonical single-link public source required")
  raw=p.read_bytes()
  require(stamp(p)==before and len(raw)==before["st_size"]
          and (wanted["bytes"] is None or len(raw)==wanted["bytes"])
          and hashlib.sha256(raw).hexdigest()==wanted["sha256"],"source changed or wrong bytes: "+path)
  rows[path]={"path":path,"bytes":len(raw),"sha256":wanted["sha256"],"stat":before}
 return rows

def read_fixed_json(c,path,wanted):
 c.check();before=stamp(path);stat_contract(before,"file")
 require(path.resolve(strict=True)==path and 0<before["st_size"]<=1024**2,"fixed public metadata file required")
 raw=path.read_bytes()
 require(stamp(path)==before and len(raw)==wanted["bytes"]==before["st_size"]
         and hashlib.sha256(raw).hexdigest()==wanted["sha256"],"fixed raw metadata differs")
 return json.loads(raw),{"path":str(path),"bytes":len(raw),"sha256":wanted["sha256"],"stat":before},raw.decode("utf-8")

def missing_observation():
 try:stamp(MISSING)
 except FileNotFoundError as error:
  require(error.errno==errno.ENOENT,"missing sysroot observation differs")
  return {"path":str(MISSING),"errno":errno.ENOENT,"observation":"ENOENT"}
 raise ValueError("known missing sysroot unexpectedly exists; no alias is permitted")

def main():
 parser=argparse.ArgumentParser(description=__doc__);parser.add_argument("--recipe-sha256",required=True);args=parser.parse_args()
 # No filesystem read, output creation, query, or helper import can precede this gate.
 require_bound()
 require(re.fullmatch("[0-9a-f]{64}",args.recipe_sha256) is not None,"exact reviewed source hash required")
 require(os.geteuid()==0 and Path(__file__).resolve(strict=True)==SELF,"fixed new-namespace reviewed root entrypoint required")
 require(ROOT.resolve(strict=True)==ROOT and not os.path.lexists(WORK),"fresh canonical tool output required")
 root=stat_contract(stamp(ROOT),"directory")
 require({k:root[k] for k in STABLE_ROOT_KEYS}==BINDING["ssd_root_identity"],"new SSD root identity changed")
 c=Controller();started=time.monotonic()
 initial=source_snapshot(c,args.recipe_sha256)
 provision,provision_id,provision_raw=read_fixed_json(c,PROVISION_PATH,BINDING["provision_receipt"])
 admitted=validate_provision(provision,provision_id)
 history={"validator_source":dict(HISTORY_IDS["validator_source"])}
 for role in ("admission","parent","root_review"):
  ignored,ident,raw=read_fixed_json(c,HISTORY_PATHS[role],HISTORY_IDS[role])
  history[role]={"identity":id_only(ident),"raw_utf8":raw}
 coverage=validate_historical_source_coverage(history)
 missing=missing_observation()
 WORK.mkdir(mode=0o700)
 record={"schema":SCHEMA,"complete":False,"passed":False,"started_utc":utc(),
  "recipe":initial[str(SELF)],"instance":admitted["instance"],"ssd_root_identity":admitted["ssd_root_identity"],
  "resource_policy":admitted["resource_policy"],"provision_receipt":provision_id,
  "provision_raw":{"identity":id_only(provision_id),"raw_utf8":provision_raw},
  "historical_source_evidence":history,"source_coverage":coverage,
  "new_live_tool_evidence_domain":"new-ssd-instance","host_envelope_qualification_required":True,
  "host_envelope_verified_by_worker":False,"worker_pid":os.getpid(),"commands":[],
  "worker_budget_seconds":BUDGET,"query_seconds":QUERY_SECONDS,"combined_query_output_limit_bytes":OUTPUT_LIMIT,
  "single_executable_limit_bytes":BINARY_LIMIT,"total_executable_content_read_limit_bytes":TOTAL_BINARY_READ_LIMIT,
  "exact_env":ENV,"historical_recorded_versions":HISTORICAL,
  "historical_binary_hashes_reused_as_current":False,"source_inputs_before":initial,
  "missing_sysroot_stat":missing,"compile_or_make_executed":False,"include_file_contents_read":False,
  "private_key_read":False,"old_initramfs_read":False,"missing_sysroot_recreated":False,
  "automatic_retry_permitted":False,"old_compiler_admission_executed_again":False,
  "current_source_inventory_performed":False,"old_namespace_stats_reused_as_current":False}
 write_new(RESULT,(json.dumps(record,sort_keys=True,indent=2)+"\n").encode());c.install();published=False
 try:
  spec=importlib.util.spec_from_file_location("ssd_tool_qualification_owned_tree",OWNED)
  module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
  record["resolved_tools_before"]=tool_snapshot(c)
  include={};record["current_version_first_lines"]={}
  for name,argv in QUERIES:
   output=query(c,record,module.OwnedTree,name,argv,record["resolved_tools_before"][argv[0]])
   if name.endswith("-version"):
    require(output.splitlines() and output.splitlines()[0]==HISTORICAL[argv[0]],"new actual tool version differs from reviewed policy")
    record["current_version_first_lines"][argv[0]]=output.splitlines()[0]
   else:
    require(len(output.splitlines())==1 and output.strip(),"one resource-directory path required")
    p=Path(output.strip());row=public_resolve(p,"directory")
    include[name]={"lookup_argv":argv,"stdout_path":str(p),**row,"include_file_contents_read":False}
  record["include_directories"]=include
  record["resolved_tools_after"]=tool_snapshot(c)
  record["source_inputs_after"]=source_snapshot(c,args.recipe_sha256)
  require(record["resolved_tools_before"]==record["resolved_tools_after"],"new tool identities changed")
  require(record["source_inputs_before"]==record["source_inputs_after"],"public metadata source changed")
  record["include_directories_after"]={}
  for name,row in include.items():
   after=public_resolve(Path(row["stdout_path"]),"directory")
   require(after=={k:row[k] for k in ("requested_path","canonical_path","symlink_chain","stat")},"new resource-directory metadata changed")
   record["include_directories_after"][name]=after
  record["missing_sysroot_stat_after"]=missing_observation()
  require(record["missing_sysroot_stat_after"]==missing,"missing sysroot observation changed")
  record.update(tool_identities_before_after_equal=True,source_identities_before_after_equal=True,
                include_directory_metadata_stable=True,query_count=len(record["commands"]))
  c.check();record.update(complete=True,passed=True,cancelled_signal=c.cancelled,
                         finished_utc=utc(),elapsed_seconds=time.monotonic()-started,
                         total_executable_content_bytes_read=c.binary_bytes_read)
  validate_tool_record(record)
 except BaseException as error:record.update(complete=False,passed=False,error=repr(error),traceback=traceback.format_exc())
 finally:
  record["total_executable_content_bytes_read"]=c.binary_bytes_read
  if "source_inputs_after" not in record:
   try:record["source_inputs_after_on_failure"]=source_snapshot(c,args.recipe_sha256)
   except BaseException as error:record["source_after_error"]=repr(error)
  published=publish_producer(record,c,started)
  c.close()
  raw=RESULT.read_bytes()
  print(json.dumps({"schema":SCHEMA,"passed":record["passed"],"complete":record["complete"],"published":published,
      "result":str(RESULT),"bytes":len(raw),"sha256":hashlib.sha256(raw).hexdigest(),
      "query_count":len(record["commands"]),"host_envelope_qualification_required":True,
      "error":record.get("error"),"receipt_write_error":record.get("receipt_write_error")}),flush=True)
 return 0 if published and record["passed"] else 1

if __name__=="__main__":raise SystemExit(main())
