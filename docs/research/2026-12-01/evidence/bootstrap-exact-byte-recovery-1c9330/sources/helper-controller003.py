#!/usr/bin/env python3
"""CT102 orchestration only: exact isolated helper, attached and bounded.
Build code runs only inside the helper. Never deletes or restarts a container.
"""
import datetime,hashlib,json,os,pathlib,re,select,signal,stat,subprocess,time
ROOT=pathlib.Path('/tank/hot/tb371fc-ct102-ssd-20261130-91bf/qemu-mrt-20261201-1c9330/bootstrap-recovery-20261201-001')
OUT=ROOT/'helper-controller003';OUT.mkdir(mode=0o700)
DOCKER=['/usr/bin/docker','--host','unix:///var/run/docker.sock']
CREATE=json.loads("[\"/usr/bin/docker\",\"--host\",\"unix:///var/run/docker.sock\",\"create\",\"--name\",\"tb371fc-bootstrap-recovery-1c9330-20261201-003\",\"--pull\",\"never\",\"--network\",\"none\",\"--read-only\",\"--cpus\",\"1\",\"--memory\",\"2g\",\"--memory-swap\",\"2g\",\"--pids-limit\",\"64\",\"--cap-drop\",\"ALL\",\"--cap-add\",\"SYS_CHROOT\",\"--security-opt\",\"no-new-privileges:true\",\"--restart\",\"no\",\"--stop-timeout\",\"10\",\"--mount\",\"type=bind,src=/tank/docker/doescontainer/docker/overlay2/af1e8d1b0b43bd828ff8759c878c17f267180be32717537b0249777b15c15390/diff,dst=/inputs/layer0,readonly\",\"--mount\",\"type=bind,src=/tank/docker/doescontainer/docker/overlay2/af1e8d1b0b43bd828ff8759c878c17f267180be32717537b0249777b15c15390-init/diff,dst=/inputs/layer1,readonly\",\"--mount\",\"type=bind,src=/tank/docker/doescontainer/docker/overlay2/b21a03a05d277675de1538095de253b18e6bee7f0d9a14f2270179c7b4b24587/diff,dst=/inputs/layer2,readonly\",\"--mount\",\"type=bind,src=/tank/hot/tb371fc-ct102-ssd-20261130-91bf/qemu-mrt-20261201-1c9330/bootstrap-recovery-20261201-001,dst=/work\",\"--user\",\"0:0\",\"--label\",\"tb371fc.owner=qemu_gpu\",\"--label\",\"tb371fc.scope=bootstrap-recovery-1c9330-20261201-003\",\"--entrypoint\",\"/usr/bin/python3.13\",\"sha256:1634de814c5ab5dbcc333384cec85c94632bcf17878f77a45cdfb427a7dfaf20\",\"-I\",\"-B\",\"/work/copy-build002.py\"]")
C1=json.loads("{\"Id\":\"c1b39497c162b3d43f2dad1f85ccc8627f88f91df7a4d76def482143178176d9\",\"Image\":\"sha256:ec92d6b34c6a7e6372d87dc9ef2fd6e8ca8125353fe7d033c676f51cf923a13b\",\"State\":{\"Status\":\"exited\",\"Running\":false,\"Paused\":false,\"Restarting\":false,\"OOMKilled\":false,\"Dead\":false,\"Pid\":0,\"ExitCode\":255,\"Error\":\"\",\"StartedAt\":\"2026-11-25T18:00:08.385204118Z\",\"FinishedAt\":\"2026-12-01T09:45:00.732356511Z\"},\"GraphDriver\":{\"Data\":{\"ID\":\"c1b39497c162b3d43f2dad1f85ccc8627f88f91df7a4d76def482143178176d9\",\"LowerDir\":\"/tank/docker/doescontainer/docker/overlay2/af1e8d1b0b43bd828ff8759c878c17f267180be32717537b0249777b15c15390-init/diff:/tank/docker/doescontainer/docker/overlay2/b21a03a05d277675de1538095de253b18e6bee7f0d9a14f2270179c7b4b24587/diff\",\"MergedDir\":\"/tank/docker/doescontainer/docker/overlay2/af1e8d1b0b43bd828ff8759c878c17f267180be32717537b0249777b15c15390/merged\",\"UpperDir\":\"/tank/docker/doescontainer/docker/overlay2/af1e8d1b0b43bd828ff8759c878c17f267180be32717537b0249777b15c15390/diff\",\"WorkDir\":\"/tank/docker/doescontainer/docker/overlay2/af1e8d1b0b43bd828ff8759c878c17f267180be32717537b0249777b15c15390/work\"},\"Name\":\"overlay2\"},\"Name\":\"/tb371fc-build-ssd-20261123\"}")
NAME='tb371fc-bootstrap-recovery-1c9330-20261201-003'
DRIVER_SHA='146b33043ae3c222828c266dd257320369f842ea259c664e4d595e4cb6e4ef32'
IMAGE='sha256:1634de814c5ab5dbcc333384cec85c94632bcf17878f77a45cdfb427a7dfaf20'
result={'schema':'tb371fc-bootstrap-helper-controller-v1','started_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'completed':False,'final_recovery_accepted':False,'original_parent_receipt_recovered':False,'kernel_qualification_inherited':False,'create_argv':CREATE,'commands':[]}
helper_id=None
def digest(path):
 before=path.stat();h=hashlib.sha256()
 assert stat.S_ISREG(before.st_mode) and not path.is_symlink()
 with path.open('rb') as f:
  for block in iter(lambda:f.read(1024*1024),b''):h.update(block)
 after=path.stat()
 assert (before.st_dev,before.st_ino,before.st_size,before.st_mtime_ns,before.st_ctime_ns)==(after.st_dev,after.st_ino,after.st_size,after.st_mtime_ns,after.st_ctime_ns)
 return {'bytes':after.st_size,'sha256':h.hexdigest()}
def run(label,args,timeout=30,accepted=(0,)):
 row={'label':label,'argv':args,'timeout_seconds':timeout,'forced_signals':[]}
 result['commands'].append(row);p=None;pidfd=None;failure=None
 def group():
  try:os.killpg(p.pid,0);return True
  except ProcessLookupError:return False
 try:
  with (OUT/(label+'.stdout')).open('xb') as stdout,(OUT/(label+'.stderr')).open('xb') as stderr:
   p=subprocess.Popen(args,stdin=subprocess.DEVNULL,stdout=stdout,stderr=stderr,
      start_new_session=True,env={'PATH':'/usr/sbin:/usr/bin:/sbin:/bin','LC_ALL':'C'})
   row['pid']=p.pid;pidfd=os.pidfd_open(p.pid)
   p.wait(timeout=timeout)
 except BaseException as error:
  failure=error;row['error']={'type':type(error).__name__,'message':str(error)}
 finally:
  if p is not None:
   try:
    for sig in (signal.SIGTERM,signal.SIGKILL):
     if not group():break
     try:os.killpg(p.pid,sig);row['forced_signals'].append(sig.name)
     except ProcessLookupError:pass
     try:p.wait(timeout=5)
     except subprocess.TimeoutExpired:pass
     if p.poll() is not None and not group():break
    if p.poll() is None:p.wait(timeout=5)
    row['exit_code']=p.poll();row['reaped']=p.poll() is not None
    row['pidfd_exited']=pidfd is not None and bool(select.select([pidfd],[],[],0)[0])
    try:os.waitpid(p.pid,os.WNOHANG);row['waitpid_echild']=False
    except ChildProcessError:row['waitpid_echild']=True
    row['process_group_empty']=not group()
   except BaseException as error:row['cleanup_error']={'type':type(error).__name__,'message':str(error)}
  if pidfd is not None:os.close(pidfd)
  for stream in ('stdout','stderr'):
   path=OUT/(label+'.'+stream)
   if path.is_file():row[stream]=digest(path)
 if failure is not None:raise failure
 assert row.get('exit_code') in accepted and row.get('reaped') and row.get('pidfd_exited') and row.get('waitpid_echild') and row.get('process_group_empty') and not row['forced_signals'] and 'cleanup_error' not in row,label
 raw=(OUT/(label+'.stdout')).read_bytes();assert len(raw)<=1024*1024
 return raw.decode()
SOURCE_FORMAT='{"Id":{{json .Id}},"Image":{{json .Image}},"Name":{{json .Name}},"State":{{json .State}},"GraphDriver":{{json .GraphDriver}}}'
HELPER_FORMAT='{"Id":{{json .Id}},"Image":{{json .Image}},"Name":{{json .Name}},"State":{{json .State}},"Mounts":{{json .Mounts}},"HostConfig":{{json .HostConfig}},"Path":{{json .Path}},"Args":{{json .Args}},"User":{{json .Config.User}},"Labels":{{json .Config.Labels}}}'
def inspect(label,identity,template):return json.loads(run(label,DOCKER+['inspect','--format',template,identity]))
def source_check(label):
 observed=inspect(label,C1['Id'],SOURCE_FORMAT)
 assert observed==C1
 assert not observed['State']['Running'] and observed['State']['Pid']==0
 return observed
def helper_check(data):
 assert data['Id']==helper_id and data['Image']==IMAGE and data['Name']=='/'+NAME
 assert data['Path']=='/usr/bin/python3.13' and data['Args']==['-I','-B','/work/copy-build002.py'] and data['User']=='0:0'
 assert data['Labels']['tb371fc.owner']=='qemu_gpu' and data['Labels']['tb371fc.scope']=='bootstrap-recovery-1c9330-20261201-003'
 h=data['HostConfig']
 assert h['NetworkMode']=='none' and h['ReadonlyRootfs'] and h['NanoCpus']==1000000000 and h['Memory']==2*1024**3 and h['MemorySwap']==2*1024**3 and h['PidsLimit']==64
 assert h['CapAdd']==['CAP_SYS_CHROOT'] and h['CapDrop']==['ALL'] and h['SecurityOpt']==['no-new-privileges:true']
 assert not h['Privileged'] and not h['AutoRemove'] and h['RestartPolicy']['Name']=='no' and h['PidMode']=='' and not h.get('Devices') and not h.get('DeviceRequests')
 expected={}
 for spec in [CREATE[i+1] for i,value in enumerate(CREATE) if value=='--mount']:
  fields={p.split('=',1)[0]:p.split('=',1)[1] for p in spec.split(',') if '=' in p}
  expected[fields['dst']]={'source':fields['src'],'rw':'readonly' not in spec.split(',')}
 assert len(data['Mounts'])==len(expected)==4
 assert {m['Destination']:{'source':m['Source'],'rw':m['RW']} for m in data['Mounts']}==expected
 assert all(m['Type']=='bind' for m in data['Mounts'])
 # Docker normalizes capabilities and marks binds under its own data-root
 # rslave. This is inspect configuration, not a runtime propagation claim.
 # Keep exact source paths/read-only bits; never accept a fourth source.
 assert {m['Destination']:m['Propagation'] for m in data['Mounts']}=={
  '/work':'rprivate','/inputs/layer0':'rslave','/inputs/layer1':'rslave','/inputs/layer2':'rslave'}
def on_signal(number,frame):raise RuntimeError('controller received signal '+str(number))
for sig in (signal.SIGTERM,signal.SIGINT,signal.SIGHUP):signal.signal(sig,on_signal)
try:
 assert not (ROOT/'copy-build002').exists()
 assert digest(ROOT/'copy-build002.py')['sha256']==DRIVER_SHA
 result['driver_before']=digest(ROOT/'copy-build002.py')
 result['controller_before']=digest(pathlib.Path(__file__))
 result['source_before']=source_check('source-before')
 listed=run('name-preflight',DOCKER+['container','ls','--all','--filter','name=^/'+NAME+'$','--format','{{.ID}} {{.Names}}'])
 assert not listed.strip(),'helper name already exists; no replay allowed'
 raw=run('create',CREATE)
 helper_id=raw.strip();assert re.fullmatch('[0-9a-f]{64}',helper_id)
 result['helper_id']=helper_id
 before=inspect('helper-before',helper_id,HELPER_FORMAT);helper_check(before)
 assert before['State']['Status']=='created' and not before['State']['Running'] and before['State']['Pid']==0
 result['helper_before']=before
 # The Docker client stays attached within this original admission slot.
 run('start-attached',DOCKER+['start','--attach',helper_id],timeout=600)
 after=inspect('helper-after',helper_id,HELPER_FORMAT);helper_check(after)
 result['helper_after']=after
 assert after['State']['Status']=='exited' and not after['State']['Running'] and after['State']['Pid']==0 and after['State']['ExitCode']==0 and not after['State']['OOMKilled'] and not after['State']['Error']
 result['source_after']=source_check('source-after')
 candidate_path=ROOT/'copy-build002/result.json'
 result['candidate_receipt']=digest(candidate_path)
 candidate=json.loads(candidate_path.read_text())
 assert candidate['candidate_recovery_complete'] and candidate['final_recovery_accepted'] is False
 result['driver_after']=digest(ROOT/'copy-build002.py')
 result['controller_after']=digest(pathlib.Path(__file__))
 assert result['driver_before']==result['driver_after'] and result['controller_before']==result['controller_after']
 result['completed']=True
except BaseException as error:
 result['error']={'type':type(error).__name__,'message':str(error)}
finally:
 # A failed attached client does not establish that the container stopped.
 # Stop only this exact newly created ID and retain it and every failure file.
 if helper_id is not None:
  try:
   current=inspect('helper-final-inspect',helper_id,HELPER_FORMAT);helper_check(current)
   if current['State']['Running']:
    result['forced_container_stop']=True
    run('stop-on-failure',DOCKER+['stop','--time','10',helper_id],timeout=25)
    current=inspect('helper-after-forced-stop',helper_id,HELPER_FORMAT);helper_check(current)
   result['helper_final']=current
   assert not current['State']['Running'] and current['State']['Pid']==0
  except BaseException as error:
   result['final_cleanup_error']={'type':type(error).__name__,'message':str(error)}
 try:result['source_final']=source_check('source-final')
 except BaseException as error:result['source_final_error']={'type':type(error).__name__,'message':str(error)}
 result['completed']=bool(result['completed'] and not result.get('forced_container_stop') and 'final_cleanup_error' not in result and 'source_final_error' not in result)
 result['finished_utc']=datetime.datetime.now(datetime.timezone.utc).isoformat()
 with (OUT/'result.json').open('x') as f:json.dump(result,f,indent=2,sort_keys=True);f.write('\n')
 print(json.dumps({k:result.get(k) for k in ('completed','error','helper_id','candidate_receipt','forced_container_stop','final_cleanup_error')}),flush=True)
raise SystemExit(0 if result['completed'] else 1)
