from pathlib import Path
import base64,datetime,hashlib,json,os,signal,subprocess,time,traceback
os.umask(0o077)
BASE=Path('/home/ezra/tmp/tb371fc-publish-91bf')
PREFIX=['sudo', '-n', '/usr/sbin/pct', 'exec', '102', '--']
FIXED_ID='c1b39497c162b3d43f2dad1f85ccc8627f88f91df7a4d76def482143178176d9'
FIXED_NAME='tb371fc-build-ssd-20261123'
EXPECTED={'Id': 'c1b39497c162b3d43f2dad1f85ccc8627f88f91df7a4d76def482143178176d9', 'Name': '/tb371fc-build-ssd-20261123', 'Running': True, 'Pid': 2043602, 'StartedAt': '2026-11-25T18:00:08.385204118Z', 'Image': 'sha256:ec92d6b34c6a7e6372d87dc9ef2fd6e8ca8125353fe7d033c676f51cf923a13b'}
CONTROL='/build-hwen-91bf/hwen-control-recovery-01'
HOST_SOURCE=Path('/home/ezra/tmp/tb371fc-publish-91bf/hwen-compiler-tools-closure-read01-preparation/host.py')
OUT=Path('/home/ezra/tmp/tb371fc-publish-91bf/hwen-compiler-tools-closure-read01-host')
RESULT=Path('/home/ezra/tmp/tb371fc-publish-91bf/hwen-compiler-tools-closure-read01-host/host-result.json')
BUDGET=900
WORKER_ID={'path': '/build-hwen-91bf/hwen-control-recovery-01/hwen-compiler-tools-closure-read01-preparation/probe.py', 'bytes': 18964, 'sha256': 'e2bc63242728df5a693dfd077c8153fad9aff03092ce96333fab49116c8e5984'}
STAGE='from pathlib import Path\nimport ast,hashlib,json,os,stat,sys\nROOT=Path("/build-hwen-91bf/hwen-control-recovery-01")\nPREP=ROOT/"hwen-compiler-tools-closure-read01-preparation"\nOUT=ROOT/"hwen-compiler-tools-closure-read01"\nKEYS=("st_dev","st_ino","st_mode","st_uid","st_gid","st_nlink","st_size","st_mtime_ns","st_ctime_ns")\nPAYLOAD=\'#!/usr/bin/env python3\\n"""Read only five exact compiler resource/version queries; never compile."""\\nfrom pathlib import Path\\nimport argparse,datetime,errno,hashlib,importlib.util,json,math,os,re,selectors,shutil,signal,stat,subprocess,sys,time,traceback\\nsys.dont_write_bytecode=True\\nROOT=Path("/build-hwen-91bf/hwen-control-recovery-01")\\nPREP=ROOT/"hwen-compiler-tools-closure-read01-preparation"\\nSELF=PREP/"probe.py"\\nWORK=ROOT/"hwen-compiler-tools-closure-read01"\\nRESULT=WORK/"result.json"\\nPARENT=Path("/build-hwen-91bf/r7-rpmh-clock-display-hwen-91bf-01")\\nSOURCE=PARENT/"linux"\\nOWNED=ROOT/"hwen-owned-tree-fd-preparation01/owned_tree.py"\\nMISSING=Path("/work/research5-services/target-sysroot")\\nENV={"PATH":"/usr/lib/llvm-19/bin:/usr/sbin:/usr/bin:/sbin:/bin","LC_ALL":"C","TZ":"UTC","PYTHONDONTWRITEBYTECODE":"1"}\\nKEYS=("st_dev","st_ino","st_mode","st_uid","st_gid","st_nlink","st_size","st_mtime_ns","st_ctime_ns")\\nSOURCES={\\n str(OWNED):(13904,"5769e81824199956c3cda9d1f6be15a47e97191fabe124dbc648b5e1b378edd6"),\\n str(SOURCE/"arch/arm64/Makefile"):(8563,"5f5bd495541ee157d1688d217ee72bb17eaca09d3e198b9a14daf65f0a5ccd93"),\\n str(SOURCE/"arch/arm64/kernel/vdso32/Makefile"):(5745,"04e158ea1d56c6c4269a3a0d0afa1cb93222d447d4f0669f8c53e4503a7acd92"),\\n str(PARENT/"out/.config"):(223595,"db7c3c966f87f03a21664282ec2dd284ec53a2d8c5612df97b3e3090e1109381")}\\nQUERIES=[\\n ("clang-version",["clang","--version"]),\\n ("ld-lld-version",["ld.lld","--version"]),\\n ("pahole-version",["pahole","--version"]),\\n ("main-cc-include",["clang","--sysroot=/work/research5-services/target-sysroot","-print-file-name=include"]),\\n ("compat-cc-include",["clang","--sysroot=/work/research5-services/target-sysroot","--target=arm-linux-gnueabi","-print-file-name=include"])]\\nHISTORICAL={"clang":"Debian clang version 19.1.7 (3+b1)",\\n "ld.lld":"Debian LLD 19.1.7 (compatible with GNU linkers)","pahole":"v1.30"}\\nBUDGET=600\\nQUERY_SECONDS=45\\nOUTPUT_LIMIT=65536\\nBINARY_LIMIT=256*1024**2\\nTOTAL_BINARY_READ_LIMIT=512*1024**2\\n\\ndef require(ok,message):\\n if not ok:raise ValueError(message)\\ndef utc():return datetime.datetime.now(datetime.timezone.utc).isoformat()\\ndef stamp(path):\\n s=Path(path).lstat();return {k:getattr(s,k) for k in KEYS}\\ndef write_new(path,raw):\\n fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)\\n with os.fdopen(fd,"wb") as stream:stream.write(raw);stream.flush();os.fsync(stream.fileno())\\ndef identity(raw,path):\\n return {"path":str(path),"bytes":len(raw),"sha256":hashlib.sha256(raw).hexdigest(),"stat":stamp(path)}\\n\\nclass Controller:\\n def __init__(self):\\n  self.deadline_ns=time.monotonic_ns()+BUDGET*10**9\\n  self.cancelled=None;self.terminal_sealed=False;self.handlers={};self.binary_bytes_read=0\\n def install(self):\\n  def latch(number,unused):\\n   if not self.terminal_sealed and self.cancelled is None:self.cancelled=number\\n  self.handlers={n:signal.signal(n,latch) for n in (signal.SIGINT,signal.SIGTERM,signal.SIGHUP)}\\n def close(self):\\n  for n,handler in self.handlers.items():signal.signal(n,handler)\\n def check(self):\\n  require(self.cancelled is None,"probe cancelled")\\n  require(time.monotonic_ns()<self.deadline_ns,"600 second probe deadline exceeded")\\n\\ndef source_snapshot(c,recipe_sha):\\n rows={}\\n for path,(size,sha) in {**SOURCES,str(SELF):(None,recipe_sha)}.items():\\n  c.check();p=Path(path);before=stamp(p)\\n  require(p.resolve(strict=True)==p and stat.S_ISREG(before["st_mode"]) and before["st_nlink"]==1\\n          and 0<before["st_size"]<=1024**2,"ordinary bounded public source required")\\n  raw=p.read_bytes()\\n  require(stamp(p)==before and len(raw)==before["st_size"]\\n          and (size is None or len(raw)==size) and hashlib.sha256(raw).hexdigest()==sha,\\n          "public source hash/stat differs: "+path)\\n  rows[path]={"path":path,"bytes":len(raw),"sha256":sha,"stat":before}\\n return rows\\n\\ndef allowed(path):\\n return any(path==base or path.is_relative_to(base) for base in (Path("/usr"),Path("/bin"),Path("/lib")))\\n\\ndef public_resolve(path,kind):\\n path=Path(path)\\n require(path.is_absolute() and allowed(path),"only /usr /bin /lib tool resources are admitted")\\n pending=list(path.parts[1:]);current=Path("/");links=[];seen=set()\\n while pending:\\n  candidate=current/pending.pop(0)\\n  require(allowed(candidate),"system path left the public allowlist")\\n  before=stamp(candidate)\\n  if stat.S_ISLNK(before["st_mode"]):\\n   require(str(candidate) not in seen and len(links)<40,"system symlink cycle or depth limit")\\n   seen.add(str(candidate));target=os.readlink(candidate)\\n   require(stamp(candidate)==before,"system symlink changed during readlink")\\n   links.append({"path":str(candidate),"target":target,"stat":before})\\n   target_path=Path(os.path.normpath(target if os.path.isabs(target) else str(candidate.parent/target)))\\n   require(allowed(target_path),"system symlink target left public roots")\\n   pending=list(target_path.parts[1:])+pending;current=Path("/")\\n  else:\\n   require(not pending or stat.S_ISDIR(before["st_mode"]),"non-directory system path component")\\n   current=candidate\\n before=stamp(current)\\n require((stat.S_ISREG(before["st_mode"]) and before["st_mode"]&0o111) if kind=="executable"\\n         else stat.S_ISDIR(before["st_mode"]),"system resource type differs")\\n return {"requested_path":str(path),"canonical_path":str(current),"symlink_chain":links,"stat":before}\\n\\ndef hash_executable(c,path,expected_stat):\\n before=stamp(path)\\n require(before==expected_stat and 0<before["st_size"]<=BINARY_LIMIT,"ordinary executable size/stat differs")\\n require(c.binary_bytes_read+before["st_size"]<=TOTAL_BINARY_READ_LIMIT,"512 MiB total executable read bound")\\n digest=hashlib.sha256();fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_CLOEXEC)\\n try:\\n  require({k:getattr(os.fstat(fd),k) for k in KEYS}==before,"opened executable identity changed")\\n  count=0\\n  while True:\\n   c.check();chunk=os.read(fd,1024**2)\\n   if not chunk:break\\n   count+=len(chunk);c.binary_bytes_read+=len(chunk)\\n   require(count<=before["st_size"] and c.binary_bytes_read<=TOTAL_BINARY_READ_LIMIT,"executable grew during bounded hash")\\n   digest.update(chunk)\\n  require(count==before["st_size"] and stamp(path)==before\\n          and {k:getattr(os.fstat(fd),k) for k in KEYS}==before,"executable changed while hashing")\\n finally:os.close(fd)\\n return {"bytes":count,"sha256":digest.hexdigest()}\\n\\ndef tool_snapshot(c):\\n rows={}\\n for name in ("clang","ld.lld","pahole"):\\n  c.check();selected=shutil.which(name,path=ENV["PATH"])\\n  require(type(selected) is str,"required tool missing from exact PATH")\\n  row=public_resolve(Path(selected),"executable")\\n  row.update(name=name,selected_path=selected,PATH=ENV["PATH"])\\n  row.update(hash_executable(c,Path(row["canonical_path"]),row["stat"]))\\n  require(public_resolve(Path(selected),"executable")=={k:row[k] for k in ("requested_path","canonical_path","symlink_chain","stat")},\\n          "tool resolution changed while hashing")\\n  rows[name]=row\\n return rows\\n\\ndef stop_owned(proc,tree,row):\\n row["forced_cleanup"]=True\\n for number,grace in ((signal.SIGTERM,2),(signal.SIGKILL,1)):\\n  end=time.monotonic()+grace;sent=set()\\n  while True:\\n   tree.signal_current(number,sent);tree.reap_adopted()\\n   if not tree.root_reaped and tree.root_waitable():\\n    tree.wait_root(proc,min(1.0,max(.001,end-time.monotonic())))\\n   if not tree.scan() or time.monotonic()>=end:break\\n   time.sleep(min(.05,max(0,end-time.monotonic())))\\n  if not tree.scan():break\\n if not tree.root_reaped:tree.wait_root(proc,1)\\n tree.reap_adopted()\\n row["cleanup_process_tree"]=tree.evidence()\\n\\ndef query(c,record,OwnedTree,name,argv,tool):\\n c.check()\\n row={"name":name,"argv":argv,"resolved_executable":tool["canonical_path"],\\n      "started_utc":utc(),"timeout_seconds":QUERY_SECONDS,"output_limit_bytes":OUTPUT_LIMIT,\\n      "child_started":False,"child_reaped":False,"exit_code":None,"forced_cleanup":False}\\n record["commands"].append(row)\\n query_started=time.monotonic()\\n tree=OwnedTree();proc=None;buffers={"stdout":bytearray(),"stderr":bytearray()};tree.enable()\\n try:\\n  deadline=min(time.monotonic()+QUERY_SECONDS,c.deadline_ns/10**9)\\n  proc=subprocess.Popen(argv,executable=tool["canonical_path"],cwd=ROOT,env=ENV,stdin=subprocess.DEVNULL,\\n                        stdout=subprocess.PIPE,stderr=subprocess.PIPE,start_new_session=True)\\n  try:\\n   tree.attach(proc);row.update(pid=proc.pid,child_started=True)\\n   with selectors.DefaultSelector() as poller:\\n    for key,stream in (("stdout",proc.stdout),("stderr",proc.stderr)):\\n     poller.register(stream,selectors.EVENT_READ,data=key)\\n    while True:\\n     c.check();require(time.monotonic()<deadline,"45 second tool query deadline exceeded")\\n     tree.scan()\\n     if tree.root_waitable():\\n      require(not [x for x in tree.scan() if x["pid"]!=proc.pid],"query exited with an owned descendant")\\n     else:tree.reap_adopted()\\n     if not poller.get_map() and tree.root_waitable():break\\n     if poller.get_map():\\n      for key,unused in poller.select(min(.1,max(0,deadline-time.monotonic()))):\\n       size=OUTPUT_LIMIT-sum(map(len,buffers.values()))\\n       chunk=os.read(key.fd,min(16384,size+1))\\n       if not chunk:poller.unregister(key.fileobj);continue\\n       buffers[key.data].extend(chunk[:size])\\n       require(len(chunk)<=size,"query output exceeded the combined 64 KiB cap")\\n     else:time.sleep(min(.02,max(0,deadline-time.monotonic())))\\n   require(tree.wait_root(proc,1),"normal bounded query wait failed")\\n   c.check()\\n   require(proc.returncode==0 and not tree.scan(),"query failed or owned descendants remained")\\n  except BaseException:\\n   try:stop_owned(proc,tree,row)\\n   except BaseException as cleanup_error:row["cleanup_error"]=repr(cleanup_error)\\n   raise\\n  finally:\\n   for stream in (proc.stdout,proc.stderr):stream.close()\\n   try:row["process_tree"]=tree.evidence()\\n   except BaseException as error:row["process_tree_error"]=repr(error)\\n   row.update(exit_code=proc.returncode,child_reaped=tree.root_reaped)\\n   if tree.root_reaped:\\n    try:os.waitpid(proc.pid,os.WNOHANG);row["already_reaped_ECHILD"]=False\\n    except ChildProcessError:row["already_reaped_ECHILD"]=True\\n   else:row["already_reaped_ECHILD"]=False\\n except BaseException as error:\\n  row["error"]=repr(error);raise\\n finally:\\n  try:tree.close()\\n  except BaseException as error:row["tree_close_error"]=repr(error)\\n  row["finished_utc"]=utc();row["elapsed_seconds"]=time.monotonic()-query_started\\n  for stream,b in buffers.items():\\n   raw=bytes(b);path=WORK/(name+"."+stream)\\n   write_new(path,raw)\\n   row[stream]={"path":str(path),"bytes":len(raw),"sha256":hashlib.sha256(raw).hexdigest(),\\n                "text":raw.decode("utf-8",errors="replace")}\\n require(row["child_reaped"] is True and row["already_reaped_ECHILD"] is True\\n         and not row["forced_cleanup"] and "error" not in row and "tree_close_error" not in row\\n         and row["process_tree"]["remaining_owned"]==[] and row["process_tree"]["open_owned_pidfd_count"]==0\\n         and row["process_tree"]["pidfd_errors"]==[] and row["process_tree"]["scan_errors"]==[],\\n         "query actual ownership/FD closure failed")\\n life=row["process_tree"]["pidfd_lifecycle"]\\n require(life["owned_opened"]==life["owned_closed"]==row["process_tree"]["historical_node_count"]\\n         and life["retired_on_poll_exit"]+life["retired_after_actual_wait"]==life["owned_closed"]\\n         and life["closed_at_finalization"]==0,"query pidfd retirement accounting differs")\\n return bytes(buffers["stdout"]).decode("utf-8",errors="strict")\\n\\ndef publish_producer(record, runner, started):\\n    """Same private-draft publication order as reviewed outer03; no success rewrite."""\\n    watched = {signal.SIGINT, signal.SIGTERM, signal.SIGHUP}\\n    old_mask = signal.pthread_sigmask(signal.SIG_BLOCK, watched)\\n    target = WORK / "result.json"\\n    published = False\\n    def outcome():\\n        pending = set(signal.sigpending()) & watched\\n        if runner.cancelled is None and pending:\\n            runner.cancelled = min(map(int, pending))\\n        record.update(finished_utc=utc(), elapsed_seconds=time.monotonic()-started,\\n                      cancelled_signal=runner.cancelled)\\n        if runner.cancelled is not None or time.monotonic_ns() >= runner.deadline_ns:\\n            record.update(complete=False, passed=False)\\n            record.setdefault("error", "cancelled or deadline expired before producer seal")\\n    try:\\n        before = stamp(target)\\n        outcome()\\n        for number in range(1, 4):\\n            state = (record["complete"], record["passed"], runner.cancelled, record.get("error"))\\n            draft = target.with_name(target.name + ".terminal-draft-%02d" % number)\\n            raw = (json.dumps(record, sort_keys=True, indent=2) + "\\\\n").encode()\\n            fd = os.open(draft, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)\\n            with os.fdopen(fd, "wb") as stream:\\n                stream.write(raw); stream.flush(); os.fsync(stream.fileno())\\n            require(stamp(target) == before, "owned producer checkpoint changed")\\n            outcome()\\n            if state != (record["complete"], record["passed"], runner.cancelled, record.get("error")):\\n                continue\\n            runner.terminal_sealed = True\\n            os.replace(draft, target)\\n            published = True\\n            break\\n        require(published, "producer terminal state did not stabilize")\\n    except BaseException as error:\\n        record.update(complete=False, passed=False, receipt_write_error=repr(error))\\n        runner.terminal_sealed = True\\n    finally:\\n        signal.pthread_sigmask(signal.SIG_SETMASK, old_mask)\\n    return published\\n\\ndef main():\\n parser=argparse.ArgumentParser(description=__doc__);parser.add_argument("--recipe-sha256",required=True);args=parser.parse_args()\\n require(re.fullmatch("[0-9a-f]{64}",args.recipe_sha256) is not None,"exact probe SHA required")\\n require(os.geteuid()==0 and Path(__file__).resolve(strict=True)==SELF,"fixed reviewed root probe required")\\n require(ROOT.resolve(strict=True)==ROOT and not os.path.lexists(WORK),"fresh canonical probe output required")\\n r=stamp(ROOT);require([r[k] for k in ("st_dev","st_ino","st_mode","st_uid","st_gid")]==[113,21981681,16832,0,0],"fixed control root changed")\\n c=Controller();started=time.monotonic();WORK.mkdir(mode=0o700)\\n record={"schema":"tb371fc-hwen-compiler-tools-resource-probe-v1","complete":False,"passed":False,\\n  "started_utc":utc(),"worker_pid":os.getpid(),"commands":[],"worker_budget_seconds":BUDGET,"query_seconds":QUERY_SECONDS,\\n  "combined_query_output_limit_bytes":OUTPUT_LIMIT,"single_executable_limit_bytes":BINARY_LIMIT,\\n  "total_executable_content_read_limit_bytes":TOTAL_BINARY_READ_LIMIT,"exact_env":ENV,\\n  "historical_recorded_versions":HISTORICAL,"historical_binary_hashes_available":False,\\n  "cc_argument":"CC=clang --sysroot=/work/research5-services/target-sysroot",\\n  "cc_compat_definition":{"inherits_main_CC":True,"added_argv":["--target=arm-linux-gnueabi"],"CLANG_FLAGS_added_to_lookup":False,\\n    "source_path":str(SOURCE/"arch/arm64/kernel/vdso32/Makefile"),"source_sha256":SOURCES[str(SOURCE/"arch/arm64/kernel/vdso32/Makefile")][1]},\\n  "source_inventory_reference":{"bytes":17407395,"sha256":"7a6c83e1e86291a0377a0cf6d5d9725a97fa0221d4c96c957bb4d6c8a50a6105"},\\n  "full_source_inventory_performed":False,"complete_sysroot_closure_claimed":False,\\n  "compile_or_make_executed":False,"include_file_contents_read":False,"private_key_read":False,\\n  "old_initramfs_read":False,"missing_sysroot_recreated":False,"automatic_retry_permitted":False}\\n write_new(RESULT,(json.dumps(record,sort_keys=True,indent=2)+"\\\\n").encode());c.install();published=False\\n try:\\n  record["source_inputs_before"]=source_snapshot(c,args.recipe_sha256)\\n  try:\\n   s=stamp(MISSING)\\n  except FileNotFoundError as error:\\n   require(error.errno==errno.ENOENT,"missing sysroot error differs")\\n   record["missing_sysroot_stat"]={"path":str(MISSING),"errno":error.errno,"error":repr(error),"observation":"ENOENT"}\\n  else:\\n   record["missing_sysroot_stat"]={"path":str(MISSING),"stat":s};raise ValueError("known missing sysroot unexpectedly exists")\\n  spec=importlib.util.spec_from_file_location("compiler_probe_owned_tree",OWNED)\\n  module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)\\n  record["resolved_tools_before"]=tool_snapshot(c)\\n  include={};record["current_version_first_lines"]={}\\n  for name,argv in QUERIES:\\n   output=query(c,record,module.OwnedTree,name,argv,record["resolved_tools_before"][argv[0]])\\n   if name.endswith("-version"):\\n    require(output.splitlines() and output.splitlines()[0]==HISTORICAL[argv[0]],"current tool version differs from historical observed version")\\n    record["current_version_first_lines"][argv[0]]=output.splitlines()[0]\\n   else:\\n    require(len(output.splitlines())==1 and output.strip(),"one include resource path required")\\n    p=Path(output.strip());row=public_resolve(p,"directory")\\n    include[name]={"lookup_argv":argv,"stdout_path":str(p),**row,"include_file_contents_read":False}\\n  record["include_directories"]=include\\n  record["resolved_tools_after"]=tool_snapshot(c)\\n  record["source_inputs_after"]=source_snapshot(c,args.recipe_sha256)\\n  require(record["resolved_tools_before"]==record["resolved_tools_after"],"current tool identity changed")\\n  require(record["source_inputs_before"]==record["source_inputs_after"],"pinned source changed")\\n  record["include_directories_after"]={}\\n  for name,row in include.items():\\n   after=public_resolve(Path(row["stdout_path"]),"directory")\\n   require(after=={k:row[k] for k in ("requested_path","canonical_path","symlink_chain","stat")},"include directory metadata changed")\\n   record["include_directories_after"][name]=after\\n  require([x["argv"] for x in record["commands"]]==[argv for name,argv in QUERIES],"exact five tool queries required")\\n  record.update(tool_identities_before_after_equal=True,source_identities_before_after_equal=True,\\n                include_directory_metadata_stable=True,query_count=5)\\n  c.check();record.update(complete=True,passed=True)\\n except BaseException as error:record.update(complete=False,passed=False,error=repr(error),traceback=traceback.format_exc())\\n finally:\\n  record["total_executable_content_bytes_read"]=c.binary_bytes_read\\n  if "source_inputs_before" in record and "source_inputs_after" not in record:\\n   try:record["source_inputs_after_on_failure"]=source_snapshot(c,args.recipe_sha256)\\n   except BaseException as error:record["source_after_error"]=repr(error)\\n  published=publish_producer(record,c,started)\\n  c.close()\\n  raw=RESULT.read_bytes()\\n  print(json.dumps({"schema":record["schema"],"passed":record["passed"],"complete":record["complete"],"published":published,\\n      "result":str(RESULT),"bytes":len(raw),"sha256":hashlib.sha256(raw).hexdigest(),"query_count":len(record["commands"]),\\n      "error":record.get("error"),"receipt_write_error":record.get("receipt_write_error")}),flush=True)\\n return 0 if published and record["passed"] else 1\\nif __name__=="__main__":raise SystemExit(main())\\n\'\nEXPECTED_SHA=\'e2bc63242728df5a693dfd077c8153fad9aff03092ce96333fab49116c8e5984\'\ndef require(ok,message):\n if not ok:raise ValueError(message)\ndef stamp(p):\n s=p.lstat();return {k:getattr(s,k) for k in KEYS}\ndef write_new(p,b):\n with p.open("xb") as f:f.write(b);f.flush();os.fsync(f.fileno())\nrequire(os.geteuid()==0,"fixed container root required")\nrequire(ROOT.resolve(strict=True)==ROOT,"fixed canonical control root required")\nbefore=stamp(ROOT)\nrequire([before[k] for k in ("st_dev","st_ino","st_mode","st_uid","st_gid")]==[113,21981681,16832,0,0],"control root identity differs")\nrequire(not os.path.lexists(PREP) and not os.path.lexists(OUT),"preserve existing probe preparation/output")\nraw=PAYLOAD.encode()\nrequire(hashlib.sha256(raw).hexdigest()==EXPECTED_SHA,"embedded exact probe differs")\ntree=ast.parse(PAYLOAD);compile(tree,str(PREP/"probe.py"),"exec")\nPREP.mkdir(mode=0o700);write_new(PREP/"probe.py",raw)\ncurrent=(PREP/"probe.py").read_bytes()\nrequire(current==raw,"created probe byte identity differs")\nrecord={"schema":"tb371fc-hwen-compiler-tools-probe-preparation-v1","complete":True,\n "source":{"path":str(PREP/"probe.py"),"bytes":len(raw),"sha256":EXPECTED_SHA,"stat":stamp(PREP/"probe.py")},\n "control_root_before":before,"control_root_after":stamp(ROOT),\n "queries_executed":False,"worker_executed":False,"make_or_compile_executed":False,\n "fixed_output":str(OUT),"output_absent":not os.path.lexists(OUT)}\nreceipt=(json.dumps(record,sort_keys=True,indent=2)+"\\n").encode();write_new(PREP/"preparation-result.json",receipt)\nprint(json.dumps({"complete":True,"source":record["source"],\n "preparation_receipt":{"path":str(PREP/"preparation-result.json"),"bytes":len(receipt),"sha256":hashlib.sha256(receipt).hexdigest(),"stat":stamp(PREP/"preparation-result.json")}}))\n'
PAYLOAD='from pathlib import Path\nimport base64,contextlib,hashlib,io,json,os,runpy,stat,sys,traceback\nsys.dont_write_bytecode=True\nROOT=Path("/build-hwen-91bf/hwen-control-recovery-01")\nPREP=ROOT/"hwen-compiler-tools-closure-read01-preparation"\nWORK=ROOT/"hwen-compiler-tools-closure-read01"\nSOURCE=PREP/"probe.py"\nWANTED=\'e2bc63242728df5a693dfd077c8153fad9aff03092ce96333fab49116c8e5984\'\nSIZE=18964\nKEYS=("st_dev","st_ino","st_mode","st_uid","st_gid","st_nlink","st_size","st_mtime_ns","st_ctime_ns")\nNAMES=["result.json"]+[name+"."+kind for name in ("clang-version","ld-lld-version","pahole-version","main-cc-include","compat-cc-include") for kind in ("stdout","stderr")]\ndef require(ok,message):\n if not ok:raise ValueError(message)\ndef stamp(p):\n s=p.lstat();return {k:getattr(s,k) for k in KEYS}\nrequire(os.geteuid()==0 and ROOT.resolve(strict=True)==ROOT,"fixed root namespace required")\nr=stamp(ROOT)\nrequire([r[k] for k in ("st_dev","st_ino","st_mode","st_uid","st_gid")]==[113,21981681,16832,0,0],"control root differs")\nrequire(not os.path.lexists(WORK),"preserve original one-time probe output")\nbefore=stamp(SOURCE)\nrequire(SOURCE.resolve(strict=True)==SOURCE and stat.S_ISREG(before["st_mode"]) and before["st_nlink"]==1 and before["st_size"]==SIZE,"exact ordinary probe required")\nraw=SOURCE.read_bytes()\nrequire(hashlib.sha256(raw).hexdigest()==WANTED and stamp(SOURCE)==before,"probe byte/stat admission differs")\nout=io.StringIO();code=1;error=None\ntry:\n sys.argv=[str(SOURCE),"--recipe-sha256",WANTED]\n with contextlib.redirect_stdout(out):\n  try:runpy.run_path(str(SOURCE),run_name="__main__")\n  except SystemExit as exc:\n   require(type(exc.code) is int,"worker exit must be integer");code=exc.code\n  else:code=0\nexcept BaseException:\n error=traceback.format_exc();code=1\nfiles={};errors={};total=0\nfor name in NAMES:\n p=WORK/name\n if not os.path.lexists(p):continue\n try:\n  s=stamp(p);limit=1024**2 if name=="result.json" else 65536\n  require(p.resolve(strict=True)==p and stat.S_ISREG(s["st_mode"]) and s["st_nlink"]==1 and 0<=s["st_size"]<=limit,"only fixed small original result/log captures")\n  b=p.read_bytes();total+=len(b)\n  require(len(b)==s["st_size"] and stamp(p)==s and total<=2*1024**2,"small capture changed or exceeded bound")\n  files[name]={"path":str(p),"bytes":len(b),"sha256":hashlib.sha256(b).hexdigest(),"stat":s,"base64":base64.b64encode(b).decode()}\n except BaseException as exc:errors[name]=repr(exc);code=1\ntry:\n after=stamp(SOURCE);current=SOURCE.read_bytes()\n require(after==before and hashlib.sha256(current).hexdigest()==WANTED and stamp(SOURCE)==after,"probe changed during execution")\nexcept BaseException as exc:errors["source_after"]=repr(exc);code=1\ntext=out.getvalue()\ntry:summary=json.loads(text)\nexcept BaseException as exc:summary=None;errors["summary"]=repr(exc);code=1\npacket={"schema":"tb371fc-hwen-compiler-tools-probe-inline-capture-v1",\n "body_exit_code":code,"worker_summary_raw":text,"worker_summary":summary,\n "source_before":before,"source_after":locals().get("after"),"source_sha256":WANTED,\n "files":files,"capture_errors":errors,"error":error}\nprint(json.dumps(packet,sort_keys=True),flush=True)\nraise SystemExit(code)\n'
CAPTURE_NAMES=['result.json', 'clang-version.stdout', 'clang-version.stderr', 'ld-lld-version.stdout', 'ld-lld-version.stderr', 'pahole-version.stdout', 'pahole-version.stderr', 'main-cc-include.stdout', 'main-cc-include.stderr', 'compat-cc-include.stdout', 'compat-cc-include.stderr']
def require(ok,message):
 if not ok:raise ValueError(message)

