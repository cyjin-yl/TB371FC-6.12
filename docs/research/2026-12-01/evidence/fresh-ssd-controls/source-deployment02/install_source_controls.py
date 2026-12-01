#!/usr/bin/env python3
"""Install only pinned public control bytes in the already-qualified new SSD namespace."""
from pathlib import Path,PurePosixPath
import base64,datetime,hashlib,importlib.util,json,os,re,signal,stat,sys,time,traceback
sys.dont_write_bytecode=True
B=Path('/build-hwen-ssd-91bf')
CONTROL=B/'control'
OUT=CONTROL/'source-deployment01'
RESULT=OUT/'result.json'
BINDING=CONTROL/'source-binding.json'
PROVISION=CONTROL/'public-inputs/provision-result.json'
TOOLS=CONTROL/'qualify_tools.py'
TOOLS_RESULT=B/'tool-qualification01/result.json'
TOOLS_HOST=CONTROL/'public-inputs/tools-host-result.json'
STAT_KEYS=('st_dev','st_ino','st_mode','st_uid','st_gid','st_nlink','st_size','st_mtime_ns','st_ctime_ns')
ROOT_KEYS=('st_dev','st_ino','st_mode','st_uid','st_gid')
MODULES={"source_profile.py":{"bytes":3265,"sha256":"72d6e7e590af0604e0ec122173272e1e72c3eb2f46c9ccf5b071fdc5494482f2"},"source_runtime.py":{"bytes":14494,"sha256":"9bab5d3e7ba91dcc1384ab9cc01e068b4d7c147e4c1853447c1bf2c3de8ee732"},"source_outer_runtime.py":{"bytes":15439,"sha256":"77111b8f8807eec3021a319b7e01b0125d138f491bf5b92f49d7a0c0ad84d2e3"},"source_contract.py":{"bytes":25888,"sha256":"9d5c3b03cbe5fc9f548b23d683a16c8b2c7d80abe9eaf5673963b61ee8b0523e"},"fetch_public_seed.py":{"bytes":7808,"sha256":"b657ed59f57cb136ef050440e58d74ccd327aed15fc1170c2faa0743bef2718a"},"reconstruct_source.py":{"bytes":15974,"sha256":"1f48b03e758e71ed980105c7a68fc88518940b91e6d67686307fd8936131548f"},"run_source_reconstruction.py":{"bytes":11641,"sha256":"8c4e202e1deb41dfd186e50b1e3c31f4f2a833574df5dce9400abdb84d32122e"}}
PACKAGE_ID={'bytes':718731,'sha256':'9405480b697aa66dcffe37e7b8ddf471800d1531a9036f4927ff69329069fdc1'}
SHARED={'bytes':13904,'sha256':'5769e81824199956c3cda9d1f6be15a47e97191fabe124dbc648b5e1b378edd6'}
PRESERVED=('qualify_tools.py','owned_tree.py','public-inputs/compiler-admission-result.json',
 'public-inputs/compiler-admission-parent-result.json','public-inputs/compiler-admission-root-review.json',
 'public-inputs/historical-compiler-validator.py','public-inputs/provision-result.json')
def require(ok,message):
 if not ok:raise ValueError(message)

def now():return datetime.datetime.now(datetime.timezone.utc).isoformat()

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

def public(path,wanted=None,limit=4*1024**2):
    path=Path(path);before=stamp(path)
    require(path.resolve(strict=True)==path and stat.S_ISREG(before['st_mode'])
            and before['st_nlink']==1 and before['st_uid']==before['st_gid']==0
            and 0<before['st_size']<=limit,'ordinary bounded root-owned control input required: '+str(path))
    raw=path.read_bytes()
    row={'path':str(path),'bytes':len(raw),'sha256':hashlib.sha256(raw).hexdigest(),'stat':before}
    require(stamp(path)==before and len(raw)==before['st_size'],'control changed during read')
    if wanted is not None:
        require(row['sha256']==wanted['sha256'] and ('bytes' not in wanted or row['bytes']==wanted['bytes']),
                'control content pin differs: '+str(path))
    return raw,row

def decode(row,expected):
    require(type(row) is dict and row.get('bytes')==expected['bytes']
            and row.get('sha256')==expected['sha256'],'transport content pin differs')
    raw=base64.b64decode(row['base64'],validate=True)
    require(len(raw)==expected['bytes'] and hashlib.sha256(raw).hexdigest()==expected['sha256'],
            'transport bytes differ')
    return raw

def ident(row):return {key:row[key] for key in ('path','bytes','sha256')}

