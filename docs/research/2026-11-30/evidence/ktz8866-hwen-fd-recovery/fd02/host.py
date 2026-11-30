from pathlib import Path
import argparse,datetime,hashlib,json,os,re,signal,subprocess,time,traceback
os.umask(0o077)
BASE=Path('/home/ezra/tmp/tb371fc-publish-91bf')
PREFIX=['sudo','-n','/usr/sbin/pct','exec','102','--']
FIXED_ID='c1b39497c162b3d43f2dad1f85ccc8627f88f91df7a4d76def482143178176d9'
FIXED_NAME='tb371fc-build-ssd-20261123'
EXPECTED={'Id':FIXED_ID,'Name':'/'+FIXED_NAME,'Running':True,'Pid':2043602,
 'StartedAt':'2026-11-25T18:00:08.385204118Z',
 'Image':'sha256:ec92d6b34c6a7e6372d87dc9ef2fd6e8ca8125353fe7d033c676f51cf923a13b'}
RESULT=BASE/'hwen-owned-tree-fd-selfcheck02-host-result.json'
CLAIM=BASE/'hwen-owned-tree-fd-selfcheck02-host-claim'
BUDGET=720
PAYLOAD='"""Admit recovered exact FD sources, run the unchanged v2 harness once, capture its small originals."""\nfrom pathlib import Path\nimport base64,contextlib,hashlib,io,json,os,re,runpy,stat,sys,traceback,zlib\nsys.dont_write_bytecode=True\nCONTROL=Path(\'/build-hwen-91bf/hwen-control-recovery-01\')\nCONTROL_IDENTITY={\'st_dev\': 113, \'st_ino\': 21981681, \'st_mode\': 16832, \'st_uid\': 0, \'st_gid\': 0}\nCONTROL_NAMESPACE_ORIGIN={\'receipt\': {\'bytes\': 1365, \'sha256\': \'2aeac59a11b244c5c93358d256bc4b37a78811ccc60ca736376f6f1cc3cf50da\'}, \'root_stat_at_creation\': {\'st_ctime_ns\': 1796051398623884410, \'st_dev\': 113, \'st_gid\': 0, \'st_ino\': 21981681, \'st_mode\': 16832, \'st_mtime_ns\': 1796051398623884410, \'st_nlink\': 2, \'st_size\': 3, \'st_uid\': 0}}\nROOT=CONTROL/\'hwen-owned-tree-fd-preparation01\'\nOUT=Path(\'/build-hwen-91bf/hwen-owned-tree-fd-selfcheck-02\')\nKEYS=(\'st_dev\',\'st_ino\',\'st_mode\',\'st_uid\',\'st_gid\',\'st_nlink\',\'st_size\',\'st_mtime_ns\',\'st_ctime_ns\')\nPINS={\'owned-tree-c704.txt\': (7258, \'6f1d56385f0022e77e40e4ec6568c4c94ed74b63567a10785888d08404c8ab9d\'), \'owned-tree.diff\': (12209, \'f8931d4d0b323e2ce9136c8c484ad7a4e1debb219115b753d2b4081e030fecd5\'), \'owned_tree.py\': (13904, \'5769e81824199956c3cda9d1f6be15a47e97191fabe124dbc648b5e1b378edd6\'), \'prepared-source01.json\': (1594, \'3fa471a5835d9d6a25dba8003e11a135720f1c9b2f8e8abf315e6e845e9c5593\'), \'prepared-tests01.json\': (5672, \'f891f59ebff8e9a39314d5877ca64fa7cd2022cea42d98ae5fa14f088b8ee0f6\'), \'run_tests.py\': (15651, \'0ae5a5edc57a63cfde3428404521f5cdf002068549ae3bfb0336be983b8f29bb\'), \'run_tests02.py\': (17344, \'d0c871a51994d1fba4307cd15efe0b1602a2b18b29dab3bd742233ea7cd5375c\'), \'test_owned_tree_fd.py\': (20986, \'fe63ea4606fa6647a1cef1c8d458542ff63bae3ff169553ffe81de3e58fdab9f\'), \'test_owned_tree_fd02.py\': (26505, \'bda301fb7f214781cb1b4f40a13496c53a9220ee3237ac4e2c38aed5be199015\')}\nPACKAGE_SHA=\'5135ec272c6a7413e8e56fee0b1082593f5312aba00729003866006f13b6b0d3\'\n\ndef require(ok,message):\n if not ok:raise ValueError(message)\ndef stamp(path):\n value=path.lstat();return {key:getattr(value,key) for key in KEYS}\ndef ordinary(path):\n before=stamp(path)\n require(path.resolve(strict=True)==path and stat.S_ISREG(before[\'st_mode\']) and before[\'st_nlink\']==1\n         and before[\'st_uid\']==before[\'st_gid\']==0,\'canonical root-owned single-link input required\')\n return before\ndef identity(path,wanted=None,limit=256*1024):\n before=ordinary(path)\n require(0<before[\'st_size\']<=limit,\'bounded public metadata/source required\')\n raw=path.read_bytes();after=stamp(path)\n require(before==after and len(raw)==before[\'st_size\'],\'input changed while reading\')\n result={\'path\':str(path),\'bytes\':len(raw),\'sha256\':hashlib.sha256(raw).hexdigest(),\'stat\':after}\n if wanted is not None:require((result[\'bytes\'],result[\'sha256\'])==wanted,\'frozen source changed: \'+path.name)\n return raw,result\nrequire(os.geteuid()==0 and ROOT.resolve(strict=True)==ROOT and CONTROL.resolve(strict=True)==CONTROL,\n        \'canonical recovered Linux control namespace required\')\ncontrol_before=stamp(CONTROL)\nrequire(all(control_before[key]==wanted for key,wanted in CONTROL_IDENTITY.items()),\'recovery control directory identity differs\')\nrequire(os.environ.get(\'PYTHONOPTIMIZE\')==\'0\' and sys.flags.optimize==0,\'explicit unoptimized harness required\')\nrequire(len(sys.argv)==2 and re.fullmatch(\'[0-9a-f]{64}\',sys.argv[1]) is not None,\n        \'explicit completed recovery receipt SHA required\')\nrecovery_sha=sys.argv[1]\nrecovery_raw,recovery_id=identity(ROOT/\'recovery-result.json\')\nrequire(recovery_id[\'sha256\']==recovery_sha,\'recovery receipt pin differs\')\nrecovery=json.loads(recovery_raw)\nrequire(recovery.get(\'schema\')==\'tb371fc-owned-tree-fd-recovery-v1\'\n        and recovery.get(\'complete\') is True and recovery.get(\'passed\') is True\n        and recovery.get(\'restored_source_count\')==9 and set(recovery[\'files\'])==set(PINS)\n        and recovery.get(\'destination\')==str(ROOT) and recovery[\'package\'][\'sha256\']==PACKAGE_SHA\n        and recovery.get(\'source_bytes_modified\') is False and recovery.get(\'tests_executed\') is False\n        and recovery.get(\'old_work_recreated\') is False and recovery.get(\'historical_stat_not_used_as_current_stat\') is True,\n        \'completed exact source recovery is required\')\nsource_before={name:identity(ROOT/name,wanted)[1] for name,wanted in PINS.items()}\nfor name,current in source_before.items():\n require(recovery[\'files\'][name][\'current_copy\']==current,\'current restored identity differs: \'+name)\n historical=recovery[\'files\'][name][\'historical_origin\']\n if historical is not None:\n  require(historical[\'path\']!=current[\'path\'],\'historical origin was relabeled as current copy\')\nrequire(not os.path.lexists(OUT),\'preserve any existing or partial FD02 test attempt\')\nharness_summary=io.StringIO();body_exit_code=None;body_error=None\nsaved_argv=sys.argv[:]\ntry:\n sys.argv=[str(ROOT/\'run_tests02.py\'),\'--work\',str(OUT)]\n with contextlib.redirect_stdout(harness_summary):\n  try:runpy.run_path(str(ROOT/\'run_tests02.py\'),run_name=\'__main__\');body_exit_code=0\n  except SystemExit as error:\n   body_exit_code=0 if error.code is None else error.code\n   require(type(body_exit_code) is int,\'harness noninteger SystemExit\')\nexcept BaseException:\n body_exit_code=1;body_error=traceback.format_exc()\nfinally:sys.argv=saved_argv\nraw_summary=harness_summary.getvalue()\nerrors=[]\ntry:\n summary=json.loads(raw_summary)\n require(type(summary) is dict,\'harness summary must be a single JSON object\')\nexcept BaseException as error:\n summary={\'passed\':False,\'complete\':False,\'case_count\':None,\'output\':None,\'bytes\':None,\'sha256\':None}\n errors.append(\'harness summary parse: \'+repr(error))\nsource_after={}\nfor name,wanted in PINS.items():\n try:source_after[name]=identity(ROOT/name,wanted)[1]\n except BaseException as error:source_after[name]={\'error\':repr(error)}\nsource_unchanged=source_after==source_before\nif not source_unchanged:errors.append(\'current recovered nine sources changed during test\')\ntry:require(identity(ROOT/\'recovery-result.json\')[1]==recovery_id,\'recovery receipt changed\')\nexcept BaseException as error:errors.append(repr(error))\ncases=(\'sequential_churn_rlimit64\',\'exit_is_not_reap_and_live_adoption\',\n       \'missing_handle_and_invalid_fd\',\'scan_error_signal_and_final_close\')\nfiles={};total=0\nfor name in (\'result.json\',\'execution-checkpoint.json\',*(case+\'/\'+leaf for case in cases for leaf in (\'result.json\',\'case.log\'))):\n path=OUT/name\n try:\n  before=ordinary(path)\n  require(before[\'st_size\']<=2*1024**2,\'small fixture file exceeds capture bound\')\n  with path.open(\'rb\') as stream:raw=stream.read(2*1024**2+1)\n  after=stamp(path)\n  require(before==after and len(raw)==before[\'st_size\'],\'fixture original changed during capture\')\n  total+=len(raw);require(total<=4*1024**2,\'inline fixture capture byte budget exceeded\')\n  files[name]={\'path\':str(path),\'exists\':True,\'bytes\':len(raw),\'sha256\':hashlib.sha256(raw).hexdigest(),\n               \'stat_before\':before,\'stat_after\':after,\'stat_stable\':True,\n               \'zlib_base64\':base64.b64encode(zlib.compress(raw,9)).decode()}\n except FileNotFoundError:\n  files[name]={\'path\':str(path),\'exists\':False}\n except BaseException as error:\n  files[name]={\'path\':str(path),\'error\':repr(error)};errors.append(name+\': \'+repr(error))\ntry:\n if body_exit_code==0:\n  require(summary.get(\'passed\') is True and summary.get(\'complete\') is True and summary.get(\'case_count\')==4,\n          \'successful body has no complete four-case summary\')\n  result=files[\'result.json\']\n  require(result.get(\'exists\') is True and summary.get(\'output\')==str(OUT/\'result.json\')\n          and (summary.get(\'bytes\'),summary.get(\'sha256\'))==(result[\'bytes\'],result[\'sha256\']),\n          \'harness summary differs from its actual result\')\n  require(all(files[case+\'/\'+leaf].get(\'exists\') is True for case in cases for leaf in (\'result.json\',\'case.log\')),\n          \'successful body omitted an actual case original\')\nexcept BaseException as error:errors.append(repr(error))\nsummary.update(body_exit_code=body_exit_code,harness_summary_raw=raw_summary,\n  body_error=body_error,recovery_receipt=recovery_id,control_parent_stat=control_before,current_source_before=source_before,\n  current_source_after=source_after,current_sources_unchanged=source_unchanged,\n  current_source_stat_fields=9,harness_source_stat_fields=6,\n  inline_capture={\'schema\':\'tb371fc-owned-tree-fd-inline-capture-v2\',\'files\':files,\n                  \'actual_uncompressed_bytes\':total,\'directory_enumeration\':False,\n                  \'no_test_reexecution\':True,\'raw_bytes_preserved\':True},transport_errors=errors,\n  kernel_media_or_export_executed=False)\npayload=(json.dumps(summary,sort_keys=True,separators=(\',\',\':\'))+\'\\n\').encode()\nrequire(len(payload)<=1536*1024,\'host single-JSON transport bound exceeded; remote originals retained\')\nsys.stdout.buffer.write(payload);sys.stdout.buffer.flush()\nraise SystemExit(0 if body_exit_code==0 and not body_error and not errors and source_unchanged else 1)\n'

