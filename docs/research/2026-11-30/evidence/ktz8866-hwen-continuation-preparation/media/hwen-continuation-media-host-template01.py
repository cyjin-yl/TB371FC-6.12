from pathlib import Path
import argparse,datetime,hashlib,json,os,re,signal,subprocess,time,traceback
os.umask(0o077)
ROOT=Path('/home/ezra/tmp/tb371fc-publish-91bf')
OUT=ROOT/'hwen-continuation-media-host-01'
PREFIX=['sudo','-n','/usr/sbin/pct','exec','102','--']
CONTAINER='tb371fc-build-ssd-20261123'
EXPECTED=['c1b39497c162b3d43f2dad1f85ccc8627f88f91df7a4d76def482143178176d9',True,'2026-11-25T18:00:08.385204118Z',2043602,'sha256:ec92d6b34c6a7e6372d87dc9ef2fd6e8ca8125353fe7d033c676f51cf923a13b']
OUTER='/work/continue-91bf-linux/hwen-continuation-media-preparation01/run_media.py'
OUTER_SHA='63bde2a6a308fead4749faee9a7ff55a93e9ebb31cc7dea9e277a6566de90c3d'
INNER="from pathlib import Path\nimport hashlib,importlib.util,json,os,shutil,stat,sys,types\nsys.dont_write_bytecode=True\nPREP=Path('/work/continue-91bf-linux/hwen-continuation-media-preparation01')\nCONT=Path('/work/continue-91bf-linux/hwen-continuation-preparation01')\nLARGE=Path('/build-hwen-91bf')\nTEST=LARGE/'hwen-continuation-media-admission-selfcheck-01'\npins={\nstr(CONT/'continue_hwen.py'):(47975,'9bba36d7f58e1ad94b335416206f32ed62b1ec0a4dea40e43c49013861917b3e'),\nstr(CONT/'run_continuation.py'):(35980,'c704f289544caf167fda77d6bc61bff27541bf8fb99deea48e6b54a42f8df634'),\nstr(PREP/'build_native_display_hwen_continuation_media.py'):(41540,'1fa12bd965446c71de7a94537f2a682f5e2b0fd36dd6dd7a8c1b90ac1941582d'),\nstr(PREP/'run_media.py'):(42186,'63bde2a6a308fead4749faee9a7ff55a93e9ebb31cc7dea9e277a6566de90c3d'),\nstr(PREP/'plan.json'):(13526,'008aab73ab8657cb2a3c75826d72ad5f9d22da30f6b3eb20ad972313acf0a196'),\nstr(PREP/'test_media_admission.py'):(11250,'fd339797c87dc72ddb51ab79393bf9844a7b838958d34fab9cdc72c0094994aa'),\nstr(PREP/'media-tests03-result.json'):(2611,'70c7f39711604364aa97a082a5a1da5b0840edf559574cc9d33f47d4ee7ff6da'),\nstr(PREP/'test_outer_pending_admission.py'):(5435,'ae192f168601baaf930bf9987322174695a3baa9e4bf0630951087ae83d4e5d4'),\nstr(TEST/'result.json'):(5986,'e8f329fff858d367748d84c79087e512aa89b8ed6c3f6ddb7ae10ac4fcfb0df9')}\ndef require(ok,message):\n if not ok:raise RuntimeError(message)\ndef stamp(p):\n s=p.lstat()\n return {k:getattr(s,k) for k in ('st_dev','st_ino','st_mode','st_uid','st_gid','st_nlink','st_size','st_mtime_ns','st_ctime_ns')}\nrows={}\nfor name,(size,wanted) in pins.items():\n p=Path(name);before=stamp(p)\n require(p.resolve(strict=True)==p and stat.S_ISREG(before['st_mode']) and before['st_nlink']==1,'canonical single-link source required')\n b=p.read_bytes()\n require(before==stamp(p) and len(b)==size and hashlib.sha256(b).hexdigest()==wanted,'reviewed source/test changed: '+name)\n rows[name]={'bytes':size,'sha256':wanted,'stat':before}\nrequire(os.geteuid()==0 and os.getpriority(os.PRIO_PROCESS,0)==0,'root nice0 outer required inside existing Linux Docker')\nrequire(shutil.disk_usage(LARGE).free>=8*1024**3,'eight GiB media admission floor')\npath=PREP/'run_media.py'\nspec=importlib.util.spec_from_file_location('root_media_host_admission',path)\nmodule=importlib.util.module_from_spec(spec);sys.modules[spec.name]=module;spec.loader.exec_module(module)\nargs=types.SimpleNamespace(build_result_sha256=sys.argv[1],continuation_outer_sha256=sys.argv[2],wrapper_sha256=pins[str(path)][1])\nlaunch=module.Launch(args)\nargv=launch.preflight()\nrequire(launch.record['child_started'] is False and not launch.output_claimed,'read-only preflight unexpectedly claimed or started media')\nfor name,row in rows.items():\n require(stamp(Path(name))==row['stat'],'admission source stat changed')\nprint(json.dumps({'reviewed_pins':rows,'actual_terminal_candidate_and_outer_metadata_admitted':True,\n 'read_only_preflight':True,'child_started':False,'output_claimed':False,\n 'proposed_argv':argv,'preflight':launch.record},sort_keys=True))\n"
def require(ok,message):
 if not ok:raise RuntimeError(message)
