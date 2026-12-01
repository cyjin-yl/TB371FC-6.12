from pathlib import Path
import argparse,datetime,hashlib,json,os,signal,subprocess,time,traceback
ROOT=Path('/home/ezra/tmp/tb371fc-publish-91bf')
SELF=ROOT/'hwen-historical-public-inputs-audit01.py'
OUT=ROOT/'hwen-historical-public-inputs-audit01'
MAP=ROOT/'hwen-continuation03-prepare02/review01/closed-origin-map.json'
PREFIX=['sudo','-n','/usr/sbin/pct','exec','102','--']
CID='c1b39497c162b3d43f2dad1f85ccc8627f88f91df7a4d76def482143178176d9'
EXPECTED={'Id':CID,'Name':'/tb371fc-build-ssd-20261123','Running':True,'Pid':2043602,'StartedAt':'2026-11-25T18:00:08.385204118Z','Image':'sha256:ec92d6b34c6a7e6372d87dc9ef2fd6e8ca8125353fe7d033c676f51cf923a13b'}
TOTAL_SECONDS=480
LOG_LIMIT=1024**2

WORKER="from pathlib import Path\nimport datetime,hashlib,json,os,signal,stat,sys,time,traceback\nROOT=Path('/build-hwen-91bf/hwen-control-recovery-01')\nOUT=ROOT/'historical-public-inputs-audit01'\nKEYS=('st_dev','st_ino','st_mode','st_uid','st_gid','st_nlink','st_size','st_mtime_ns','st_ctime_ns')\nMAP_SHA='b08c09ddd306493a4520900b358ff958eea0d0d42240252bf650a1dc667c2624'\ndef require(ok,msg):\n if not ok:raise RuntimeError(msg)\ndef now():return datetime.datetime.now(datetime.timezone.utc).isoformat()\ndef stamp(p):\n s=p.lstat();return {k:getattr(s,k) for k in KEYS}\ndef timeout(*_):raise TimeoutError('historical public-input audit deadline')\nsignal.signal(signal.SIGALRM,timeout);signal.alarm(300)\nstarted=time.monotonic()\nraw=sys.stdin.buffer.read(65537)\nrequire(len(raw)==16104 and hashlib.sha256(raw).hexdigest()==MAP_SHA,'exact reviewed closed origin map')\nmapping=json.loads(raw)\nrequire(len(mapping)==43,'closed 43-origin table')\nlost=[(k,v) for k,v in mapping.items() if v['actual_path'] is None]\nrequire(len(lost)==1 and lost[0][0]=='/work/r7-rpmh-clock-display-91bf-01/out/certs/signing_key.x509' and lost[0][1]['identity']=={'bytes':1324,'sha256':'8415f5828f7eaa932637a66f6c3e54c1d1ab31e6d093ac8b71fa86b3d5114893'},'only witnessed unavailable public DER')\nrequire(os.geteuid()==0 and ROOT.resolve(strict=True)==ROOT and not os.path.lexists(OUT),'fresh fixed control output')\ns=stamp(ROOT);require([s[k] for k in ('st_dev','st_ino','st_mode','st_uid','st_gid')]==[113,21981681,16832,0,0],'control root identity')\nos.umask(0o077);OUT.mkdir(mode=0o700)\nrecord={'schema':'tb371fc-hwen-historical-public-input-audit-v1','started_utc':now(),'complete':False,'passed':False,'origin_map_sha256':MAP_SHA,'origin_bindings':{},'unique_current_files':{},'unavailable_origin':lost[0][0],'unavailable_payload_read':False,'original_namespace_continuity_claimed':False,'source_files_modified':False,'private_key_read':False,'recovery_manifest_created':False,'compiler_closure_created':False,'baseline_recovery_qualified':False,'build_or_guest_executed':False}\ndef check():\n if time.monotonic()-started>=295:raise TimeoutError('audit work budget')\ndef read(path,wanted):\n check();p=Path(path);before=stamp(p)\n require(p.is_absolute() and p.resolve(strict=True)==p and stat.S_ISREG(before['st_mode']) and before['st_nlink']==1 and before['st_uid']==before['st_gid']==0,'ordinary canonical public file')\n require(before['st_size']==wanted['bytes']<=32*1024**2,'public file exact size/bound')\n fd=os.open(p,os.O_RDONLY|os.O_NOFOLLOW|os.O_CLOEXEC);h=hashlib.sha256();count=0\n try:\n  require(all(getattr(os.fstat(fd),k)==v for k,v in before.items()),'opened public identity differs')\n  while True:\n   check();part=os.read(fd,1024**2)\n   if not part:break\n   count+=len(part);require(count<=wanted['bytes'],'public file grew');h.update(part)\n  require(count==wanted['bytes'] and h.hexdigest()==wanted['sha256'],'public original-byte pin differs: '+path)\n  require(stamp(p)==before and all(getattr(os.fstat(fd),k)==v for k,v in before.items()),'public file changed while hashing')\n finally:os.close(fd)\n return {'path':path,'bytes':count,'sha256':h.hexdigest(),'stat':before}\ntry:\n for origin,spec in mapping.items():\n  path=spec['actual_path']\n  if path is None:\n   row={'origin_path':origin,'historical_identity':spec['identity'],'resolution':spec['resolution'],'actual_file':None}\n  else:\n   if path not in record['unique_current_files']:record['unique_current_files'][path]=read(path,spec['identity'])\n   actual=record['unique_current_files'][path]\n   require({k:actual[k] for k in ('bytes','sha256')}==spec['identity'],'two origins disagree about one actual copy')\n   row={'origin_path':origin,'historical_identity':spec['identity'],'resolution':spec['resolution'],'actual_file':actual}\n  record['origin_bindings'][origin]=row\n for path,row in record['unique_current_files'].items():\n  check();require(stamp(Path(path))==row['stat'],'public input changed after audit')\n require(len(record['origin_bindings'])==43 and len(record['unique_current_files'])==40,'exact origin and unique file counts')\n record.update(complete=True,passed=True,origin_count=43,available_origin_count=42,unique_current_file_count=40,source_before_after_equal=True,unique_bytes_hashed=sum(x['bytes'] for x in record['unique_current_files'].values()))\nexcept BaseException:record['error']=traceback.format_exc()\nfinally:\n signal.alarm(0);record.update(finished_utc=now(),elapsed_seconds=time.monotonic()-started)\n b=(json.dumps(record,sort_keys=True,indent=2)+'\\n').encode()\n p=OUT/'result.json'\n with p.open('xb') as f:f.write(b);f.flush();os.fsync(f.fileno())\n require(p.read_bytes()==b,'audit result readback')\n print(json.dumps({'passed':record['passed'],'complete':record['complete'],'result':{'path':str(p),'bytes':len(b),'sha256':hashlib.sha256(b).hexdigest()},'available_origin_count':record.get('available_origin_count'),'unique_current_file_count':record.get('unique_current_file_count'),'unique_bytes_hashed':record.get('unique_bytes_hashed'),'error':record.get('error')},sort_keys=True))\nraise SystemExit(0 if record['passed'] else 1)\n"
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
require(not os.path.lexists(OUT),'exclusive audit host output')
OUT.mkdir(mode=0o700)
start=time.monotonic();deadline=start+TOTAL_SECONDS
record={'schema':'tb371fc-hwen-historical-public-input-audit-host-v1','started_utc':now(),'recipe_sha256':args.recipe_sha256,'host_budget_seconds':TOTAL_SECONDS,'commands':[],'commands_retried':False,'complete':False,'passed':False,'build_or_guest_executed':False}
fmt='{"Id":{{json .Id}},"Name":{{json .Name}},"Running":{{json .State.Running}},"Pid":{{json .State.Pid}},"StartedAt":{{json .State.StartedAt}},"Image":{{json .Image}}}'
try:
 m=MAP.read_bytes();require(len(m)==16104 and hashlib.sha256(m).hexdigest()=='b08c09ddd306493a4520900b358ff958eea0d0d42240252bf650a1dc667c2624','reviewed origin map differs')
 raw=run('inspect-before',PREFIX+['docker','inspect','--format',fmt,CID,'tb371fc-build-ssd-20261123'],timeout=45)
 before=[json.loads(x) for x in raw.decode().splitlines()];require(before==[EXPECTED,EXPECTED],'fixed instance differs')
 raw=run('audit-public-origins',PREFIX+['docker','exec','-i','-w','/build-hwen-91bf',CID,'python3','-B','-c',WORKER],input_file=MAP,timeout=360)
 outcome=json.loads(raw);record['docker_outcome']=outcome;require(outcome['passed'] is True,'historical public-input audit failed')
 raw=run('inspect-after',PREFIX+['docker','inspect','--format',fmt,CID,'tb371fc-build-ssd-20261123'],timeout=45)
 require([json.loads(x) for x in raw.decode().splitlines()]==before,'instance changed')
 require(MAP.read_bytes()==m,'reviewed map changed')
 record.update(complete=True,passed=True,instance_unchanged=True)
except BaseException:record['error']=traceback.format_exc()
finally:
 record.update(finished_utc=now(),elapsed_seconds=time.monotonic()-start);save()
 print(json.dumps({'passed':record['passed'],'docker_outcome':record.get('docker_outcome'),'host_result':str(OUT/'host-result.json'),'error':record.get('error')},sort_keys=True))
raise SystemExit(0 if record['passed'] else 1)