def require(ok,message):
 if not ok:raise ValueError(message)
def now():return datetime.datetime.now(datetime.timezone.utc).isoformat()
def proc_identity(pid):
 raw=Path('/proc/%d/stat'%pid).read_text();fields=raw[raw.rindex(')')+2:].split()
 return {'pid':pid,'pgid':int(fields[2]),'sid':int(fields[3]),'starttime_ticks':int(fields[19])}
def run_client(argv,payload,row,limit):
 p=None;output=b'';error=b''
 row.update(argv=argv,child_started=False,child_reaped=False,forced_cleanup=False,started_utc=now())
 try:
  remaining=min(limit,deadline-time.monotonic()-4)
  require(remaining>0,'host deadline exhausted before Popen')
  row['actual_timeout_seconds']=remaining
  p=subprocess.Popen(argv,stdin=subprocess.PIPE if payload is not None else subprocess.DEVNULL,
                     stdout=subprocess.PIPE,stderr=subprocess.PIPE,start_new_session=True)
  # Every action after Popen belongs to this cleanup try, including identity capture.
  row.update(child_started=True,pid=p.pid)
  own=proc_identity(p.pid);row['owned_identity']=own
  require(own['pgid']==p.pid and own['sid']==p.pid,'owned host client session differs')
  output,error=p.communicate(payload.encode() if payload is not None else None,timeout=remaining)
  row.update(exit_code=p.returncode,child_reaped=True,wait_method='Popen.communicate')
  require(p.returncode==0,'single authorized client returned failure; no automatic retry')
  require(len(output)<=1536*1024 and len(error)<=65536,'bounded host result transport exceeded')
 except BaseException as failure:
  row['remote_state_requires_inspection']=True
  if isinstance(failure,subprocess.TimeoutExpired):output=failure.output or output;error=failure.stderr or error
  if p is not None:
   for number,seconds in ((signal.SIGTERM,2),(signal.SIGKILL,1)):
    if p.returncode is not None:break
    row['forced_cleanup']=True
    try:
     current=proc_identity(p.pid)
     if current==row.get('owned_identity'):os.killpg(p.pid,number)
     else:row.setdefault('cleanup_errors',[]).append('owned host client identity changed')
    except (ProcessLookupError,FileNotFoundError):pass
    except BaseException as cleanup_error:row.setdefault('cleanup_errors',[]).append(repr(cleanup_error))
    try:
     code=p.wait(timeout=seconds)
     row.setdefault('cleanup_waits',[]).append({'timeout_seconds':seconds,'exit_code':code})
    except subprocess.TimeoutExpired:continue
    except BaseException as cleanup_error:row.setdefault('cleanup_errors',[]).append(repr(cleanup_error))
  row['error']=traceback.format_exc();raise
 finally:
  if p is not None:
   row.update(exit_code=p.returncode,child_reaped=p.returncode is not None)
   if p.returncode is not None:
    try:os.waitpid(p.pid,os.WNOHANG);row['already_reaped_ECHILD']=False
    except ChildProcessError:row['already_reaped_ECHILD']=True
   else:row.setdefault('cleanup_errors',[]).append('host client remains unreaped after bounded cleanup')
   for stream in (p.stdin,p.stdout,p.stderr):
    if stream is not None:stream.close()
  row.update(stdout=output.decode(errors='replace'),stderr=error.decode(errors='replace'),
             stdout_bytes=len(output),stdout_sha256=hashlib.sha256(output).hexdigest(),
             stderr_bytes=len(error),stderr_sha256=hashlib.sha256(error).hexdigest(),finished_utc=now())
 return output
