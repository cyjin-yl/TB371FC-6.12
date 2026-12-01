from pathlib import Path
import ast,base64,contextlib,hashlib,io,json,os,runpy,stat,sys,traceback
sys.dont_write_bytecode=True
B=Path("/build-hwen-ssd-91bf")
KEYS=("st_dev","st_ino","st_mode","st_uid","st_gid","st_nlink","st_size","st_mtime_ns","st_ctime_ns")
NAMES=["result.json"]+[name+"."+kind for name in
 ("clang-version","ld-lld-version","pahole-version","main-cc-include","compat-cc-include") for kind in ("stdout","stderr")]
TARGETS={
 "qualify_tools.py":B/"control/qualify_tools.py",
 "owned_tree.py":B/"control/owned_tree.py",
 "compiler-admission-result.json":B/"control/public-inputs/compiler-admission-result.json",
 "compiler-admission-parent-result.json":B/"control/public-inputs/compiler-admission-parent-result.json",
 "compiler-admission-root-review.json":B/"control/public-inputs/compiler-admission-root-review.json",
 "historical-compiler-validator.py":B/"control/public-inputs/historical-compiler-validator.py",
 "provision-result.json":B/"control/public-inputs/provision-result.json"}
def require(ok,message):
 if not ok:raise ValueError(message)
def stamp(p):return {k:getattr(p.lstat(),k) for k in KEYS}
def write(p,raw):
 fd=os.open(p,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
 with os.fdopen(fd,"wb") as f:f.write(raw);f.flush();os.fsync(f.fileno())
def fixed_read(p,wanted,limit=1048576):
 before=stamp(p)
 require(p.resolve(strict=True)==p and stat.S_ISREG(before["st_mode"]) and before["st_nlink"]==1
         and 0<=before["st_size"]<=limit,"fixed bounded ordinary file required")
 raw=p.read_bytes()
 require(stamp(p)==before and len(raw)==before["st_size"]==wanted["bytes"]
         and hashlib.sha256(raw).hexdigest()==wanted["sha256"],"fixed file bytes/stat differ")
 return raw,{"path":str(p),"bytes":len(raw),"sha256":wanted["sha256"],"stat":before}
payload=json.loads(sys.stdin.read(1048577))
require(len(json.dumps(payload))<=1048576,"stage packet exceeds one MiB")
binding=payload["binding"];files=payload["files"]
require(os.geteuid()==0 and Path.cwd()==B and B.resolve(strict=True)==B,"fixed new namespace/cwd required")
root=stamp(B)
require({k:root[k] for k in ("st_dev","st_ino","st_mode","st_uid","st_gid")}==binding["ssd_root_identity"],
        "new SSD root identity differs")
for p in (B/"control",B/"control/public-inputs"):
 require(p.resolve(strict=True)==p and stat.S_ISDIR(p.lstat().st_mode),"canonical provisioned control directories required")
require(set(files)==set(TARGETS),"exact seven source/input files required")
work=B/"tool-qualification01";claim=B/"control/tool-qualification-launch01.json"
require(not os.path.lexists(work) and not os.path.lexists(claim),"one-time tool qualification was already claimed")
require(all(not os.path.lexists(p) for p in TARGETS.values()),"preserve any pre-existing tool qualification input")
decoded={};total=0
for name,row in files.items():
 raw=base64.b64decode(row["base64"],validate=True);total+=len(raw)
 require(len(raw)==row["bytes"] and 0<len(raw)<=262144 and total<=1048576
         and hashlib.sha256(raw).hexdigest()==row["sha256"],"bounded stage input byte identity differs")
 decoded[name]=raw
source=decoded["qualify_tools.py"];tree=ast.parse(source)
nodes=[n for n in tree.body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=="BINDING" for t in n.targets)]
require(len(nodes)==1 and ast.literal_eval(nodes[0].value)==binding,"bound recipe literal differs")
compile(tree,str(TARGETS["qualify_tools.py"]),"exec")
write(claim,(json.dumps({"schema":"tb371fc-hwen-ssd-tools-one-time-claim-v1",
 "worker":{"bytes":len(source),"sha256":hashlib.sha256(source).hexdigest()},
 "instance":binding["instance"],"automatic_retry_permitted":False},sort_keys=True,indent=2)+"\n").encode())
before={};after={};summary_text="";code=1;error=None;body_started=False;created=[];capture={};capture_errors={}
try:
 for name,p in TARGETS.items():
  write(p,decoded[name]);created.append(str(p))
  ignored,before[name]=fixed_read(p,files[name])
 out=io.StringIO()
 sys.argv=[str(TARGETS["qualify_tools.py"]),"--recipe-sha256",files["qualify_tools.py"]["sha256"]]
 body_started=True
 with contextlib.redirect_stdout(out):
  try:runpy.run_path(str(TARGETS["qualify_tools.py"]),run_name="__main__")
  except SystemExit as exc:
   require(type(exc.code) is int,"actual worker exit must be an integer");code=exc.code
  else:code=0
 summary_text=out.getvalue()
except BaseException:
 error=traceback.format_exc();code=1
finally:
 if "out" in locals():summary_text=out.getvalue()
 total=0
 for name in NAMES:
  p=work/name
  if not os.path.lexists(p):continue
  try:
   s=stamp(p);limit=1048576 if name=="result.json" else 65536
   require(p.resolve(strict=True)==p and stat.S_ISREG(s["st_mode"]) and s["st_nlink"]==1
           and 0<=s["st_size"]<=limit,"only fixed original small outputs may be captured")
   raw=p.read_bytes();total+=len(raw)
   require(stamp(p)==s and len(raw)==s["st_size"] and total<=1048576,"original output changed or total cap exceeded")
   capture[name]={"path":str(p),"bytes":len(raw),"sha256":hashlib.sha256(raw).hexdigest(),
                  "stat":s,"base64":base64.b64encode(raw).decode()}
  except BaseException as exc:capture_errors[name]=repr(exc);code=1
 for name,p in TARGETS.items():
  try:ignored,after[name]=fixed_read(p,files[name])
  except BaseException as exc:capture_errors["source_after:"+name]=repr(exc);code=1
 try:summary=json.loads(summary_text)
 except BaseException as exc:summary=None;capture_errors["worker_summary"]=repr(exc);code=1
 if before!=after:capture_errors["source_before_after"]="not equal";code=1
 packet={"schema":"tb371fc-hwen-ssd-tools-inline-capture-v1","body_exit_code":code,"body_started":body_started,
         "worker_summary_raw":summary_text,"worker_summary":summary,
         "source_before":before,"source_after":after,"created_files":created,
         "files":capture,"capture_errors":capture_errors,"error":error,
         "one_time_claim":str(claim),"automatic_retry_permitted":False}
 print(json.dumps(packet,sort_keys=True),flush=True)
raise SystemExit(code)
