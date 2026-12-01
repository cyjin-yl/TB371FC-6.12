#!/usr/bin/env python3
"""Single installation of reviewed public source controls after actual new-instance tool qualification."""
from pathlib import Path
import argparse,base64,hashlib,importlib.util,json,os,re,signal,stat,time,traceback
os.umask(0o077)
ROOT=Path('/home/ezra/tmp/tb371fc-publish-91bf')
PREP=ROOT/'hwen-ssd-source-deployment-preparation02'
OUT=ROOT/'hwen-ssd-source-deployment01'
PREFIX=['sudo','-n','/usr/sbin/pct','exec','102','--']
B='/build-hwen-ssd-91bf'
NAME='tb371fc-recovery-ssd-20261130-91bf-02'
CT_SOURCE='/tank/hot/tb371fc-ct102-ssd-20261130-91bf/'+NAME
PROVISION=ROOT/'hwen-ssd-provision04/host-result.json'
TOOLS_HOST=ROOT/'hwen-ssd-tools-qualification01/host-result.json'
PACKAGE=ROOT/'hwen-ssd-source-public-input-preparation01/public-inputs.json'
SOURCE_PREP=ROOT/'hwen-ssd-source-factory-preparation03'
MODULES={"source_profile.py":{"bytes":3265,"sha256":"72d6e7e590af0604e0ec122173272e1e72c3eb2f46c9ccf5b071fdc5494482f2"},"source_runtime.py":{"bytes":14494,"sha256":"9bab5d3e7ba91dcc1384ab9cc01e068b4d7c147e4c1853447c1bf2c3de8ee732"},"source_outer_runtime.py":{"bytes":15439,"sha256":"77111b8f8807eec3021a319b7e01b0125d138f491bf5b92f49d7a0c0ad84d2e3"},"source_contract.py":{"bytes":25888,"sha256":"9d5c3b03cbe5fc9f548b23d683a16c8b2c7d80abe9eaf5673963b61ee8b0523e"},"fetch_public_seed.py":{"bytes":7808,"sha256":"b657ed59f57cb136ef050440e58d74ccd327aed15fc1170c2faa0743bef2718a"},"reconstruct_source.py":{"bytes":15974,"sha256":"1f48b03e758e71ed980105c7a68fc88518940b91e6d67686307fd8936131548f"},"run_source_reconstruction.py":{"bytes":11641,"sha256":"8c4e202e1deb41dfd186e50b1e3c31f4f2a833574df5dce9400abdb84d32122e"}}
RUNTIME_PIN={"bytes":6440,"sha256":"1d6bd91b49f8cc3e0ff14104d468cf63e66328277aa28e37125f1ebeaeaf51a3"}
WORKER_PIN={"bytes":16105,"sha256":"9c001a9a41b05ebb33f2614a1af4569eff069ee0713406045fa4d0677881bff8"}
STAT_KEYS=('st_dev','st_ino','st_mode','st_uid','st_gid','st_nlink','st_size','st_mtime_ns','st_ctime_ns')
NEW_FORMAT="{\"Id\":{{json .Id}},\"Name\":{{json .Name}},\"Image\":{{json .Image}},\"State\":{\"Running\":{{json .State.Running}},\"StartedAt\":{{json .State.StartedAt}},\"Pid\":{{json .State.Pid}}},\"Mounts\":{{json .Mounts}},\"Config\":{\"User\":{{json .Config.User}},\"WorkingDir\":{{json .Config.WorkingDir}},\"Entrypoint\":{{json .Config.Entrypoint}},\"Cmd\":{{json .Config.Cmd}}},\"HostConfig\":{\"ReadonlyRootfs\":{{json .HostConfig.ReadonlyRootfs}},\"Memory\":{{json .HostConfig.Memory}},\"MemorySwap\":{{json .HostConfig.MemorySwap}},\"NetworkMode\":{{json .HostConfig.NetworkMode}},\"Privileged\":{{json .HostConfig.Privileged}},\"RestartPolicy\":{{json .HostConfig.RestartPolicy}},\"Tmpfs\":{{json (index .HostConfig \"Tmpfs\")}}}}"
# NEW_FORMAT is a Docker Go template and deliberately excludes Config.Env.
def require(ok,message):
    if not ok:raise ValueError(message)