def now():return datetime.datetime.now(datetime.timezone.utc).isoformat()
parser=argparse.ArgumentParser(description='Unique bounded host orchestration for the reviewed continuation media outer; requires actual final receipt SHA-256 inputs.')
parser.add_argument('--build-result-sha256',required=True)
parser.add_argument('--continuation-outer-sha256',required=True)
args=parser.parse_args()
for value in (args.build_result_sha256,args.continuation_outer_sha256):
 require(re.fullmatch('[0-9a-f]{64}',value) is not None,'explicit final receipt SHA-256 required')
require(os.geteuid()==1000 and ROOT.resolve(strict=True)==ROOT and not ROOT.is_symlink(),'existing ezra host orchestration directory required')
OUT.mkdir(mode=0o700)
record={'schema':'tb371fc-hwen-continuation-media-host-launch-v1','started_utc':now(),
 'container':CONTAINER,'outer_sha256':OUTER_SHA,'build_result_sha256':args.build_result_sha256,
 'continuation_outer_sha256':args.continuation_outer_sha256,'commands':[],
 'launched':False,'outer_client_success':False,
 'full_media_qualification_requires_actual_receipt_review':True}
def save():
 raw=(json.dumps(record,sort_keys=True,indent=2)+'\n').encode()
 tmp=OUT/'host-result.json.writing'
 with tmp.open('xb') as f:f.write(raw);f.flush();os.fsync(f.fileno())
 os.replace(tmp,OUT/'host-result.json')
def wait_client(proc,row,timeout):
 event={'called':'Popen.wait','timeout_seconds':timeout}
 row.setdefault('wait_calls',[]).append(event)
 try:code=proc.wait(timeout=timeout)
 except BaseException as error:
  event['error']=repr(error);raise
 event['returned_exit_code']=code
 row.update(exit_code=code,child_reaped=True)
 return code
def signal_client(proc,row,number):
 event={'signal':number}
 row.setdefault('signal_events',[]).append(event)
 if proc.returncode is not None:
  event['result']='skipped-already-reaped';return
 try:os.killpg(proc.pid,number);event['result']='sent'
 except ProcessLookupError:event['result']='group-gone'
def finish_client(proc,row):
 errors=[]
 try:signal_client(proc,row,signal.SIGTERM)
 except BaseException as error:errors.append(repr(error))
 try:wait_client(proc,row,1 if proc.returncode is not None else 5)
 except subprocess.TimeoutExpired:
  try:signal_client(proc,row,signal.SIGKILL)
  except BaseException as error:errors.append(repr(error))
  try:wait_client(proc,row,1)
  except BaseException as error:errors.append(repr(error))
 except BaseException as error:errors.append(repr(error))
 if errors:row['cleanup_error']='; '.join(errors)
 if row.get('child_reaped') is not True:
  row.update(child_reaped=False,exit_code=None)
  row.setdefault('cleanup_error','owned host client was not reaped within bounded waits')
