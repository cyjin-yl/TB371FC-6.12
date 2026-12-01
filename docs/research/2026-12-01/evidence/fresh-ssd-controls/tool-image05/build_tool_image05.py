#!/usr/bin/env python3
"""Build one new public Debian tool image; no old layer or source copied."""
from pathlib import Path
import argparse,datetime,hashlib,json,os,re,shlex,signal,stat,subprocess,time,traceback
os.umask(0o077)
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

def stamp(path):
 return {key:getattr(path.lstat(),key) for key in STAT_KEYS}

def write_new(path,raw):
 fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
 with os.fdopen(fd,'wb') as stream:
  stream.write(raw);stream.flush();os.fsync(stream.fileno())

class Publication:
 def __init__(self,record):
  self.record=record;self.cancelled=None;self.sealed=False;self.stamp=None;self.sequence=0
 def latch(self,number,unused):
  if not self.sealed and self.cancelled is None:self.cancelled=number
 def check(self):
  require(self.cancelled is None,'provisioning cancelled')
  require(time.monotonic()<deadline,'provisioning host deadline expired')
 def checkpoint(self):
  require(not self.sealed and self.record['complete'] is False and self.record['passed'] is False,
          'only incomplete checkpoints may be published')
  if self.stamp is not None:require(stamp(RESULT)==self.stamp,'owned incomplete receipt changed')
  else:require(not os.path.lexists(RESULT),'preserve existing provisioning receipt')
  self.sequence+=1
  path=OUT/('checkpoint-%03d.json'%self.sequence)
  write_new(path,(json.dumps(self.record,sort_keys=True,indent=2)+'\n').encode())
  os.replace(path,RESULT);self.stamp=stamp(RESULT)
 def outcome(self):
  pending=set(signal.sigpending())&{signal.SIGINT,signal.SIGTERM,signal.SIGHUP}
  if self.cancelled is None and pending:self.cancelled=min(map(int,pending))
  self.record.update(ended_utc=now(),elapsed_seconds=time.monotonic()-started,cancelled_signal=self.cancelled)
  if self.cancelled is not None or time.monotonic()>=deadline:
   self.record.update(complete=False,passed=False)
   self.record.setdefault('error','cancelled or deadline expired before terminal publication')
 def publish(self):
  watched={signal.SIGINT,signal.SIGTERM,signal.SIGHUP}
  previous=signal.pthread_sigmask(signal.SIG_BLOCK,watched);published=False
  try:
   self.outcome()
   for number in range(1,4):
    state=(self.record['complete'],self.record['passed'],self.cancelled,self.record.get('error'))
    draft=OUT/('terminal-draft-%02d.json'%number)
    write_new(draft,(json.dumps(self.record,sort_keys=True,indent=2)+'\n').encode())
    require(self.stamp is not None and stamp(RESULT)==self.stamp,'owned incomplete receipt changed')
    self.outcome()
    if state!=(self.record['complete'],self.record['passed'],self.cancelled,self.record.get('error')):continue
    # The final decision plus this single replace is the completion boundary.
    self.sealed=True
    os.replace(draft,RESULT);published=True;break
   require(published,'terminal state failed to stabilize')
  except BaseException as error:
   self.record.update(complete=False,passed=False,receipt_write_error=repr(error));self.sealed=True
  finally:signal.pthread_sigmask(signal.SIG_SETMASK,previous)
  return published

BASE_IMAGE='sha256:ec92d6b34c6a7e6372d87dc9ef2fd6e8ca8125353fe7d033c676f51cf923a13b'
BASE_REPO='debian@sha256:a99cfc517144bc59b1978475ec53b46ecabec7e43635402ee5b77cc54cd1b20a'
TAG='tb371fc-hwen-public-tools:91bf-02'
PREFIX=['sudo','-n','/usr/sbin/pct','exec','102','--']
ROOT=Path('/home/ezra/tmp/tb371fc-publish-91bf')
OUT=ROOT/'hwen-ssd-tool-image-build05'
RESULT=OUT/'host-result.json'
DOCKERFILE=Path(__file__).parent/'Dockerfile'
OLD={
 'tb371fc-build-ssd-20261123':['c1b39497c162b3d43f2dad1f85ccc8627f88f91df7a4d76def482143178176d9',2043602,'2026-11-25T18:00:08.385204118Z',BASE_IMAGE],
 'tb371fc-build-20261123':['1b1381050decaa1cb54724e4cdd719b9bb5740898c374b5092b645c3e7b6c1a1',2053325,'2026-11-25T18:03:17.129124046Z',BASE_IMAGE],
 'tb371fc-recovery-ssd-20261130-91bf-01':['0b35623e1138a8a2f50cd3e26d652e0a93e9a5f22854167fc048c4f84bc2a6f0',1861213,'2026-11-30T19:23:50.164161393Z',BASE_IMAGE]}
