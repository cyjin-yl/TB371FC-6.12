#!/usr/bin/env python3
"""Single reviewed SSD namespace provisioning attempt; no download, extraction or build.

Run only after source review with --reviewed-source-sha256 <this exact source>.
An incomplete attempt is retained, including any newly created directory/container.
No automatic removal, retry, package installation, image pull or old-instance mutation.
"""
from pathlib import Path
import argparse,datetime,hashlib,json,os,re,signal,stat,subprocess,time,traceback
os.umask(0o077)
HOSTROOT=Path('/home/ezra/tmp/tb371fc-publish-91bf')
OUT=HOSTROOT/'hwen-ssd-provision04'
RESULT=OUT/'host-result.json'
PREFIX=['sudo','-n','/usr/sbin/pct','exec','102','--']
BASE_IMAGE='sha256:ec92d6b34c6a7e6372d87dc9ef2fd6e8ca8125353fe7d033c676f51cf923a13b'
NAME='tb371fc-recovery-ssd-20261130-91bf-02'
CT_ROOT='/tank/hot/tb371fc-ct102-ssd-20261130-91bf/'+NAME
BASE='/build-hwen-ssd-91bf'
MEMORY_BYTES=12*1024**3
TASK_PATH='/usr/lib/llvm-19/bin:/usr/sbin:/usr/bin:/sbin:/bin'
IMAGE_FORMAT='{"Id":{{json .Id}},"RepoDigests":{{json .RepoDigests}},"Created":{{json .Created}},"Architecture":{{json .Architecture}},"Os":{{json .Os}},"Config":{"Volumes":{{json (index .Config "Volumes")}}}}'
NEW_FORMAT='{"Id":{{json .Id}},"Name":{{json .Name}},"Image":{{json .Image}},"State":{"Running":{{json .State.Running}},"StartedAt":{{json .State.StartedAt}},"Pid":{{json .State.Pid}}},"Mounts":{{json .Mounts}},"Config":{"User":{{json .Config.User}},"WorkingDir":{{json .Config.WorkingDir}},"Entrypoint":{{json .Config.Entrypoint}},"Cmd":{{json .Config.Cmd}}},"HostConfig":{"ReadonlyRootfs":{{json .HostConfig.ReadonlyRootfs}},"Memory":{{json .HostConfig.Memory}},"MemorySwap":{{json .HostConfig.MemorySwap}},"NetworkMode":{{json .HostConfig.NetworkMode}},"Privileged":{{json .HostConfig.Privileged}},"RestartPolicy":{{json .HostConfig.RestartPolicy}},"Tmpfs":{{json (index .HostConfig "Tmpfs")}}}}'
OLD={
 'tb371fc-build-ssd-20261123':['c1b39497c162b3d43f2dad1f85ccc8627f88f91df7a4d76def482143178176d9',True,'2026-11-25T18:00:08.385204118Z',2043602,BASE_IMAGE],
 'tb371fc-build-20261123':['1b1381050decaa1cb54724e4cdd719b9bb5740898c374b5092b645c3e7b6c1a1',True,'2026-11-25T18:03:17.129124046Z',2053325,BASE_IMAGE],
 'tb371fc-recovery-ssd-20261130-91bf-01':['0b35623e1138a8a2f50cd3e26d652e0a93e9a5f22854167fc048c4f84bc2a6f0',True,'2026-11-30T19:23:50.164161393Z',1861213,BASE_IMAGE]}
