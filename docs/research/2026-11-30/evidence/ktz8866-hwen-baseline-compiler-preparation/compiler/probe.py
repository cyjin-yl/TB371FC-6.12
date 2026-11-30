#!/usr/bin/env python3
"""Read only five exact compiler resource/version queries; never compile."""
from pathlib import Path
import argparse,datetime,errno,hashlib,importlib.util,json,math,os,re,selectors,shutil,signal,stat,subprocess,sys,time,traceback
sys.dont_write_bytecode=True
ROOT=Path("/build-hwen-91bf/hwen-control-recovery-01")
PREP=ROOT/"hwen-compiler-tools-closure-read01-preparation"
SELF=PREP/"probe.py"
WORK=ROOT/"hwen-compiler-tools-closure-read01"
RESULT=WORK/"result.json"
PARENT=Path("/build-hwen-91bf/r7-rpmh-clock-display-hwen-91bf-01")
SOURCE=PARENT/"linux"
OWNED=ROOT/"hwen-owned-tree-fd-preparation01/owned_tree.py"
MISSING=Path("/work/research5-services/target-sysroot")
ENV={"PATH":"/usr/lib/llvm-19/bin:/usr/sbin:/usr/bin:/sbin:/bin","LC_ALL":"C","TZ":"UTC","PYTHONDONTWRITEBYTECODE":"1"}
KEYS=("st_dev","st_ino","st_mode","st_uid","st_gid","st_nlink","st_size","st_mtime_ns","st_ctime_ns")
SOURCES={
 str(OWNED):(13904,"5769e81824199956c3cda9d1f6be15a47e97191fabe124dbc648b5e1b378edd6"),
 str(SOURCE/"arch/arm64/Makefile"):(8563,"5f5bd495541ee157d1688d217ee72bb17eaca09d3e198b9a14daf65f0a5ccd93"),
 str(SOURCE/"arch/arm64/kernel/vdso32/Makefile"):(5745,"04e158ea1d56c6c4269a3a0d0afa1cb93222d447d4f0669f8c53e4503a7acd92"),
 str(PARENT/"out/.config"):(223595,"db7c3c966f87f03a21664282ec2dd284ec53a2d8c5612df97b3e3090e1109381")}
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

def source_snapshot(c,recipe_sha):
 rows={}
 for path,(size,sha) in {**SOURCES,str(SELF):(None,recipe_sha)}.items():
  c.check();p=Path(path);before=stamp(p)
  require(p.resolve(strict=True)==p and stat.S_ISREG(before["st_mode"]) and before["st_nlink"]==1
          and 0<before["st_size"]<=1024**2,"ordinary bounded public source required")
  raw=p.read_bytes()
  require(stamp(p)==before and len(raw)==before["st_size"]
          and (size is None or len(raw)==size) and hashlib.sha256(raw).hexdigest()==sha,
          "public source hash/stat differs: "+path)
  rows[path]={"path":path,"bytes":len(raw),"sha256":sha,"stat":before}
 return rows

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

