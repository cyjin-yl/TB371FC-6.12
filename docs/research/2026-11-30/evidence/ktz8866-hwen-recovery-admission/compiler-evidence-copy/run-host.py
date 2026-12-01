from pathlib import Path
import argparse,base64,datetime,hashlib,json,os,signal,stat,subprocess,time,traceback
ROOT=Path('/home/ezra/tmp/tb371fc-publish-91bf')
SELF=ROOT/'hwen-compiler-evidence-copy01.py'
OUT=ROOT/'hwen-compiler-evidence-copy01'
PREFIX=['sudo','-n','/usr/sbin/pct','exec','102','--']
FIXED_ID='c1b39497c162b3d43f2dad1f85ccc8627f88f91df7a4d76def482143178176d9'
EXPECTED={'Id':FIXED_ID,'Name':'/tb371fc-build-ssd-20261123','Running':True,'Pid':2043602,'StartedAt':'2026-11-25T18:00:08.385204118Z','Image':'sha256:ec92d6b34c6a7e6372d87dc9ef2fd6e8ca8125353fe7d033c676f51cf923a13b'}
ROWS=[["kernel-userprogs-public-inputs.json","/home/ezra/tmp/tb371fc-publish-91bf/hwen-userprogs-closure-read01/kernel-userprogs-public-inputs.json",2822526,"b56b790121f73faf4781f0f2e7c4ad3ae2e4fc6639df9f19c039da76860faef6"],["partial-host-result.json","/home/ezra/tmp/tb371fc-publish-91bf/hwen-userprogs-closure-read01/host-result.json",6339,"51735a8ce1ef61d185751b78b08953b63ab3b848e1da646dad0d71aa4cbdb3b2"],["construction-difference-events.jsonl","/home/ezra/tmp/tb371fc-publish-91bf/hwen-userprogs-closure-read02/construction-difference-events.jsonl",2136347,"f72b1431b73f9a22964b2a171c6dabd1dfc5398361f63bb62e07e2a685625ff3"],["worker-terminal.json","/home/ezra/tmp/tb371fc-publish-91bf/hwen-userprogs-closure-read02/worker-terminal.json",58169,"3b7eb0b99e76ea61049da0b12902c28318dec92be3a73f54ff5949ccf0efbb41"],["difference-host-result.json","/home/ezra/tmp/tb371fc-publish-91bf/hwen-userprogs-closure-read02/host-result.json",32866,"05fa842d6cab361c0dda14fff297c4efa05179c66062206d4a6254f8d3f1e524"],["Kbuild","/home/ezra/tmp/tb371fc-publish-91bf/hwen-userprogs-closure-review01/primary-public-source/Kbuild",2573,"339b9ec44fce768d901a27e9e697f8bb5c924508cfd2c578c9fe03c50c3c32cd"],["bpf-Makefile","/home/ezra/tmp/tb371fc-publish-91bf/hwen-userprogs-closure-review01/primary-public-source/kernel/bpf/Makefile",1999,"ae1e87573e14afaf6cf62cbd2c56ed1f2361ad510fae63249c3a6bded873e1fd"]]
WORKER="from pathlib import Path\nimport base64,datetime,hashlib,json,os,signal,stat,sys,time,traceback\nROOT=Path('/build-hwen-91bf/hwen-control-recovery-01')\nOUT=ROOT/'compiler-evidence01'\nROWS=[[\"kernel-userprogs-public-inputs.json\",\"/home/ezra/tmp/tb371fc-publish-91bf/hwen-userprogs-closure-read01/kernel-userprogs-public-inputs.json\",2822526,\"b56b790121f73faf4781f0f2e7c4ad3ae2e4fc6639df9f19c039da76860faef6\"],[\"partial-host-result.json\",\"/home/ezra/tmp/tb371fc-publish-91bf/hwen-userprogs-closure-read01/host-result.json\",6339,\"51735a8ce1ef61d185751b78b08953b63ab3b848e1da646dad0d71aa4cbdb3b2\"],[\"construction-difference-events.jsonl\",\"/home/ezra/tmp/tb371fc-publish-91bf/hwen-userprogs-closure-read02/construction-difference-events.jsonl\",2136347,\"f72b1431b73f9a22964b2a171c6dabd1dfc5398361f63bb62e07e2a685625ff3\"],[\"worker-terminal.json\",\"/home/ezra/tmp/tb371fc-publish-91bf/hwen-userprogs-closure-read02/worker-terminal.json\",58169,\"3b7eb0b99e76ea61049da0b12902c28318dec92be3a73f54ff5949ccf0efbb41\"],[\"difference-host-result.json\",\"/home/ezra/tmp/tb371fc-publish-91bf/hwen-userprogs-closure-read02/host-result.json\",32866,\"05fa842d6cab361c0dda14fff297c4efa05179c66062206d4a6254f8d3f1e524\"],[\"Kbuild\",\"/home/ezra/tmp/tb371fc-publish-91bf/hwen-userprogs-closure-review01/primary-public-source/Kbuild\",2573,\"339b9ec44fce768d901a27e9e697f8bb5c924508cfd2c578c9fe03c50c3c32cd\"],[\"bpf-Makefile\",\"/home/ezra/tmp/tb371fc-publish-91bf/hwen-userprogs-closure-review01/primary-public-source/kernel/bpf/Makefile\",1999,\"ae1e87573e14afaf6cf62cbd2c56ed1f2361ad510fae63249c3a6bded873e1fd\"]]\nKEYS=('st_dev','st_ino','st_mode','st_uid','st_gid','st_nlink','st_size','st_mtime_ns','st_ctime_ns')\ndef require(ok,msg):\n if not ok:raise RuntimeError(msg)\ndef now():return datetime.datetime.now(datetime.timezone.utc).isoformat()\ndef stamp(p):\n s=p.lstat();return {k:getattr(s,k) for k in KEYS}\ndef alarm(*_):raise TimeoutError('compiler evidence copy deadline')\ndef put(p,b):\n with p.open('xb') as f:f.write(b);f.flush();os.fsync(f.fileno())\n before=stamp(p)\n require(stat.S_ISREG(before['st_mode']) and before['st_nlink']==1 and before['st_uid']==before['st_gid']==0,'new ordinary root-owned file')\n require(p.read_bytes()==b and stamp(p)==before,'new evidence copy readback or metadata differs')\n return {'path':str(p),'bytes':len(b),'sha256':hashlib.sha256(b).hexdigest(),'stat':before}\nsignal.signal(signal.SIGALRM,alarm);signal.alarm(120)\nstarted=time.monotonic();os.umask(0o077)\nrequire(os.geteuid()==0 and ROOT.resolve(strict=True)==ROOT,'fixed control namespace')\ns=stamp(ROOT);require([s[k] for k in ('st_dev','st_ino','st_mode','st_uid','st_gid')]==[113,21981681,16832,0,0],'control root stable identity')\nrequire(len(sys.argv)==2 and len(sys.argv[1])==64 and not os.path.lexists(OUT),'fresh exact-copy target')\nraw=sys.stdin.buffer.read(8*1024**2+1)\nrequire(len(raw)<=8*1024**2 and hashlib.sha256(raw).hexdigest()==sys.argv[1],'pinned bounded copy transport')\nrequest=json.loads(raw)\nrequire(type(request) is dict and request.get('schema')=='tb371fc-compiler-public-evidence-copy-transport-v1','copy transport schema')\nitems=request.get('files');require(type(items) is list and len(items)==7,'seven public originals only')\nchecked=[]\nfor item,(name,source,size,want) in zip(items,ROWS):\n require(item['name']==name and item['source']['path']==source and item['source']['bytes']==size and item['source']['sha256']==want,'fixed original identity')\n ss=item['source']['stat']\n require(type(ss) is dict and set(ss)==set(KEYS) and all(type(ss[k]) is int for k in KEYS) and stat.S_ISREG(ss['st_mode']) and ss['st_nlink']==1 and ss['st_size']==size,'host original metadata must remain current host metadata')\n b=base64.b64decode(item['raw_base64'],validate=True)\n require(len(b)==size and hashlib.sha256(b).hexdigest()==want,'copy bytes differ')\n checked.append((name,item['source'],b))\nOUT.mkdir(mode=0o700)\nrecord={'schema':'tb371fc-hwen-compiler-public-evidence-copy-v1','started_utc':now(),'complete':False,'passed':False,'files':[],'transport_sha256':sys.argv[1],'compiler_validator_executed':False,'compiler_closure_created':False,'recovery_manifest_created':False,'producer_or_outer_modified':False,'build_or_guest_executed':False,'private_key_read':False,'old_namespace_recreated':False,'historical_inode_reproduced':False}\ntry:\n for name,source,b in checked:\n  row=put(OUT/name,b);record['files'].append({'host_original':source,'actual_copy':row})\n require(sum(r['actual_copy']['bytes'] for r in record['files'])==5060819,'exact copied byte total')\n for row in record['files']:\n  require(stamp(Path(row['actual_copy']['path']))==row['actual_copy']['stat'],'new public evidence changed after copy')\n record.update(complete=True,passed=True,copied_file_count=7,copied_bytes=5060819,new_copies_final_metadata_equal=True)\nexcept BaseException:record['error']=traceback.format_exc()\nfinally:\n signal.alarm(0);record.update(finished_utc=now(),elapsed_seconds=time.monotonic()-started)\n b=(json.dumps(record,sort_keys=True,indent=2)+'\\n').encode()\n ident=put(OUT/'copy-result.json',b)\n print(json.dumps({'passed':record['passed'],'complete':record['complete'],'copied_file_count':record.get('copied_file_count'),'copied_bytes':record.get('copied_bytes'),'result':{k:ident[k] for k in ('path','bytes','sha256')},'error':record.get('error')},sort_keys=True))\nraise SystemExit(0 if record['passed'] else 1)\n"
KEYS=('st_dev','st_ino','st_mode','st_uid','st_gid','st_nlink','st_size','st_mtime_ns','st_ctime_ns')
TOTAL_SECONDS=420
LOG_LIMIT=1024**2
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
def stamp(p):
 s=p.lstat();return {k:getattr(s,k) for k in KEYS}
