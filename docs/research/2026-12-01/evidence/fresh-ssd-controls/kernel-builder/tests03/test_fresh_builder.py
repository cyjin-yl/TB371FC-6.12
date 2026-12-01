#!/usr/bin/env python3
"""Seven bounded synthetic consumer checks; no live namespace, build or key qualification."""
from __future__ import annotations
import argparse,ast,copy,hashlib,importlib.util,io,json,math,os,re,select,selectors,shutil,signal,stat,subprocess,sys,time,traceback,types
from pathlib import Path,PurePosixPath
PREP=Path("/build-hwen-91bf/hwen-control-recovery-01/hwen-fresh-ssd-builder-tests03")
SOURCES=Path("/build-hwen-91bf/hwen-control-recovery-01/hwen-fresh-ssd-kernel-preparation04")
WORK=Path("/build-hwen-91bf/hwen-fresh-ssd-builder-selfcheck-02")
SELF=PREP/"test_fresh_builder.py"
RESULT=WORK/"result.json"
PINS={
 "fresh_profile.py":"5cadce1496b6a4b449cd232fbb39e01bf4009c3b27b87973a6e9fdc93c3183e6",
 "build_fresh_kernel.py":"0ef2db945c1a22e480c317fe987d39c848cb17cba413347df26d7e57cac7bc15",
 "run_fresh_kernel.py":"51a5e0e32058921b6e09e756d3b100088a3fc3bb0f8f92b954f7bcceecbb9199",
 "kernel_runtime.py":"674b5e1f783da765498cb080a2f2fd49ea78f8912e299cae832672eccf76ac41",
 "kernel_outer_runtime.py":"9c1ddbc2671baa1282dde992bf3b4b30fddf15de6624a8fe5e97167d03391339",
 "owned_tree.py":"5769e81824199956c3cda9d1f6be15a47e97191fabe124dbc648b5e1b378edd6",
 "hwen_recipe_support.py":"9a030900a6cfa5903c2801b7465ea716b6032e5880b9f2fc434b607e8fc2a81e"}
K=("st_dev","st_ino","st_mode","st_uid","st_gid","st_nlink","st_size","st_mtime_ns","st_ctime_ns")
DEADLINE=time.monotonic()+60
def check(v,m):
 if not v:raise AssertionError(m)
def snapshot(p):
 before={k:getattr(p.lstat(),k) for k in K}
 check(stat.S_ISREG(before["st_mode"]) and before["st_nlink"]==1,"ordinary test input")
 raw=p.read_bytes()
 check({k:getattr(p.lstat(),k) for k in K}==before,"test input changed")
 return raw,{"path":str(p),"bytes":len(raw),"sha256":hashlib.sha256(raw).hexdigest(),"stat":before}
def copy_json(v):return json.loads(json.dumps(v))
def hash_text(s):return hashlib.sha256(s.encode()).hexdigest()
def statrow(mode=stat.S_IFREG|0o600,size=1,ino=1):
 return dict(zip(K,(113,ino,mode,0,0,1,size,1790000000000000001,1790000000000000001)))
def desc(path,size=8,sha=None,ino=1):
 return {"path":str(path),"bytes":size,"sha256":sha or hash_text(str(path)),
         "stat":statrow(size=size,ino=ino)}
def bare_module(source):
 tree=ast.parse(source)
 # Only declarations and literal/Path constant assignments; no bootstrap if/for or main.
 nodes=[n for n in tree.body if isinstance(n,(ast.FunctionDef,ast.ClassDef,ast.Assign,ast.AnnAssign))]
 env={"__name__":"synthetic_fresh_profile","Path":Path,"hashlib":hashlib,"importlib":__import__("importlib"),
      "json":json,"math":math,"os":os,"re":re,"shutil":shutil,"stat":stat,"sys":sys}
 exec(compile(ast.Module(body=nodes,type_ignores=[]),"<exact-profile-declarations>","exec"),env)
 return env
def functions(source,names,env):
 tree=ast.parse(source)
 nodes=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name in names]
 check({n.name for n in nodes}==set(names),"exact function selection")
 exec(compile(ast.Module(body=nodes,type_ignores=[]),"<exact-selected-definitions>","exec"),env)

parser=argparse.ArgumentParser()
parser.add_argument("--body-sha256",required=True)
args=parser.parse_args()
check(sys.flags.optimize==0 and os.environ.get("PYTHONOPTIMIZE")=="0","real assertions must remain enabled")
before={};raw={}
for name,pin in PINS.items():
 b,row=snapshot(SOURCES/name);check(row["sha256"]==pin,"production source pin")
 raw[name]=b.decode();before[str(SOURCES/name)]=row
