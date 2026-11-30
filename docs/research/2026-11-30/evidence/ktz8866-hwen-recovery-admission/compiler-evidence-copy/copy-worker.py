from pathlib import Path
import base64,datetime,hashlib,json,os,signal,stat,sys,time,traceback
ROOT=Path('/build-hwen-91bf/hwen-control-recovery-01')
OUT=ROOT/'compiler-evidence01'
ROWS=[["kernel-userprogs-public-inputs.json","/home/ezra/tmp/tb371fc-publish-91bf/hwen-userprogs-closure-read01/kernel-userprogs-public-inputs.json",2822526,"b56b790121f73faf4781f0f2e7c4ad3ae2e4fc6639df9f19c039da76860faef6"],["partial-host-result.json","/home/ezra/tmp/tb371fc-publish-91bf/hwen-userprogs-closure-read01/host-result.json",6339,"51735a8ce1ef61d185751b78b08953b63ab3b848e1da646dad0d71aa4cbdb3b2"],["construction-difference-events.jsonl","/home/ezra/tmp/tb371fc-publish-91bf/hwen-userprogs-closure-read02/construction-difference-events.jsonl",2136347,"f72b1431b73f9a22964b2a171c6dabd1dfc5398361f63bb62e07e2a685625ff3"],["worker-terminal.json","/home/ezra/tmp/tb371fc-publish-91bf/hwen-userprogs-closure-read02/worker-terminal.json",58169,"3b7eb0b99e76ea61049da0b12902c28318dec92be3a73f54ff5949ccf0efbb41"],["difference-host-result.json","/home/ezra/tmp/tb371fc-publish-91bf/hwen-userprogs-closure-read02/host-result.json",32866,"05fa842d6cab361c0dda14fff297c4efa05179c66062206d4a6254f8d3f1e524"],["Kbuild","/home/ezra/tmp/tb371fc-publish-91bf/hwen-userprogs-closure-review01/primary-public-source/Kbuild",2573,"339b9ec44fce768d901a27e9e697f8bb5c924508cfd2c578c9fe03c50c3c32cd"],["bpf-Makefile","/home/ezra/tmp/tb371fc-publish-91bf/hwen-userprogs-closure-review01/primary-public-source/kernel/bpf/Makefile",1999,"ae1e87573e14afaf6cf62cbd2c56ed1f2361ad510fae63249c3a6bded873e1fd"]]
KEYS=('st_dev','st_ino','st_mode','st_uid','st_gid','st_nlink','st_size','st_mtime_ns','st_ctime_ns')
def require(ok,msg):
 if not ok:raise RuntimeError(msg)
def now():return datetime.datetime.now(datetime.timezone.utc).isoformat()
def stamp(p):
 s=p.lstat();return {k:getattr(s,k) for k in KEYS}
def alarm(*_):raise TimeoutError('compiler evidence copy deadline')
def put(p,b):
 with p.open('xb') as f:f.write(b);f.flush();os.fsync(f.fileno())
 before=stamp(p)
 require(stat.S_ISREG(before['st_mode']) and before['st_nlink']==1 and before['st_uid']==before['st_gid']==0,'new ordinary root-owned file')
 require(p.read_bytes()==b and stamp(p)==before,'new evidence copy readback or metadata differs')
 return {'path':str(p),'bytes':len(b),'sha256':hashlib.sha256(b).hexdigest(),'stat':before}
signal.signal(signal.SIGALRM,alarm);signal.alarm(120)
started=time.monotonic();os.umask(0o077)
require(os.geteuid()==0 and ROOT.resolve(strict=True)==ROOT,'fixed control namespace')
s=stamp(ROOT);require([s[k] for k in ('st_dev','st_ino','st_mode','st_uid','st_gid')]==[113,21981681,16832,0,0],'control root stable identity')
require(len(sys.argv)==2 and len(sys.argv[1])==64 and not os.path.lexists(OUT),'fresh exact-copy target')
raw=sys.stdin.buffer.read(8*1024**2+1)
require(len(raw)<=8*1024**2 and hashlib.sha256(raw).hexdigest()==sys.argv[1],'pinned bounded copy transport')
request=json.loads(raw)
require(type(request) is dict and request.get('schema')=='tb371fc-compiler-public-evidence-copy-transport-v1','copy transport schema')
items=request.get('files');require(type(items) is list and len(items)==7,'seven public originals only')
checked=[]
for item,(name,source,size,want) in zip(items,ROWS):
 require(item['name']==name and item['source']['path']==source and item['source']['bytes']==size and item['source']['sha256']==want,'fixed original identity')
 ss=item['source']['stat']
 require(type(ss) is dict and set(ss)==set(KEYS) and all(type(ss[k]) is int for k in KEYS) and stat.S_ISREG(ss['st_mode']) and ss['st_nlink']==1 and ss['st_size']==size,'host original metadata must remain current host metadata')
 b=base64.b64decode(item['raw_base64'],validate=True)
 require(len(b)==size and hashlib.sha256(b).hexdigest()==want,'copy bytes differ')
 checked.append((name,item['source'],b))
OUT.mkdir(mode=0o700)
record={'schema':'tb371fc-hwen-compiler-public-evidence-copy-v1','started_utc':now(),'complete':False,'passed':False,'files':[],'transport_sha256':sys.argv[1],'compiler_validator_executed':False,'compiler_closure_created':False,'recovery_manifest_created':False,'producer_or_outer_modified':False,'build_or_guest_executed':False,'private_key_read':False,'old_namespace_recreated':False,'historical_inode_reproduced':False}
try:
 for name,source,b in checked:
  row=put(OUT/name,b);record['files'].append({'host_original':source,'actual_copy':row})
 require(sum(r['actual_copy']['bytes'] for r in record['files'])==5060819,'exact copied byte total')
 for row in record['files']:
  require(stamp(Path(row['actual_copy']['path']))==row['actual_copy']['stat'],'new public evidence changed after copy')
 record.update(complete=True,passed=True,copied_file_count=7,copied_bytes=5060819,new_copies_final_metadata_equal=True)
except BaseException:record['error']=traceback.format_exc()
finally:
 signal.alarm(0);record.update(finished_utc=now(),elapsed_seconds=time.monotonic()-started)
 b=(json.dumps(record,sort_keys=True,indent=2)+'\n').encode()
 ident=put(OUT/'copy-result.json',b)
 print(json.dumps({'passed':record['passed'],'complete':record['complete'],'copied_file_count':record.get('copied_file_count'),'copied_bytes':record.get('copied_bytes'),'result':{k:ident[k] for k in ('path','bytes','sha256')},'error':record.get('error')},sort_keys=True))
raise SystemExit(0 if record['passed'] else 1)
