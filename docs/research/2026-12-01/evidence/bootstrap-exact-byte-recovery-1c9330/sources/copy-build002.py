#!/usr/bin/env python3
"""Reconstruct two pinned bootstrap ELFs in a fresh private chroot.
Only explicit ordinary copies are made. Original Docker layers are read-only.
A final privileged host metadata check is required after this helper exits.
"""
import ctypes,datetime,hashlib,json,os,pathlib,re,select,signal,stat,subprocess,sys,time
ROOT=pathlib.Path('/work')
RUN=ROOT/'copy-build002'
RUN.mkdir(mode=0o700)
CHROOT=RUN/'root';CHROOT.mkdir(mode=0o700)
LAYERS=[pathlib.Path('/inputs/layer'+str(i)) for i in range(3)]
result={'schema':'tb371fc-bootstrap-copy-build-v1','started_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'copy_and_compile_completed':False,'final_recovery_accepted':False,'host_post_metadata_required':True,'original_parent_receipt_recovered':False,'kernel_qualification_inherited':False,'guest_executed':False,'commands':[]}
source_before={};source_after={};copies={};control_before={};groups={}
STABLE=['st_dev','st_ino','st_mode','st_nlink','st_uid','st_gid','st_rdev','st_size','st_blksize','st_blocks','st_mtime_ns','st_ctime_ns']
def sha(data):return hashlib.sha256(data).hexdigest()
def save(path,data):
 with path.open('x') as f:json.dump(data,f,indent=2,sort_keys=True);f.write('\n')
def digest(path):
 before=path.stat()
 h=hashlib.sha256()
 with path.open('rb') as f:
  for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
 after=path.stat()
 assert all(getattr(before,k)==getattr(after,k) for k in STABLE)
 return {'bytes':after.st_size,'sha256':h.hexdigest(),'mode':stat.S_IMODE(after.st_mode)}
def maps(path):return [tuple(map(int,l.split())) for l in pathlib.Path(path).read_text().splitlines()]
UID_MAP=maps('/proc/self/uid_map');GID_MAP=maps('/proc/self/gid_map')
def to_host(value,mapping):
 for inside,outside,count in mapping:
  if inside<=value<inside+count:return outside+(value-inside)
 raise RuntimeError('unmapped source uid/gid')
def fdmeta(fd):
 s=os.fstat(fd)
 return {'stat':{k:getattr(s,k) for k in STABLE},'atime_ns':s.st_atime_ns,
         'visible_xattrs':{n:os.getxattr(fd,n).hex() for n in os.listxattr(fd)}}
def verify_meta(fd,layer,relative):
 actual=fdmeta(fd)
 expected=plan['metadata_before'][str(layer)+':'+relative]
 assert expected['exists']
 for k,value in expected['stat'].items():
  assert actual['stat'][k]==value,('source stat changed',layer,relative,k,actual['stat'][k],value)
 assert to_host(actual['stat']['st_uid'],UID_MAP)==expected['uid']
 assert to_host(actual['stat']['st_gid'],GID_MAP)==expected['gid']
 assert actual['stat']['st_rdev']==expected['rdev']
 # The helper lacks SYS_ADMIN; trusted.* absence is not observable here.
 # Full trusted/user metadata is checked by the privileged host before/after.
 visible={k:v for k,v in actual['visible_xattrs'].items() if not k.startswith('trusted.')}
 expected_visible={k:v for k,v in expected['xattrs'].items() if not k.startswith('trusted.')}
 assert visible==expected_visible,('visible xattr changed',layer,relative)
 return actual
def open_source(layer,relative):
 parts=pathlib.PurePosixPath(relative).parts
 assert parts and all(p not in ('.','..','') for p in parts)
 fd=os.open(LAYERS[layer],os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
 try:
  verify_meta(fd,layer,'')
  done=[]
  for part in parts[:-1]:
   newfd=os.open(part,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW,dir_fd=fd)
   os.close(fd);fd=newfd;done.append(part)
   verify_meta(fd,layer,'/'.join(done))
  source=os.open(parts[-1],os.O_RDONLY|os.O_NOFOLLOW,dir_fd=fd)
  try:
   info=verify_meta(source,layer,relative)
   assert stat.S_ISREG(info['stat']['st_mode'])
   assert not(info['stat']['st_mode'] & (stat.S_ISUID|stat.S_ISGID))
   return source,info
  except BaseException:
   os.close(source);raise
 finally:os.close(fd)
def stable(a,b):
 return a['stat']==b['stat'] and a['visible_xattrs']==b['visible_xattrs']
def fresh_parent(path):
 assert path.is_relative_to(CHROOT)
 for d in reversed([path.parent,*path.parents]):
  if not d.is_relative_to(CHROOT):continue
  if d.exists():assert d.is_dir() and not d.is_symlink()
  else:d.mkdir(mode=0o755)
def copy_group(key,entries):
 layer,relative=key
 fd,before=open_source(layer,relative)
 targets=[];h=hashlib.sha256();size=0
 try:
  for entry in entries:
   out=CHROOT/entry['destination'].lstrip('/')
   fresh_parent(out)
   dest=os.open(out,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
   targets.append((dest,out,entry['destination']))
  while True:
   block=os.read(fd,1024*1024)
   if not block:break
   h.update(block);size+=len(block)
   for target,_,_ in targets:
    offset=0
    while offset<len(block):offset+=os.write(target,block[offset:])
  after=verify_meta(fd,layer,relative)
  assert stable(before,after) and size==before['stat']['st_size']
  identity={'source_layer':layer,'source_relative':relative,'bytes':size,'sha256':h.hexdigest(),'metadata_before':before,'metadata_after':after}
  source_before[str(layer)+':'+relative]=identity
  for target,out,destination in targets:
   os.fchmod(target,stat.S_IMODE(before['stat']['st_mode']))
   os.fsync(target)
   got=digest(out)
   assert got['bytes']==size and got['sha256']==identity['sha256']
   copies[destination]={'source_key':str(layer)+':'+relative,**got}
 finally:
  os.close(fd)
  for target,_,_ in targets:os.close(target)
def check_source_again(key):
 layer,relative=key
 fd,before=open_source(layer,relative);h=hashlib.sha256();size=0
 try:
  while True:
   block=os.read(fd,1024*1024)
   if not block:break
   h.update(block);size+=len(block)
  after=verify_meta(fd,layer,relative)
  assert stable(before,after) and size==before['stat']['st_size']
  old=source_before[str(layer)+':'+relative]
  assert h.hexdigest()==old['sha256'] and size==old['bytes']
  assert stable(old['metadata_before'],before)
  return {'source_layer':layer,'source_relative':relative,'bytes':size,'sha256':h.hexdigest(),'metadata_before':before,'metadata_after':after}
 finally:os.close(fd)
def put_input(relative,data,expected_sha):
 assert sha(data)==expected_sha
 path=CHROOT/relative.lstrip('/');fresh_parent(path)
 with path.open('xb') as f:f.write(data)
 path.chmod(0o644)
 return digest(path)
def run(label,argv,timeout=75):
 row={'name':label,'argv':argv,'chroot':str(CHROOT),'environment':ENV,
      'timeout_seconds':timeout,'forced_signals':[],'adopted_reaps':[],
      'started_monotonic':time.monotonic()}
 result['commands'].append(row)
 def enter():os.chroot(CHROOT);os.chdir('/')
 process=None;pidfd=None;failure=None
 def group_exists():
  try:os.killpg(process.pid,0);return True
  except ProcessLookupError:return False
 def reap_adopted():
  # Popen owns the leader's wait status. Adopted group children are reaped only
  # after that leader has been waited, even if it exited before its children.
  if process.poll() is None:return
  while True:
   try:pid,status=os.waitpid(-process.pid,os.WNOHANG)
   except ChildProcessError:return
   if pid==0:return
   row['adopted_reaps'].append({'pid':pid,'wait_status':status})
 def settle(seconds):
  deadline=time.monotonic()+seconds
  while True:
   process.poll();reap_adopted()
   if not group_exists():return
   if time.monotonic()>=deadline:return
   time.sleep(0.05)
 try:
  with (RUN/(label+'.stdout')).open('xb') as stdout,(RUN/(label+'.stderr')).open('xb') as stderr:
   process=subprocess.Popen(argv,stdout=stdout,stderr=stderr,stdin=subprocess.DEVNULL,
       env=ENV,start_new_session=True,preexec_fn=enter)
   row['pid']=process.pid;row['owned_pgid']=process.pid
   pidfd=os.pidfd_open(process.pid)
   try:process.wait(timeout=timeout)
   except subprocess.TimeoutExpired:
    row['timed_out']=True
    raise
 except BaseException as error:
  failure=error
  row['execution_error']={'type':type(error).__name__,'message':str(error)}
 finally:
  if process is not None:
   try:
    process.poll();reap_adopted()
    # Do not key cleanup only on leader liveness: grandchildren can outlive it.
    for sig in (signal.SIGTERM,signal.SIGKILL):
     if not group_exists():break
     try:
      os.killpg(process.pid,sig)
      row['forced_signals'].append(sig.name)
     except ProcessLookupError:pass
     settle(5)
    if process.poll() is None:process.wait(timeout=5)
    reap_adopted()
    row['exit_code']=process.poll();row['reaped']=row['exit_code'] is not None
    row['pidfd_opened']=pidfd is not None
    row['pidfd_exited']=pidfd is not None and bool(select.select([pidfd],[],[],0)[0])
    try:os.waitpid(process.pid,os.WNOHANG);row['waitpid_echild']=False
    except ChildProcessError:row['waitpid_echild']=True
    try:os.waitpid(-process.pid,os.WNOHANG);row['group_wait_echild']=False
    except ChildProcessError:row['group_wait_echild']=True
    row['process_group_empty']=not group_exists()
   except BaseException as error:
    row['cleanup_error']={'type':type(error).__name__,'message':str(error)}
  if pidfd is not None:os.close(pidfd)
  for stream in ('stdout','stderr'):
   path=RUN/(label+'.'+stream)
   if path.is_file():row[stream]=digest(path)
  row['finished_monotonic']=time.monotonic()
 if failure is not None:raise failure
 assert (row.get('exit_code')==0 and row.get('reaped') and
         row.get('pidfd_exited') and row.get('waitpid_echild') and
         row.get('group_wait_echild') and row.get('process_group_empty') and
         not row['forced_signals'] and 'cleanup_error' not in row),label
 return (RUN/(label+'.stdout')).read_text()

try:
 assert pathlib.Path('/.dockerenv').is_file()
 status=pathlib.Path('/proc/self/status').read_text()
 cap=next(l.split()[1] for l in status.splitlines() if l.startswith('CapEff:'))
 assert int(cap,16)==1<<18,('helper capabilities',cap)
 libc=ctypes.CDLL(None,use_errno=True)
 assert libc.prctl(36,1,0,0,0)==0,('PR_SET_CHILD_SUBREAPER',ctypes.get_errno())
 result['helper_identity']={'child_subreaper_enabled':True,'cap_eff':cap,'uid_map':UID_MAP,'gid_map':GID_MAP,'trusted_xattr_absence_observable':False}
 plan_path=ROOT/'overlay-plan003.json'
 assert digest(plan_path)['sha256']=='f7b9796cfeaeefccbbaae0d2cc05930c13387aa3460e469a54995351fee8bdeb'
 plan=json.loads(plan_path.read_text())
 assert plan['completed'] and plan['metadata_after_unchanged'] and plan['file_count']==1583 and plan['unique_source_count']==1559 and plan['copy_bytes']==117505184
 prep_path=ROOT/'source-preparation001.json'
 assert digest(prep_path)['sha256']=='a0bd9873147a6c28c25ba98178550185844577180cd7d2a90eb85ebb888723b7'
 prep=json.loads(prep_path.read_text());assert prep['completed']
 config_path=ROOT/'reconstruction-inputs001.json'
 assert digest(config_path)['sha256']=='7493b179c4b96f710b483447cf47ef323d75cd3af0cabb03f5993aa8b37b36b2'
 config=json.loads(config_path.read_text())
 control_paths=[plan_path,prep_path,config_path,ROOT/'copy-build002.py',ROOT/'original-header-recipe.py',ROOT/'derived001/early_init.c',ROOT/'derived001/wait_and_exec.c']
 control_paths += [ROOT/'headers001'/h['path'] for h in prep['headers']]
 control_before={str(p):digest(p) for p in control_paths}
 result['control_inputs_before']=control_before
 for entry in plan['selected_files']:
  groups.setdefault((entry['source_layer'],entry['source_relative']),[]).append(entry)
 assert len(groups)==1559
 for count,(key,entries) in enumerate(sorted(groups.items()),1):
  copy_group(key,entries)
  if count%200==0:print(json.dumps({'phase':'copy','unique_sources':count,'total':len(groups)}),flush=True)
 assert len(copies)==1583
 result['copied_file_count']=len(copies);result['copied_bytes']=sum(x['bytes'] for x in copies.values())
 assert result['copied_bytes']==117505184
 for path,pin in {
 '/usr/bin/aarch64-linux-gnu-gcc':'fb743ca27a77466c91da66047eec879a615993feaabd860aaf3750e7b222b131',
 '/usr/bin/aarch64-linux-gnu-gcc-14':'fb743ca27a77466c91da66047eec879a615993feaabd860aaf3750e7b222b131',
 '/usr/libexec/gcc-cross/aarch64-linux-gnu/14/cc1':'2161f3a2c38a7e7153796895aa2d17d47975f9da3fccad8507808f1773430a4e',
 '/usr/bin/aarch64-linux-gnu-readelf':'24f2c9ff1291d14f86cdd07bf15a0e48c0275cb3776421d0ca1760cceda20be3'}.items():
  assert copies[path]['sha256']==pin,(path,'original fixed tool pin mismatch')
 fixed='/work/continue-91bf-linux/early-suppliers-display01'
 bootstrap_inputs={}
 for name,pin in [('early_init.c','f46059e485644eeca031d51c55ad278f3983641679af14839b6e48e645ccc01d'),('wait_and_exec.c','c4b6e18e6bd6d8db2ccd59f76701d5a9586d4a61547e8062d5904708888118ab')]:
  bootstrap_inputs[fixed+'/'+name]=put_input(fixed+'/'+name,(ROOT/'derived001'/name).read_bytes(),pin)
 for header in prep['headers']:
  name=fixed+'/headers/'+header['path']
  bootstrap_inputs[name]=put_input(name,(ROOT/'headers001'/header['path']).read_bytes(),header['sha256'])
 (CHROOT/'tmp').mkdir(mode=0o1777)
 ENV={'PATH':'/usr/bin:/bin','LC_ALL':'C','SOURCE_DATE_EPOCH':'1795392000','TMPDIR':'/tmp'}
 assert all(ENV[k]==v for k,v in config['source_required_environment'].items())
 result['compiler_version']=run('compiler-version',['/usr/bin/aarch64-linux-gnu-gcc','--version']).splitlines()[0]
 run('early-init',config['original_compile_command'])
 run('waiter',config['original_waiter_compile_command'])
 result['artifacts']={}
 for label,pin in [('early-init',config['expected_artifact']),('waiter',config['expected_waiter'])]:
  artifact=CHROOT/pin['path'].lstrip('/');identity=digest(artifact)
  assert identity['bytes']==pin['bytes'] and identity['sha256']==pin['sha256'] and identity['mode']==0o755,(label,'ELF pin mismatch',identity)
  programs=run(label+'-program',['/usr/bin/aarch64-linux-gnu-readelf','-l',pin['path']])
  dynamic=run(label+'-dynamic',['/usr/bin/aarch64-linux-gnu-readelf','-d',pin['path']])
  interpreter=re.findall(r'Requesting program interpreter: ([^\]]+)',programs)
  needed=re.findall(r'\(NEEDED\).*?\[([^\]]+)\]',dynamic)
  assert interpreter==[pin['interpreter']] and needed==pin['needed']
  result['artifacts'][label]={'path':str(artifact),**identity,'interpreter':interpreter,'needed':needed,'fixed_pin_matched':True}
 result['bootstrap_inputs_unchanged']=all(digest(CHROOT/p.lstrip('/'))==i for p,i in bootstrap_inputs.items())
 assert result['bootstrap_inputs_unchanged']
 result['copy_and_compile_completed']=True
except BaseException as error:
 result['error']={'type':type(error).__name__,'message':str(error)}
finally:
 try:
  for key in sorted(groups):
   if str(key[0])+':'+key[1] in source_before:
    source_after[str(key[0])+':'+key[1]]=check_source_again(key)
  result['source_contents_unchanged']=len(source_before)==len(source_after)==1559
  result['tool_copies_after']={path:digest(CHROOT/path.lstrip('/')) for path in copies}
  result['tool_copies_unchanged']=all(result['tool_copies_after'][p]=={k:v for k,v in i.items() if k!='source_key'} for p,i in copies.items()) and len(copies)==1583
  result['control_inputs_after']={p:digest(pathlib.Path(p)) for p in control_before}
  result['control_inputs_unchanged']=result['control_inputs_after']==control_before
 except BaseException as error:result['final_verification_error']={'type':type(error).__name__,'message':str(error)}
 save(RUN/'source-content-before001.json',source_before)
 save(RUN/'source-content-after001.json',source_after)
 save(RUN/'copies001.json',copies)
 result['source_before_receipt']=digest(RUN/'source-content-before001.json')
 result['source_after_receipt']=digest(RUN/'source-content-after001.json')
 result['copies_receipt']=digest(RUN/'copies001.json')
 result['candidate_recovery_complete']=bool(result['copy_and_compile_completed'] and result.get('source_contents_unchanged') and result.get('tool_copies_unchanged') and result.get('control_inputs_unchanged') and 'final_verification_error' not in result)
 result['finished_utc']=datetime.datetime.now(datetime.timezone.utc).isoformat()
 save(RUN/'result.json',result)
 print(json.dumps({k:result.get(k) for k in ['copy_and_compile_completed','candidate_recovery_complete','error','final_verification_error','copied_file_count','copied_bytes','artifacts','source_contents_unchanged','tool_copies_unchanged','control_inputs_unchanged','host_post_metadata_required']}),flush=True)
raise SystemExit(0 if result['candidate_recovery_complete'] else 1)