b,row=snapshot(PREP/"module-paths-reference.json")
check(row["bytes"]==4104 and row["sha256"]=="475a7e0e910618d540c7690eea60c7085e4c725d2c099a3eeda64ec65758eb97","public module path cohort")
paths=json.loads(b);before[str(PREP/"module-paths-reference.json")]=row
b,row=snapshot(SELF);check(row["sha256"]==args.body_sha256,"body source pin");before[str(SELF)]=row
source=bare_module(raw["fresh_profile.py"])
# Pure reviewed FD metadata function only; no OwnedTree object or process is created.
fd_env={"require":source["require"],"select":select}
functions(raw["kernel_runtime.py"],{"validate_pidfd_lifecycle"},fd_env)
audit_counts={"forbidden_open":0,"spawn":0,"mutation":0}
readable=set(before)
def audit(event,args):
 if event=="open":
  target,mode,flags=args
  if type(target) not in (str,bytes):
   audit_counts["forbidden_open"]+=1;raise AssertionError("body opened an unapproved fd")
  target=os.fsdecode(target)
  writing=bool(flags&(os.O_WRONLY|os.O_RDWR|os.O_CREAT|os.O_TRUNC|os.O_APPEND))
  if (writing and target!=str(RESULT)) or (not writing and target not in readable):
   audit_counts["forbidden_open"]+=1;raise AssertionError("body opened unapproved file: "+target)
 elif event in ("subprocess.Popen","os.system","os.posix_spawn","os.posix_spawnp","os.exec","os.fork","os.forkpty"):
  audit_counts["spawn"]+=1;raise AssertionError("no child is permitted in metadata body")
 elif event in ("os.mkdir","os.rmdir","os.remove","os.rename","os.link","os.symlink","os.chmod","os.chown","os.truncate"):
  audit_counts["mutation"]+=1;raise AssertionError("no filesystem mutation in metadata body")
sys.addaudithook(audit)
record={"schema":"tb371fc-hwen-fresh-ssd-builder-selfcheck-v1","complete":False,"passed":False,
 "optimize":sys.flags.optimize,"groups":[],"source_before":before,
 "synthetic_receipts_and_module_payloads":True,"fake_live_filesystem":True,"fake_pure_dependency_apis":True,
 "actual_new_namespace_qualified":False,"actual_kernel_built":False,"private_key_read":False,
 "actual_source_inventory_or_tool_queries":False,"production_source_modified":False}
rejects=[]
def reject(label,call):
 try:call()
 except ValueError as e:
  rejects.append({"label":label,"error_type":"ValueError","message":str(e)})
 else:raise AssertionError("negative case was accepted: "+label)
 # AssertionError/audit/spawn sentinels are deliberately not rejection successes.

