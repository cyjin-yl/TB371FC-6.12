#!/usr/bin/env python3
from pathlib import Path
import datetime,hashlib,json,os,signal,stat,subprocess,time,traceback
root=Path('/tank/hot/tb371fc-build-20261123/continue-91bf-linux/hwen-export-transport-02')
run=Path('/tank/docker/doescontainer/docker/volumes/qemu-tb371fc-build/_data/continue-91bf/hwen-export-transport-02/ct-run01')
script=root/'transport_fixture.py'
production=Path('/tank/hot/tb371fc-build-20261123/continue-91bf-linux/ktz-sync-repo/scripts/research/system-kernel/research7-rpmh-clock/export_native_hwen_media.py')
pins={str(script):'7b36790e6a36626458244703dda26024279b5607e0d3a5bccaddbb01119b5548',str(production):'2acb93a7bcfadbf65378528323d54ff88ba3773e0f2dd0f9f73a984ac7fdfa29'}
def stamp(p):
 s=p.lstat()
 return {k:getattr(s,k) for k in ('st_dev','st_ino','st_mode','st_uid','st_gid','st_nlink','st_size','st_mtime_ns','st_ctime_ns')}
def identity(p):
 raw=p.read_bytes()
 return {'bytes':len(raw),'sha256':hashlib.sha256(raw).hexdigest(),'stat':stamp(p)}
def need(ok,message):
 if not ok:raise RuntimeError(message)
def new_json(p,value):
 with p.open('x') as f:json.dump(value,f,sort_keys=True,indent=2);f.write('\n');f.flush();os.fsync(f.fileno())
record={'schema':'tb371fc-hwen-transport-outer-wrapper-v1','complete':False,'passed':False,'child_started':False,'child_reaped':False,'exit_code':None,'forced_kill':False,'actual_transport_fixture':True,'actual_media_export':False,'started_at_utc':datetime.datetime.now(datetime.timezone.utc).isoformat()}
command=['python3','-B','-O',str(script),'--execute-fixture','--harness-sha256',pins[str(script)]]
record['command']=command
process=None;started=time.monotonic()
try:
 need(root.resolve(strict=True)==root,'wrapper root aliases')
 for p in (root/'wrapper-result.json',root/'wrapper-launch.json',root/'fixture.log',run.parent):
  need(not os.path.lexists(p),'prior attempt exists: '+str(p))
 before={str(p):identity(p) for p in (script,production)}
 for name,row in before.items():
  need(row['sha256']==pins[name] and stat.S_ISREG(row['stat']['st_mode']) and row['stat']['st_nlink']==1,'source pin or ordinary file differs')
 record['before']=before
 new_json(root/'wrapper-launch.json',record)
 with (root/'fixture.log').open('xb') as log:
  process=subprocess.Popen(command,stdout=log,stderr=subprocess.STDOUT,start_new_session=True)
  record.update(pid=process.pid,child_started=True)
  try:
   record['exit_code']=process.wait(timeout=300)
  except subprocess.TimeoutExpired:
   record['timeout']=True
   os.killpg(process.pid,signal.SIGTERM)
   try:record['exit_code']=process.wait(timeout=45)
   except subprocess.TimeoutExpired:
    record['forced_kill']=True;os.killpg(process.pid,signal.SIGKILL);record['exit_code']=process.wait()
  record['child_reaped']=True
  try:os.waitpid(process.pid,os.WNOHANG)
  except ChildProcessError:record['already_reaped_ECHILD']=True
  else:record['already_reaped_ECHILD']=False
 after={str(p):identity(p) for p in (script,production)}
 record['after']=after
 record['source_before_after_equal']=after==before
 result=run/'result.json'
 if result.exists():
  record['fixture_result_identity']=identity(result)
  result_record=json.loads(result.read_bytes())
  record['fixture_complete']=result_record.get('complete')
  record['fixture_passed']=result_record.get('passed')
  record['fixture_error']=result_record.get('error')
 need(record['exit_code']==0 and record.get('already_reaped_ECHILD') is True and not record['forced_kill'] and not record.get('timeout'),'fixture child exit/lifecycle failed')
 need(record['source_before_after_equal'] and record.get('fixture_complete') is True and record.get('fixture_passed') is True,'fixture did not qualify')
 record.update(complete=True,passed=True)
except BaseException as e:
 record['error']=repr(e)
 traceback.print_exc()
 if process is not None and process.poll() is None:
  record['cleanup_after_exception']=True
  try:os.killpg(process.pid,signal.SIGTERM)
  except ProcessLookupError:pass
  try:record['exit_code']=process.wait(timeout=45)
  except subprocess.TimeoutExpired:
   record['forced_kill']=True;os.killpg(process.pid,signal.SIGKILL);record['exit_code']=process.wait()
  record['child_reaped']=True
finally:
 record['elapsed_seconds']=time.monotonic()-started
 record['ended_at_utc']=datetime.datetime.now(datetime.timezone.utc).isoformat()
 if 'after' not in record:
  try:record['after']={str(p):identity(p) for p in (script,production)}
  except BaseException as e:record['after_error']=repr(e)
 record['source_before_after_equal']=record.get('before')==record.get('after') if 'before' in record and 'after' in record else False
 log=root/'fixture.log'
 if log.exists():record['log_identity']=identity(log)
 new_json(root/'wrapper-result.json',record)
 print(json.dumps({'complete':record['complete'],'passed':record['passed'],'exit_code':record['exit_code'],'child_reaped':record['child_reaped'],'error':record.get('error'),'result':str(root/'wrapper-result.json')}),flush=True)
raise SystemExit(0 if record['passed'] else 1)