def inspect_fixed_instance():
 fmt='{"Id":{{json .Id}},"Name":{{json .Name}},"Running":{{json .State.Running}},"Pid":{{json .State.Pid}},"StartedAt":{{json .State.StartedAt}},"Image":{{json .Image}}}'
 proof={};record['inspection_child']=proof
 raw=run_client(PREFIX+['docker','inspect','--format',fmt,FIXED_ID,FIXED_NAME],None,proof,60)
 rows=[json.loads(line) for line in raw.decode().splitlines()]
 require(rows==[EXPECTED,EXPECTED],'fixed Linux ID/name, instance, or image changed')
 record['fixed_container_before']=rows

parser=argparse.ArgumentParser()
parser.add_argument('--recipe-sha256',required=True)
parser.add_argument('--recovery-sha256',required=True)
args=parser.parse_args()
self_path=Path(__file__).resolve();self_raw=self_path.read_bytes()
require(re.fullmatch('[0-9a-f]{64}',args.recipe_sha256) is not None
        and hashlib.sha256(self_raw).hexdigest()==args.recipe_sha256,'host source pin differs')
require(os.geteuid()==1000 and BASE.resolve(strict=True)==BASE and not BASE.is_symlink(),
        'existing canonical ezra host orchestration directory required')
require(not os.path.lexists(RESULT) and not os.path.lexists(CLAIM),'preserve prior or partial host attempt')
require(re.fullmatch('[0-9a-f]{64}',args.recovery_sha256) is not None,'exact reviewed recovery receipt SHA is mandatory')
CLAIM.mkdir(mode=0o700)
start=time.monotonic();deadline=start+BUDGET
record={'schema': 'tb371fc-owned-tree-fd-selfcheck-host-v2', 'client_budget_seconds': 720, 'automatic_retry_permitted': False, 'child_started': False, 'child_reaped': False, 'forced_cleanup': False}
record.update(host_started_utc=now(),source_payload_sha256=hashlib.sha256(PAYLOAD.encode()).hexdigest(),recipe={'path':str(self_path),'bytes':len(self_raw),'sha256':args.recipe_sha256})
record.update(test_body_budget_seconds=480,test_log_limit_bytes=65536,recovery_receipt_sha256=args.recovery_sha256,test_body_started=None)
argv=PREFIX+['docker','exec','-i','-e','PYTHONOPTIMIZE=0','-w','/build-hwen-91bf/hwen-control-recovery-01/hwen-owned-tree-fd-preparation01',FIXED_ID,'python3','-B','-',args.recovery_sha256]
try:
 inspect_fixed_instance()
 raw=run_client(argv,PAYLOAD,record,BUDGET)
 summary=json.loads(raw)
 record['test_body_started']=summary.get('body_exit_code') is not None
 record['actual_harness_summary_raw']=summary.get('harness_summary_raw')
 require(summary.get('passed') is True and summary.get('complete') is True
         and summary.get('case_count')==4 and summary.get('body_exit_code')==0
         and summary.get('current_sources_unchanged') is True and summary.get('transport_errors')==[],
         'FD02 actual four-case result or transport failed')
 require(summary.get('output')=='/build-hwen-91bf/hwen-owned-tree-fd-selfcheck-02/result.json',
         'unexpected actual FD result path')
 record['actual_test_summary']={key:summary.get(key) for key in ('passed','complete','case_count','output','bytes','sha256')}
except BaseException:record['error']=traceback.format_exc()
finally:
 record['host_finished_utc']=now();record['elapsed_seconds']=time.monotonic()-start
 if record['elapsed_seconds']>=BUDGET:record.setdefault('error','shared host budget exceeded')
 raw=(json.dumps(record,indent=2,sort_keys=True)+'\n').encode()
 require(len(raw)<=2*1024**2,'bounded host receipt required; original attempt not replayed')
 with RESULT.open('xb') as stream:stream.write(raw);stream.flush();os.fsync(stream.fileno())
 print(json.dumps({'host_result':str(RESULT),'bytes':len(raw),'sha256':hashlib.sha256(raw).hexdigest(),
                   'exit_code':record.get('exit_code'),'child_reaped':record['child_reaped'],
                   'error':record.get('error')},sort_keys=True),flush=True)
raise SystemExit(0 if record.get('exit_code')==0 and record['child_reaped']
                 and record.get('already_reaped_ECHILD') is True and not record['forced_cleanup']
                 and 'error' not in record else 1)