STAT_KEYS=('st_dev','st_ino','st_mode','st_uid','st_gid','st_nlink','st_size','st_mtime_ns','st_ctime_ns')

TAG_PROBE='import json,os,signal,subprocess,time\nargv=["docker","image","inspect","--format","{{.Id}}","tb371fc-hwen-public-tools:91bf-02"]\nrecord={"schema":"tb371fc-exact-tool-image-tag-probe-v1","argv":argv,"child_started":False,\n        "child_reaped":False,"already_reaped_ECHILD":False,"forced_cleanup":False,"budget_seconds":30}\nstarted=time.monotonic();proc=None;out=b"";err=b""\ntry:\n    proc=subprocess.Popen(argv,stdout=subprocess.PIPE,stderr=subprocess.PIPE,start_new_session=True)\n    record.update(child_started=True,pid=proc.pid)\n    out,err=proc.communicate(timeout=30)\n    record.update(exit_code=proc.returncode,child_reaped=True)\n    if len(out)>65536 or len(err)>65536:raise ValueError("tag probe output bound")\nexcept BaseException as failure:\n    record["error"]=repr(failure)\n    if isinstance(failure,subprocess.TimeoutExpired):out=failure.output or out;err=failure.stderr or err\n    if proc is not None:\n        for number,seconds in ((signal.SIGTERM,2),(signal.SIGKILL,1)):\n            if proc.returncode is not None:break\n            record["forced_cleanup"]=True\n            try:os.killpg(proc.pid,number)\n            except ProcessLookupError:pass\n            try:proc.wait(timeout=seconds)\n            except subprocess.TimeoutExpired:continue\nfinally:\n    if proc is not None:\n        record.update(exit_code=proc.returncode,child_reaped=proc.returncode is not None)\n        if proc.returncode is not None:\n            try:os.waitpid(proc.pid,os.WNOHANG)\n            except ChildProcessError:record["already_reaped_ECHILD"]=True\n        proc.stdout.close();proc.stderr.close()\n    record.update(stdout=out.decode(errors="replace"),stderr=err.decode(errors="replace"),\n                  elapsed_seconds=time.monotonic()-started)\nprint(json.dumps(record,sort_keys=True))\nraise SystemExit(0 if "error" not in record and record["child_reaped"] and record["already_reaped_ECHILD"] else 1)\n'