def input_fixture(mutator=None):
 e=bare_module(raw["fresh_profile.py"])
 rows={role:desc(path,ino=i+100) for i,(role,path) in enumerate(e["PATHS"].items())}
 for role,pin in e["FIXED"].items():
  rows[role].update(pin);rows[role]["stat"]["st_size"]=pin["bytes"]
 instance={"Id":"d"*64,"Pid":12345,"StartedAt":"2026-12-01T00:00:00Z","Image":"sha256:"+"e"*64}
 dirs={}
 for i,p in enumerate((e["B"],e["CONTROL"],e["B"]/"tmp",e["SOURCE"],e["BASELINE"])):
  dirs[str(p)]=statrow(stat.S_IFDIR|0o700,4096,10000+i)
 root={k:dirs[str(e["B"])][k] for k in e["ROOT_KEYS"]}
 sid=lambda role:{k:rows[role][k] for k in ("path","bytes","sha256")}
 sq={"candidate_source":str(e["SOURCE"]),"retained_baseline_source":str(e["BASELINE"]),
     "source_inventory":sid("source_inventory"),"baseline_inventory":sid("baseline_inventory"),
     "provision_receipt":sid("provision_receipt"),"tool_qualification":sid("tool_receipt"),
     "tool_host_qualification":sid("tool_host_receipt"),"candidate_root_stat":dirs[str(e["SOURCE"])],
     "baseline_root_stat":dirs[str(e["BASELINE"])],"instance":instance}
 resources={};links={};tools={}
 for i,name in enumerate(e["TOOLCHAIN"]):
  canonical="/usr/lib/llvm-19/bin/"+("lld" if name=="ld.lld" else name) if name!="pahole" else "/usr/bin/pahole"
  selected="/usr/lib/llvm-19/bin/ld.lld" if name=="ld.lld" else canonical
  st=statrow(stat.S_IFREG|0o755,100+i,2000+i);resources[canonical]=st;chain=[]
  if name=="ld.lld":
   lst=statrow(stat.S_IFLNK|0o777,3,3000+i);resources[selected]=lst;links[selected]="lld"
   chain=[{"path":selected,"target":"lld","stat":lst}]
  tools[name]={"name":name,"PATH":e["PATH_ENV"],"selected_path":selected,"requested_path":selected,
       "canonical_path":canonical,"bytes":st["st_size"],"sha256":hash_text(name),"stat":copy_json(st),"symlink_chain":chain}
 include="/usr/lib/llvm-19/lib/clang/19/include"
 dirs[include]=statrow(stat.S_IFDIR|0o755,210,4000)
 includes={}
 for name in ("main-cc-include","compat-cc-include"):
  argv=["clang","--sysroot="+str(e["SYSROOT"])]
  if name=="compat-cc-include":argv+=["--target=arm-linux-gnueabi"]
  argv+=["-print-file-name=include"]
  includes[name]={"lookup_argv":argv,"requested_path":include,"canonical_path":include,
                  "stat":dirs[include],"symlink_chain":[]}
 tq={"instance":instance,"provision_receipt":rows["provision_receipt"],"versions":e["TOOLCHAIN"],
     "tools":tools,"include_directories":includes,
     "sysroot":{"path":str(e["SYSROOT"]),"absent":True,"alias_created":False},
     "source_coverage":{"source_inventory":e["SOURCE_ID"],"config":e["CONFIG_ID"],
          "image_modules_sysroot_dependency_excluded":True,"cc_literal":e["CC_LITERAL"],"old_namespace_recreated":False}}
 hq={"instance":instance,"tool_qualification":rows["tool_receipt"],"host_qualification":rows["tool_host_receipt"],
     "provision_receipt":rows["provision_receipt"],"host_actual_clients":3,
     "fixed_instance_before_after_equal":True,"five_query_worker_and_host_jointly_qualified":True,
     "historical_source_coverage_reexecuted":False}
 binding={"schema":"tb371fc-hwen-fresh-ssd-build-inputs-v1","complete":True,"passed":True,
    "instance":instance,"ssd_root_identity":root,"resource_policy":e["RESOURCE_POLICY"],"inputs":rows,
    "source_qualification":sq,"tool_qualification":tq,"tool_host_qualification":hq}
 base={"drivers/video/backlight/tb371fc-ktz8866.c":{"type":"file","executable":False,**e["BASE_DRIVER"]},
       "drivers/video/backlight/Kconfig":{"type":"file","executable":False,**e["BASE_KCONFIG"]}}
 candidate=copy_json(base)
 for rel,pin in {**e["CHANGED"],e["DTS_REL"]:e["DTS_ID"]}.items():
  candidate[rel]={"type":"file","executable":False,**pin}
 data={
 "source_receipt":{"instance":instance},"source_outer":{"instance":instance},
 "provision_receipt":{"synthetic":True},"tool_receipt":{"synthetic":True},
 "tool_host_receipt":{"instance_before":{"Mounts":[{"Type":"bind","Source":e["CT_BIND_SOURCE"],"Destination":str(e["B"]),"RW":True}]}},
 "source_inventory":candidate,"baseline_inventory":base,"module_paths":paths}
 state={"e":e,"rows":rows,"binding":binding,"sq":sq,"tq":tq,"hq":hq,"dirs":dirs,"resources":resources,
        "links":links,"data":data,"api_calls":[],"fake_reads":[]}
 if mutator:mutator(state)
 br=desc(e["BINDING"],len(json.dumps(binding).encode()),hash_text("synthetic reviewed input binding"),999)
 bypath={str(e["PATHS"][role]):row for role,row in rows.items() if role in e["PATHS"]}
 bypath[str(e["BINDING"])]=br
 def pub(path,wanted=None,limit=None):
  key=str(path);state["fake_reads"].append(key)
  row=copy_json(bypath[key])
  if wanted is not None:
   expected=e["payload"](wanted) if type(wanted) is dict else {"bytes":row["bytes"],"sha256":e["digest"](wanted)}
   e["require"](e["payload"](row)==expected,"fake public byte identity mismatch")
  return row
 def rjson(path,wanted=None,limit=32*1024**2):
  row=pub(path,wanted,limit)
  if str(path)==str(e["BINDING"]):return copy_json(binding),row
  role=next(role for role,p in e["PATHS"].items() if str(p)==str(path))
  return copy_json(data[role]),row
 def full(role,value):
  check(set(value)=={"path","bytes","sha256","stat"} and value==rows[role],"consumer passed full current descriptor to "+role)
  e["full_stat"](value["stat"])
  state["api_calls"].append(role)
 def vp(record,value):
  full("provision_receipt",value)
  return copy_json({"instance":instance,"ssd_root_identity":root,"resource_policy":e["RESOURCE_POLICY"]})
 def vt(record,value):full("tool_receipt",value);return copy_json(tq)
 def vh(host,tool,hostid,toolid):
  full("tool_host_receipt",hostid);full("tool_receipt",toolid);return copy_json(hq)
 def vs(record,outer,value):
  check(set(value)=={"path","bytes","sha256"} and value==sid("source_receipt"),"source API receives only exact ID3")
  state["api_calls"].append("source-receipt-ID3")
  return copy_json(sq)
 tools_api=types.SimpleNamespace(validate_provision=vp,validate_tools_qualification=vt,validate_tools_host_qualification=vh)
 source_api=types.SimpleNamespace(validate_source_reconstruction=vs)
 e["public"]=pub;e["read_json"]=rjson
 e["read_public"]=lambda path,wanted=None,limit=None:(b"SYNTHETIC-CONFIG-NOT-AN-ACTUAL-BUILD",pub(path,wanted,limit))
 e["load_public"]=lambda name,path,wanted:tools_api if str(path)==str(e["PATHS"]["tool_qualifier"]) else source_api
 metadata={**dirs,**resources}
 class FakePath:
  def __init__(self,p):self.p=PurePosixPath(str(p))
  def __str__(self):return str(self.p)
  def __eq__(self,other):return str(self)==str(other)
  def __hash__(self):return hash(str(self))
  def __truediv__(self,other):return FakePath(self.p/str(other))
  @property
  def parent(self):return FakePath(self.p.parent)
  @property
  def parts(self):return self.p.parts
  def is_absolute(self):return self.p.is_absolute()
  def resolve(self,strict=False):
   current=self
   for unused in range(8):
    if str(current) not in links:break
    dest=PurePosixPath(links[str(current)])
    current=FakePath(dest if dest.is_absolute() else current.p.parent/dest)
   if strict and str(current) not in metadata:raise FileNotFoundError(str(current))
   return current
  def lstat(self):return types.SimpleNamespace(**metadata[str(self)])
  def is_symlink(self):return str(self) in links
 e["Path"]=FakePath
 e["stamp"]=lambda path:copy_json(metadata[str(path)])
 original_canonical=e["canonical_dir"]
 e["canonical_dir"]=lambda path:original_canonical(FakePath(path))
 e["os"]=types.SimpleNamespace(access=lambda path,mode:str(path) in metadata,
      X_OK=os.X_OK,readlink=lambda path:links[str(path)],
      path=types.SimpleNamespace(lexists=lambda path:str(path) in metadata))
 e["require"](not e["os"].path.lexists(e["SYSROOT"]),"fake absent sysroot")
 state["run"]=lambda:e["Inputs"](br["sha256"])
 return state


