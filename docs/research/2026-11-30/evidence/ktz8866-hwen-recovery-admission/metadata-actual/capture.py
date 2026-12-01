import base64,hashlib,json,os,stat,time
from pathlib import Path
WORK=Path("/build-hwen-91bf/hwen-control-recovery-01/hwen-continuation03-metadata-selfcheck-01")
KEYS=("st_dev","st_ino","st_mode","st_uid","st_gid","st_nlink","st_size","st_mtime_ns","st_ctime_ns")
started=time.monotonic();total=0;rows={}
for name in ("result.json","build-result.json","metadata-tests.log"):
 p=WORK/name
 try:
  if time.monotonic()-started>90:raise TimeoutError("bounded recovery-v3-metadata capture")
  a=p.lstat()
  if not (p.resolve(strict=True)==p and stat.S_ISREG(a.st_mode) and a.st_uid==a.st_gid==0 and a.st_nlink==1 and a.st_size<=1024*1024):
   raise ValueError("fixed ordinary bounded metadata evidence required")
  raw=p.read_bytes();b=p.lstat();before={k:getattr(a,k) for k in KEYS};after={k:getattr(b,k) for k in KEYS}
  if before!=after or len(raw)!=a.st_size:raise ValueError("metadata evidence changed during capture")
  total+=len(raw)
  if total>3*1024*1024:raise ValueError("metadata capture aggregate limit")
  rows[name]={"path":str(p),"bytes":len(raw),"sha256":hashlib.sha256(raw).hexdigest(),
              "stat_before":before,"stat_after":after,"raw_base64":base64.b64encode(raw).decode()}
 except FileNotFoundError as error:rows[name]={"path":str(p),"missing":True,"errno":error.errno,"error":repr(error)}
print(json.dumps({"schema":"tb371fc-hwen-recovery-v3-metadata-original-capture-v1","files":rows,
 "all_three_present":all("raw_base64" in row for row in rows.values()),"total_bytes":total,
 "per_file_limit":1024*1024,"aggregate_limit":3*1024*1024,"elapsed_seconds":time.monotonic()-started},sort_keys=True))