STAT_KEYS=('st_dev','st_ino','st_mode','st_uid','st_gid','st_nlink','st_size','st_mtime_ns','st_ctime_ns')
CT_PREFLIGHT="from pathlib import Path\nimport hashlib,json,os,stat,sys\nPARENT=Path('/tank/hot/tb371fc-ct102-ssd-20261130-91bf')\nTARGET=PARENT/'tb371fc-recovery-ssd-20261130-91bf-02'\nKEYS=('st_dev','st_ino','st_mode','st_uid','st_gid','st_nlink','st_size','st_mtime_ns','st_ctime_ns')\ndef require(ok,message):\n if not ok:raise ValueError(message)\ndef stamp(p):return {k:getattr(p.lstat(),k) for k in KEYS}\nrequire(os.geteuid()==0,'CT root metadata admission required')\nbefore=stamp(PARENT)\nrequire([before[k] for k in ('st_dev','st_ino','st_mode','st_uid','st_gid')]==[53,4757112,16832,0,0],'fixed CT-mapped parent identity differs')\nrequire(PARENT.resolve(strict=True)==PARENT and stat.S_ISDIR(before['st_mode'])\n        and not PARENT.is_symlink(),'canonical existing SSD parent required')\nrequire(not os.path.lexists(TARGET),'preserve any existing SSD recovery namespace')\nv=os.statvfs(PARENT)\nrequire(v.f_bavail*v.f_frsize>=32*1024**3,'32 GiB available disk space required before creation')\nrequire(v.f_favail>=250000,'250000 available inodes required; zero/unreported inode availability is not waived')\nrequire(stamp(PARENT)==before,'SSD parent metadata changed during admission')\nprint(json.dumps({'schema':'tb371fc-hwen-ssd-parent-admission-v1','parent':str(PARENT),\n 'parent_stat':before,'target':str(TARGET),'target_absent':True,\n 'statvfs':{k:getattr(v,k) for k in ('f_bsize','f_frsize','f_blocks','f_bfree','f_bavail','f_files','f_ffree','f_favail')},\n 'available_bytes':v.f_bavail*v.f_frsize,'precreate_disk_floor_bytes':32*1024**3,\n 'precreate_available_inode_floor':250000,'inode_zero_semantics':'reject-as-unqualified'},sort_keys=True))\n"
CT_CREATE="from pathlib import Path\nimport json,os,re,stat,sys\nPARENT=Path('/tank/hot/tb371fc-ct102-ssd-20261130-91bf')\nTARGET=PARENT/'tb371fc-recovery-ssd-20261130-91bf-02'\nKEYS=('st_dev','st_ino','st_mode','st_uid','st_gid','st_nlink','st_size','st_mtime_ns','st_ctime_ns')\ndef require(ok,message):\n if not ok:raise ValueError(message)\ndef stamp(p):return {k:getattr(p.lstat(),k) for k in KEYS}\npacket=json.loads(sys.argv[1])\nrequire(type(packet.get('image')) is str and re.fullmatch('sha256:[0-9a-f]{64}',packet['image']),\n        'explicit admitted public tool image required')\nos.umask(0o077)\nrequire(os.geteuid()==0 and PARENT.resolve(strict=True)==PARENT,'canonical CT-root parent required')\nrequire(stamp(PARENT)==packet['parent_stat'],'admitted SSD parent changed before exclusive creation')\nrequire(not os.path.lexists(TARGET),'SSD recovery root must be fresh')\nv=os.statvfs(PARENT)\nrequire(v.f_bavail*v.f_frsize>=32*1024**3 and v.f_favail>=250000,'precreate resource floor changed')\nTARGET.mkdir(mode=0o700)\nfor name in ('control','control/public-inputs','control/public-source-inputs','tmp','downloads'):\n (TARGET/name).mkdir(mode=0o700)\nclaim={'schema':'tb371fc-hwen-ssd-namespace-claim-v1','host_source_sha256':packet['host_source_sha256'],\n 'ct_root':str(TARGET),'container_root':'/build-hwen-ssd-91bf',\n 'container_name':'tb371fc-recovery-ssd-20261130-91bf-02',\n 'image':packet['image'],\n 'download_started':False,'source_construction_started':False,'build_started':False}\nraw=(json.dumps(claim,sort_keys=True,indent=2)+'\\n').encode()\np=TARGET/'provision-claim.json'\nfd=os.open(p,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)\nwith os.fdopen(fd,'wb') as f:f.write(raw);f.flush();os.fsync(f.fileno())\nprint(json.dumps({'schema':'tb371fc-hwen-ssd-exclusive-root-creation-v1',\n 'root':str(TARGET),'root_stat':stamp(TARGET),'claim':claim,\n 'subdirectory_stats':{n:stamp(TARGET/n) for n in ('control','control/public-inputs','control/public-source-inputs','tmp','downloads')},\n 'old_namespace_modified':False},sort_keys=True))\n"
CONTAINER_METADATA="from pathlib import Path\nimport hashlib,json,os,shutil,stat\nBASE=Path('/build-hwen-ssd-91bf')\nKEYS=('st_dev','st_ino','st_mode','st_uid','st_gid','st_nlink','st_size','st_mtime_ns','st_ctime_ns')\ndef require(ok,message):\n if not ok:raise ValueError(message)\ndef stamp(p):return {k:getattr(p.lstat(),k) for k in KEYS}\nrequire(os.geteuid()==0 and Path.cwd()==BASE and BASE.resolve(strict=True)==BASE,'fixed new container root/cwd required')\nbefore=stamp(BASE)\nrequire(os.environ.get('PATH')=='/usr/lib/llvm-19/bin:/usr/sbin:/usr/bin:/sbin:/bin','fixed public tool PATH required')\ntmp=BASE/'tmp'\nrequire(all(os.environ.get(k)==str(tmp) for k in ('TMPDIR','TMP','TEMP')),'all temporary-directory variables must use SSD bind')\nrequire(tmp.resolve(strict=True)==tmp and stat.S_ISDIR(tmp.lstat().st_mode),'canonical SSD temporary directory required')\nmount_raw=Path('/proc/self/mountinfo').read_bytes()\nrequire(len(mount_raw)<=1024*1024,'mount metadata limit exceeded')\nmounts=[]\nfor line in mount_raw.decode().splitlines():\n fields=line.split()\n if len(fields)>6 and fields[4] in ('/',str(BASE)):mounts.append({'mountpoint':fields[4],'options':fields[5].split(','),'line':line})\nrequire(len([r for r in mounts if r['mountpoint']=='/'])==1\n        and 'ro' in next(r['options'] for r in mounts if r['mountpoint']=='/'),'container rootfs must be readonly')\nrequire(len([r for r in mounts if r['mountpoint']==str(BASE)])==1\n        and 'rw' in next(r['options'] for r in mounts if r['mountpoint']==str(BASE)),'one writable SSD bind required')\nnames=('python3','sleep','tar','xz','git','patch','cp','make','clang','ld.lld','pahole','openssl','readelf','depmod','zstd','qemu-aarch64')\ntools={};missing=[]\nfor name in names:\n found=shutil.which(name)\n if found is None:missing.append(name);continue\n p=Path(found).resolve(strict=True)\n require(any(p.is_relative_to(Path(root)) for root in ('/usr','/bin','/lib','/sbin')),'tool resolves outside public system directories')\n s=stamp(p)\n require(stat.S_ISREG(s['st_mode']) and os.access(p,os.X_OK),'ordinary executable tool required')\n tools[name]={'resolved_path':str(p),'path_result':found,'stat':s,'content_hashed':False,'version_queried':False}\npackages=Path('/usr/share/tb371fc-toolchain-package-versions.txt')\npackage_before=stamp(packages)\nrequire(packages.resolve(strict=True)==packages and stat.S_ISREG(package_before['st_mode'])\n        and package_before['st_nlink']==1 and 0<package_before['st_size']<=65536,\n        'bounded ordinary public package-version manifest required')\npackage_raw=packages.read_bytes()\nrequire(stamp(packages)==package_before and len(package_raw)==package_before['st_size'],\n        'package-version manifest changed during read')\npackage_id={'path':str(packages),'bytes':len(package_raw),'sha256':hashlib.sha256(package_raw).hexdigest(),\n            'stat':package_before,'text':package_raw.decode('utf-8')}\nv=os.statvfs(BASE)\nrequire(v.f_bavail*v.f_frsize>=12*1024**3,'12 GiB running disk floor reached')\nrequire(stamp(BASE)==before,'SSD bind root changed during metadata admission')\nprint(json.dumps({'schema':'tb371fc-hwen-ssd-container-metadata-v1',\n 'root':str(BASE),'root_stat':before,'tmp_stat':stamp(tmp),\n 'temporary_environment':{k:os.environ[k] for k in ('TMPDIR','TMP','TEMP')},\n 'path_environment':os.environ.get('PATH'),'mounts':mounts,\n 'package_versions':package_id,'tools':tools,'missing_tools':missing,'tool_presence_passed':not missing,\n 'full_tool_qualification_pending':True,'tool_hashes_or_versions_verified':False,\n 'source_or_seed_payload_opened':False,'available_bytes':v.f_bavail*v.f_frsize,\n 'running_disk_floor_bytes':12*1024**3},sort_keys=True))\n"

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

