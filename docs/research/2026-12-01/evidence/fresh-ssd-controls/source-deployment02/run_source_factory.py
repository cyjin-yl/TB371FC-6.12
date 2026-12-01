#!/usr/bin/env python3
"""One explicit bounded source-only reconstruction in the qualified new SSD instance."""
from pathlib import Path
import argparse,hashlib,importlib.util,json,os,re,signal,stat,time,traceback
PREP=Path('/home/ezra/tmp/tb371fc-publish-91bf/hwen-ssd-source-deployment-preparation02')
DEPLOY_PIN={"bytes":11123,"sha256":"b5540e93d8795eacc419e4b228246bdf984d36e9efea15ddaffe15167ed1107c"}
RUNTIME_PIN={"bytes":6440,"sha256":"1d6bd91b49f8cc3e0ff14104d468cf63e66328277aa28e37125f1ebeaeaf51a3"}
READ_PROGRAM="from pathlib import Path\nimport argparse,hashlib,importlib.util,json,os,stat,sys\nsys.dont_write_bytecode=True\nB=Path('/build-hwen-ssd-91bf');C=B/'control'\nKEYS=('st_dev','st_ino','st_mode','st_uid','st_gid','st_nlink','st_size','st_mtime_ns','st_ctime_ns')\nPINS={\"source_profile.py\":{\"bytes\":3265,\"sha256\":\"72d6e7e590af0604e0ec122173272e1e72c3eb2f46c9ccf5b071fdc5494482f2\"},\"source_runtime.py\":{\"bytes\":14494,\"sha256\":\"9bab5d3e7ba91dcc1384ab9cc01e068b4d7c147e4c1853447c1bf2c3de8ee732\"},\"source_outer_runtime.py\":{\"bytes\":15439,\"sha256\":\"77111b8f8807eec3021a319b7e01b0125d138f491bf5b92f49d7a0c0ad84d2e3\"},\"source_contract.py\":{\"bytes\":25888,\"sha256\":\"9d5c3b03cbe5fc9f548b23d683a16c8b2c7d80abe9eaf5673963b61ee8b0523e\"},\"fetch_public_seed.py\":{\"bytes\":7808,\"sha256\":\"b657ed59f57cb136ef050440e58d74ccd327aed15fc1170c2faa0743bef2718a\"},\"reconstruct_source.py\":{\"bytes\":15974,\"sha256\":\"1f48b03e758e71ed980105c7a68fc88518940b91e6d67686307fd8936131548f\"},\"run_source_reconstruction.py\":{\"bytes\":11641,\"sha256\":\"8c4e202e1deb41dfd186e50b1e3c31f4f2a833574df5dce9400abdb84d32122e\"}}\nPINS.update({'hwen_recipe_support.py':{'bytes':9459,'sha256':'9a030900a6cfa5903c2801b7465ea716b6032e5880b9f2fc434b607e8fc2a81e'},\n             'owned_tree.py':{'bytes':13904,'sha256':'5769e81824199956c3cda9d1f6be15a47e97191fabe124dbc648b5e1b378edd6'}})\ndef require(ok,message):\n if not ok:raise ValueError(message)\ndef stamp(p):return {key:getattr(p.lstat(),key) for key in KEYS}\ndef read(path,wanted=None,limit=4*1024**2):\n before=stamp(path)\n require(path.resolve(strict=True)==path and stat.S_ISREG(before['st_mode']) and before['st_nlink']==1\n         and before['st_uid']==before['st_gid']==0 and 0<before['st_size']<=limit,'bounded ordinary control/receipt required')\n raw=path.read_bytes()\n info={'path':str(path),'bytes':len(raw),'sha256':hashlib.sha256(raw).hexdigest(),'stat':before}\n require(stamp(path)==before and len(raw)==before['st_size'],'input changed during read')\n if wanted is not None:\n  require(all(info[key]==value for key,value in wanted.items()),'explicit input identity differs')\n return raw,info\nmode=sys.argv[1];packet=json.loads(sys.argv[2])\nrequire(mode in ('admit','terminal') and os.geteuid()==0 and Path.cwd()==B,'fixed readonly source admission required')\nfor name,pin in PINS.items():read(C/name,pin,limit=256*1024)\ndeployment_raw,deployment_id=read(C/'source-deployment01/result.json',packet['deployment'])\ndeployment=json.loads(deployment_raw)\nrequire(deployment.get('schema')=='tb371fc-hwen-ssd-source-deployment-v1'\n        and deployment.get('complete') is True and deployment.get('passed') is True\n        and deployment.get('cancelled_signal') is None and 'error' not in deployment\n        and deployment.get('installed_controls_validated') is True\n        and deployment.get('preserved_inputs_unchanged') is True\n        and deployment.get('source_construction_started') is False\n        and deployment.get('instance')==packet['instance'],'completed matching source-control installation required')\nbinding_raw,binding_id=read(C/'source-binding.json',packet['source_binding'])\nrequire(binding_id==deployment['source_binding'],'actual source binding differs from deployment')\nsys.path.insert(0,str(C))\nimport source_contract as p\nif mode=='admit':\n from run_source_reconstruction import Launch\n args=argparse.Namespace(recipe_sha256=PINS['reconstruct_source.py']['sha256'],\n                        wrapper_sha256=PINS['run_source_reconstruction.py']['sha256'],\n                        binding_sha256=binding_id['sha256'])\n launch=Launch(args);launch.preflight()\n require(launch.record.get('instance')==packet['instance'],'admitted source instance differs')\n result={'schema':'tb371fc-hwen-ssd-source-readonly-admission-v1','read_only':True,\n         'claim_created':False,'children_started':False,'source_construction_started':False,\n         'deployment':deployment_id,'source_binding':binding_id,'instance':packet['instance'],\n         'tracked_inputs':launch.tracked}\nelse:\n producer_raw,producer_id=read(B/'source-reconstruction01/result.json')\n outer_raw,outer_id=read(B/'source-reconstruction01-wrapper-result.json')\n producer=json.loads(producer_raw);outer=json.loads(outer_raw)\n proof=p.validate_source_reconstruction(producer,outer,{key:producer_id[key] for key in ('path','bytes','sha256')})\n require(proof['instance']==packet['instance']\n         and producer.get('source_binding')=={key:binding_id[key] for key in ('path','bytes','sha256')},\n         'actual completed source pair belongs to another deployment')\n require(stamp(Path(proof['candidate_source']))==proof['candidate_root_stat']\n         and stamp(Path(proof['retained_baseline_source']))==proof['baseline_root_stat'],'constructed root metadata changed')\n result={'schema':'tb371fc-hwen-ssd-source-terminal-read-v1','complete':True,'passed':True,\n         'metadata_reader_only':True,'inventories_rehashed_by_this_reader':False,\n         'producer':producer_id,'outer':outer_id,'qualification':proof,\n         'phase_count':len(producer['commands']),'generation_step_count':len(producer['generation_steps'])}\nrequire(read(C/'source-deployment01/result.json')[1]==deployment_id\n        and read(C/'source-binding.json')[1]==binding_id,'deployment/binding changed during read')\nprint(json.dumps(result,sort_keys=True))\n"
def require(ok,message):
    if not ok:raise ValueError(message)
