#!/usr/bin/env python3
"""Read-only exact-reference history and log observation of the failed image04 attempt."""
from pathlib import Path
import argparse,hashlib,importlib.util,json,os,re,signal,stat,time,traceback
ROOT=Path('/home/ezra/tmp/tb371fc-publish-91bf')
OUT=ROOT/'hwen-ssd-tool-image-build04-observation04'
OLD=ROOT/'hwen-ssd-tool-image-build04/host-result.json'
RUNTIME=ROOT/'hwen-ssd-source-deployment-preparation02/host_runtime.py'
RUNTIME_SHA='1d6bd91b49f8cc3e0ff14104d468cf63e66328277aa28e37125f1ebeaeaf51a3'
PREFIX=['sudo','-n','/usr/sbin/pct','exec','102','--']
TAG='tb371fc-hwen-public-tools:91bf-01'
def require(ok,message):
 if not ok:raise ValueError(message)
def main():
 parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--recipe-sha256',required=True);args=parser.parse_args()
 require(re.fullmatch('[0-9a-f]{64}',args.recipe_sha256) and os.geteuid()==1000,'explicit reviewed host source required')
 raw=RUNTIME.read_bytes();require(len(raw)==6440 and hashlib.sha256(raw).hexdigest()==RUNTIME_SHA,'reviewed host runtime differs')
 spec=importlib.util.spec_from_file_location('image_observation_runtime',RUNTIME)
 rt=importlib.util.module_from_spec(spec);spec.loader.exec_module(rt)
 source=Path(__file__).resolve(strict=True);before=rt.stamp(source);raw=source.read_bytes()
 require(hashlib.sha256(raw).hexdigest()==args.recipe_sha256 and rt.stamp(source)==before,'observation source differs')
 old_before=rt.stamp(OLD);old_raw=OLD.read_bytes()
 require(len(old_raw)==65453 and hashlib.sha256(old_raw).hexdigest()=='4da989f494513a10a5db4b0c3c0f3f7fe5e7db5010d5b47eaf7cb4dbe034d686'
         and rt.stamp(OLD)==old_before,'original failed image04 receipt differs')
 os.umask(0o077);OUT.mkdir(mode=0o700)
 rt.OUT=OUT;rt.RESULT=OUT/'host-result.json';rt.started=time.monotonic();rt.deadline=rt.started+150
 record={'schema':'tb371fc-hwen-tool-image-readonly-observation-v1','complete':False,'passed':False,
  'started_utc':rt.now(),'commands':[],'host_budget_seconds':150,'per_client_seconds':45,
  'recipe':{'path':str(source),'bytes':len(raw),'sha256':args.recipe_sha256,'stat':before},
  'original_failed_receipt':{'path':str(OLD),'bytes':len(old_raw),'sha256':hashlib.sha256(old_raw).hexdigest(),'stat':old_before},
  'image_qualified':False,'remote_build_stopped_proven':False,'automatic_retry_permitted':False,
  'read_only':True,'build_prune_remove_kill_or_provision_called':False}
 pub=rt.Publication(record)
 for number in (signal.SIGINT,signal.SIGTERM,signal.SIGHUP):signal.signal(number,pub.latch)
 ref='3r3fzil49tmk685vh4fzxbrop'
 queries=[('exact-ref-history-inspect',['docker','buildx','history','inspect','--builder','default','--format','json',ref]),
          ('exact-ref-history-logs',['docker','buildx','history','logs','--builder','default','--progress','plain',ref])]
 record['exact_build_ref']=ref;record['observed_full_ref']='default/default/3r3fzil49tmk685vh4fzxbrop';record['raw_outputs']={}

 try:
  pub.checkpoint()
  for label,argv in queries:
   pub.check();row={'label':label};record['commands'].append(row);pub.checkpoint()
   try:rt.run_client(PREFIX+argv,None,row,45)
   except BaseException:
    # A normal nonzero query exit is evidence, never normalized to success.
    # Timeouts or failed ownership/cleanup end this one observation.
    if not (type(row.get('exit_code')) is int and row['exit_code']!=0 and row.get('child_reaped') is True
            and row.get('already_reaped_ECHILD') is True and row.get('forced_cleanup') is False
            and not row.get('cleanup_errors')):raise
   finally:pub.checkpoint()
   pub.check()
   output=row['stdout'].encode('utf-8')
   require(len(output)==row['stdout_bytes'] and hashlib.sha256(output).hexdigest()==row['stdout_sha256'],
           'raw stdout cannot be reproduced exactly')
   name='history-inspect.json' if label=='exact-ref-history-inspect' else 'history-logs.log'
   target=OUT/name;rt.write_new(target,output)
   record['raw_outputs'][name]={'path':str(target),'bytes':len(output),
                               'sha256':hashlib.sha256(output).hexdigest(),'stat':rt.stamp(target)}
  require(rt.stamp(source)==before and rt.stamp(OLD)==old_before,'observation source or original failure changed')
  record.update(complete=True,passed=True,original_failure_unchanged=True)
 except BaseException:record.update(complete=False,passed=False,error=traceback.format_exc())
 finally:published=pub.publish()
 print(json.dumps({'complete':record['complete'],'passed':record['passed'],'published':published,
  'output':str(rt.RESULT),'history_query_exit_code':record['commands'][0].get('exit_code') if record['commands'] else None,
  'image_qualified':False,'remote_build_stopped_proven':False,'error':record.get('error')},sort_keys=True),flush=True)
 return 0 if published and record['complete'] and record['passed'] else 1
if __name__=='__main__':raise SystemExit(main())
