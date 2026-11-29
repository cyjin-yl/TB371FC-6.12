from pathlib import Path
import hashlib,json,subprocess,time
WORK=Path('/work/r7-uart-icc-1248-20261129-01')
RELEASE='6.12.114-tb371fc-research7-rpmh-clock'
def identity(p):
 with p.open('rb') as f:sha=hashlib.file_digest(f,'sha256').hexdigest()
 return {'path':str(p),'bytes':p.stat().st_size,'sha256':sha}
old=json.loads((WORK/'result.json').read_text())
assert old['status']=='failed' and old['commands'][-1]['name']=='same-build-module-abi'
assert old['commands'][-1]['exit_code']==1
report=dict(old)
report['construction_attempt']=identity(WORK/'result.json')
report['earlier_verification_error']=report.pop('error')
report['status']='verifying-count-aware-development-profile'
report['module_abi_verifier']=identity(WORK/'verify_module_abi.py')
report['actual_module_count_bound']=old['module_count']
report['followup_commands']=[]
for name,argv in [
 ('count-aware-module-abi',['python3','-B',str(WORK/'verify_module_abi.py'),'--modules',str(WORK/'modules/lib/modules'/RELEASE),'--release',RELEASE,'--symvers',str(WORK/'out/Module.symvers'),'--expected-paths',str(WORK/'expected-module-paths.json'),'--expected-count',str(old['module_count']),'--output',str(WORK/'module-abi.json')]),
 ('new-module-signatures',['python3','-B','/work/native-pgtable-cf805-20261128/scripts/research/display/verify_module_signatures.py','--modules',str(WORK/'modules'),'--certificate',str(WORK/'artifacts/signing-cert.der'),'--expected-count',str(old['module_count']),'--output',str(WORK/'module-signatures.json')])
]:
 start=time.monotonic()
 with (WORK/('followup-'+name+'.log')).open('xb') as log:
  result=subprocess.run(argv,stdout=log,stderr=subprocess.STDOUT)
 report['followup_commands'].append({'name':name,'argv':argv,'exit_code':result.returncode,'seconds':time.monotonic()-start})
 assert result.returncode==0,(name,result.returncode)
for name,row in old['artifacts'].items():assert identity(Path(row['path']))==row
for name,row in old['prior_artifacts'].items():assert identity(Path(row['path']))==row
for rel,row in old['dependency_sources'].items():assert identity(Path(row['path']))==row
assert identity(WORK/'out/certs/signing_key.x509')['sha256']==old['prior_artifacts']['signing-cert.der']['sha256']
report.update(status='built-and-modules-verified',original_artifacts_unchanged=True,certificate_unchanged=True,dependency_sources_unchanged=True,finished_unix=time.time())
with (WORK/'validated-result.json').open('x') as f:json.dump(report,f,indent=2);f.write('\n')
print(json.dumps({'status':report['status'],'module_count':report['module_count'],'artifacts':report['artifacts']},indent=2))