def now():return datetime.datetime.now(datetime.timezone.utc).isoformat()

def proc_identity(pid):
 raw=Path('/proc/%d/stat'%pid).read_text();fields=raw[raw.rindex(')')+2:].split()
 return {'pid':pid,'pgid':int(fields[2]),'sid':int(fields[3]),'starttime_ticks':int(fields[19])}

def run_client(argv,payload,row,limit):
 p=None;output=b'';error=b''
 row.update(argv=argv,child_started=False,child_reaped=False,forced_cleanup=False,started_utc=now())
 try:
  remaining=min(limit,deadline-time.monotonic()-4)
  require(remaining>0,'host deadline exhausted before Popen')
  row['actual_timeout_seconds']=remaining
  p=subprocess.Popen(argv,stdin=subprocess.PIPE if payload is not None else subprocess.DEVNULL,
                     stdout=subprocess.PIPE,stderr=subprocess.PIPE,start_new_session=True)
  # Every action after Popen belongs to this cleanup try, including identity capture.
  row.update(child_started=True,pid=p.pid)
  own=proc_identity(p.pid);row['owned_identity']=own
  require(own['pgid']==p.pid and own['sid']==p.pid,'owned host client session differs')
  output,error=p.communicate(payload.encode() if payload is not None else None,timeout=remaining)
  row.update(exit_code=p.returncode,child_reaped=True,wait_method='Popen.communicate')
  require(p.returncode==0,'single authorized client returned failure; no automatic retry')
  require(len(output)<=1536*1024 and len(error)<=65536,'bounded host result transport exceeded')
 except BaseException as failure:
  row['remote_state_requires_inspection']=True
  if isinstance(failure,subprocess.TimeoutExpired):output=failure.output or output;error=failure.stderr or error
  if p is not None:
   for number,seconds in ((signal.SIGTERM,2),(signal.SIGKILL,1)):
    if p.returncode is not None:break
    row['forced_cleanup']=True
    try:
     current=proc_identity(p.pid)
     if current==row.get('owned_identity'):os.killpg(p.pid,number)
     else:row.setdefault('cleanup_errors',[]).append('owned host client identity changed')
    except (ProcessLookupError,FileNotFoundError):pass
    except BaseException as cleanup_error:row.setdefault('cleanup_errors',[]).append(repr(cleanup_error))
    try:
     code=p.wait(timeout=seconds)
     row.setdefault('cleanup_waits',[]).append({'timeout_seconds':seconds,'exit_code':code})
    except subprocess.TimeoutExpired:continue
    except BaseException as cleanup_error:row.setdefault('cleanup_errors',[]).append(repr(cleanup_error))
  row['error']=traceback.format_exc();raise
 finally:
  if p is not None:
   row.update(exit_code=p.returncode,child_reaped=p.returncode is not None)
   if p.returncode is not None:
    try:os.waitpid(p.pid,os.WNOHANG);row['already_reaped_ECHILD']=False
    except ChildProcessError:row['already_reaped_ECHILD']=True
   else:row.setdefault('cleanup_errors',[]).append('host client remains unreaped after bounded cleanup')
   for stream in (p.stdin,p.stdout,p.stderr):
    if stream is not None:stream.close()
  row.update(stdout=output.decode(errors='replace'),stderr=error.decode(errors='replace'),
             stdout_bytes=len(output),stdout_sha256=hashlib.sha256(output).hexdigest(),
             stderr_bytes=len(error),stderr_sha256=hashlib.sha256(error).hexdigest(),finished_utc=now())
 return output

