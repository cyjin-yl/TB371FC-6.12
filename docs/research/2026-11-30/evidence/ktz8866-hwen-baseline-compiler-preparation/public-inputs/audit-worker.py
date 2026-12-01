from pathlib import Path
import datetime,hashlib,json,os,signal,stat,sys,time,traceback
ROOT=Path('/build-hwen-91bf/hwen-control-recovery-01')
OUT=ROOT/'historical-public-inputs-audit01'
KEYS=('st_dev','st_ino','st_mode','st_uid','st_gid','st_nlink','st_size','st_mtime_ns','st_ctime_ns')
MAP_SHA='b08c09ddd306493a4520900b358ff958eea0d0d42240252bf650a1dc667c2624'
def require(ok,msg):
 if not ok:raise RuntimeError(msg)
def now():return datetime.datetime.now(datetime.timezone.utc).isoformat()
def stamp(p):
 s=p.lstat();return {k:getattr(s,k) for k in KEYS}
def timeout(*_):raise TimeoutError('historical public-input audit deadline')
signal.signal(signal.SIGALRM,timeout);signal.alarm(300)
started=time.monotonic()
raw=sys.stdin.buffer.read(65537)
require(len(raw)==16104 and hashlib.sha256(raw).hexdigest()==MAP_SHA,'exact reviewed closed origin map')
mapping=json.loads(raw)
require(len(mapping)==43,'closed 43-origin table')
lost=[(k,v) for k,v in mapping.items() if v['actual_path'] is None]
require(len(lost)==1 and lost[0][0]=='/work/r7-rpmh-clock-display-91bf-01/out/certs/signing_key.x509' and lost[0][1]['identity']=={'bytes':1324,'sha256':'8415f5828f7eaa932637a66f6c3e54c1d1ab31e6d093ac8b71fa86b3d5114893'},'only witnessed unavailable public DER')
require(os.geteuid()==0 and ROOT.resolve(strict=True)==ROOT and not os.path.lexists(OUT),'fresh fixed control output')
s=stamp(ROOT);require([s[k] for k in ('st_dev','st_ino','st_mode','st_uid','st_gid')]==[113,21981681,16832,0,0],'control root identity')
os.umask(0o077);OUT.mkdir(mode=0o700)
record={'schema':'tb371fc-hwen-historical-public-input-audit-v1','started_utc':now(),'complete':False,'passed':False,'origin_map_sha256':MAP_SHA,'origin_bindings':{},'unique_current_files':{},'unavailable_origin':lost[0][0],'unavailable_payload_read':False,'original_namespace_continuity_claimed':False,'source_files_modified':False,'private_key_read':False,'recovery_manifest_created':False,'compiler_closure_created':False,'baseline_recovery_qualified':False,'build_or_guest_executed':False}
def check():
 if time.monotonic()-started>=295:raise TimeoutError('audit work budget')
def read(path,wanted):
 check();p=Path(path);before=stamp(p)
 require(p.is_absolute() and p.resolve(strict=True)==p and stat.S_ISREG(before['st_mode']) and before['st_nlink']==1 and before['st_uid']==before['st_gid']==0,'ordinary canonical public file')
 require(before['st_size']==wanted['bytes']<=32*1024**2,'public file exact size/bound')
 fd=os.open(p,os.O_RDONLY|os.O_NOFOLLOW|os.O_CLOEXEC);h=hashlib.sha256();count=0
 try:
  require(all(getattr(os.fstat(fd),k)==v for k,v in before.items()),'opened public identity differs')
  while True:
   check();part=os.read(fd,1024**2)
   if not part:break
   count+=len(part);require(count<=wanted['bytes'],'public file grew');h.update(part)
  require(count==wanted['bytes'] and h.hexdigest()==wanted['sha256'],'public original-byte pin differs: '+path)
  require(stamp(p)==before and all(getattr(os.fstat(fd),k)==v for k,v in before.items()),'public file changed while hashing')
 finally:os.close(fd)
 return {'path':path,'bytes':count,'sha256':h.hexdigest(),'stat':before}
try:
 for origin,spec in mapping.items():
  path=spec['actual_path']
  if path is None:
   row={'origin_path':origin,'historical_identity':spec['identity'],'resolution':spec['resolution'],'actual_file':None}
  else:
   if path not in record['unique_current_files']:record['unique_current_files'][path]=read(path,spec['identity'])
   actual=record['unique_current_files'][path]
   require({k:actual[k] for k in ('bytes','sha256')}==spec['identity'],'two origins disagree about one actual copy')
   row={'origin_path':origin,'historical_identity':spec['identity'],'resolution':spec['resolution'],'actual_file':actual}
  record['origin_bindings'][origin]=row
 for path,row in record['unique_current_files'].items():
  check();require(stamp(Path(path))==row['stat'],'public input changed after audit')
 require(len(record['origin_bindings'])==43 and len(record['unique_current_files'])==40,'exact origin and unique file counts')
 record.update(complete=True,passed=True,origin_count=43,available_origin_count=42,unique_current_file_count=40,source_before_after_equal=True,unique_bytes_hashed=sum(x['bytes'] for x in record['unique_current_files'].values()))
except BaseException:record['error']=traceback.format_exc()
finally:
 signal.alarm(0);record.update(finished_utc=now(),elapsed_seconds=time.monotonic()-started)
 b=(json.dumps(record,sort_keys=True,indent=2)+'\n').encode()
 p=OUT/'result.json'
 with p.open('xb') as f:f.write(b);f.flush();os.fsync(f.fileno())
 require(p.read_bytes()==b,'audit result readback')
 print(json.dumps({'passed':record['passed'],'complete':record['complete'],'result':{'path':str(p),'bytes':len(b),'sha256':hashlib.sha256(b).hexdigest()},'available_origin_count':record.get('available_origin_count'),'unique_current_file_count':record.get('unique_current_file_count'),'unique_bytes_hashed':record.get('unique_bytes_hashed'),'error':record.get('error')},sort_keys=True))
raise SystemExit(0 if record['passed'] else 1)