def main():
 global started,deadline
 parser=argparse.ArgumentParser(description=__doc__)
 parser.add_argument('--reviewed-source-sha256',required=True)
 parser.add_argument('--image-build-sha256',required=True)
 parser.add_argument('--image-id',required=True)
 args=parser.parse_args()
 require(re.fullmatch('[0-9a-f]{64}',args.reviewed_source_sha256),'explicit reviewed source SHA required')
 require(re.fullmatch('[0-9a-f]{64}',args.image_build_sha256) and re.fullmatch('sha256:[0-9a-f]{64}',args.image_id),
         'explicit completed public image receipt and image ID required')
 IMAGE=args.image_id
 path=Path(__file__).resolve(strict=True);before=stamp(path);raw=path.read_bytes()
 require(stat.S_ISREG(before['st_mode']) and before['st_nlink']==1 and stamp(path)==before
         and hashlib.sha256(raw).hexdigest()==args.reviewed_source_sha256,'reviewed provisioner differs')
 require(os.geteuid()==1000 and HOSTROOT.resolve(strict=True)==HOSTROOT,'existing ezra host orchestration root required')
 parent_receipt_path=HOSTROOT/'hwen-ssd-mapped-parent01/host-result.json'
 parent_before=stamp(parent_receipt_path);parent_raw=parent_receipt_path.read_bytes()
 require(len(parent_raw)==2713 and hashlib.sha256(parent_raw).hexdigest()=='159f1a81b35e0c5410c64aa0381eaf3ed11c0fc8660d27e021d8db8d7f7d2b8a'
         and stamp(parent_receipt_path)==parent_before,'root-approved mapped-parent creation receipt differs')
 parent_input={'path':str(parent_receipt_path),'bytes':len(parent_raw),'sha256':hashlib.sha256(parent_raw).hexdigest(),
               'stat':parent_before,'record':json.loads(parent_raw)}
 image_receipt_path=HOSTROOT/'hwen-ssd-tool-image-build05/host-result.json'
 image_before=stamp(image_receipt_path)
 require(image_receipt_path.resolve(strict=True)==image_receipt_path
         and stat.S_ISREG(image_before['st_mode']) and image_before['st_nlink']==1
         and 0<image_before['st_size']<=2*1024**2,'bounded ordinary public image receipt required')
 image_raw=image_receipt_path.read_bytes()
 require(len(image_raw)==image_before['st_size'] and stamp(image_receipt_path)==image_before
         and hashlib.sha256(image_raw).hexdigest()==args.image_build_sha256,'explicit image receipt differs')
 image_build=json.loads(image_raw)
 require(image_build.get('schema')=='tb371fc-hwen-public-tool-image-build-v1'
         and image_build.get('complete') is True and image_build.get('passed') is True
         and image_build.get('cancelled_signal') is None and 'error' not in image_build
         and 'receipt_write_error' not in image_build,'completed public tool image build required')
 require(image_build.get('base_config_image')==BASE_IMAGE
         and image_build.get('base_repository_digest')=='debian@sha256:a99cfc517144bc59b1978475ec53b46ecabec7e43635402ee5b77cc54cd1b20a'
         and image_build.get('new_image_tag')=='tb371fc-hwen-public-tools:91bf-02'
         and image_build.get('new_image',{}).get('Id')==IMAGE and IMAGE!=BASE_IMAGE,
         'reviewed public image lineage differs')
 require(image_build.get('recipe',{}).get('sha256')=='6e2eb1a63aad39a712d8fce9139fc06f39bb5df59ad0c7ec0040695060055f28'
         and image_build.get('dockerfile',{}).get('sha256')=='03b645be546852e415e0f379a2ce5efae6c3eb12149bf9e3610d62cbe2d65a14',
         'reviewed image runner or Dockerfile differs')
 require(image_build.get('image_build_timeout_seconds')==7200
         and image_build.get('host_budget_seconds')==7500,
         'reviewed image05 bounded budgets differ')
 require(all(image_build.get(k) is False for k in ('automatic_retry_permitted','old_container_layers_copied',
         'docker_commit_used','source_or_output_or_key_copied','kernel_or_source_build_executed'))
         and image_build.get('source_identities_unchanged') is True
         and image_build.get('preserved_instances_unchanged') is True
         and image_build.get('preserved_before')==image_build.get('preserved_after'),
         'public image build provenance or preserved instances differ')
 expected_labels=['preserved-instances-before','base-image-admission','new-image-tag-absence',
                  'public-debian-tool-image-build','new-image-identity','preserved-instances-after']
 image_commands=image_build.get('commands')
 require(type(image_commands) is list and [row.get('label') for row in image_commands]==expected_labels,
         'complete public image command sequence required')
 require(all(type(row.get('exit_code')) is int and row['exit_code']==0
             and row.get('child_started') is True and row.get('child_reaped') is True
             and row.get('already_reaped_ECHILD') is True and row.get('forced_cleanup') is False
             and not row.get('cleanup_errors') and 'error' not in row
             and not row.get('remote_state_requires_inspection') for row in image_commands),
         'public image clients must all be actually reaped without forced or unknown cleanup')
 image_input={'path':str(image_receipt_path),'bytes':len(image_raw),'sha256':args.image_build_sha256,
              'stat':image_before,'record':image_build}
 OUT.mkdir(mode=0o700)
 started=time.monotonic();deadline=started+600
 record={'schema':'tb371fc-hwen-ssd-provision-v1','started_utc':now(),'complete':False,'passed':False,
  'recipe':{'path':str(path),'bytes':len(raw),'sha256':args.reviewed_source_sha256,'stat':before},
  'commands':[],'host_budget_seconds':600,'automatic_retry_permitted':False,
  'new_memory_limit_bytes':MEMORY_BYTES,'memory_limit_is_new_policy':True,
  'precreate_disk_floor_bytes':32*1024**3,'running_disk_floor_bytes':12*1024**3,
  'precreate_available_inode_floor':250000,'source_construction_started':False,
  'download_started':False,'build_started':False,'old_instances_modified':False,
  'full_tool_qualification_pending':True,'mapped_parent_creation_input':parent_input,
  'public_tool_image_build_input':image_input}
 publication=Publication(record)
 for number in (signal.SIGINT,signal.SIGTERM,signal.SIGHUP):signal.signal(number,publication.latch)
 def call(label,argv,payload=None,limit=90):
  publication.check()
  row={'label':label};record['commands'].append(row);publication.checkpoint()
  try:
   result=run_client(argv,payload,row,min(limit,max(1,deadline-time.monotonic()-5)))
   publication.check()
   return result
  finally:publication.checkpoint()
 def docker(label,argv,payload=None,limit=90):
  return call(label,PREFIX+['docker',*argv],payload,limit)
 def old_instances(label):
  fmt='{"Id":{{json .Id}},"Name":{{json .Name}},"Running":{{json .State.Running}},"StartedAt":{{json .State.StartedAt}},"Pid":{{json .State.Pid}},"Image":{{json .Image}},"Mounts":{{json .Mounts}}}'
  values=[json.loads(line) for line in docker(label,['inspect','--format',fmt,*OLD]).decode().splitlines()]
  result={v['Name'].lstrip('/'):v for v in values}
  require(set(result)==set(OLD),'exact three preserved instances required')
  for name,wanted in OLD.items():
   v=result[name];require([v['Id'],v['Running'],v['StartedAt'],v['Pid'],v['Image']]==wanted,'old instance identity changed: '+name)
  return result
 try:
  publication.checkpoint()
  record['old_instances_before']=old_instances('old-instances-before')
  images=[json.loads(line) for line in docker('immutable-image',['image','inspect','--format',IMAGE_FORMAT,IMAGE]).decode().splitlines()]
  require(len(images)==1 and images[0]['Id']==IMAGE,'exact locally present image required; no pull')
  require(not images[0].get('Config',{}).get('Volumes'),'image-declared anonymous volumes are not permitted')
  record['image']={k:images[0].get(k) for k in ('Id','RepoDigests','Created','Architecture','Os')}
  names=docker('new-name-absence',['container','ls','--all','--filter','name=^/'+NAME+'$','--format','{{.Names}}']).decode().strip()
  require(not names,'preserve existing named recovery container')
  mount=json.loads(call('ssd-mount-admission',PREFIX+['findmnt','--json','--target','/tank/hot/tb371fc-ct102-ssd-20261130-91bf','--output','TARGET,SOURCE,FSTYPE,OPTIONS']).decode())
  fs=mount.get('filesystems',[])
  require(len(fs)==1 and fs[0].get('source')=='rpool/hot' and fs[0].get('fstype')=='zfs'
          and 'rw' in fs[0].get('options','').split(','),'SSD parent must resolve to writable rpool/hot ZFS')
  record['ssd_mount']=mount
  parent=json.loads(call('ssd-parent-admission',PREFIX+['python3','-B','-'],CT_PREFLIGHT).decode())
  record['parent_admission']=parent
  packet={'parent_stat':parent['parent_stat'],'host_source_sha256':args.reviewed_source_sha256,'image':IMAGE}
  creation=json.loads(call('exclusive-ssd-root-creation',PREFIX+['python3','-B','-',json.dumps(packet,separators=(',',':'))],CT_CREATE).decode())
  record['root_creation']=creation
  create_argv=['create','--name',NAME,'--hostname',NAME,'--read-only','--network','bridge',
   '--memory',str(MEMORY_BYTES),'--memory-swap',str(MEMORY_BYTES),'--restart','no',
   '--user','0:0','--workdir',BASE,'--mount','type=bind,src='+CT_ROOT+',dst='+BASE,
   '--env','PATH='+TASK_PATH,'--env','TMPDIR='+BASE+'/tmp','--env','TMP='+BASE+'/tmp','--env','TEMP='+BASE+'/tmp',
   '--label','tb371fc.recovery=ssd-20261130-91bf-02','--entrypoint','/bin/sleep',IMAGE,'infinity']
  cid=docker('create-new-container',create_argv,limit=120).decode().strip()
  require(re.fullmatch('[0-9a-f]{64}',cid),'new immutable Docker ID required')
  record['new_container_id']=cid
  docker('start-new-container',['start',cid],limit=120)
  values=[json.loads(line) for line in docker('new-instance-admission',['inspect','--format',NEW_FORMAT,cid]).decode().splitlines()]
  require(len(values)==1,'exact new container required')
  new=values[0];cfg=new['Config'];hc=new['HostConfig'];state=new['State'];mounts=new['Mounts']
  require(new['Id']==cid and new['Name']=='/'+NAME and new['Image']==IMAGE
          and state['Running'] is True and type(state['Pid']) is int and state['Pid']>0,
          'new container identity or running state differs')
  require(hc['ReadonlyRootfs'] is True and hc['Memory']==MEMORY_BYTES
          and hc['MemorySwap']==MEMORY_BYTES and hc['NetworkMode']=='bridge'
          and hc['Privileged'] is False and hc['RestartPolicy']['Name']=='no'
          and not hc.get('Tmpfs'),'container resource/isolation policy differs')
  require(len(mounts)==1 and mounts[0]['Type']=='bind' and mounts[0]['Source']==CT_ROOT
          and mounts[0]['Destination']==BASE and mounts[0]['RW'] is True,'sole new SSD bind differs')
  require(cfg['User']=='0:0' and cfg['WorkingDir']==BASE and cfg['Entrypoint']==['/bin/sleep']
          and cfg['Cmd']==['infinity'],'persistent idle container entrypoint differs')
  record['new_instance']={'Id':cid,'Name':new['Name'],'Running':state['Running'],'StartedAt':state['StartedAt'],
   'Pid':state['Pid'],'Image':new['Image'],'Mounts':mounts,'HostConfig':{k:hc[k] for k in
   ('ReadonlyRootfs','Memory','MemorySwap','NetworkMode','Privileged','RestartPolicy')}}
  meta=json.loads(docker('new-container-readonly-metadata',['exec','-i','-w',BASE,cid,'python3','-B','-'],CONTAINER_METADATA).decode())
  record['new_container_metadata']=meta
  require(meta['root_stat']==creation['root_stat'],'CT and new-container SSD root metadata differ')
  record['old_instances_after']=old_instances('old-instances-after')
  require(record['old_instances_after']==record['old_instances_before'],'old container metadata/mounts changed')
  values=[json.loads(line) for line in docker('new-instance-after',['inspect','--format',NEW_FORMAT,cid]).decode().splitlines()];after=values[0]
  require(len(values)==1 and after['Id']==cid and after['Image']==IMAGE and after['Mounts']==mounts
          and [after['State'][k] for k in ('Running','StartedAt','Pid')]==[state[k] for k in ('Running','StartedAt','Pid')],
          'new instance changed during admission')
  record['new_instance_after']={'Id':after['Id'],'Image':after['Image'],'Mounts':after['Mounts'],
                               **{k:after['State'][k] for k in ('Running','StartedAt','Pid')}}
  require(meta['tool_presence_passed'] is True and meta['missing_tools']==[],'required public tool presence failed; no package installation attempted')
  require(stamp(path)==before,'reviewed host source changed')
  require(stamp(parent_receipt_path)==parent_before,'mapped-parent receipt metadata changed')
  require(stamp(image_receipt_path)==image_before,'admitted public image receipt changed')
  record.update(complete=True,passed=True,old_instance_metadata_unchanged=True,
                container_work_paths_confined_to_new_ssd_bind=True)
 except BaseException:
  record.update(complete=False,passed=False,error=traceback.format_exc())
 finally:
  published=publication.publish()
 print(json.dumps({'schema':record['schema'],'complete':record['complete'],'passed':record['passed'],
  'published':published,'output':str(RESULT),'new_container_id':record.get('new_container_id'),
  'error':record.get('error'),'receipt_write_error':record.get('receipt_write_error')},sort_keys=True),flush=True)
 return 0 if published and record['passed'] and record['complete'] else 1

if __name__=='__main__':raise SystemExit(main())
