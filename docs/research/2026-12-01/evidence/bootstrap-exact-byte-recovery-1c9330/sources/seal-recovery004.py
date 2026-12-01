#!/usr/bin/env python3
"""Accept only a new, independently observed bootstrap recovery.
The missing historical parent receipt and kernel qualification stay missing.
"""
import datetime,hashlib,json,os,pathlib,re,stat
ROOT=pathlib.Path('/work/bootstrap-recovery-20261201-001')
OUT=ROOT/'seal004';OUT.mkdir(mode=0o700)
RUN=ROOT/'copy-build002'
CTRL=ROOT/'helper-controller003'
CHROOT=RUN/'root'
PINNED={
'save-plan003-post001.py':'9defe401c153896e6006debcc463672ad46c3a0c4820212c92ed6c77afa35a5a',
'copy-build002.py':'146b33043ae3c222828c266dd257320369f842ea259c664e4d595e4cb6e4ef32',
'helper-controller003.py':'18596227a8773c60d342a6c6856e4b144123686315dbfa21c62185e9b77674e5',
'overlay-plan003.py':'6e3a795a882692fa11dd5055519c1d7e4516adf76415a87e91a8eac0027aa107',
'overlay-plan003.json':'f7b9796cfeaeefccbbaae0d2cc05930c13387aa3460e469a54995351fee8bdeb',
'source-preparation001.json':'a0bd9873147a6c28c25ba98178550185844577180cd7d2a90eb85ebb888723b7',
'reconstruction-inputs001.json':'7493b179c4b96f710b483447cf47ef323d75cd3af0cabb03f5993aa8b37b36b2'}
report={'schema':'tb371fc-bootstrap-independent-recovery-v1','started_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'recovery_accepted':False,'original_parent_receipt_recovered':False,'original_parent_receipt_expected':{'bytes':14521,'sha256':'96745c89f9544413e9d8ada149d06f72f8f5477f4a3041d0722b75e1d2f70a8b'},'kernel_qualification_inherited':False,'original_receipts_modified':False,'guest_executed':False,'physical_hardware_validated':False}
inputs={}
STABLE=('st_dev','st_ino','st_mode','st_nlink','st_uid','st_gid','st_size','st_mtime_ns','st_ctime_ns')
def digest(path,with_mode=False):
 assert path.is_absolute() and path.is_relative_to(ROOT)
 assert not path.is_symlink() and path.resolve(strict=True)==path
 fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW)
 try:
  before=os.fstat(fd);assert stat.S_ISREG(before.st_mode)
  h=hashlib.sha256();size=0
  while True:
   block=os.read(fd,1024*1024)
   if not block:break
   h.update(block);size+=len(block)
  after=os.fstat(fd)
  assert all(getattr(before,k)==getattr(after,k) for k in STABLE)
  assert size==before.st_size
  result={'bytes':size,'sha256':h.hexdigest()}
  if with_mode:result['mode']=stat.S_IMODE(before.st_mode)
  return result
 finally:os.close(fd)
def read(relative,pin=None):
 path=ROOT/relative
 identity=digest(path)
 if pin is not None:assert identity['sha256']==pin,(relative,'pin mismatch')
 data=json.loads(path.read_text())
 assert digest(path)==identity
 inputs[relative]=identity
 return data
def utc_ns(value):
 assert isinstance(value,str)
 match=re.fullmatch(r'(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d)(?:\.(\d{1,9}))?(Z|\+00:00)',value)
 assert match is not None,('not an explicit UTC timestamp',value)
 seconds=datetime.datetime.strptime(match[1],'%Y-%m-%dT%H:%M:%S').replace(tzinfo=datetime.timezone.utc)
 return int(seconds.timestamp())*10**9+int((match[2] or '').ljust(9,'0'))
def driver_control_path(path):
 p=pathlib.PurePosixPath(path)
 assert p.is_absolute() and p.parts[1]=='work' and '..' not in p.parts
 return ROOT.joinpath(*p.parts[2:])
