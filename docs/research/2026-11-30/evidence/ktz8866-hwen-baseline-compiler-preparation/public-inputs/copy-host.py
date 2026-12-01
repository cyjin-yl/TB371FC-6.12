from pathlib import Path
import argparse,datetime,hashlib,json,os,signal,subprocess,time,traceback
ROOT=Path('/home/ezra/tmp/tb371fc-publish-91bf')
SELF=ROOT/'hwen-public-input-recovery01.py'
OUT=ROOT/'hwen-public-input-recovery01'
PREFIX=['sudo','-n','/usr/sbin/pct','exec','102','--']
CID='c1b39497c162b3d43f2dad1f85ccc8627f88f91df7a4d76def482143178176d9'
EXPECTED={'Id':CID,'Name':'/tb371fc-build-ssd-20261123','Running':True,'Pid':2043602,'StartedAt':'2026-11-25T18:00:08.385204118Z','Image':'sha256:ec92d6b34c6a7e6372d87dc9ef2fd6e8ca8125353fe7d033c676f51cf923a13b'}
TOTAL_SECONDS=420
LOG_LIMIT=1024**2

WORKER="from pathlib import Path\nimport datetime,hashlib,json,os,signal,stat,sys,time,traceback\nROOT=Path('/build-hwen-91bf/hwen-control-recovery-01')\nREPO=ROOT/'ktz-sync-repo02'\nOUT=ROOT/'public-inputs'\nKEYS=('st_dev','st_ino','st_mode','st_uid','st_gid','st_nlink','st_size','st_mtime_ns','st_ctime_ns')\nOLD='/work/continue-91bf-linux/'\nE=REPO/'docs/research/2026-11-30/evidence'\nROWS=[\n ('continuation01-producer.py',E/'ktz8866-hwen-continuation-preparation/continuation/continue_hwen.py',47975,'9bba36d7f58e1ad94b335416206f32ed62b1ec0a4dea40e43c49013861917b3e',OLD+'hwen-continuation-preparation01/continue_hwen.py'),\n ('continuation01-outer.py',E/'ktz8866-hwen-continuation-preparation/continuation/run_continuation.py',35980,'c704f289544caf167fda77d6bc61bff27541bf8fb99deea48e6b54a42f8df634',OLD+'hwen-continuation-preparation01/run_continuation.py'),\n ('continuation01-host-result.json',E/'ktz8866-hwen-fd-recovery/continuation01/host-result.json',7107,'c3e1d932400786f133bbd9a7f68451a0f2c52fe8f1bdd28ae1ea830c92746ae1',OLD+'hwen-continuation-preparation02/public-failure-inputs/continuation01-host-result.json'),\n ('parent-wrapper.json',E/'ktz8866-hwen-media-orchestration/candidate-failed01/wrapper-result.json',4836,'2828f89c3fff74ee042ff20b797eef230fd999bfde1f373b18ab38ea00a7e092',OLD+'hwen-full-build-wrapper01-result.json'),\n ('baseline-build.json',E/'native-display-media-91bf/build-result.json',36127,'69d5bc9250a498c00f499f55b7f44a7c251b5731873b31a0454178772eb15f9b','/work/r7-rpmh-clock-display-91bf-01/build-result.json'),\n ('baseline-kernel.config',Path('/build-hwen-91bf/r7-rpmh-clock-display-hwen-91bf-01/out/.config'),223595,'db7c3c966f87f03a21664282ec2dd284ec53a2d8c5612df97b3e3090e1109381','/work/r7-rpmh-clock-display-91bf-01/out/.config')\n]\ndef require(ok,msg):\n if not ok:raise RuntimeError(msg)\ndef now():return datetime.datetime.now(datetime.timezone.utc).isoformat()\ndef stamp(p):\n s=p.lstat();return {k:getattr(s,k) for k in KEYS}\ndef read(p,size,sha):\n before=stamp(p)\n require(p.resolve(strict=True)==p and stat.S_ISREG(before['st_mode']) and before['st_nlink']==1 and before['st_uid']==before['st_gid']==0,'ordinary canonical public input')\n require(before['st_size']==size<=256*1024,'public input bound')\n b=p.read_bytes()\n require(len(b)==size and hashlib.sha256(b).hexdigest()==sha and stamp(p)==before,'public source bytes/identity differ')\n return b,{'path':str(p),'bytes':size,'sha256':sha,'stat':before}\ndef put(p,b):\n with p.open('xb') as f:f.write(b);f.flush();os.fsync(f.fileno())\n require(p.read_bytes()==b,'new public copy readback differs')\n return {'path':str(p),'bytes':len(b),'sha256':hashlib.sha256(b).hexdigest(),'stat':stamp(p)}\ndef timeout(*_):raise TimeoutError('public copy deadline')\nsignal.signal(signal.SIGALRM,timeout);signal.alarm(120)\nrequire(os.geteuid()==0 and ROOT.resolve(strict=True)==ROOT,'fixed root')\ns=stamp(ROOT);require([s[k] for k in ('st_dev','st_ino','st_mode','st_uid','st_gid')]==[113,21981681,16832,0,0],'control root identity')\nrequire(not os.path.lexists(OUT),'fresh public-copy destination')\nrecord={'schema':'tb371fc-hwen-public-input-byte-recovery-v1','started_utc':now(),'complete':False,'passed':False,'files':[],'original_namespace_continuity_claimed':False,'source_files_modified':False,'private_key_read':False,'baseline_certificate_body_recovered':False,'recovery_manifest_created':False,'compiler_closure_created':False,'build_or_guest_executed':False}\nsources=[]\nfor name,p,size,sha,origin in ROWS:\n b,ident=read(p,size,sha);sources.append((name,p,b,ident,origin))\nOUT.mkdir(mode=0o700)\ntry:\n for name,p,b,ident,origin in sources:\n  new=put(OUT/name,b)\n  record['files'].append({'historical_origin':origin,'historical_payload_identity':{'bytes':len(b),'sha256':hashlib.sha256(b).hexdigest()},'actual_copy_source':ident,'actual_copy':new,'former_inode_reproduced':False})\n for name,p,b,ident,origin in sources:require(stamp(p)==ident['stat'],'copy source changed')\n record.update(complete=True,passed=True,source_before_after_equal=True,recovered_file_count=len(sources),copied_bytes=sum(len(x[2]) for x in sources))\nexcept BaseException:record['error']=traceback.format_exc()\nfinally:\n signal.alarm(0);record['finished_utc']=now()\n b=(json.dumps(record,sort_keys=True,indent=2)+'\\n').encode()\n ident=put(OUT/'copy-result.json',b)\n print(json.dumps({'passed':record['passed'],'complete':record['complete'],'recovered_file_count':record.get('recovered_file_count'),'copied_bytes':record.get('copied_bytes'),'result':{k:ident[k] for k in ('path','bytes','sha256')},'error':record.get('error')},sort_keys=True))\nraise SystemExit(0 if record['passed'] else 1)\n"
def require(ok,message):
 if not ok:raise RuntimeError(message)