def inspect_fixed_instance():
 fmt='{"Id":{{json .Id}},"Name":{{json .Name}},"Running":{{json .State.Running}},"Pid":{{json .State.Pid}},"StartedAt":{{json .State.StartedAt}},"Image":{{json .Image}}}'
 proof={};record['inspection_child']=proof
 raw=run_client(PREFIX+['docker','inspect','--format',fmt,FIXED_ID,FIXED_NAME],None,proof,60)
 rows=[json.loads(line) for line in raw.decode().splitlines()]
 require(rows==[EXPECTED,EXPECTED],'fixed Linux ID/name, instance, or image changed')
 record['fixed_container_before']=rows


def write_new(path,raw):
 with path.open("xb") as stream:stream.write(raw);stream.flush();os.fsync(stream.fileno())
def stamp(path):
 s=path.lstat()
 return {key:getattr(s,key) for key in ("st_dev","st_ino","st_mode","st_uid","st_gid","st_nlink","st_size","st_mtime_ns","st_ctime_ns")}
def save():
 raw=(json.dumps(record,sort_keys=True,indent=2)+"\n").encode()
 require(len(raw)<=2*1024**2,"host receipt limit exceeded")
 tmp=OUT/"host-result.tmp"
 with tmp.open("wb") as stream:stream.write(raw);stream.flush();os.fsync(stream.fileno())
 os.replace(tmp,RESULT)