def previous_attempt_evidence():
 specs={
  'image04':(ROOT/'hwen-ssd-tool-image-build04/host-result.json',65453,
             '4da989f494513a10a5db4b0c3c0f3f7fe5e7db5010d5b47eaf7cb4dbe034d686'),
  'observation04':(ROOT/'hwen-ssd-tool-image-build04-observation04/host-result.json',55798,
                  '671762bb29fd9dd126543be495ec88ec37f126e5d5042c992384be480b4d5de1')}
 values={};inputs={}
 for name,(path,size,wanted) in specs.items():
  before=stamp(path)
  require(path.resolve(strict=True)==path and stat.S_ISREG(before['st_mode'])
          and before['st_nlink']==1 and before['st_size']==size,
          'fixed previous-attempt evidence must be ordinary and bounded')
  raw=path.read_bytes()
  require(stamp(path)==before and len(raw)==size and hashlib.sha256(raw).hexdigest()==wanted,
          'fixed previous-attempt evidence changed')
  values[name]=json.loads(raw)
  inputs[name]={'path':str(path),'bytes':size,'sha256':wanted,'stat':before}
 previous=values['image04'];observation=values['observation04']
 require(previous.get('schema')=='tb371fc-hwen-public-tool-image-build-v1'
         and previous.get('complete') is False and previous.get('passed') is False
         and previous.get('image_build_timeout_seconds')==1800
         and len(previous.get('commands',[]))==4,'preserve the actual failed image04 attempt')
 build=previous['commands'][-1]
 require(build.get('label')=='public-debian-tool-image-build' and build.get('exit_code')==-15
         and build.get('child_reaped') is True and build.get('already_reaped_ECHILD') is True,
         'image04 host build client was not actually recovered')
 require(observation.get('schema')=='tb371fc-hwen-tool-image-readonly-observation-v1'
         and observation.get('complete') is True and observation.get('passed') is True
         and observation.get('cancelled_signal') is None and not observation.get('error'),
         'completed exact-record observation required')
 rows=observation.get('commands',[])
 require([row.get('label') for row in rows]==['exact-ref-history-inspect','exact-ref-history-logs']
         and all(type(row.get('exit_code')) is int and row['exit_code']==0
                 and row.get('child_reaped') is True and row.get('already_reaped_ECHILD') is True
                 and row.get('forced_cleanup') is False and not row.get('error') for row in rows),
         'exact-record observation clients did not finish cleanly')
 raw=rows[0]['stdout'].encode()
 require(len(raw)==2134 and hashlib.sha256(raw).hexdigest()==
         '46416e45c051eaf50aa64ffb597572b35ee6280671f239a23b398d2f824e7eba',
         'original BuildKit record output differs')
 info=json.loads(raw)
 require(info.get('Ref')=='3r3fzil49tmk685vh4fzxbrop' and info.get('Status')=='canceled'
         and info.get('Error',{}).get('Code')==1 and info['Error'].get('Message')=='context canceled'
         and info.get('CompletedAt')=='2026-12-01T04:46:22.85844424Z',
         'image04 BuildKit record must be terminal canceled')
 return {'inputs':inputs,'buildkit_ref':info['Ref'],'status':info['Status'],
         'completed_at':info['CompletedAt'],'all_os_descendants_reaped_claimed':False}

