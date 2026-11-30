from pathlib import Path
import argparse,datetime,hashlib,json,os,signal,subprocess,time,traceback
os.umask(0o077)
ROOT=Path('/home/ezra/tmp/tb371fc-publish-91bf')
SELF=ROOT/'hwen-control-recovery02.py'
OUT=ROOT/'hwen-control-recovery02'
BARE=ROOT/'linux-display/repo.git'
PREFIX=['sudo','-n','/usr/sbin/pct','exec','102','--']
FIXED_ID='c1b39497c162b3d43f2dad1f85ccc8627f88f91df7a4d76def482143178176d9'
FIXED_NAME='tb371fc-build-ssd-20261123'
EXPECTED={'Id':FIXED_ID,'Name':'/'+FIXED_NAME,'Running':True,'Pid':2043602,
 'StartedAt':'2026-11-25T18:00:08.385204118Z',
 'Image':'sha256:ec92d6b34c6a7e6372d87dc9ef2fd6e8ca8125353fe7d033c676f51cf923a13b'}
HEAD='eeee7c956be8e0e27b3173d5adcb1a4cb187ae42'
BRANCH='tb371fc-hwen-media-recipes-91bf'
TOTAL_SECONDS=420
LOG_LIMIT=1024**2
WORKER='FIRST_FAILURE_SHA=\'355c761326fdfb3d63202efe861348726a1eea2f065e4d5db87ea378938e2313\'\nSHALLOW_ORIGIN_RAW=b\'{"commands": [{"argv": ["git", "--git-dir=/home/ezra/tmp/tb371fc-publish-91bf/linux-display/repo.git", "rev-parse", "--is-shallow-repository"], "completed_wait": true, "elapsed_seconds": 0.0038749739760532975, "exit_code": 0, "stderr": "", "stdout": "true\\\\n"}, {"argv": ["git", "--git-dir=/home/ezra/tmp/tb371fc-publish-91bf/linux-display/repo.git", "fsck", "--connectivity-only", "--no-reflogs"], "completed_wait": true, "elapsed_seconds": 0.07000295998295769, "exit_code": 0, "stderr": "\\\\u6ce8\\\\u610f\\\\uff1aHEAD \\\\u6307\\\\u5411\\\\u4e00\\\\u4e2a\\\\u5c1a\\\\u672a\\\\u8bde\\\\u751f\\\\u7684\\\\u5206\\\\u652f\\\\uff08master\\\\uff09\\\\n", "stdout": ""}], "read_only": true, "schema": "tb371fc-public-git-shallow-metadata-read-v1", "shallow": {"bytes": 41, "path": "/home/ezra/tmp/tb371fc-publish-91bf/linux-display/repo.git/shallow", "raw_utf8": "77e6ff43847cc99c53e5d595ce6737422e465c17\\\\n", "sha256": "b90ce0d952e0675605037f77ce49363b55d672c4ce08bf0d59e22f9704a04d2b", "stat": {"st_ctime_ns": 1796004198507150342, "st_dev": 29, "st_gid": 1000, "st_ino": 14148807, "st_mode": 33204, "st_mtime_ns": 1796004197156076982, "st_nlink": 1, "st_size": 41, "st_uid": 1000}}}\'\nfrom pathlib import Path\nimport datetime,hashlib,json,os,signal,stat,subprocess,sys,time,traceback\nos.umask(0o077)\nROOT=Path(\'/build-hwen-91bf/hwen-control-recovery-01\')\nREPO=ROOT/\'ktz-sync-repo02\';BUNDLE=ROOT/\'source.bundle\'\nHEAD=\'eeee7c956be8e0e27b3173d5adcb1a4cb187ae42\'\nBRANCH=\'tb371fc-hwen-media-recipes-91bf\'\nKEYS=(\'st_dev\',\'st_ino\',\'st_mode\',\'st_uid\',\'st_gid\',\'st_nlink\',\'st_size\',\'st_mtime_ns\',\'st_ctime_ns\')\ndef stamp(p):\n s=p.lstat();return {k:getattr(s,k) for k in KEYS}\ndef require(ok,msg):\n if not ok:raise ValueError(msg)\ndef now():return datetime.datetime.now(datetime.timezone.utc).isoformat()\ndef identity(p):\n before=stamp(p)\n require(p.resolve(strict=True)==p and stat.S_ISREG(before[\'st_mode\']) and before[\'st_nlink\']==1,\'canonical single-link public file required\')\n require(before[\'st_size\']<=16*1024**2,\'bounded public bundle required\')\n raw=p.read_bytes();require(stamp(p)==before,\'public input changed\')\n return {\'path\':str(p),\'bytes\':len(raw),\'sha256\':hashlib.sha256(raw).hexdigest(),\'stat\':before}\nrequire(os.geteuid()==0 and ROOT.resolve(strict=True)==ROOT and not os.path.lexists(REPO),\'fresh isolated author repository required\')\norigin=json.loads((ROOT/\'namespace-created01.json\').read_bytes())\nbefore=identity(BUNDLE)\nrequire(before==origin[\'public_bundle\'],\'recovered public bundle differs\')\nfirst_raw=(ROOT/\'git-recovery-result01.json\').read_bytes()\nrequire(hashlib.sha256(first_raw).hexdigest()==FIRST_FAILURE_SHA,\'preserve exact failed first recovery\')\nfirst=json.loads(first_raw)\nrequire(first.get(\'passed\') is False and len(first.get(\'commands\',[]))==1 and first[\'commands\'][0].get(\'exit_code\')==128 and first[\'commands\'][0].get(\'child_reaped\') is True and first[\'commands\'][0].get(\'already_reaped_ECHILD\') is True,\'known terminated initial Git failure required\')\nshallow_origin=json.loads(SHALLOW_ORIGIN_RAW)\nshallow_raw=shallow_origin[\'shallow\'][\'raw_utf8\'].encode()\nrequire(len(shallow_raw)==41 and hashlib.sha256(shallow_raw).hexdigest()==\'b90ce0d952e0675605037f77ce49363b55d672c4ce08bf0d59e22f9704a04d2b\',\'exact original public shallow boundary required\')\nrecord={\'schema\':\'tb371fc-control-recovery-git-v2\',\'started_utc\':now(),\'complete\':False,\'passed\':False,\n \'historical_original_repository\':\'/work/continue-91bf-linux/ktz-sync-repo\',\'actual_recovered_repository\':str(REPO),\n \'expected_head\':HEAD,\'expected_branch\':BRANCH,\'bundle_before\':before,\'commands\':[],\n \'original_work_mapping_restored\':False,\'source_build_cache_modified\':False,\'private_keys_read_or_copied\':False,\n \'build_media_or_guest_executed\':False,\'construction_qualification_claimed\':False}\nrecord[\'first_recovery_failure\']={\'path\':str(ROOT/\'git-recovery-result01.json\'),\'bytes\':len(first_raw),\'sha256\':FIRST_FAILURE_SHA}\nrecord[\'public_shallow_origin\']=shallow_origin\nrecord[\'full_ancestral_history_claimed\']=False\ndef run(argv,seconds):\n row={\'argv\':argv,\'started_utc\':now(),\'child_started\':False,\'child_reaped\':False,\'forced_cleanup\':False}\n record[\'commands\'].append(row)\n p=None\n try:\n  p=subprocess.Popen(argv,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE,start_new_session=True,cwd=ROOT)\n  row.update(child_started=True,pid=p.pid)\n  out,err=p.communicate(timeout=seconds)\n  row.update(exit_code=p.returncode,child_reaped=True,wait_method=\'Popen.communicate\',stdout=out.decode(\'utf-8\',\'strict\'),stderr=err.decode(\'utf-8\',\'strict\'))\n  require(p.returncode==0,\'Git recovery command failed\')\n  return out\n except BaseException:\n  if p is not None and p.returncode is None:\n   row[\'forced_cleanup\']=True\n   os.killpg(p.pid,signal.SIGTERM)\n   try:p.wait(timeout=5)\n   except subprocess.TimeoutExpired:os.killpg(p.pid,signal.SIGKILL);p.wait(timeout=1)\n  raise\n finally:\n  if p is not None:\n   row.update(exit_code=p.returncode,child_reaped=p.returncode is not None)\n   if p.returncode is not None:\n    try:os.waitpid(p.pid,os.WNOHANG);row[\'already_reaped_ECHILD\']=False\n    except ChildProcessError:row[\'already_reaped_ECHILD\']=True\n   for stream in (p.stdout,p.stderr):\n    if stream is not None:stream.close()\n  row[\'finished_utc\']=now()\ntry:\n run([\'git\',\'init\',\'--quiet\',\'--initial-branch\',BRANCH,str(REPO)],30)\n with (REPO/\'.git/shallow\').open(\'xb\') as f:f.write(shallow_raw);f.flush();os.fsync(f.fileno())\n heads=run([\'git\',\'-C\',str(REPO),\'bundle\',\'unbundle\',str(BUNDLE)],180)\n require(heads.decode().strip()==HEAD+\' refs/heads/\'+BRANCH,\'unbundled published branch differs\')\n run([\'git\',\'-C\',str(REPO),\'update-ref\',\'refs/heads/\'+BRANCH,HEAD],30)\n run([\'git\',\'-C\',str(REPO),\'reset\',\'--hard\',HEAD],60)\n run([\'git\',\'-C\',str(REPO),\'fsck\',\'--connectivity-only\',\'--no-reflogs\'],30)\n require((REPO/\'.git/shallow\').read_bytes()==shallow_raw,\'shallow boundary changed\')\n record[\'actual_shallow_boundary\']=identity(REPO/\'.git/shallow\')\n record[\'original_shallow_boundary_preserved\']=True\n observed=run([\'git\',\'-C\',str(REPO),\'rev-parse\',\'HEAD\'],30).decode().strip()\n require(observed==HEAD,\'recovered HEAD differs from published branch\')\n record[\'observed_head\']=observed\n record[\'observed_tree\']=run([\'git\',\'-C\',str(REPO),\'rev-parse\',\'HEAD^{tree}\'],30).decode().strip()\n clean=run([\'git\',\'-C\',str(REPO),\'status\',\'--porcelain=v1\',\'-z\',\'--untracked-files=all\'],30)\n require(clean==b\'\',\'recovered repository must be clean\')\n record[\'clean_worktree\']=True;record[\'bundle_after\']=identity(BUNDLE)\n require(record[\'bundle_after\']==before,\'public bundle changed during clone\')\n record[\'recovered_repository_stat\']=stamp(REPO)\n record.update(complete=True,passed=True)\nexcept BaseException:record[\'error\']=traceback.format_exc()\nfinally:\n record[\'finished_utc\']=now()\n raw=(json.dumps(record,indent=2,sort_keys=True)+\'\\n\').encode()\n with (ROOT/\'git-recovery-result02.json\').open(\'xb\') as f:f.write(raw);f.flush();os.fsync(f.fileno())\n print(raw.decode(),end=\'\')\nraise SystemExit(0 if record[\'passed\'] else 1)\n'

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

