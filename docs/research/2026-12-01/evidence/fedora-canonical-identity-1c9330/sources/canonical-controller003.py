#!/usr/bin/env python3
"""CT102 orchestration of one bounded, read-only canonical Fedora stream.
The stream runs only in its own helper. No source mutation, build or guest.
"""
import datetime,hashlib,json,os,pathlib,re,select,signal,stat,subprocess,time
ROOT=pathlib.Path("/tank/hot/tb371fc-ct102-ssd-20261130-91bf/qemu-mrt-20261201-1c9330/fedora-canonical-admission-20261201-001")
OUT=ROOT/'canonical-controller003';OUT.mkdir(mode=0o700)
SOURCE=pathlib.Path("/tank/docker/doescontainer/docker/volumes/tb371fc-build-20261123/_data/fedora-system-integration-v1")
DOCKER=['/usr/bin/docker','--host','unix:///var/run/docker.sock']
CREATE=json.loads("[\"/usr/bin/docker\",\"--host\",\"unix:///var/run/docker.sock\",\"create\",\"--name\",\"tb371fc-fedora-canonical-1c9330-20261201-003\",\"--pull\",\"never\",\"--network\",\"none\",\"--read-only\",\"--cpus\",\"1\",\"--memory\",\"1g\",\"--memory-swap\",\"1g\",\"--pids-limit\",\"64\",\"--cap-drop\",\"ALL\",\"--cap-add\",\"CAP_DAC_READ_SEARCH\",\"--security-opt\",\"no-new-privileges:true\",\"--restart\",\"no\",\"--stop-timeout\",\"10\",\"--mount\",\"type=bind,src=/tank/docker/doescontainer/docker/volumes/tb371fc-build-20261123/_data/fedora-system-integration-v1,dst=/inputs/fedora-base,readonly\",\"--mount\",\"type=bind,src=/tank/hot/tb371fc-ct102-ssd-20261130-91bf/qemu-mrt-20261201-1c9330/fedora-canonical-admission-20261201-001,dst=/work\",\"--user\",\"0:0\",\"--env\",\"LC_ALL=C\",\"--env\",\"LANG=C\",\"--label\",\"tb371fc.owner=qemu_gpu\",\"--label\",\"tb371fc.scope=fedora-canonical-stream-1c9330-20261201-003\",\"--entrypoint\",\"/usr/bin/python3.13\",\"sha256:1634de814c5ab5dbcc333384cec85c94632bcf17878f77a45cdfb427a7dfaf20\",\"-I\",\"-B\",\"/work/canonical003.py\"]")
NAME="tb371fc-fedora-canonical-1c9330-20261201-003"
DRIVER_SHA="81b73272c4feb2f5728ff31364995d2750912b7543ade7d8685c6a70e09b427a"
IMAGE="sha256:1634de814c5ab5dbcc333384cec85c94632bcf17878f77a45cdfb427a7dfaf20"
result={'schema':'tb371fc-fedora-canonical-stream-dac-read-search-controller-v1','started_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),
 'completed':False,'canonical_passed':False,'canonical_tar_executed':False,'create_argv':CREATE,'commands':[]}
EXPECTED_PROCESS_STATUS=json.loads("{\"CapInh\":\"0000000000000000\",\"CapPrm\":\"0000000000000004\",\"CapEff\":\"0000000000000004\",\"CapBnd\":\"0000000000000004\",\"CapAmb\":\"0000000000000000\",\"NoNewPrivs\":\"1\"}")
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

HELPER_FORMAT='{"Id":{{json .Id}},"Image":{{json .Image}},"Name":{{json .Name}},"State":{{json .State}},"Mounts":{{json .Mounts}},"HostConfig":{{json .HostConfig}},"Path":{{json .Path}},"Args":{{json .Args}},"User":{{json .Config.User}},"Labels":{{json .Config.Labels}}}'
def inspect(label):
 return json.loads(run(label,DOCKER+['inspect','--format',HELPER_FORMAT,helper_id]))
def source_check():
 out={'euid':os.geteuid(),'uid_map':pathlib.Path('/proc/self/uid_map').read_text(),
 'gid_map':pathlib.Path('/proc/self/gid_map').read_text(),'user_namespace':os.readlink('/proc/self/ns/user'),'paths':{}}
 fields=('st_dev','st_ino','st_mode','st_nlink','st_uid','st_gid','st_size','st_mtime_ns','st_ctime_ns')
 for name in ('','rootfs','fedora-system-integration.json','runtime.json','vm-verify-01','vm-verify-01/result.json'):
  path=SOURCE/name
  try:
   observed=os.lstat(path)
   out['paths'][str(path)]={k:getattr(observed,k) for k in fields}
  except OSError as e:out['paths'][str(path)]={'type':type(e).__name__,'errno':e.errno,'message':str(e)}
 return out