def put(p,b):
 with p.open('xb') as f:f.write(b);f.flush();os.fsync(f.fileno())
 require(p.read_bytes()==b,'new host evidence readback')
 return {'path':str(p),'bytes':len(b),'sha256':hashlib.sha256(b).hexdigest(),'stat':stamp(p)}
parser=argparse.ArgumentParser();parser.add_argument('--recipe-sha256',required=True);args=parser.parse_args()
require(os.getuid()==1000,'expected orchestration uid')
require(hashlib.sha256(SELF.read_bytes()).hexdigest()==args.recipe_sha256,'copy host recipe differs')
require(not os.path.lexists(OUT),'exclusive copy host output')
os.umask(0o077);OUT.mkdir(mode=0o700)
start=time.monotonic();deadline=start+TOTAL_SECONDS
record={'schema':'tb371fc-hwen-compiler-evidence-copy-host-v1','started_utc':now(),'recipe_sha256':args.recipe_sha256,'host_budget_seconds':TOTAL_SECONDS,'commands':[],'commands_retried':False,'complete':False,'passed':False,'compiler_validator_executed':False,'compiler_closure_created':False,'recovery_manifest_created':False,'build_or_guest_executed':False,'host_source_files':[]}
fmt='{"Id":{{json .Id}},"Name":{{json .Name}},"Running":{{json .State.Running}},"Pid":{{json .State.Pid}},"StartedAt":{{json .State.StartedAt}},"Image":{{json .Image}}}'
try:
 payload=[]
 for name,path,size,want in ROWS:
  require(time.monotonic()<deadline-240,'host preparation budget')
  p=Path(path);before=stamp(p)
  require(p.resolve(strict=True)==p and stat.S_ISREG(before['st_mode']) and before['st_nlink']==1 and before['st_size']==size<=4*1024**2,'ordinary exact public host source')
  b=p.read_bytes();require(len(b)==size and hashlib.sha256(b).hexdigest()==want and stamp(p)==before,'public host source identity differs')
  source={'path':path,'bytes':size,'sha256':want,'stat':before};record['host_source_files'].append(source)
  payload.append({'name':name,'source':source,'raw_base64':base64.b64encode(b).decode('ascii')})
 require(sum(row['bytes'] for row in record['host_source_files'])==5060819,'exact original byte total')
 request=(json.dumps({'schema':'tb371fc-compiler-public-evidence-copy-transport-v1','files':payload},sort_keys=True,separators=(',',':'))+'\n').encode()
 require(len(request)<=8*1024**2,'bounded public transport')
 transport=put(OUT/'input.json',request);record['transport']=transport
 record['worker_source']=put(OUT/'copy-worker.py',WORKER.encode());save()
 raw=run('inspect-before',PREFIX+['docker','inspect','--format',fmt,FIXED_ID,'tb371fc-build-ssd-20261123'],timeout=60)
 before_instance=[json.loads(x) for x in raw.decode().splitlines()]
 require(before_instance==[EXPECTED,EXPECTED],'fixed Linux instance differs')
 record['instance_before']=before_instance;save()
 raw=run('copy-seven-public-evidence',PREFIX+['docker','exec','-i','-w','/build-hwen-91bf',FIXED_ID,'python3','-B','-c',WORKER,transport['sha256']],input_file=OUT/'input.json',timeout=180)
 outcome=json.loads(raw);record['docker_outcome']=outcome;save()
 require(outcome.get('passed') is True and outcome.get('complete') is True and outcome.get('copied_file_count')==7 and outcome.get('copied_bytes')==5060819,'actual copy outcome differs')
 require(outcome['result']['path']=='/build-hwen-91bf/hwen-control-recovery-01/compiler-evidence01/copy-result.json','fixed copy receipt')
 raw=run('inspect-after',PREFIX+['docker','inspect','--format',fmt,FIXED_ID,'tb371fc-build-ssd-20261123'],timeout=60)
 after=[json.loads(x) for x in raw.decode().splitlines()];require(after==before_instance,'fixed instance changed')
 for row in record['host_source_files']:require(stamp(Path(row['path']))==row['stat'],'host original metadata changed after copy')
 record.update(complete=True,passed=True,instance_after=after,source_before_after_equal=True,source_bytes_read=5060819)
except BaseException:record['error']=traceback.format_exc()
finally:
 record.update(finished_utc=now(),elapsed_seconds=time.monotonic()-start);save()
 print(json.dumps({'passed':record['passed'],'complete':record['complete'],'host_result':str(OUT/'host-result.json'),'docker_outcome':record.get('docker_outcome'),'error':record.get('error')},sort_keys=True))
raise SystemExit(0 if record['passed'] else 1)