def run(name,argv,*,input_text=None,timeout=45):
 row={'name':name,'argv':argv,'started_utc':now(),'timeout_seconds':timeout,
      'child_started':False,'child_reaped':False,'exit_code':None}
 record['commands'].append(row);save()
 log=OUT/(name+'.log');proc=None;inp=None
 try:
  if input_text is not None:
   input_path=OUT/(name+'.input.py')
   with input_path.open('xb') as f:f.write(input_text.encode());f.flush();os.fsync(f.fileno())
   inp=input_path.open('rb')
  with log.open('xb') as stream:
   proc=subprocess.Popen(argv,stdin=inp if inp is not None else subprocess.DEVNULL,
                         stdout=stream,stderr=subprocess.STDOUT,start_new_session=True)
   row.update(child_started=True,pid=proc.pid);save()
   deadline=time.monotonic()+timeout
   # Polling does the ordinary waitpid without accumulating repeated one-second
   # timeout rows. One explicit bounded Popen.wait confirms the final status.
   while proc.poll() is None:
    if time.monotonic()>=deadline:raise TimeoutError('owned host client deadline exceeded')
    if os.fstat(stream.fileno()).st_size>64*1024**2:raise RuntimeError('host client log exceeded 64 MiB')
    time.sleep(0.2)
   wait_client(proc,row,1)
   stream.flush();os.fsync(stream.fileno())
  require(row['exit_code']==0,'host orchestration command failed: '+name)
  raw=log.read_bytes()
  require(len(raw)<=64*1024**2,'bounded host output required')
  row.update(stdout_bytes=len(raw),stdout_sha256=hashlib.sha256(raw).hexdigest())
  return raw
 except BaseException as error:
  row['error']=repr(error)
  if proc is not None:
   row['remote_state_requires_inspection']=True
   finish_client(proc,row)
  raise
 finally:
  if inp is not None:inp.close()
  row['finished_utc']=now();save()
def inspect(label):
 fmt='{{json .Id}}\n{{json .State.Running}}\n{{json .State.StartedAt}}\n{{json .State.Pid}}\n{{json .Image}}'
 values=[json.loads(x) for x in run(label,PREFIX+['docker','inspect','--format',fmt,CONTAINER],timeout=30).decode().splitlines()]
 require(values==EXPECTED,'Linux Docker identity or instance changed')
 return dict(zip(['id','running','started_at','pid','image'],values))
try:
 record['container_before']=inspect('container-before')
 raw=run('reviewed-read-only-terminal-admission',PREFIX+['docker','exec','-i',EXPECTED[0],'python3','-B','-',args.build_result_sha256,args.continuation_outer_sha256],input_text=INNER,timeout=90)
 admission=json.loads(raw);require(admission['read_only_preflight'] is True and admission['child_started'] is False and admission['output_claimed'] is False,'admission unexpectedly mutated state')
 with (OUT/'admission.json').open('xb') as f:f.write(raw);f.flush();os.fsync(f.fileno())
 record['admission_identity']={'bytes':len(raw),'sha256':hashlib.sha256(raw).hexdigest()}
 record['container_at_launch']=inspect('container-at-launch')
 argv=PREFIX+['docker','exec',EXPECTED[0],'python3','-u','-B','-O',OUTER,
  '--build-result-sha256',args.build_result_sha256,
  '--continuation-outer-sha256',args.continuation_outer_sha256,
  '--wrapper-sha256',OUTER_SHA]
 record.update(launch_argv=argv,launch_requested_utc=now(),launched=True)
 save()
 print(json.dumps({'launched':True,'launch_requested_utc':record['launch_requested_utc'],'actual_completion_pending':True}),flush=True)
 run('bounded-continuation-media-outer',argv,timeout=7400)
 record['outer_client_success']=True
 record['container_after']=inspect('container-after')
except BaseException:
 record['error']=traceback.format_exc()
finally:
 record['finished_utc']=now()
 save()
 raw=(OUT/'host-result.json').read_bytes()
 print(json.dumps({'launched':record['launched'],'outer_client_success':record['outer_client_success'],
  'error':record.get('error'),'host_receipt_bytes':len(raw),'host_receipt_sha256':hashlib.sha256(raw).hexdigest()},sort_keys=True),flush=True)
raise SystemExit(0 if record['outer_client_success'] and 'error' not in record else 1)