def helper_check(d):
 assert d['Id']==helper_id and d['Image']==IMAGE and d['Name']=='/'+NAME
 assert d['Path']=='/usr/bin/python3.13' and d['Args']==['-I','-B','/work/canonical003.py'] and d['User']=='0:0'
 assert d['Labels']['tb371fc.owner']=='qemu_gpu' and d['Labels']['tb371fc.scope']=='fedora-canonical-stream-1c9330-20261201-003'
 h=d['HostConfig']
 assert h['NetworkMode']=='none' and h['ReadonlyRootfs'] and h['NanoCpus']==1000000000
 assert h['Memory']==1024**3 and h['MemorySwap']==1024**3 and h['PidsLimit']==64
 assert h['CapAdd']==['CAP_DAC_READ_SEARCH'] and h['CapDrop']==['ALL'] and h['SecurityOpt']==['no-new-privileges:true']
 assert not h['Privileged'] and not h['AutoRemove'] and h['RestartPolicy']['Name']=='no' and h['PidMode']=='' and not h.get('Devices') and not h.get('DeviceRequests')
 actual={m['Destination']:{'Source':m['Source'],'RW':m['RW'],'Type':m['Type'],'Propagation':m['Propagation']} for m in d['Mounts']}
 assert len(d['Mounts'])==2 and actual=={
  '/work':{'Source':str(ROOT),'RW':True,'Type':'bind','Propagation':'rprivate'},
  '/inputs/fedora-base':{'Source':str(SOURCE),'RW':False,'Type':'bind','Propagation':'rslave'}}
def on_signal(number,frame):raise RuntimeError('controller received signal '+str(number))
for sig in (signal.SIGTERM,signal.SIGINT,signal.SIGHUP):signal.signal(sig,on_signal)
try:
 result['ct_capability_bounding']={}
 for status_path in ('/proc/self/status','/proc/1/status'):
  fields={line.split(':',1)[0]:line.split(':',1)[1].strip() for line in pathlib.Path(status_path).read_text().splitlines() if line.startswith('CapBnd:')}
  assert int(fields['CapBnd'],16)&4,'CT102 CAP_DAC_READ_SEARCH bounding bit is absent'
  result['ct_capability_bounding'][status_path]=fields
 assert not (ROOT/'canonical003').exists()
 assert digest(ROOT/'canonical003.py')['sha256']==DRIVER_SHA
 result['driver_before']=digest(ROOT/'canonical003.py')
 result['controller_before']=digest(pathlib.Path(__file__))
 result['source_before']=source_check()
 listed=run('name-preflight',DOCKER+['container','ls','--all','--filter','name=^/'+NAME+'$','--format','{{.ID}} {{.Names}}'])
 assert not listed.strip(),'helper already exists; no replay'
 helper_id=run('create',CREATE).strip();assert re.fullmatch('[0-9a-f]{64}',helper_id)
 result['helper_id']=helper_id
 before=inspect('helper-before');helper_check(before)
 assert before['State']['Status']=='created' and not before['State']['Running'] and before['State']['Pid']==0
 result['helper_before']=before
 run('start-attached',DOCKER+['start','--attach',helper_id],timeout=1900,accepted=(0,1))
 after=inspect('helper-after');helper_check(after);result['helper_after']=after
 assert after['State']['Status']=='exited' and not after['State']['Running'] and after['State']['Pid']==0
 assert after['State']['ExitCode'] in (0,1) and not after['State']['OOMKilled'] and not after['State']['Error']
 result['source_after']=source_check()
 assert result['source_after']==result['source_before'],'source metadata changed'
 candidate=ROOT/'canonical003/result.json'
 result['observation_receipt']=digest(candidate);data=json.loads(candidate.read_text())
 assert data['schema']=='tb371fc-fedora-canonical-stream-dac-read-search-admission-v1' and type(data['canonical_tar_executed']) is bool
 assert data['required_process_status']==EXPECTED_PROCESS_STATUS and data['process_status']==EXPECTED_PROCESS_STATUS
 assert data['process_status_after']==EXPECTED_PROCESS_STATUS
 result['actual_helper_process_status']=data['process_status']
 result['previous_failed_attempt']=data['previous_failed_attempt']
 result['canonical_tar_executed']=data['canonical_tar_executed']
 assert data['source_tree_enumerated_outside_tar'] is False and data['build_executed'] is False and data['guest_executed'] is False
 assert data['source_payloads_written'] is False and data['policy_load_executed'] is False
 assert data['observer_exit_code']==after['State']['ExitCode']
 result['canonical_passed']=data['passed'] is True
 result['driver_after']=digest(ROOT/'canonical003.py');result['controller_after']=digest(pathlib.Path(__file__))
 assert result['driver_before']==result['driver_after'] and result['controller_before']==result['controller_after']
 result['completed']=True
except BaseException as error:
 result['error']={'type':type(error).__name__,'message':str(error)}
finally:
 if helper_id is not None:
  try:
   current=inspect('helper-final-inspect');helper_check(current)
   if current['State']['Running']:
    result['forced_container_stop']=True
    run('stop-on-failure',DOCKER+['stop','--time','10',helper_id],timeout=25)
    current=inspect('helper-after-forced-stop');helper_check(current)
   result['helper_final']=current
   assert not current['State']['Running'] and current['State']['Pid']==0
  except BaseException as error:result['final_cleanup_error']={'type':type(error).__name__,'message':str(error)}
 try:
  result['source_final']=source_check()
  assert result['source_final']==result['source_before'],'final source metadata changed'
 except BaseException as error:result['source_final_error']={'type':type(error).__name__,'message':str(error)}
 result['completed']=bool(result['completed'] and not result.get('forced_container_stop') and 'final_cleanup_error' not in result and 'source_final_error' not in result)
 result['finished_utc']=datetime.datetime.now(datetime.timezone.utc).isoformat()
 with (OUT/'result.json').open('x') as f:json.dump(result,f,indent=2,sort_keys=True);f.write('\n')
 print(json.dumps({k:result.get(k) for k in ('completed','canonical_passed','error','helper_id','observation_receipt','forced_container_stop','final_cleanup_error')}),flush=True)
raise SystemExit(0 if result['completed'] and result['canonical_passed'] else 1)
