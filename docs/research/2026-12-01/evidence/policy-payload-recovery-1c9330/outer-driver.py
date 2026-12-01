import pathlib,subprocess,json,time,os,signal,hashlib,datetime
root=pathlib.Path('/tank/hot/tb371fc-policy-recovery-1c9330-20261201')
def utc():return datetime.datetime.now(datetime.timezone.utc).isoformat()
def save(p,r):
 with p.open('x') as f:json.dump(r,f,sort_keys=True,indent=2);f.write('\n')
argv=['/home/ezra/.omp/agent/bin/agent-heavy','--wait','20','--','docker','exec','-e','LC_ALL=C','-e','LANG=C','-e','PYTHONDONTWRITEBYTECODE=1','tb371fc-policy-recovery-1c9330','nice','-n','10','ionice','-c','2','-n','7','python3','/work/run-recovery001.py']
r={'schema':'tb371fc-policy-recovery-outer-v1','started_utc':utc(),'argv':argv,'outer_pid':os.getpid(),'tmux_session':'tb371fc-policy-1c9330','tmux_host':'doesvm','complete':False,'passed':False,'container_stop_attempted':False}
save(root/'records/outer001-started.json',r)
start=time.monotonic()
with (root/'records/admission-and-driver001.log').open('xb') as log:
 p=subprocess.Popen(argv,stdout=log,stderr=subprocess.STDOUT,start_new_session=True)
 r['child_pid']=p.pid
 try:r['exit_code']=p.wait(timeout=2400)
 except subprocess.TimeoutExpired:
  r['timeout']=True
  inspect=subprocess.run(['docker','inspect','--format','{{.Id}}','tb371fc-policy-recovery-1c9330'],capture_output=True,text=True,timeout=15)
  if inspect.returncode==0 and inspect.stdout.strip()=='62d92dbfe90d4d43ea5a92a8f603f7b5a163f9c64cab7b5e5ef458ea15923b51':
   r['container_stop_attempted']=True
   try:
    stop=subprocess.run(['docker','stop','--time','10','tb371fc-policy-recovery-1c9330'],capture_output=True,text=True,timeout=25)
    r['container_stop']={'exit':stop.returncode,'stdout':stop.stdout,'stderr':stop.stderr}
   except subprocess.TimeoutExpired:r['container_stop']={'timeout':True}
  try:os.killpg(p.pid,signal.SIGTERM)
  except ProcessLookupError:pass
  try:r['exit_code']=p.wait(timeout=8)
  except subprocess.TimeoutExpired:
   os.killpg(p.pid,signal.SIGKILL);r['kill_required']=True;r['exit_code']=p.wait(timeout=8)
 r['child_reaped']=p.returncode is not None
 try:os.killpg(p.pid,0);r['group_absent']=False
 except ProcessLookupError:r['group_absent']=True
 report=root/'records/recovery001-result.json'
 if report.is_file():
  raw=report.read_bytes();obj=json.loads(raw)
  r['inner_result']={'bytes':len(raw),'sha256':hashlib.sha256(raw).hexdigest(),'complete':obj.get('complete'),'passed':obj.get('passed'),'policy_payload_recovered':obj.get('policy_payload_recovered'),'error':obj.get('error')}
 r['passed']=r.get('exit_code')==0 and r.get('child_reaped') and r.get('group_absent') and r.get('inner_result',{}).get('complete') is True and r.get('inner_result',{}).get('passed') is True and not r.get('timeout')
r['complete']=True;r['finished_utc']=utc();r['elapsed_seconds']=time.monotonic()-start
save(root/'records/outer001-result.json',r)
print(json.dumps(r),flush=True)
raise SystemExit(0 if r['passed'] else 1)