def stamp(path):return {key:getattr(path.lstat(),key) for key in STAT_KEYS}
def public(path,pin=None,limit=4*1024**2):
    before=stamp(path)
    require(path.resolve(strict=True)==path and stat.S_ISREG(before['st_mode']) and before['st_nlink']==1
            and 0<before['st_size']<=limit,'bounded ordinary host input required')
    raw=path.read_bytes()
    row={'path':str(path),'bytes':len(raw),'sha256':hashlib.sha256(raw).hexdigest(),'stat':before}
    require(stamp(path)==before and len(raw)==before['st_size'],'host input changed')
    if pin is not None:
        require(row['sha256']==pin['sha256'] and ('bytes' not in pin or row['bytes']==pin['bytes']),
                'exact host input differs: '+str(path))
    return raw,row
def load_runtime():
    raw,identity=public(PREP/'host_runtime.py',RUNTIME_PIN)
    spec=importlib.util.spec_from_file_location('source_factory_host_runtime',PREP/'host_runtime.py')
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    return module,identity
def normalize(row):
    state=row['State'];hc=row['HostConfig']
    return {'Id':row['Id'],'Name':row['Name'],'Running':state['Running'],'StartedAt':state['StartedAt'],
            'Pid':state['Pid'],'Image':row['Image'],'Mounts':row['Mounts'],
            'HostConfig':{key:hc[key] for key in ('ReadonlyRootfs','Memory','MemorySwap','NetworkMode','Privileged','RestartPolicy')}}