def load_reviewed(path,pin,name):
    keys=('st_dev','st_ino','st_mode','st_uid','st_gid','st_nlink','st_size','st_mtime_ns','st_ctime_ns')
    value=path.lstat();before={key:getattr(value,key) for key in keys}
    require(path.resolve(strict=True)==path and stat.S_ISREG(before['st_mode'])
            and before['st_nlink']==1 and before['st_size']==pin['bytes'],'ordinary exact-size host module required')
    raw=path.read_bytes();value=path.lstat();after={key:getattr(value,key) for key in keys}
    require(len(raw)==pin['bytes'] and hashlib.sha256(raw).hexdigest()==pin['sha256']
            and after==before,'reviewed host module differs')
    spec=importlib.util.spec_from_file_location(name,path)
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module);return module
def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--reviewed-source-sha256',required=True)
    parser.add_argument('--deployment-host-sha256',required=True)
    args=parser.parse_args()
    for value in vars(args).values():require(re.fullmatch('[0-9a-f]{64}',value),'explicit final source/deployment hashes required')
    d=load_reviewed(PREP/'deploy_source_factory.py',DEPLOY_PIN,'reviewed_source_deployment')
    require(os.geteuid()==1000 and d.ROOT.resolve(strict=True)==d.ROOT,'fixed host owner/root required')
    rt=load_reviewed(PREP/'host_runtime.py',RUNTIME_PIN,'reviewed_source_host_runtime')
    tracked={}
    def read(path,pin=None):
        raw,row=d.public(path,pin);tracked[str(path)]=row;return raw,row
    require(Path(__file__).resolve(strict=True)==PREP/'run_source_factory.py','fixed source reconstruction host entrypoint required')
    own,own_id=read(Path(__file__).resolve(strict=True),{'sha256':args.reviewed_source_sha256})
    read(PREP/'deploy_source_factory.py',DEPLOY_PIN);read(PREP/'host_runtime.py',RUNTIME_PIN)
    raw,deployment_host_id=read(d.OUT/'host-result.json',{'sha256':args.deployment_host_sha256})
    deployment_host=json.loads(raw)
    require(deployment_host.get('schema')=='tb371fc-hwen-ssd-source-deployment-host-v1'
            and deployment_host.get('complete') is True and deployment_host.get('passed') is True
            and deployment_host.get('cancelled_signal') is None and 'error' not in deployment_host
            and deployment_host.get('source_inputs_unchanged') is True
            and deployment_host.get('source_before')==deployment_host.get('source_after'),
            'completed exact deployment host required')
    expected_labels=['new-instance-before','install-public-source-controls','new-instance-after']
    rows=deployment_host.get('commands',[])
    require([row.get('label') for row in rows]==expected_labels
            and all(type(row.get('exit_code')) is int and row['exit_code']==0
                    and row.get('child_started') is True and row.get('child_reaped') is True
                    and row.get('already_reaped_ECHILD') is True and row.get('forced_cleanup') is False
                    and 'error' not in row and not row.get('cleanup_errors')
                    and not row.get('remote_state_requires_inspection') for row in rows),
            'three actual successful deployment clients required')
    require(deployment_host.get('instance_before')==deployment_host.get('instance_after'),'deployment instance changed')
    instance=deployment_host['instance'];expected_snapshot=deployment_host['instance_after']
    actual=deployment_host['actual_deployment']
    require(actual.get('complete') is True and actual.get('passed') is True and actual.get('published') is True,
            'actual installed control terminal required')
    packet={'instance':instance,'deployment':actual['result'],'source_binding':actual['source_binding']}
    packet_json=json.dumps(packet,separators=(',',':'))
    OUT=d.ROOT/'hwen-ssd-source-reconstruction01-host';OUT.mkdir(mode=0o700)
    rt.OUT=OUT;rt.RESULT=OUT/'host-result.json';rt.started=time.monotonic();rt.deadline=rt.started+22200
    record={'schema':'tb371fc-hwen-ssd-source-reconstruction-host-v1','started_utc':rt.now(),
            'complete':False,'passed':False,'commands':[],'recipe':own_id,'source_before':tracked,
            'instance':instance,'deployment_host':deployment_host_id,'host_budget_seconds':22200,
            'source_outer_budget_seconds':21600,'source_client_budget_seconds':21800,
            'automatic_retry_permitted':False,'launch_requested':False,'kernel_or_media_build_started':False}
    publication=rt.Publication(record)
    for number in (signal.SIGINT,signal.SIGTERM,signal.SIGHUP):signal.signal(number,publication.latch)
    def call(label,argv,payload=None,limit=45):
        publication.check();row={'label':label};record['commands'].append(row);publication.checkpoint()
        try:
            out=rt.run_client(argv,payload,row,limit);publication.check();return out
        finally:publication.checkpoint()
    def inspect(label):
        raw=call(label,d.PREFIX+['docker','inspect','--format',d.NEW_FORMAT,instance['Id']])
        current=json.loads(raw)
        require(current==expected_snapshot,'new instance/mount/resource policy changed since deployment')
        return current
    def observe(mode):
        raw=call('readonly-source-'+mode,d.PREFIX+['docker','exec','-i','-w',d.B,instance['Id'],
                 'python3','-B','-',mode,packet_json],READ_PROGRAM,limit=120)
        return json.loads(raw)
    try:
        publication.checkpoint()
        record['instance_before']=inspect('new-instance-before')
        admission=observe('admit')
        require(admission.get('read_only') is True and admission.get('claim_created') is False
                and admission.get('children_started') is False,'readonly prelaunch admission scope differs')
        record['readonly_admission']=admission
        argv=d.PREFIX+['docker','exec','-w',d.B,instance['Id'],'python3','-u','-B',
              d.B+'/control/run_source_reconstruction.py',
              '--recipe-sha256',d.MODULES['reconstruct_source.py']['sha256'],
              '--wrapper-sha256',d.MODULES['run_source_reconstruction.py']['sha256'],
              '--binding-sha256',actual['source_binding']['sha256']]
        record.update(launch_requested=True,launch_requested_utc=rt.now(),launch_argv=argv)
        publication.checkpoint()
        call('single-source-reconstruction',argv,limit=21800)
        terminal=observe('terminal')
        require(terminal.get('complete') is True and terminal.get('passed') is True
                and terminal.get('metadata_reader_only') is True and terminal.get('phase_count')==34
                and terminal.get('generation_step_count')==30,'actual source reconstruction pair required')
        record['source_qualification']=terminal
        record['instance_after']=inspect('new-instance-after')
        require(record['instance_before']==record['instance_after'],'new instance changed during reconstruction')
        after={path:d.public(Path(path))[1] for path in tracked}
        require(after==tracked,'reviewed host inputs changed')
        publication.check()
        record.update(source_after=after,source_inputs_unchanged=True,complete=True,passed=True)
    except BaseException:record.update(complete=False,passed=False,error=traceback.format_exc())
    finally:published=publication.publish()
    print(json.dumps({'schema':record['schema'],'complete':record['complete'],'passed':record['passed'],
                      'published':published,'launch_requested':record['launch_requested'],
                      'result':str(rt.RESULT),'qualification':record.get('source_qualification'),
                      'error':record.get('error')},sort_keys=True),flush=True)
    return 0 if published and record['complete'] and record['passed'] else 1
if __name__=='__main__':raise SystemExit(main())