require(os.geteuid()==1000 and BASE.resolve(strict=True)==BASE,"existing ezra host root required")
require(Path(__file__).resolve(strict=True)==HOST_SOURCE,"fixed compiler probe host source required")
source_before=stamp(HOST_SOURCE);host_raw=HOST_SOURCE.read_bytes()
require(stamp(HOST_SOURCE)==source_before,"host source changed during admission")
OUT.mkdir(mode=0o700)
started=time.monotonic();deadline=started+BUDGET
record={"schema":"tb371fc-hwen-compiler-tools-probe-host-v1","complete":False,"passed":False,
 "started_utc":now(),"host_budget_seconds":BUDGET,"worker_budget_seconds":600,
 "query_budget_seconds":45,"worker_query_count":5,"commands":[],"automatic_retry_permitted":False,
 "host_source":{"path":str(HOST_SOURCE),"bytes":len(host_raw),"sha256":hashlib.sha256(host_raw).hexdigest(),"stat":source_before},
 "worker_source":WORKER_ID,"stage_payload_sha256":hashlib.sha256(STAGE.encode()).hexdigest(),
 "execution_payload_sha256":hashlib.sha256(PAYLOAD.encode()).hexdigest(),"probe_execution_requested":False}
save()
try:
 inspect_fixed_instance()
 stage_row={"label":"exclusive-prepare-only"};record["commands"].append(stage_row);save()
 raw=run_client(PREFIX+["docker","exec","-i","-w",CONTROL,FIXED_ID,"python3","-B","-"],STAGE,stage_row,180)
 created=json.loads(raw)
 require(created["complete"] is True and created["source"]["bytes"]==WORKER_ID["bytes"]
         and created["source"]["sha256"]==WORKER_ID["sha256"],"created compiler probe differs")
 record["preparation"]=created
 write_new(OUT/"preparation-stdout.json",raw);save()
 proof={"label":"single-readonly-five-query-probe"};record["commands"].append(proof)
 record["probe_execution_requested"]=True;record["probe_execution_requested_utc"]=now();save()
 raw=run_client(PREFIX+["docker","exec","-i","-w",CONTROL,FIXED_ID,"python3","-B","-"],PAYLOAD,proof,900)
 packet=json.loads(raw)
 require(packet["schema"]=="tb371fc-hwen-compiler-tools-probe-inline-capture-v1"
         and packet["body_exit_code"]==0 and packet["capture_errors"]=={} and packet["error"] is None,
         "actual probe or original-output capture failed")
 require(packet["source_before"]==packet["source_after"] and packet["source_sha256"]==WORKER_ID["sha256"],
         "probe source changed")
 summary=packet["worker_summary"]
 require(summary["complete"] is True and summary["passed"] is True and summary["published"] is True
         and summary["query_count"]==5,"actual worker summary did not pass")
 require(set(packet["files"])==set(CAPTURE_NAMES),"exact fixed result/log file set required")
 copies={}
 capture=OUT/"actual-evidence";capture.mkdir(mode=0o700)
 for name,row in packet["files"].items():
  b=base64.b64decode(row["base64"],validate=True)
  require(len(b)==row["bytes"] and hashlib.sha256(b).hexdigest()==row["sha256"],"captured raw identity differs")
  write_new(capture/name,b)
  copies[name]={"origin":{key:row[key] for key in ("path","bytes","sha256","stat")},
                "copy":{"path":str(capture/name),"stat":stamp(capture/name)}}
 actual_raw=(capture/"result.json").read_bytes();actual=json.loads(actual_raw)
 require(actual["complete"] is True and actual["passed"] is True and actual["cancelled_signal"] is None
         and "error" not in actual and len(actual["commands"])==5
         and actual["tool_identities_before_after_equal"] is True and actual["source_identities_before_after_equal"] is True
         and actual["compile_or_make_executed"] is False and actual["complete_sysroot_closure_claimed"] is False,
         "actual terminal worker receipt does not qualify this five-query observation")
 require(all(row["child_reaped"] is True and row["already_reaped_ECHILD"] is True
             and type(row["exit_code"]) is int and row["exit_code"]==0
             and row["forced_cleanup"] is False and "error" not in row
             for row in actual["commands"]),"five query children did not actually exit/reap")
 require(summary["bytes"]==len(actual_raw) and summary["sha256"]==hashlib.sha256(actual_raw).hexdigest(),
         "summary and raw result differ")
 record["actual_result"]=copies["result.json"]["origin"]
 record["original_output_copies"]=copies
 write_new(OUT/"inline-capture.json",raw)
 record["inline_capture_identity"]={"bytes":len(raw),"sha256":hashlib.sha256(raw).hexdigest()}
 record["worker_summary"]=summary
 require(time.monotonic()<deadline,"host deadline reached before terminal qualification")
 record.update(complete=True,passed=True)