def now():return datetime.datetime.now(datetime.timezone.utc).isoformat()

def save():
 raw=(json.dumps(record,sort_keys=True,indent=2)+'\n').encode()
 tmp=OUT/'host-result.json.writing'
 with tmp.open('xb') as f:f.write(raw);f.flush();os.fsync(f.fileno())
 os.replace(tmp,OUT/'host-result.json')

def proc_identity(pid):
 raw=Path('/proc/%d/stat'%pid).read_text();fields=raw[raw.rindex(')')+2:].split()
 return {'pid':pid,'pgid':int(fields[2]),'sid':int(fields[3]),'starttime_ticks':int(fields[19])}

def wait_client(proc,row,timeout):
 event={'called':'Popen.wait','timeout_seconds':timeout}
 row.setdefault('wait_calls',[]).append(event)
 try:code=proc.wait(timeout=timeout)
 except BaseException as error:event['error']=repr(error);raise
 event['returned_exit_code']=code
 row.update(exit_code=code,child_reaped=True)
 return code

def signal_client(proc,row,number):
 event={'signal':number};row.setdefault('signal_events',[]).append(event)
 if proc.returncode is not None:event['result']='skipped-already-reaped';return
 try:
  require(proc_identity(proc.pid)==row['owned_identity'],'owned host identity changed')
  os.killpg(proc.pid,number);event['result']='sent'
 except (ProcessLookupError,FileNotFoundError):event['result']='group-gone'

def finish_client(proc,row):
 errors=[]
 for number,seconds in ((signal.SIGTERM,5),(signal.SIGKILL,1)):
  if proc.returncode is not None:break
  row['forced_cleanup']=True
  try:signal_client(proc,row,number)
  except BaseException as error:errors.append(repr(error))
  try:wait_client(proc,row,seconds)
  except subprocess.TimeoutExpired:continue
  except BaseException as error:errors.append(repr(error))
 if errors:row['cleanup_error']='; '.join(errors)
 if proc.returncode is None:
  row.update(child_reaped=False,exit_code=None)
  row.setdefault('cleanup_error','owned host client not reaped within bounded waits')