def load(path,name):
    spec=importlib.util.spec_from_file_location(name,path)
    module=importlib.util.module_from_spec(spec);sys.modules[name]=module;spec.loader.exec_module(module)
    return module

def canonical_dir(path):
    require(path.resolve(strict=True)==path and stat.S_ISDIR(path.lstat().st_mode)
            and path.lstat().st_uid==path.lstat().st_gid==0,'canonical owned control directory required')

def main():
    global started,deadline
    started=time.monotonic();deadline=started+180
    packet_raw=sys.stdin.buffer.read(5*1024**2+1)
    require(0<len(packet_raw)<=5*1024**2,'bounded deployment packet required')
    packet=json.loads(packet_raw)
    require(packet.get('schema')=='tb371fc-hwen-ssd-source-deployment-input-v1','deployment packet schema differs')
    require(os.geteuid()==0 and Path.cwd()==B,'fixed new-container root/cwd required')
    for path in (B,CONTROL,CONTROL/'public-inputs',CONTROL/'public-source-inputs',B/'tmp'):canonical_dir(path)
    require(not os.path.lexists(OUT) and not os.path.lexists(BINDING),'preserve any existing source deployment or binding')
    for path in ('source-reconstruction01','reconstructed-baseline01','reconstructed-hwen01','public-download01',
                 'source-reconstruction01-launch.json','source-reconstruction01-wrapper-result.json','source-reconstruction01.log'):
        require(not os.path.lexists(B/path),'source attempt already exists')
    require(os.environ.get('PATH')=='/usr/lib/llvm-19/bin:/usr/sbin:/usr/bin:/sbin:/bin'
            and all(os.environ.get(k)==str(B/'tmp') for k in ('TMPDIR','TMP','TEMP')),'fixed SSD environment required')
    watched={signal.SIGINT,signal.SIGTERM,signal.SIGHUP}
    record={'schema':'tb371fc-hwen-ssd-source-deployment-v1','complete':False,'passed':False,
            'started_utc':now(),'budget_seconds':180,'commands':[],'children_started':False,
            'source_construction_started':False,'download_started':False,'build_started':False,
            'automatic_retry_permitted':False}
    publication=Publication(record);claimed=False
    def alarm(number,unused):raise TimeoutError('source control deployment deadline expired')
    for number in watched:signal.signal(number,publication.latch)
    signal.signal(signal.SIGALRM,alarm);signal.alarm(180)
    try:
        publication.check()
        qualifier_raw,qualifier_id=public(TOOLS,packet['tool_qualifier'])
        preserved_before={str(CONTROL/name):public(CONTROL/name)[1] for name in PRESERVED}
        public(CONTROL/'owned_tree.py',SHARED)
        provision_raw,provision_id=public(PROVISION,packet['provision'])
        tools_raw,tools_id=public(TOOLS_RESULT)
        require(tools_id==packet['tools_result'],'actual tool result identity differs from completed host envelope')
        host_bytes=decode(packet['tools_host'],packet['tools_host'])
        host_value=json.loads(host_bytes)
        module=load(TOOLS,'source_deployment_tools')
        provision=module.validate_provision(json.loads(provision_raw),provision_id)
        tools=module.validate_tools_qualification(json.loads(tools_raw),tools_id)
        require(provision['instance']==tools['instance']==packet['instance']
                and tools['provision_receipt']==provision_id,'actual provision/tools instance mismatch')
        require({k:stamp(B)[k] for k in ROOT_KEYS}==provision['ssd_root_identity'],
                'current SSD bind root differs from actual provision')
        package_raw=decode(packet['public_package'],PACKAGE_ID);package=json.loads(package_raw)
        require(package.get('schema')=='tb371fc-hwen-public-source-control-package-v1'
                and package.get('contains_only_public_control_inputs') is True
                and package.get('kernel_archive_included') is False
                and package.get('old_source_tree_opened') is False
                and package.get('output_cache_or_key_included') is False,'public package scope differs')
        files=package['files']
        require(type(files) is dict and len(files)==27 and 'owned_tree.py' in files,'exact public package required')
        require(set(packet['modules'])==set(MODULES),'exact seven factory modules required')
        pending={}
        for name,row in files.items():
            rel=PurePosixPath(name)
            require(not rel.is_absolute() and '..' not in rel.parts and str(rel)==name,'unsafe public package path')
            data=decode(row,row)
            if name=='owned_tree.py':
                require({'bytes':len(data),'sha256':hashlib.sha256(data).hexdigest()}==SHARED,
                        'shared FD component differs')
                continue
            pending[name]=data
        for name,pin in MODULES.items():
            require(name not in pending,'duplicate module path')
            pending[name]=decode(packet['modules'][name],pin)
        require(len(pending)==33,'exact 26 public plus seven new control files required')
        for name in pending:
            path=CONTROL/name
            require(path.resolve(strict=False)==path and not os.path.lexists(path),'new public control target must be absent: '+name)
        host_existing=None
        if os.path.lexists(TOOLS_HOST):
            host_current,host_existing=public(TOOLS_HOST,packet['tools_host'])
            require(host_current==host_bytes,'existing host envelope bytes differ')
        publication.check()
        OUT.mkdir(mode=0o700);claimed=True
        record.update(instance=packet['instance'],public_package=PACKAGE_ID,
                      preserved_before=preserved_before,tool_qualification=tools_id,
                      provision_receipt=provision_id,tool_qualifier=qualifier_id)
        publication.checkpoint()
        if host_existing is None:
            write_new(TOOLS_HOST,host_bytes)
        host_raw,host_id=public(TOOLS_HOST,packet['tools_host'])
        require(host_raw==host_bytes,'copied host envelope bytes differ')
        joint=module.validate_tools_host_qualification(host_value,json.loads(tools_raw),host_id,tools_id)
        record['joint_tools_host_qualification']=joint
        written={}
        for name,data in pending.items():
            publication.check();path=CONTROL/name
            parts=PurePosixPath(name).parts[:-1];parent=CONTROL
            for component in parts:
                parent=parent/component
                if not os.path.lexists(parent):parent.mkdir(mode=0o700)
                canonical_dir(parent)
            write_new(path,data)
            unused,row=public(path,{'bytes':len(data),'sha256':hashlib.sha256(data).hexdigest()})
            written[name]=row
        for name,row in preserved_before.items():require(public(Path(name))[1]==row,'preexisting tool source changed')
        require(public(TOOLS_RESULT)[1]==tools_id and public(PROVISION)[1]==provision_id
                and public(TOOLS_HOST)[1]==host_id,'tool/provision/host evidence changed')
        binding={'schema':'tb371fc-hwen-ssd-source-binding-v1','complete':True,'instance':packet['instance'],
                 'source_modules':MODULES,'provision_receipt':ident(provision_id),
                 'tool_qualification':ident(tools_id),'tool_host_qualification':ident(host_id),
                 'tool_qualifier':ident(qualifier_id)}
        publication.check()
        write_new(BINDING,(json.dumps(binding,sort_keys=True,indent=2)+'\n').encode())
        unused,binding_id=public(BINDING)
        sys.path.insert(0,str(CONTROL))
        contract=load(CONTROL/'source_contract.py','installed_source_factory_contract')
        actual,tracked,prov,tool=contract.controls(MODULES['reconstruct_source.py']['sha256'],
            MODULES['run_source_reconstruction.py']['sha256'],binding_id['sha256'])
        require(actual==binding and prov['instance']==tool['instance']==packet['instance'],
                'installed control qualification differs')
        preserved_after={name:public(Path(name))[1] for name in preserved_before}
        require(preserved_after==preserved_before,'preexisting tools control files changed')
        publication.check()
        record.update(written_files=written,written_file_count=33,shared_owned_tree_rewritten=False,
            tools_host_receipt=host_id,tools_host_copied=host_existing is None,
            source_binding=binding_id,source_modules=MODULES,
            preserved_after=preserved_after,preserved_inputs_unchanged=True,
            installed_controls_validated=True,root_identity=provision['ssd_root_identity'],
            complete=True,passed=True)
    except BaseException:
        record.update(complete=False,passed=False,error=traceback.format_exc())
    finally:
        # Stop and consume only this controller's alarm before terminal publication.
        previous_alarm_mask=signal.pthread_sigmask(signal.SIG_BLOCK,{signal.SIGALRM})
        signal.alarm(0)
        if signal.SIGALRM in signal.sigpending():
            signal.sigwait({signal.SIGALRM})
            record.update(complete=False,passed=False)
            record.setdefault('error','deployment deadline reached before terminal publication')
        published=publication.publish() if claimed else False
        if not claimed:publication.outcome()
        signal.pthread_sigmask(signal.SIG_SETMASK,previous_alarm_mask)
        result_id=None
        if published:unused,result_id=public(RESULT)
        print(json.dumps({'schema':record['schema'],'complete':record['complete'],'passed':record['passed'],
              'published':published,'result':result_id,'source_binding':record.get('source_binding'),
              'error':record.get('error'),'receipt_write_error':record.get('receipt_write_error')},sort_keys=True),flush=True)
    return 0 if published and record['complete'] and record['passed'] else 1
if __name__=='__main__':raise SystemExit(main())
