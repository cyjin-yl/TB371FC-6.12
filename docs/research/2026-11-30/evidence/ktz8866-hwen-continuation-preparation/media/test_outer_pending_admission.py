#!/usr/bin/env python3
"""Reject the real in-progress continuation before any media child or output."""
from pathlib import Path
import hashlib,importlib.util,json,os,stat,sys,time
from types import SimpleNamespace
from unittest import mock
sys.dont_write_bytecode=True
os.umask(0o077)
PREP=Path('/work/continue-91bf-linux/hwen-continuation-media-preparation01')
ROOT=Path('/build-hwen-91bf/hwen-continuation-media-admission-selfcheck-01')
WRAPPER=PREP/'run_media.py'
WRAPPER_SHA='63bde2a6a308fead4749faee9a7ff55a93e9ebb31cc7dea9e277a6566de90c3d'
MEDIA=PREP/'build_native_display_hwen_continuation_media.py'
MEDIA_SHA='1fa12bd965446c71de7a94537f2a682f5e2b0fd36dd6dd7a8c1b90ac1941582d'
PLAN=PREP/'plan.json'
PLAN_SHA='008aab73ab8657cb2a3c75826d72ad5f9d22da30f6b3eb20ad972313acf0a196'
BUILD=Path('/build-hwen-91bf/r7-rpmh-clock-display-hwen-continuation-91bf-01/build-result.json')
BUILD_OUTER=Path('/build-hwen-91bf/hwen-continuation01-wrapper-result.json')
def require(ok,msg):
 if not ok:raise RuntimeError(msg)
def identity(path):
 raw=path.read_bytes()
 return {'bytes':len(raw),'sha256':hashlib.sha256(raw).hexdigest()}
def metadata(path):
 s=path.lstat()
 return {k:getattr(s,k) for k in ('st_dev','st_ino','st_mode','st_uid','st_gid','st_nlink','st_size','st_mtime_ns','st_ctime_ns')}
for p,sha in [(WRAPPER,WRAPPER_SHA),(MEDIA,MEDIA_SHA),(PLAN,PLAN_SHA)]:
 require(identity(p)['sha256']==sha,'reviewed source changed')
require(not os.path.lexists(ROOT),'exclusive actual-admission fixture required')
ROOT.mkdir(mode=0o700)
before={str(p):{'identity':identity(p),'stat':metadata(p)} for p in [WRAPPER,MEDIA,PLAN,Path(__file__)]}
record={'schema':'tb371fc-continuation-media-actual-pending-admission-test-v1','passed':False,
        'full_media_construction_executed':False,'candidate_modified':False,'synthetic_candidate_used':False,
        'source_before':before}
started=time.monotonic()
try:
 build_raw=BUILD.read_bytes();outer_raw=BUILD_OUTER.read_bytes()
 build=json.loads(build_raw);outer=json.loads(outer_raw)
 require(build.get('complete') is False and build.get('passed') is False
         and build.get('schema')=='tb371fc-rpmh-hwen-continuation-v1',
         'this check requires an actual currently incomplete continuation')
 require(outer.get('complete') is False and outer.get('passed') is False,'actual bounded outer already terminal')
 for name,data in [('observed-build-checkpoint.json',build_raw),('observed-outer-checkpoint.json',outer_raw)]:
  with (ROOT/name).open('xb') as f:f.write(data)
 record['observed_build']={'path':str(BUILD),'bytes':len(build_raw),'sha256':hashlib.sha256(build_raw).hexdigest(),
                           'complete':False,'passed':False,'phases':[r['name'] for r in build['commands']]}
 record['observed_outer']={'path':str(BUILD_OUTER),'bytes':len(outer_raw),'sha256':hashlib.sha256(outer_raw).hexdigest(),
                           'complete':False,'passed':False}
 spec=importlib.util.spec_from_file_location('actual_pending_media_outer',WRAPPER)
 m=importlib.util.module_from_spec(spec);sys.modules[spec.name]=m;spec.loader.exec_module(m)
 destinations=[m.MEDIA_WORK,m.LOG,m.RESULT,m.CLAIM]
 record['media_outputs_absent_before']={str(p):not os.path.lexists(p) for p in destinations}
 require(all(record['media_outputs_absent_before'].values()),'media destination already present')
 args=SimpleNamespace(build_result_sha256=record['observed_build']['sha256'],
                      continuation_outer_sha256=record['observed_outer']['sha256'],wrapper_sha256=WRAPPER_SHA)
 runner=m.Launch(args)
 error=None
 with mock.patch.object(m.subprocess,'Popen',side_effect=AssertionError('no child may start in admission')) as spy:
  try:runner.preflight()
  except BaseException as caught:error=repr(caught)
  calls=spy.call_count
 require(calls==0,'admission spawned a child')
 require(error is not None and 'terminal completed continuation required; checkpoints are not admissible' in error,
         'did not reach the intended real incomplete-receipt rejection: '+str(error))
 record.update(popen_calls_in_admission=calls,actual_guard_error=error,
               real_pending_receipt_rejected_before_child=True)
 record['media_outputs_absent_after']={str(p):not os.path.lexists(p) for p in destinations}
 require(record['media_outputs_absent_after']==record['media_outputs_absent_before'],'media output was created')
 record['passed']=True
except BaseException as error:
 record['error']=repr(error)
finally:
 record['source_after']={str(p):{'identity':identity(p),'stat':metadata(p)} for p in [WRAPPER,MEDIA,PLAN,Path(__file__)]}
 record['source_before_after_equal']=record['source_before']==record['source_after']
 if not record['source_before_after_equal']:record.update(passed=False,error='admission sources changed')
 record['elapsed_seconds']=time.monotonic()-started
 raw=(json.dumps(record,sort_keys=True,indent=2)+'\n').encode()
 with (ROOT/'result.json').open('xb') as f:f.write(raw);f.flush();os.fsync(f.fileno())
 print(json.dumps({'passed':record['passed'],'error':record.get('error'),'actual_guard_error':record.get('actual_guard_error'),
                   'popen_calls_in_admission':record.get('popen_calls_in_admission'),
                   'source_before_after_equal':record['source_before_after_equal'],
                   'result_bytes':len(raw),'result_sha256':hashlib.sha256(raw).hexdigest()},sort_keys=True))
raise SystemExit(0 if record['passed'] else 1)