def outer_read_fixture(*,stale_control=False,full_wanted=False):
 """Real outer preflight/read/final-read code over an in-memory read-only file API."""
 profile=bare_module(raw["fresh_profile.py"])
 files={};metadata={};handles={};counts={"opened":0,"closed":0,"read_calls":0}
 class MemoryPath:
  def __init__(self,p):self.p=PurePosixPath(str(p))
  def __str__(self):return str(self.p)
  def __eq__(self,other):return str(self)==str(other)
  def __hash__(self):return hash(str(self))
  def __truediv__(self,name):return MemoryPath(self.p/str(name))
  @property
  def name(self):return self.p.name
  @property
  def parent(self):return MemoryPath(self.p.parent)
  def with_name(self,name):return MemoryPath(self.p.with_name(name))
  def is_absolute(self):return self.p.is_absolute()
  def resolve(self,strict=False):
   if strict and str(self) not in metadata:raise FileNotFoundError(str(self))
   return self
  def is_symlink(self):return False
  def lstat(self):return types.SimpleNamespace(**metadata[str(self)])
  def read_bytes(self):
   check(str(self) in files,"normal import bootstrap stays in virtual exact files")
   return files[str(self)]
  @property
  def parts(self):return self.p.parts
 def put(path,value):
  key=str(path)
  if key not in files:
   files[key]=value;metadata[key]=statrow(size=len(value),ino=9000+len(files))
  return {"path":key,"bytes":len(files[key]),"sha256":hashlib.sha256(files[key]).hexdigest(),"stat":copy_json(metadata[key])}
 def open_read(path,flags):
  check(flags==(os.O_RDONLY|os.O_NOFOLLOW|os.O_CLOEXEC),"actual read must request exact readonly flags")
  key=str(path);check(key in files,"read outside virtual exact input set")
  fd=1000+counts["opened"];counts["opened"]+=1;handles[fd]=key;return fd
 def wrap_read(fd,mode,closefd=True):
  check(fd in handles and mode=="rb" and closefd is False,"actual fd wrapper contract")
  counts["read_calls"]+=1
  return io.BytesIO(files[handles[fd]])
 def close_read(fd):
  check(fd in handles,"virtual descriptor closed once")
  del handles[fd];counts["closed"]+=1
 fake_os=types.SimpleNamespace(O_RDONLY=os.O_RDONLY,O_NOFOLLOW=os.O_NOFOLLOW,O_CLOEXEC=os.O_CLOEXEC,
   open=open_read,fdopen=wrap_read,close=close_read,fstat=lambda fd:types.SimpleNamespace(**metadata[handles[fd]]),
   geteuid=lambda:0,getpriority=lambda *args:0,PRIO_PROCESS=0,getpid=lambda:424242,
   environ={k:str(profile["B"]/"tmp") for k in ("TMPDIR","TMP","TEMP")},
   path=types.SimpleNamespace(lexists=lambda p:False))
 # Import complete, unchanged source modules through a normal memory loader.
 # Virtual os/pathlib provide the readonly filesystem; no missing module is
 # injected into a production module's globals.
 def virtual_disk_usage(path):
  check(str(path)==str(profile["B"]),"virtual disk usage accepts only exact SSD B")
  counts["disk_usage_calls"]=counts.get("disk_usage_calls",0)+1
  return types.SimpleNamespace(total=32*1024**3,used=12*1024**3,free=20*1024**3)
 fake_shutil=types.ModuleType("shutil");fake_shutil.__dict__.update(vars(shutil));fake_shutil.disk_usage=virtual_disk_usage
 fake_os_module=types.ModuleType("os");fake_os_module.__dict__.update(vars(os));fake_os_module.__dict__.update(vars(fake_os))
 fake_pathlib=types.ModuleType("pathlib");fake_pathlib.__dict__.update(vars(__import__("pathlib")));fake_pathlib.Path=MemoryPath
 fake_owned=types.ModuleType("owned_tree")
 fake_owned.OwnedTree=lambda:(_ for _ in ()).throw(AssertionError("no process tree in metadata test"))
 fake_owned.process_info=lambda *a:(_ for _ in ()).throw(AssertionError("no proc tree read"))
 fake_owned.utc=lambda:"synthetic-utc"
 env={name:MemoryPath(profile[name]) for name in ("B","CONTROL","WORK","CLAIM","OUTER_RESULT","OUTER_LOG","BINDING")}
 env["PATHS"]={name:MemoryPath(p) for name,p in profile["PATHS"].items()}
 env["SELF"]=env["CONTROL"]/"run_fresh_kernel.py"
 env["PRODUCER"]=env["CONTROL"]/"build_fresh_kernel.py"
 for i,path in enumerate((env["B"],env["CONTROL"],env["B"]/"tmp")):
  metadata[str(path)]=statrow(stat.S_IFDIR|0o700,4096,8000+i)
 outer_id=put(env["SELF"],raw["run_fresh_kernel.py"].encode())
 binding_id=put(env["BINDING"],b'{"synthetic":"bound input"}\n')
 original=raw["build_fresh_kernel.py"]
 bound=original.replace("REVIEWED_OUTER_SHA = None","REVIEWED_OUTER_SHA = "+repr(outer_id["sha256"]))
 bound=bound.replace("REVIEWED_INPUT_BINDING_SHA = None","REVIEWED_INPUT_BINDING_SHA = "+repr(binding_id["sha256"]))
 producer_id=put(env["PRODUCER"],bound.encode())
 controls={}
 for name in ("build_fresh_kernel.py","run_fresh_kernel.py","fresh_profile.py","kernel_runtime.py",
              "kernel_outer_runtime.py","owned_tree.py","hwen_recipe_support.py"):
  controls[name]=put(env["CONTROL"]/name,raw[name].encode())
 rows={role:put(path,("synthetic dependency "+role).encode()) for role,path in env["PATHS"].items()}
 if stale_control:
  controls["fresh_profile.py"]["stat"]["st_ctime_ns"]+=1
 fake_api=types.SimpleNamespace(REVIEWED_OUTER_SHA=outer_id["sha256"],
   REVIEWED_INPUT_BINDING_SHA=binding_id["sha256"],reviewed=lambda:None,
   control_sources=lambda *args:copy_json(controls))
 qualified=types.SimpleNamespace(rows=copy_json(rows),projection=lambda:{"synthetic-qualified-API":True})
 def make_inputs(value):
  check(value==binding_id["sha256"],"outer sends exact input pin to synthetic qualifier")
  return qualified
 names={"fresh_profile":"fresh_profile.py","kernel_outer_runtime":"kernel_outer_runtime.py","run_fresh_kernel":"run_fresh_kernel.py"}
 class MemoryLoader:
  def create_module(self,spec):return None
  def exec_module(self,module):
   name=names[module.__name__];module.__file__=str(env["CONTROL"]/name)
   exec(compile(raw[name],"<normal-import:"+name+">","exec"),module.__dict__)
 class MemoryFinder:
  def find_spec(self,name,path=None,target=None):
   if name in names:
    return importlib.util.spec_from_loader(name,MemoryLoader(),origin=str(env["CONTROL"]/names[name]))
   return None
 saved={name:sys.modules.get(name) for name in (*names,"os","pathlib","owned_tree","shutil")}
 finder=MemoryFinder()
 try:
  for name in names:sys.modules.pop(name,None)
  sys.modules.update(os=fake_os_module,pathlib=fake_pathlib,owned_tree=fake_owned,shutil=fake_shutil)
  sys.meta_path.insert(0,finder)
  outer=importlib.import_module("run_fresh_kernel")
  base=importlib.import_module("kernel_outer_runtime")
  check(outer.OWNED_TREE_REVIEW is None,"normal import preserves unbound outer literal")
  outer.OWNED_TREE_REVIEW="retiring-pidfds-v1"  # Private synthetic admission only, never a file edit.
  outer.Inputs=make_inputs
  launch=outer.Launch(types.SimpleNamespace(producer_sha256=producer_id["sha256"],
                   outer_sha256=outer_id["sha256"],binding_sha256=binding_id["sha256"]))
  # Only dependency execution is fake; normal module imports and read are real.
  launch.load=lambda *args:fake_api
  check(launch.read.__func__ is base.LaunchBase.read,"inherited read must not be stubbed")
  before_preflight=counts["read_calls"]
  if full_wanted:
   return launch.read(env["SELF"],copy_json(outer_id))
  got=launch.preflight()
  check(got==outer_id and len(launch.inputs.rows)==21,"actual full preflight reached qualified virtual inputs")
  check(counts.get("disk_usage_calls")==1,"real preflight called the exact virtual disk floor")
  preflight_reads=counts["read_calls"]-before_preflight
  cls=next(n for n in ast.parse(raw["run_fresh_kernel.py"]).body if isinstance(n,ast.ClassDef) and n.name=="Launch")
  run=next(n for n in cls.body if isinstance(n,ast.FunctionDef) and n.name=="run")
  loops=[n for n in ast.walk(run) if isinstance(n,ast.For) and isinstance(n.target,ast.Tuple)
         and [x.id for x in n.target.elts if isinstance(x,ast.Name)]==["path","before"]]
  check(len(loops)==1,"exact final tracked-read loop")
  final_start=counts["read_calls"];scope=dict(vars(outer));scope.update(self=launch,after={})
  exec(compile(ast.Module(body=loops,type_ignores=[]),"<actual-final-tracked-read-loop>","exec"),scope)
  check(scope["after"]==launch.tracked,"final actual read retains all full metadata")
  check(not handles and counts["opened"]==counts["closed"],"virtual read handles close after actual method")
  return {"actual_preflight_and_inherited_read_executed":True,"actual_final_tracked_read_loop_executed":True,
          "preflight_read_calls":preflight_reads,"final_read_calls":counts["read_calls"]-final_start,
          "virtual_opened":counts["opened"],"virtual_closed":counts["closed"],
          "virtual_disk_usage_calls":counts["disk_usage_calls"],
          "normal_full_module_imports":list(names),"runtime_hashlib_resolved_by_own_import":base.hashlib is hashlib,
          "underlying_file_system_and_dependency_loader_fake":True,"owned_tree_dependency_fake":True,
          "real_kernel_namespace_or_file_descriptors_qualified":False}
 finally:
  if finder in sys.meta_path:sys.meta_path.remove(finder)
  for name,value in saved.items():
   if value is None:sys.modules.pop(name,None)
   else:sys.modules[name]=value