except BaseException:
 record.update(complete=False,passed=False,error=traceback.format_exc())
 # Keep any actual failed worker originals from the same returned stdout.
 try:
  raw=record["commands"][-1].get("stdout","").encode()
  packet=json.loads(raw)
  if packet.get("schema")=="tb371fc-hwen-compiler-tools-probe-inline-capture-v1":
   failure=OUT/"failed-actual-evidence";failure.mkdir(mode=0o700);copies={}
   for name,row in packet.get("files",{}).items():
    require(name in CAPTURE_NAMES,"failure capture path outside fixed scope")
    b=base64.b64decode(row["base64"],validate=True)
    require(len(b)==row["bytes"] and len(b)<=1024**2 and hashlib.sha256(b).hexdigest()==row["sha256"],"failed raw identity differs")
    write_new(failure/name,b)
    copies[name]={"path":str(failure/name),"bytes":len(b),"sha256":row["sha256"],"origin_stat":row["stat"]}
   record["failed_original_output_copies"]=copies
   record["failed_worker_summary"]=packet.get("worker_summary")
 except BaseException as error:record["failure_capture_error"]=repr(error)
finally:
 try:
  after=stamp(HOST_SOURCE)
  require(after==source_before and HOST_SOURCE.read_bytes()==host_raw and stamp(HOST_SOURCE)==after,"host source changed")
  record["host_source_after"]=after;record["host_source_unchanged"]=True
 except BaseException:
  record.update(complete=False,passed=False,host_source_error=traceback.format_exc())
 record.update(finished_utc=now(),elapsed_seconds=time.monotonic()-started)
 if record["elapsed_seconds"]>=BUDGET:record.update(complete=False,passed=False,deadline_exceeded=True)
 save()
 terminal=RESULT.read_bytes()
 print(json.dumps({"passed":record["passed"],"complete":record["complete"],"actual_result":record.get("actual_result"),
  "host_result":{"path":str(RESULT),"bytes":len(terminal),"sha256":hashlib.sha256(terminal).hexdigest()},
  "error":record.get("error")},sort_keys=True),flush=True)
raise SystemExit(0 if record["passed"] and record["complete"] else 1)
