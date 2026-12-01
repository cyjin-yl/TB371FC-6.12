from pathlib import Path
import datetime,hashlib,json,os,signal,stat,sys,time,traceback
ROOT=Path('/build-hwen-91bf/hwen-control-recovery-01')
REPO=ROOT/'ktz-sync-repo02'
OUT=ROOT/'public-inputs'
KEYS=('st_dev','st_ino','st_mode','st_uid','st_gid','st_nlink','st_size','st_mtime_ns','st_ctime_ns')
OLD='/work/continue-91bf-linux/'
E=REPO/'docs/research/2026-11-30/evidence'
ROWS=[
 ('continuation01-producer.py',E/'ktz8866-hwen-continuation-preparation/continuation/continue_hwen.py',47975,'9bba36d7f58e1ad94b335416206f32ed62b1ec0a4dea40e43c49013861917b3e',OLD+'hwen-continuation-preparation01/continue_hwen.py'),
 ('continuation01-outer.py',E/'ktz8866-hwen-continuation-preparation/continuation/run_continuation.py',35980,'c704f289544caf167fda77d6bc61bff27541bf8fb99deea48e6b54a42f8df634',OLD+'hwen-continuation-preparation01/run_continuation.py'),
 ('continuation01-host-result.json',E/'ktz8866-hwen-fd-recovery/continuation01/host-result.json',7107,'c3e1d932400786f133bbd9a7f68451a0f2c52fe8f1bdd28ae1ea830c92746ae1',OLD+'hwen-continuation-preparation02/public-failure-inputs/continuation01-host-result.json'),
 ('parent-wrapper.json',E/'ktz8866-hwen-media-orchestration/candidate-failed01/wrapper-result.json',4836,'2828f89c3fff74ee042ff20b797eef230fd999bfde1f373b18ab38ea00a7e092',OLD+'hwen-full-build-wrapper01-result.json'),
 ('baseline-build.json',E/'native-display-media-91bf/build-result.json',36127,'69d5bc9250a498c00f499f55b7f44a7c251b5731873b31a0454178772eb15f9b','/work/r7-rpmh-clock-display-91bf-01/build-result.json'),
 ('baseline-kernel.config',Path('/build-hwen-91bf/r7-rpmh-clock-display-hwen-91bf-01/out/.config'),223595,'db7c3c966f87f03a21664282ec2dd284ec53a2d8c5612df97b3e3090e1109381','/work/r7-rpmh-clock-display-91bf-01/out/.config')
]
def require(ok,msg):
 if not ok:raise RuntimeError(msg)
def now():return datetime.datetime.now(datetime.timezone.utc).isoformat()
def stamp(p):
 s=p.lstat();return {k:getattr(s,k) for k in KEYS}
def read(p,size,sha):
 before=stamp(p)
 require(p.resolve(strict=True)==p and stat.S_ISREG(before['st_mode']) and before['st_nlink']==1 and before['st_uid']==before['st_gid']==0,'ordinary canonical public input')
 require(before['st_size']==size<=256*1024,'public input bound')
 b=p.read_bytes()
 require(len(b)==size and hashlib.sha256(b).hexdigest()==sha and stamp(p)==before,'public source bytes/identity differ')
 return b,{'path':str(p),'bytes':size,'sha256':sha,'stat':before}
def put(p,b):
 with p.open('xb') as f:f.write(b);f.flush();os.fsync(f.fileno())
 require(p.read_bytes()==b,'new public copy readback differs')
 return {'path':str(p),'bytes':len(b),'sha256':hashlib.sha256(b).hexdigest(),'stat':stamp(p)}
def timeout(*_):raise TimeoutError('public copy deadline')
signal.signal(signal.SIGALRM,timeout);signal.alarm(120)
require(os.geteuid()==0 and ROOT.resolve(strict=True)==ROOT,'fixed root')
s=stamp(ROOT);require([s[k] for k in ('st_dev','st_ino','st_mode','st_uid','st_gid')]==[113,21981681,16832,0,0],'control root identity')
require(not os.path.lexists(OUT),'fresh public-copy destination')
record={'schema':'tb371fc-hwen-public-input-byte-recovery-v1','started_utc':now(),'complete':False,'passed':False,'files':[],'original_namespace_continuity_claimed':False,'source_files_modified':False,'private_key_read':False,'baseline_certificate_body_recovered':False,'recovery_manifest_created':False,'compiler_closure_created':False,'build_or_guest_executed':False}
sources=[]
for name,p,size,sha,origin in ROWS:
 b,ident=read(p,size,sha);sources.append((name,p,b,ident,origin))
OUT.mkdir(mode=0o700)
try:
 for name,p,b,ident,origin in sources:
  new=put(OUT/name,b)
  record['files'].append({'historical_origin':origin,'historical_payload_identity':{'bytes':len(b),'sha256':hashlib.sha256(b).hexdigest()},'actual_copy_source':ident,'actual_copy':new,'former_inode_reproduced':False})
 for name,p,b,ident,origin in sources:require(stamp(p)==ident['stat'],'copy source changed')
 record.update(complete=True,passed=True,source_before_after_equal=True,recovered_file_count=len(sources),copied_bytes=sum(len(x[2]) for x in sources))
except BaseException:record['error']=traceback.format_exc()
finally:
 signal.alarm(0);record['finished_utc']=now()
 b=(json.dumps(record,sort_keys=True,indent=2)+'\n').encode()
 ident=put(OUT/'copy-result.json',b)
 print(json.dumps({'passed':record['passed'],'complete':record['complete'],'recovered_file_count':record.get('recovered_file_count'),'copied_bytes':record.get('copied_bytes'),'result':{k:ident[k] for k in ('path','bytes','sha256')},'error':record.get('error')},sort_keys=True))
raise SystemExit(0 if record['passed'] else 1)