def build_fixture():
 e=source;cert={"bytes":1324,"sha256":hash_text("new synthetic public DER")}
 artifacts={name:{"bytes":128,"sha256":hash_text("artifact "+name)} for name in e["ARTIFACTS"]}
 artifacts.update({"Image":{"bytes":42000000,"sha256":hash_text("new Image")},"kernel.config":e["CONFIG_ID"],
                   "board.dtb":e["DTB_ID"],"signing-cert.der":cert})
 modules={};signed=[];abis=[]
 for i,rel in enumerate(paths):
  identity={"bytes":1000+i,"sha256":hash_text("synthetic module "+rel)}
  modules[e["PREFIX"]+rel]=identity
  signed.append({"path":"lib/modules/"+e["RELEASE"]+"/"+rel,**identity,"passed":True,
                 "verified_content_matches":True,"verified_signer_der_sha256":cert["sha256"]})
  abis.append({"path":rel,**identity,"imported_symbol_crcs_match":True,"debug_info_stripped":True})
 rows=[]
 for name in e["EXPECTED_PHASES"]:
  small=name.startswith("toolchain-") or name=="ktz-regulator-import"
  rows.append({"name":name,"argv":e["phase_argv"]()[name],"timeout_seconds":120 if small or name=="extract-kernel-btf" else e["PHASE_SECONDS"],
    "log_limit_bytes":65536 if small else 64*1024**2,"child_started":True,"child_reaped":True,"exit_code":0,
    "log":{"bytes":0,"sha256":hash_text("")}})
 r={"schema":e["SCHEMA"],"construction_profile":e["PROFILE"],"complete":True,"passed":True,
 "cancelled_signal":None,"elapsed_seconds":1.0,"kernel_release":e["RELEASE"],"module_count":84,
 "candidate_config":e["CONFIG_ID"],"candidate_source_delta":sorted([*e["CHANGED"],e["DTS_REL"]]),
 "baseline_source_inventory":e["BASE_ID"],"source_inventory":e["SOURCE_ID"],
 "final_source_inventory":e["SOURCE_ID"],"retained_source_inventory":e["BASE_ID"],
 "source_inputs_reverified":True,"input_qualification":{"current_C1_live_evidence_reused":False},
 "fresh_output_initially_empty":True,"temporary_environment":{k:str(e["TMP"]) for k in ("TMPDIR","TMP","TEMP")},
 "construction_budget_seconds":e["TOTAL_SECONDS"],"phase_limit_seconds":e["PHASE_SECONDS"],"running_disk_floor_bytes":e["SPACE_FLOOR"],
 "fresh_signing_key_generated_by_kbuild":True,"future_guest_command_line_requirement":"module.sig_enforce=1",
 "public_certificate_before_and_after_equal":True,"diagnostic_dtb_role":"diagnostic-only-not-native-board-model",
 "commands":rows,"toolchain":e["TOOLCHAIN"],"artifacts":artifacts,"new_signing_certificate":cert,
 "public_certificate_found_in_image":True,"modules":modules,"expected_module_paths":paths,
 "ktz_regulator_import_verified":True,
 "module_metadata":{n:{"built":artifacts[n],"installed":artifacts[n]} for n in e["METADATA"]}}
 for key in ("old_objects_copied","old_private_key_copied","private_key_read","guest_executed",
             "runtime_signature_enforcement_verified","runtime_board_model_dtb_replaced",
             "old_output_cache_reused","full_recompilation_claimed"):r[key]=False
 signatures={"passed":True,"input_snapshot_stable":True,"private_key_accessed":False,"module_count":84,
       "public_certificate":{"der_sha256":cert["sha256"]},"modules":signed}
 abi={"passed":True,"input_snapshot_stable":True,"module_count":84,"kernel_release":e["RELEASE"],
      "module_symvers":artifacts["Module.symvers"],"modules":abis}
 return r,signatures,abi