try:
 self_path=pathlib.Path(__file__).absolute()
 report['sealer_source_before']=digest(self_path)
 inputs[self_path.name]=dict(report['sealer_source_before'])
 for name,pin in PINNED.items():
  identity=digest(ROOT/name)
  assert identity['sha256']==pin,name
  inputs[name]=identity
 before=read('overlay-plan003.json',PINNED['overlay-plan003.json'])
 after=read('overlay-plan003-post001.json')
 for value in (before,after):
  assert value['completed'] and value['metadata_after_unchanged']
  view=value['trusted_xattr_visibility']
  assert view['euid']==0 and view['sys_admin_present'] and view['self_user_namespace']==view['init_user_namespace']
  assert int(view['cap_eff'],16)&(1<<21)
 assert set(before)==set(after)
 volatile={'started_utc','finished_utc'}
 assert {k:v for k,v in before.items() if k not in volatile}=={k:v for k,v in after.items() if k not in volatile},'privileged complete layer/ancestor/negative lookup metadata changed'
 report['host_privileged_metadata_before_after_equal']=True
 report['source_metadata_entry_count']=len(before['metadata_before'])
 controller=read('helper-controller003/result.json')
 assert controller['schema']=='tb371fc-bootstrap-helper-controller-v1' and controller['completed']
 assert not controller.get('forced_container_stop') and 'final_cleanup_error' not in controller and 'source_final_error' not in controller
 assert controller['source_before']==controller['source_after']==controller['source_final']
 assert not controller['source_before']['State']['Running'] and controller['source_before']['State']['Pid']==0
 assert controller['driver_before']==controller['driver_after']==digest(ROOT/'copy-build002.py')
 assert controller['controller_before']==controller['controller_after']==digest(ROOT/'helper-controller003.py')
 assert controller['helper_after']==controller['helper_final']
 final=controller['helper_final']
 chronology=[
  ('before.finished',before['finished_utc']),
  ('controller.started',controller['started_utc']),
  ('helper.StartedAt',final['State']['StartedAt']),
  ('helper.FinishedAt',final['State']['FinishedAt']),
  ('controller.finished',controller['finished_utc']),
  ('after.started',after['started_utc']),
  ('after.finished',after['finished_utc']),
  ('sealer.started',report['started_utc'])]
 times=[utc_ns(value) for _,value in chronology]
 assert all(a<=b for a,b in zip(times,times[1:])),'post metadata must follow this helper/controller and precede this sealer'
 report['utc_ordering']=[{'label':name,'utc':value,'unix_ns':stamp} for (name,value),stamp in zip(chronology,times)]
 assert final['Id']==controller['helper_id'] and final['State']['Status']=='exited' and not final['State']['Running'] and final['State']['Pid']==0 and final['State']['ExitCode']==0 and not final['State']['OOMKilled'] and not final['State']['Error']
 for command in controller['commands']:
  assert command['exit_code']==0 and command['reaped'] and command['pidfd_exited'] and command['waitpid_echild'] and command['process_group_empty'] and not command['forced_signals'] and 'cleanup_error' not in command
  for stream in ('stdout','stderr'):
   assert digest(CTRL/(command['label']+'.'+stream))==command[stream]
 candidate=read('copy-build002/result.json')
 assert digest(RUN/'result.json')==controller['candidate_receipt']
 assert candidate['candidate_recovery_complete'] and candidate['copy_and_compile_completed']
 assert candidate['final_recovery_accepted'] is False and candidate['host_post_metadata_required']
 assert candidate['original_parent_receipt_recovered'] is False and candidate['kernel_qualification_inherited'] is False
 assert candidate['source_contents_unchanged'] and candidate['tool_copies_unchanged'] and candidate['control_inputs_unchanged']
 assert 'error' not in candidate and 'final_verification_error' not in candidate
 assert candidate['helper_identity']['child_subreaper_enabled'] and int(candidate['helper_identity']['cap_eff'],16)==1<<18
 assert candidate['helper_identity']['trusted_xattr_absence_observable'] is False
 assert candidate['control_inputs_before']==candidate['control_inputs_after']
 for path,identity in candidate['control_inputs_after'].items():
  assert digest(driver_control_path(path),True)==identity
 sources_before=read('copy-build002/source-content-before001.json')
 sources_after=read('copy-build002/source-content-after001.json')
 copies=read('copy-build002/copies001.json')
 for name,key in [('source-content-before001.json','source_before_receipt'),('source-content-after001.json','source_after_receipt'),('copies001.json','copies_receipt')]:
  assert digest(RUN/name,True)==candidate[key]
 expected_keys={str(e['source_layer'])+':'+e['source_relative'] for e in before['selected_files']}
 assert set(sources_before)==set(sources_after)==expected_keys and len(expected_keys)==1559
 for key in sorted(expected_keys):
  a,b=sources_before[key],sources_after[key]
  assert a['source_layer']==b['source_layer'] and a['source_relative']==b['source_relative']
  assert a['bytes']==b['bytes'] and a['sha256']==b['sha256']
  meta=before['metadata_before'][key]
  assert a['bytes']==meta['stat']['st_size']
  for side in (a,b):
   assert side['metadata_before']['stat']==side['metadata_after']['stat']
   assert side['metadata_before']['visible_xattrs']==side['metadata_after']['visible_xattrs']
  assert a['metadata_before']['stat']==b['metadata_before']['stat']
  assert a['metadata_before']['visible_xattrs']==b['metadata_before']['visible_xattrs']
 assert len(copies)==len(before['selected_files'])==1583
 assert set(copies)=={e['destination'] for e in before['selected_files']}
 total=0
 for entry in before['selected_files']:
  dest=entry['destination'];copy=copies[dest]
  key=str(entry['source_layer'])+':'+entry['source_relative']
  assert copy['source_key']==key
  identity={k:v for k,v in copy.items() if k!='source_key'}
  assert identity['bytes']==sources_before[key]['bytes'] and identity['sha256']==sources_before[key]['sha256']
  assert identity['mode']==stat.S_IMODE(entry['stat']['st_mode'])
  assert candidate['tool_copies_after'][dest]==identity
  assert digest(CHROOT/dest.lstrip('/'),True)==identity
  total+=identity['bytes']
 assert total==before['copy_bytes']==candidate['copied_bytes']==117505184
 assert candidate['copied_file_count']==1583
 assert [c['name'] for c in candidate['commands']]==['compiler-version','early-init','waiter','early-init-program','early-init-dynamic','waiter-program','waiter-dynamic']
 for command in candidate['commands']:
  assert command['exit_code']==0 and command['reaped'] and command['pidfd_exited'] and command['waitpid_echild'] and command['group_wait_echild'] and command['process_group_empty'] and not command['forced_signals'] and 'cleanup_error' not in command and 'execution_error' not in command
  for stream in ('stdout','stderr'):
   assert digest(RUN/(command['name']+'.'+stream),True)==command[stream]
 config=read('reconstruction-inputs001.json',PINNED['reconstruction-inputs001.json'])
 assert candidate['commands'][1]['argv']==config['original_compile_command']
 assert candidate['commands'][2]['argv']==config['original_waiter_compile_command']
 for command in candidate['commands']:
  assert all(command['environment'][k]==v for k,v in config['source_required_environment'].items())
 report['recovered_artifacts']={}
 for label,key in [('early-init','expected_artifact'),('waiter','expected_waiter')]:
  pin=config[key];path=CHROOT/pin['path'].lstrip('/')
  identity=digest(path,True)
  assert identity['bytes']==pin['bytes'] and identity['sha256']==pin['sha256'] and identity['mode']==0o755
  claimed=candidate['artifacts'][label]
  assert all(claimed[k]==identity[k] for k in identity)
  assert claimed['fixed_pin_matched'] and claimed['interpreter']==[pin['interpreter']] and claimed['needed']==pin['needed']
  report['recovered_artifacts'][label]={'actual_new_path':str(path),'historical_compile_output_path_in_private_chroot':pin['path'],**identity,'interpreter':pin['interpreter'],'needed':pin['needed']}
 report['unique_source_files']=1559;report['ordinary_copied_files']=1583;report['copied_bytes']=total
 report['source_content_before_after_equal']=True
 report['source_container_id']=controller['source_before']['Id']
 report['helper_container_id']=controller['helper_id']
 report['helper_exit_code']=0;report['helper_running']=False;report['helper_pid']=0
 report['all_command_children_reaped']=True
 report['no_forced_signals']=True
 report['input_identities_before']=dict(inputs)
 assert all(digest(ROOT/name)==identity for name,identity in inputs.items())
 report['input_identities_after']=dict(inputs)
 report['sealer_source_after']=digest(self_path)
 assert report['sealer_source_after']==report['sealer_source_before']
 report['recovery_accepted']=True
except BaseException as error:report['error']={'type':type(error).__name__,'message':str(error)}
finally:
 report['finished_utc']=datetime.datetime.now(datetime.timezone.utc).isoformat()
 with (OUT/'result.json').open('x') as f:json.dump(report,f,indent=2,sort_keys=True);f.write('\n')
 print(json.dumps({k:report.get(k) for k in ('recovery_accepted','error','recovered_artifacts','ordinary_copied_files','copied_bytes','original_parent_receipt_recovered','kernel_qualification_inherited')}),flush=True)
raise SystemExit(0 if report['recovery_accepted'] else 1)