parser=argparse.ArgumentParser()
parser.add_argument('--recipe-sha256',required=True)
args=parser.parse_args()
require(hashlib.sha256(SELF.read_bytes()).hexdigest()==args.recipe_sha256,'host recipe differs')
require(os.geteuid()==1000 and ROOT.resolve(strict=True)==ROOT,'canonical host orchestration root required')
OUT.mkdir(mode=0o700)
start=time.monotonic();deadline=start+TOTAL_SECONDS
record={'schema':'tb371fc-control-recovery-host-v2','started_utc':now(),'recipe_sha256':args.recipe_sha256,
 'host_budget_seconds':TOTAL_SECONDS,'commands_retried':False,'commands':[],'complete':False,'passed':False,
 'previous_known_failed_attempt_preserved':True,'public_shallow_boundary_restored':False,
 'original_work_mount_changed':False,'original_container_restarted':False,'private_keys_read_or_copied':False,
 'build_media_or_guest_executed':False,'construction_qualification_claimed':False}
fmt='{"Id":{{json .Id}},"Name":{{json .Name}},"Running":{{json .State.Running}},"Pid":{{json .State.Pid}},"StartedAt":{{json .State.StartedAt}},"Image":{{json .Image}}}'
try:
 save()
 raw=run('fixed-instance-before',PREFIX+['docker','inspect','--format',fmt,FIXED_ID,FIXED_NAME],timeout=60)
 instances=[json.loads(line) for line in raw.decode().splitlines()]
 require(instances==[EXPECTED,EXPECTED],'same fixed container instance required')
 record['fixed_instance_before']=instances
 raw=run('recover-shallow-git',PREFIX+['docker','exec','-i','-w','/build-hwen-91bf/hwen-control-recovery-01',FIXED_ID,'python3','-B','-'],input_text=WORKER,timeout=350)
 recovered=json.loads(raw)
 require(recovered.get('complete') is True and recovered.get('passed') is True and recovered.get('observed_head')==HEAD and recovered.get('clean_worktree') is True and recovered.get('original_shallow_boundary_preserved') is True,'shallow Git recovery did not qualify')
 record['git_recovery']=recovered
 require(all(c.get('exit_code')==0 and c.get('child_reaped') is True and c.get('already_reaped_ECHILD') is True and not c.get('forced_cleanup') for c in record['commands']),'all actual orchestration clients must finish and reap')
 record.update(complete=True,passed=True,public_shallow_boundary_restored=True)
except BaseException:record['error']=traceback.format_exc()
finally:
 record['finished_utc']=now();record['elapsed_seconds']=time.monotonic()-start;save()
 raw=(OUT/'host-result.json').read_bytes()
 print(json.dumps({'path':str(OUT/'host-result.json'),'bytes':len(raw),'sha256':hashlib.sha256(raw).hexdigest(),'complete':record['complete'],'passed':record['passed'],'error':record.get('error')},sort_keys=True),flush=True)
raise SystemExit(0 if record['passed'] else 1)