def main():
 global started,deadline
 parser=argparse.ArgumentParser(description=__doc__)
 parser.add_argument('--recipe-sha256',required=True)
 parser.add_argument('--dockerfile-sha256',required=True)
 args=parser.parse_args()
 require(all(re.fullmatch('[0-9a-f]{64}',x) for x in (args.recipe_sha256,args.dockerfile_sha256)),
         'exact reviewed source hashes required')
 recipe=Path(__file__).resolve(strict=True);recipe_before=stamp(recipe);recipe_raw=recipe.read_bytes()
 source_before=stamp(DOCKERFILE);source_raw=DOCKERFILE.read_bytes()
 require(hashlib.sha256(recipe_raw).hexdigest()==args.recipe_sha256 and stamp(recipe)==recipe_before,
         'reviewed image runner differs')
 require(hashlib.sha256(source_raw).hexdigest()==args.dockerfile_sha256 and stamp(DOCKERFILE)==source_before
         and source_raw.decode().splitlines()[0]=='FROM '+BASE_REPO,'reviewed exact public Dockerfile differs')
 require(os.geteuid()==1000 and ROOT.resolve(strict=True)==ROOT,'fixed host operator/root required')
 previous=previous_attempt_evidence()
 OUT.mkdir(mode=0o700);started=time.monotonic();deadline=started+7500
 record={'schema':'tb371fc-hwen-public-tool-image-build-v1','complete':False,'passed':False,
  'started_utc':now(),'commands':[],'host_budget_seconds':7500,'image_build_timeout_seconds':7200,
  'automatic_retry_permitted':False,'old_container_layers_copied':False,'docker_commit_used':False,
  'source_or_output_or_key_copied':False,'kernel_or_source_build_executed':False,
  'base_config_image':BASE_IMAGE,'base_repository_digest':BASE_REPO,'new_image_tag':TAG,
  'recipe':{'path':str(recipe),'bytes':len(recipe_raw),'sha256':args.recipe_sha256,'stat':recipe_before},
  'dockerfile':{'path':str(DOCKERFILE),'bytes':len(source_raw),'sha256':args.dockerfile_sha256,'stat':source_before},
  'installed_package_versions_file':'/usr/share/tb371fc-toolchain-package-versions.txt',
  'runtime_tool_qualification_pending':True,'previous_attempt_evidence':previous}
 publication=Publication(record)
 for sig in (signal.SIGINT,signal.SIGTERM,signal.SIGHUP):signal.signal(sig,publication.latch)
 def call(label,argv,payload=None,limit=45):
  publication.check();row={'label':label};record['commands'].append(row);publication.checkpoint()
  try:
   raw=run_client(argv,payload,row,limit);publication.check();return raw
  finally:publication.checkpoint()
 def inspect_old(label):
  fmt='{"Id":{{json .Id}},"Name":{{json .Name}},"Pid":{{json .State.Pid}},"Running":{{json .State.Running}},"StartedAt":{{json .State.StartedAt}},"Image":{{json .Image}},"Mounts":{{json .Mounts}}}'
  raw=call(label,PREFIX+['docker','inspect','--format',fmt,*OLD])
  rows={r['Name'].lstrip('/'):r for r in map(json.loads,raw.decode().splitlines())}
  require(set(rows)==set(OLD),'exact preserved three instances required')
  for name,want in OLD.items():
   r=rows[name];require(r['Running'] is True and [r[k] for k in ('Id','Pid','StartedAt','Image')]==want,
                        'preserved instance identity changed: '+name)
  return rows
 try:
  publication.checkpoint()
  record['preserved_before']=inspect_old('preserved-instances-before')
  fmt='{"Id":{{json .Id}},"RepoDigests":{{json .RepoDigests}},"Os":{{json .Os}},"Architecture":{{json .Architecture}}}'
  base=json.loads(call('base-image-admission',PREFIX+['docker','image','inspect','--format',fmt,BASE_IMAGE]))
  require(base['Id']==BASE_IMAGE and BASE_REPO in base['RepoDigests']
          and base['Os']=='linux' and base['Architecture']=='amd64','exact public base image differs')
  record['base_image_actual']=base
  raw=call('new-image-tag-absence',PREFIX+['python3','-B','-'],TAG_PROBE,limit=90)
  tag=json.loads(raw);record['exact_tag_probe']=tag
  require(tag.get('schema')=='tb371fc-exact-tool-image-tag-probe-v1'
          and tag.get('argv')==['docker','image','inspect','--format','{{.Id}}',TAG]
          and tag.get('child_started') is True and tag.get('child_reaped') is True
          and tag.get('already_reaped_ECHILD') is True and tag.get('forced_cleanup') is False
          and 'error' not in tag and type(tag.get('exit_code')) is int
          and tag['exit_code']==1 and tag.get('stdout') in ('','\n')
          and tag.get('stderr','').strip() in ('Error response from daemon: No such image: '+TAG,
                                              'Error: No such image: '+TAG),
          'exact tag must be demonstrably absent; all other outcomes fail closed')
  argv=['docker','build','--pull=false','--network=default','--progress=plain','--tag',TAG,'-']
  record['build_argv']=argv
  # Docker accepts the sole Dockerfile on stdin as an empty build context.
  # No host directory, old container layer, source/output tree or key is sent.
  call('public-debian-tool-image-build',PREFIX+['/bin/sh','-c','exec '+shlex.join(argv)+' 2>&1'],
       source_raw.decode(),limit=7200)
  new=json.loads(call('new-image-identity',PREFIX+['docker','image','inspect','--format',fmt,TAG]))
  require(re.fullmatch('sha256:[0-9a-f]{64}',new['Id']) and new['Id']!=BASE_IMAGE
          and new['Os']=='linux' and new['Architecture']=='amd64','new immutable tool image required')
  record['new_image']=new
  record['preserved_after']=inspect_old('preserved-instances-after')
  require(record['preserved_before']==record['preserved_after'],'preserved instance metadata changed')
  require(stamp(recipe)==recipe_before and stamp(DOCKERFILE)==source_before,'reviewed image sources changed')
  require(all(stamp(Path(row['path']))==row['stat'] for row in previous['inputs'].values()),
          'previous-attempt evidence changed during this attempt')
  record.update(complete=True,passed=True,source_identities_unchanged=True,
                preserved_instances_unchanged=True)
 except BaseException:record.update(complete=False,passed=False,error=traceback.format_exc())
 finally:published=publication.publish()
 print(json.dumps({'schema':record['schema'],'complete':record['complete'],'passed':record['passed'],
  'published':published,'new_image':record.get('new_image'),'result':str(RESULT),
  'error':record.get('error'),'receipt_write_error':record.get('receipt_write_error')},sort_keys=True),flush=True)
 return 0 if published and record['complete'] and record['passed'] else 1

if __name__=='__main__':raise SystemExit(main())