def main():
 parser=argparse.ArgumentParser(description=__doc__);parser.add_argument("--recipe-sha256",required=True);args=parser.parse_args()
 require(re.fullmatch("[0-9a-f]{64}",args.recipe_sha256) is not None,"exact probe SHA required")
 require(os.geteuid()==0 and Path(__file__).resolve(strict=True)==SELF,"fixed reviewed root probe required")
 require(ROOT.resolve(strict=True)==ROOT and not os.path.lexists(WORK),"fresh canonical probe output required")
 r=stamp(ROOT);require([r[k] for k in ("st_dev","st_ino","st_mode","st_uid","st_gid")]==[113,21981681,16832,0,0],"fixed control root changed")
 c=Controller();started=time.monotonic();WORK.mkdir(mode=0o700)
 record={"schema":"tb371fc-hwen-compiler-tools-resource-probe-v1","complete":False,"passed":False,
  "started_utc":utc(),"worker_pid":os.getpid(),"commands":[],"worker_budget_seconds":BUDGET,"query_seconds":QUERY_SECONDS,
  "combined_query_output_limit_bytes":OUTPUT_LIMIT,"single_executable_limit_bytes":BINARY_LIMIT,
  "total_executable_content_read_limit_bytes":TOTAL_BINARY_READ_LIMIT,"exact_env":ENV,
  "historical_recorded_versions":HISTORICAL,"historical_binary_hashes_available":False,
  "cc_argument":"CC=clang --sysroot=/work/research5-services/target-sysroot",
  "cc_compat_definition":{"inherits_main_CC":True,"added_argv":["--target=arm-linux-gnueabi"],"CLANG_FLAGS_added_to_lookup":False,
    "source_path":str(SOURCE/"arch/arm64/kernel/vdso32/Makefile"),"source_sha256":SOURCES[str(SOURCE/"arch/arm64/kernel/vdso32/Makefile")][1]},
  "source_inventory_reference":{"bytes":17407395,"sha256":"7a6c83e1e86291a0377a0cf6d5d9725a97fa0221d4c96c957bb4d6c8a50a6105"},
  "full_source_inventory_performed":False,"complete_sysroot_closure_claimed":False,
  "compile_or_make_executed":False,"include_file_contents_read":False,"private_key_read":False,
  "old_initramfs_read":False,"missing_sysroot_recreated":False,"automatic_retry_permitted":False}
 write_new(RESULT,(json.dumps(record,sort_keys=True,indent=2)+"\n").encode());c.install();published=False
 try:
  record["source_inputs_before"]=source_snapshot(c,args.recipe_sha256)
  try:
   s=stamp(MISSING)
  except FileNotFoundError as error:
   require(error.errno==errno.ENOENT,"missing sysroot error differs")
   record["missing_sysroot_stat"]={"path":str(MISSING),"errno":error.errno,"error":repr(error),"observation":"ENOENT"}
  else:
   record["missing_sysroot_stat"]={"path":str(MISSING),"stat":s};raise ValueError("known missing sysroot unexpectedly exists")
  spec=importlib.util.spec_from_file_location("compiler_probe_owned_tree",OWNED)
  module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
  record["resolved_tools_before"]=tool_snapshot(c)
  include={};record["current_version_first_lines"]={}
  for name,argv in QUERIES:
   output=query(c,record,module.OwnedTree,name,argv,record["resolved_tools_before"][argv[0]])
   if name.endswith("-version"):
    require(output.splitlines() and output.splitlines()[0]==HISTORICAL[argv[0]],"current tool version differs from historical observed version")
    record["current_version_first_lines"][argv[0]]=output.splitlines()[0]
   else:
    require(len(output.splitlines())==1 and output.strip(),"one include resource path required")
    p=Path(output.strip());row=public_resolve(p,"directory")
    include[name]={"lookup_argv":argv,"stdout_path":str(p),**row,"include_file_contents_read":False}
  record["include_directories"]=include
  record["resolved_tools_after"]=tool_snapshot(c)
  record["source_inputs_after"]=source_snapshot(c,args.recipe_sha256)
  require(record["resolved_tools_before"]==record["resolved_tools_after"],"current tool identity changed")
  require(record["source_inputs_before"]==record["source_inputs_after"],"pinned source changed")
  record["include_directories_after"]={}
  for name,row in include.items():
   after=public_resolve(Path(row["stdout_path"]),"directory")
   require(after=={k:row[k] for k in ("requested_path","canonical_path","symlink_chain","stat")},"include directory metadata changed")
   record["include_directories_after"][name]=after
  require([x["argv"] for x in record["commands"]]==[argv for name,argv in QUERIES],"exact five tool queries required")
  record.update(tool_identities_before_after_equal=True,source_identities_before_after_equal=True,
                include_directory_metadata_stable=True,query_count=5)
  c.check();record.update(complete=True,passed=True)
 except BaseException as error:record.update(complete=False,passed=False,error=repr(error),traceback=traceback.format_exc())
 finally:
  record["total_executable_content_bytes_read"]=c.binary_bytes_read
  if "source_inputs_before" in record and "source_inputs_after" not in record:
   try:record["source_inputs_after_on_failure"]=source_snapshot(c,args.recipe_sha256)
   except BaseException as error:record["source_after_error"]=repr(error)
  published=publish_producer(record,c,started)
  c.close()
  raw=RESULT.read_bytes()
  print(json.dumps({"schema":record["schema"],"passed":record["passed"],"complete":record["complete"],"published":published,
      "result":str(RESULT),"bytes":len(raw),"sha256":hashlib.sha256(raw).hexdigest(),"query_count":len(record["commands"]),
      "error":record.get("error"),"receipt_write_error":record.get("receipt_write_error")}),flush=True)
 return 0 if published and record["passed"] else 1
if __name__=="__main__":raise SystemExit(main())