def validate_build(values):return source["validate_artifact_evidence"](*values)
def changed(values,change):
 values=copy_json(values);change(*values);return values

def exception_metadata(error):
 frames=[];tb=error.__traceback__
 while tb is not None:
  frames.append({"file":tb.tb_frame.f_code.co_filename,"line":tb.tb_lineno,"function":tb.tb_frame.f_code.co_name})
  tb=tb.tb_next
 return {"type":type(error).__name__,"message":str(error),"frames":frames,"source_lines_read":False}

def group(name,call):
 check(time.monotonic()<DEADLINE,"metadata body deadline")
 start=len(rejects);detail=call() or {}
 record["groups"].append({"name":name,"passed":True,"negative_count":len(rejects)-start,**detail})

try:
 # Every later negative starts from complete positive synthetic producer evidence.
 check(input_fixture()["run"]().paths==paths,"complete synthetic source/tool/provision/host positive")
 check(validate_build(build_fixture())==paths,"complete synthetic 84-module/signature/ABI positive")
 def g1():
  env={"digest":source["digest"],"REVIEWED_OUTER_SHA":None,"REVIEWED_INPUT_BINDING_SHA":None}
  functions(raw["build_fresh_kernel.py"],{"reviewed"},env)
  reject("producer outer None",env["reviewed"])
  env["REVIEWED_OUTER_SHA"]="a"*64
  reject("producer input binding None",env["reviewed"])
  tree=ast.parse(raw["run_fresh_kernel.py"])
  cls=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=="Launch")
  fn=next(n for n in cls.body if isinstance(n,ast.FunctionDef) and n.name=="preflight")
  ns={"require":source["require"],"OWNED_TREE_REVIEW":None}
  exec(compile(ast.Module(body=[fn],type_ignores=[]),"<exact-outer-preflight>","exec"),ns)
  reject("outer owned-tree None",lambda:ns["preflight"](object()))
  return {"gates_extracted_from_actual_sources":3,"no_fake_or_real_admission_called":True}
 group("unbound-gates",g1)
 def g2():
  for label,mut in (
   ("unknown role",lambda s:s["binding"]["inputs"].update(extra=copy_json(s["rows"]["config"]))),
   ("missing role",lambda s:s["binding"]["inputs"].pop("tool_host_receipt")),
   ("foreign role path",lambda s:s["rows"]["config"].update(path="/foreign/config")),
   ("fixed config wrong hash",lambda s:s["rows"]["config"].update(sha256="a"*64)),
   ("nanosecond bool",lambda s:s["rows"]["config"]["stat"].update(st_mtime_ns=True))):
    reject(label,lambda mut=mut:input_fixture(mut)["run"]())
  return {"positive_role_count":21,"full9_integers_required":True}
 group("closed-inputs",g2)
 def g3():
  state=input_fixture();state["run"]()
  check(state["api_calls"]==["provision_receipt","tool_receipt","tool_host_receipt","tool_receipt","source-receipt-ID3"],"actual consumer call shapes")
  for label,mut in (
   ("source stale instance",lambda s:s["data"]["source_outer"].update(instance={**s["binding"]["instance"],"Pid":99})),
   ("host foreign instance",lambda s:s["hq"].update(instance={**s["binding"]["instance"],"Id":"f"*64})),
   ("missing compat directory",lambda s:s["tq"]["include_directories"].pop("compat-cc-include")),
   ("CC literal changed",lambda s:s["tq"]["source_coverage"].update(cc_literal="CC=clang")),
   ("live tool metadata stale",lambda s:s["resources"]["/usr/bin/pahole"].update(st_ctime_ns=99))):
    reject(label,lambda mut=mut:input_fixture(mut)["run"]())
  read_proof=outer_read_fixture()
  reject("inherited read rejects caller full descriptor",lambda:outer_read_fixture(full_wanted=True))
  reject("outer rejects stale control full metadata",lambda:outer_read_fixture(stale_control=True))
  return {"fake_api_expected_calls":state["api_calls"],"new_namespace_or_actual_api_qualification_claimed":False,
          "inherited_read_proof":read_proof}
 group("current-source-tools-provision",g3)
 def g4():
  for old in source["OLD_CERTS"]:
   reject("historical public DER "+old[:8],lambda old=old:validate_build(changed(build_fixture(),lambda r,s,a:r["new_signing_certificate"].update(sha256=old))))
  reject("wrong SSD temporary directory",lambda:validate_build(changed(build_fixture(),lambda r,s,a:r["temporary_environment"].update(TMPDIR="/tmp"))))
  # Exact admit function reaches its fresh-work check using fake current claim data.
  env=dict(source);env.update({"__file__":str(source["CONTROL"]/"build_fresh_kernel.py"),
    "SELF":source["CONTROL"]/"build_fresh_kernel.py","OUTER":source["CONTROL"]/"run_fresh_kernel.py",
    "REVIEWED_OUTER_SHA":"a"*64,"REVIEWED_INPUT_BINDING_SHA":"b"*64,"time":time})
  functions(raw["build_fresh_kernel.py"],{"reviewed","admit"},env)
  env["os"]=types.SimpleNamespace(geteuid=lambda:0,getpriority=lambda *x:10,PRIO_PROCESS=0,getppid=lambda:123,
         environ={k:str(source["B"]/"tmp") for k in ("TMPDIR","TMP","TEMP")},
         path=types.SimpleNamespace(lexists=lambda p:p==source["WORK"]))
  class FixedPath:
   def __init__(self,p):self.p=p
   def resolve(self,*args,**kwargs):return source["CONTROL"]/"build_fresh_kernel.py"
  env["Path"]=FixedPath;env["canonical_dir"]=lambda p:p
  env["process_identity"]=lambda pid:{"pid":pid,"starttime_ticks":1}
  env["public"]=lambda path,wanted=None,limit=None:desc(path,10,wanted or "c"*64)
  claim={"schema":"tb371fc-hwen-fresh-ssd-launch-v1",
    "producer":{"path":str(env["SELF"]),"bytes":10,"sha256":"c"*64},
    "outer":{"path":str(env["OUTER"]),"bytes":10,"sha256":"a"*64},"binding_sha256":"b"*64,
    "work":str(source["WORK"]),"construction_budget_seconds":source["TOTAL_SECONDS"],
    "outer_process":{"pid":123,"starttime_ticks":1},"deadline_monotonic_ns":time.monotonic_ns()+10**9}
  env["read_json"]=lambda *a,**k:(claim,desc(source["CLAIM"]))
  env["Inputs"]=lambda unused:(_ for _ in ()).throw(AssertionError("fresh-output rejection must precede dependency admission"))
  reject("existing output",lambda:env["admit"](types.SimpleNamespace(producer_sha256="c"*64,outer_sha256="a"*64,binding_sha256="b"*64)))
  return {"no_real_output_directory_read_or_created":True}
 group("fresh-output-and-key",g4)
 def g5():
  for label,mut in (
   ("missing phase",lambda r,s,a:r["commands"].pop()),
   ("foreign make argv",lambda r,s,a:r["commands"][5]["argv"].append("-j99")),
   ("nonzero phase exit",lambda r,s,a:r["commands"][5].update(exit_code=1)),
   ("unreaped phase",lambda r,s,a:r["commands"][5].update(child_reaped=False))):
    reject(label,lambda mut=mut:validate_build(changed(build_fixture(),mut)))
  return {"positive_phase_count":14,"actual_command_execution_claimed":False}
 group("fourteen-phase-ledger",g5)
 def g6():
  for label,mut in (
   ("wrong module signer",lambda r,s,a:s["modules"][0].update(verified_signer_der_sha256="0"*64)),
   ("signature payload differs",lambda r,s,a:s["modules"][0].update(sha256="0"*64)),
   ("ABI Symvers differs",lambda r,s,a:a["module_symvers"].update(sha256="0"*64))):
    reject(label,lambda mut=mut:validate_build(changed(build_fixture(),mut)))
  return {"positive_payload_count":84,"path_list_is_real_pinned_public_cohort":True,"module_bytes_are_synthetic":True}
 group("same84-public-payloads",g6)
 def g7():
  env=dict(source);env.update({"SELF":source["CONTROL"]/"build_fresh_kernel.py",
        "REVIEWED_INPUT_BINDING_SHA":"b"*64,"validate_pidfd_lifecycle":fd_env["validate_pidfd_lifecycle"]})
  functions(raw["build_fresh_kernel.py"],{"producer_argv","validate_outer"},env)
  r,unused1,unused2=build_fixture()
  r.update(recipe={"path":str(env["SELF"]),"bytes":10,"sha256":"c"*64},
       outer_recipe={"path":str(source["CONTROL"]/"run_fresh_kernel.py"),"bytes":10,"sha256":"a"*64})
  rid={"path":str(source["WORK"]/"build-result.json"),"bytes":100,"sha256":"d"*64}
  cid={"path":str(source["CLAIM"]),"bytes":100,"sha256":"e"*64};r["launch_claim"]=cid
  tree={"pidfd_evidence_precedes_final_close":True,"open_owned_pidfd_count":0,"pidfd_errors":[],"scan_errors":[],
      "pidfd_lifecycle":{"owned_opened":1,"owned_closed":1,"retired_on_poll_exit":0,"retired_after_actual_wait":1,
                        "closed_at_finalization":0,"peak_owned_handles":1},"historical_node_count":1,
      "observed_owned_processes":[{"identity":{"pid":1,"starttime_ticks":1},"pidfd_retirement":{"reason":"Popen.wait-reaped"},
                                   "actually_reaped_by_outer":True}],"remaining_owned":[],"root_actually_reaped":True}
  outer={"schema":"tb371fc-hwen-fresh-ssd-outer-v1","complete":True,"passed":True,"cancelled_signal":None,
    "child_started":True,"child_reaped":True,"exit_code":0,"already_reaped_ECHILD":True,"owned_tree_recovered":True,
    "process_tree":tree,"construction_budget_seconds":source["TOTAL_SECONDS"],"elapsed_seconds":2,
    "phase_count":14,"build_receipt":rid,"launch_claim":cid,"input_qualification":r["input_qualification"],
    "public_inputs_before":{"synthetic":True},"public_inputs_after":{"synthetic":True},
    "available_inputs_unchanged":True,"recipe":r["outer_recipe"],
    "argv":env["producer_argv"]("c"*64,"a"*64,"b"*64)}
  claim={"schema":"tb371fc-hwen-fresh-ssd-launch-v1","producer":r["recipe"],"outer":r["outer_recipe"],
    "input_qualification":r["input_qualification"],"work":str(source["WORK"]),"construction_budget_seconds":source["TOTAL_SECONDS"]}
  values=[r,outer,rid,claim,cid]
  env["validate_outer"](*values)
  for label,mut in (
   ("wrong producer receipt",lambda v:v[1]["build_receipt"].update(sha256="f"*64)),
   ("root not actually reaped",lambda v:v[1]["process_tree"].update(root_actually_reaped=False)),
   ("late outer cancellation",lambda v:v[1].update(cancelled_signal=15))):
    v=copy_json(values);mut(v)
    reject(label,lambda v=v:env["validate_outer"](*v))
  return {"owned_tree_proof_is_synthetic":True,"historical_actual_fd_matrix_not_rerun":True}
 group("joint-outer",g7)
 check(len(record["groups"])==7 and not any(audit_counts.values()),"exact metadata groups and zero forbidden actions")
 record.update(complete=True,passed=True,negative_cases=rejects,negative_count=len(rejects))
except BaseException as error:
 record.update(complete=False,passed=False,error=repr(error),traceback=exception_metadata(error),
               negative_cases=rejects,negative_count=len(rejects))
finally:
 record["source_after"]={p:snapshot(Path(p))[1] for p in before}
 if record["source_after"]!=before:
  record.update(complete=False,passed=False,error="test source identities changed")
 record["source_before_after_equal"]=record["source_after"]==before
 record["audit_counts"]=audit_counts
 record["elapsed_seconds"]=60-(DEADLINE-time.monotonic())
 with RESULT.open("x") as stream:
  json.dump(record,stream,sort_keys=True,indent=2);stream.write("\n");stream.flush();os.fsync(stream.fileno())
 print(json.dumps({"complete":record["complete"],"passed":record["passed"],"groups":len(record["groups"]),
                   "negative_count":record.get("negative_count"),"result":str(RESULT)}),flush=True)
raise SystemExit(0 if record["passed"] else 1)