def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ('reviewed-source-sha256','provision-sha256','tools-host-sha256','tools-qualifier-sha256'):
        parser.add_argument('--'+name,required=True)
    args=parser.parse_args()
    for value in vars(args).values():require(re.fullmatch('[0-9a-f]{64}',value),'explicit final source/evidence hashes required')
    require(os.geteuid()==1000 and ROOT.resolve(strict=True)==ROOT,'fixed host orchestration root required')
    tracked={}
    def read(path,pin):
        raw,row=public(path,pin);tracked[str(path)]=row;return raw,row
    own,own_id=read(Path(__file__).resolve(strict=True),{'sha256':args.reviewed_source_sha256})
    require(Path(__file__).resolve(strict=True)==PREP/'deploy_source_factory.py','fixed reviewed deployment entrypoint required')
    rt,runtime_id=load_runtime();tracked[runtime_id['path']]=runtime_id
    worker_raw,worker_id=read(PREP/'install_source_controls.py',WORKER_PIN)
    provision_raw,provision_id=read(PROVISION,{'sha256':args.provision_sha256})
    provision=json.loads(provision_raw)
    require(provision.get('schema')=='tb371fc-hwen-ssd-provision-v1'
            and provision.get('complete') is True and provision.get('passed') is True
            and provision.get('cancelled_signal') is None and 'error' not in provision,
            'actual completed new provisioning required')
    new=provision['new_instance'];instance={key:new[key] for key in ('Id','Pid','StartedAt','Image')}
    require(new['Name']=='/'+NAME and new['Running'] is True
            and len(new['Mounts'])==1 and new['Mounts'][0]['Type']=='bind'
            and new['Mounts'][0]['Source']==CT_SOURCE and new['Mounts'][0]['Destination']==B
            and new['Mounts'][0]['RW'] is True,'fixed new02 SSD namespace required')
    tools_raw,tools_host_id=read(TOOLS_HOST,{'sha256':args.tools_host_sha256})
    tools_host=json.loads(tools_raw)
    require(tools_host.get('schema')=='tb371fc-hwen-ssd-tools-qualification-host-v1'
            and tools_host.get('complete') is True and tools_host.get('passed') is True
            and tools_host.get('cancelled_signal') is None and tools_host.get('remote_state_unknown') is False
            and 'error' not in tools_host,'completed actual tools host envelope required')
    tools_result=tools_host['worker_result']
    require(tools_result.get('path')==B+'/tool-qualification01/result.json'
            and type(tools_result.get('stat')) is dict,'actual tools result full identity required')
    package_raw,package_id=read(PACKAGE,{'bytes':718731,'sha256':'9405480b697aa66dcffe37e7b8ddf471800d1531a9036f4927ff69329069fdc1'})
    module_rows={}
    for name,pin in MODULES.items():
        raw,row=read(SOURCE_PREP/name,pin)
        module_rows[name]={'bytes':row['bytes'],'sha256':row['sha256'],'base64':base64.b64encode(raw).decode()}
    packet={'schema':'tb371fc-hwen-ssd-source-deployment-input-v1','instance':instance,
            'provision':{key:provision_id[key] for key in ('bytes','sha256')},
            'tool_qualifier':{'sha256':args.tools_qualifier_sha256},
            'tools_host':{'bytes':tools_host_id['bytes'],'sha256':tools_host_id['sha256'],
                          'base64':base64.b64encode(tools_raw).decode()},
            'tools_result':tools_result,'public_package':{**{key:package_id[key] for key in ('bytes','sha256')},
                          'base64':base64.b64encode(package_raw).decode()},'modules':module_rows}
    payload=json.dumps(packet,separators=(',',':'))
    require(len(payload.encode())<=5*1024**2,'bounded public deployment packet required')
    OUT.mkdir(mode=0o700);rt.OUT=OUT;rt.RESULT=OUT/'host-result.json'
    rt.started=time.monotonic();rt.deadline=rt.started+600
    record={'schema':'tb371fc-hwen-ssd-source-deployment-host-v1','started_utc':rt.now(),
            'complete':False,'passed':False,'commands':[],'automatic_retry_permitted':False,
            'host_budget_seconds':600,'worker_budget_seconds':180,'client_budget_seconds':240,
            'instance':instance,'source_before':tracked,'recipe':own_id,'worker':worker_id,
            'public_package':package_id,'provision_receipt':provision_id,'tools_host_receipt':tools_host_id,
            'source_construction_started':False,'download_started':False,'build_started':False}
    publication=rt.Publication(record)
    for number in (signal.SIGINT,signal.SIGTERM,signal.SIGHUP):signal.signal(number,publication.latch)
    def call(label,argv,payload=None,limit=45):
        publication.check();row={'label':label};record['commands'].append(row);publication.checkpoint()
        try:
            out=rt.run_client(argv,payload,row,limit);publication.check();return out
        finally:publication.checkpoint()
    def inspect(label):
        raw=call(label,PREFIX+['docker','inspect','--format',NEW_FORMAT,instance['Id']])
        row=json.loads(raw)
        require(normalize(row)==new and row['Config']['User']=='0:0'
                and row['Config']['WorkingDir']==B and not row['HostConfig'].get('Tmpfs'),
                'actual new instance differs from qualified provisioning')
        return row
    try:
        publication.checkpoint()
        record['instance_before']=inspect('new-instance-before')
        raw=call('install-public-source-controls',PREFIX+['docker','exec','-i','-w',B,instance['Id'],
                  'python3','-B','-c',worker_raw.decode()],payload,limit=240)
        actual=json.loads(raw)
        require(actual.get('complete') is True and actual.get('passed') is True
                and actual.get('published') is True and actual.get('result',{}).get('path')==B+'/control/source-deployment01/result.json'
                and actual.get('source_binding',{}).get('path')==B+'/control/source-binding.json',
                'actual deployment terminal success required')
        record['actual_deployment']=actual
        record['instance_after']=inspect('new-instance-after')
        require(record['instance_after']==record['instance_before'],'new instance changed during control deployment')
        after={path:public(Path(path))[1] for path in tracked}
        require(after==tracked,'reviewed host public inputs changed')
        record.update(source_after=after,source_inputs_unchanged=True,complete=True,passed=True)
    except BaseException:record.update(complete=False,passed=False,error=traceback.format_exc())
    finally:published=publication.publish()
    print(json.dumps({'complete':record['complete'],'passed':record['passed'],'published':published,
                      'result':str(rt.RESULT),'actual_deployment':record.get('actual_deployment'),
                      'error':record.get('error')},sort_keys=True),flush=True)
    return 0 if published and record['complete'] and record['passed'] else 1
if __name__=='__main__':raise SystemExit(main())