def run(name,argv,*,input_text=None,input_file=None,timeout=60):
 require(time.monotonic()<deadline-7,'shared host budget exhausted before client')
 row={'name':name,'argv':argv,'started_utc':now(),'child_started':False,
      'child_reaped':False,'exit_code':None,'forced_cleanup':False}
 record['commands'].append(row);save()
 log=OUT/(name+'.log');proc=None;inp=None
 try:
  if input_text is not None:
   input_path=OUT/(name+'.input.py')
   with input_path.open('xb') as f:f.write(input_text.encode());f.flush();os.fsync(f.fileno())
   inp=input_path.open('rb')
  if input_file is not None:
   require(input_text is None,'choose one stdin source')
   inp=Path(input_file).open('rb')
  stage_end=min(time.monotonic()+timeout,deadline-7)
  row['timeout_seconds']=max(0,stage_end-time.monotonic())
  require(row['timeout_seconds']>0,'shared host budget exhausted before Popen')
  with log.open('xb') as stream:
   proc=subprocess.Popen(argv,stdin=inp if inp is not None else subprocess.DEVNULL,
                         stdout=stream,stderr=subprocess.STDOUT,start_new_session=True)
   row.update(child_started=True,pid=proc.pid)
   own=proc_identity(proc.pid);row['owned_identity']=own
   require(own['pgid']==proc.pid and own['sid']==proc.pid,'owned client session differs')
   save()
   while proc.poll() is None:
    if time.monotonic()>=stage_end:raise TimeoutError('shared bounded readonly client deadline')
    if os.fstat(stream.fileno()).st_size>LOG_LIMIT:raise RuntimeError('one MiB log bound exceeded')
    time.sleep(.2)
   wait_client(proc,row,1)
   stream.flush();os.fsync(stream.fileno())
  require(row['exit_code']==0,'readonly host client failed: '+name)
  raw=log.read_bytes()
  require(len(raw)<=LOG_LIMIT,'bounded readonly stdout required')
  row.update(stdout_bytes=len(raw),stdout_sha256=hashlib.sha256(raw).hexdigest())
  return raw
 except BaseException as error:
  row['error']=repr(error)
  if proc is not None:
   row['remote_state_requires_inspection']=True
   finish_client(proc,row)
  raise
 finally:
  if proc is not None:
   row['exit_code']=proc.returncode;row['child_reaped']=proc.returncode is not None
   if proc.returncode is not None:
    try:os.waitpid(proc.pid,os.WNOHANG);row['already_reaped_ECHILD']=False
    except ChildProcessError:row['already_reaped_ECHILD']=True
  if inp is not None:inp.close()
  row['finished_utc']=now();save()
parser=argparse.ArgumentParser();parser.add_argument('--recipe-sha256',required=True);args=parser.parse_args()
require(os.getuid()==1000,'fixed orchestration uid')
require(hashlib.sha256(SELF.read_bytes()).hexdigest()==args.recipe_sha256,'host source differs')
require(not os.path.lexists(OUT),'exclusive public-copy host output')
OUT.mkdir(mode=0o700)
start=time.monotonic();deadline=start+TOTAL_SECONDS
record={'schema':'tb371fc-hwen-public-input-byte-recovery-host-v1','started_utc':now(),'recipe_sha256':args.recipe_sha256,'host_budget_seconds':TOTAL_SECONDS,'commands':[],'commands_retried':False,'complete':False,'passed':False,'build_or_guest_executed':False}
fmt='{"Id":{{json .Id}},"Name":{{json .Name}},"Running":{{json .State.Running}},"Pid":{{json .State.Pid}},"StartedAt":{{json .State.StartedAt}},"Image":{{json .Image}}}'
try:
 raw=run('inspect-before',PREFIX+['docker','inspect','--format',fmt,CID,'tb371fc-build-ssd-20261123'],timeout=60)
 before=[json.loads(x) for x in raw.decode().splitlines()];require(before==[EXPECTED,EXPECTED],'fixed instance differs')
 raw=run('recover-six-public-inputs',PREFIX+['docker','exec','-w','/build-hwen-91bf',CID,'python3','-B','-c',WORKER],timeout=180)
 outcome=json.loads(raw);record['docker_outcome']=outcome
 require(outcome['passed'] is True and outcome['recovered_file_count']==6,'six public copies required')
 raw=run('inspect-after',PREFIX+['docker','inspect','--format',fmt,CID,'tb371fc-build-ssd-20261123'],timeout=60)
 require([json.loads(x) for x in raw.decode().splitlines()]==before,'instance changed')
 record.update(complete=True,passed=True,instance_unchanged=True)
except BaseException:record['error']=traceback.format_exc()
finally:
 record.update(finished_utc=now(),elapsed_seconds=time.monotonic()-start);save()
 print(json.dumps({'passed':record['passed'],'docker_outcome':record.get('docker_outcome'),'host_result':str(OUT/'host-result.json'),'error':record.get('error')},sort_keys=True))
raise SystemExit(0 if record['passed'] else 1)
