#!/usr/bin/env python3
"""One fixed-C1 bounded read-only userprogs/config capture. Never retry."""
from pathlib import Path
import argparse,base64,datetime,hashlib,json,os,re,signal,stat,subprocess,time,traceback
ROOT=Path("/home/ezra/tmp/tb371fc-publish-91bf")
SELF=ROOT/"hwen-userprogs-closure-read01.py"
OUT=ROOT/"hwen-userprogs-closure-read01"
PREFIX=["sudo","-n","/usr/sbin/pct","exec","102","--"]
CONTAINER_ID="c1b39497c162b3d43f2dad1f85ccc8627f88f91df7a4d76def482143178176d9"
CONTAINER_NAME="/tb371fc-build-ssd-20261123"
IMAGE="sha256:ec92d6b34c6a7e6372d87dc9ef2fd6e8ca8125353fe7d033c676f51cf923a13b"
EXPECTED_PID=2043602
EXPECTED_STARTED_AT="2026-11-25T18:00:08.385204118Z"
SOURCE_ROOT="/build-hwen-91bf/r7-rpmh-clock-display-hwen-91bf-01/linux"
CONFIG_PATH="/build-hwen-91bf/r7-rpmh-clock-display-hwen-91bf-01/out/.config"
CONFIG_BYTES=223595
CONFIG_SHA="db7c3c966f87f03a21664282ec2dd284ec53a2d8c5612df97b3e3090e1109381"
STAT_KEYS=("st_dev","st_ino","st_mode","st_uid","st_gid","st_nlink","st_size","st_mtime_ns","st_ctime_ns")
INSPECT_FORMAT='{"Id":{{json .Id}},"Name":{{json .Name}},"Image":{{json .Image}},"State":{"Running":{{json .State.Running}},"Status":{{json .State.Status}},"Pid":{{json .State.Pid}},"StartedAt":{{json .State.StartedAt}}},"Mounts":{{json .Mounts}}}'
HOST_SECONDS=900
JOB_OUTPUT_LIMIT=48*1024**2
JOB="\"\"\"One bounded read-only scan of public construction metadata; no build execution.\"\"\"\nfrom pathlib import Path\nimport base64,datetime,hashlib,json,os,re,signal,stat,sys,time,traceback\nROOT=Path(\"/build-hwen-91bf/r7-rpmh-clock-display-hwen-91bf-01/linux\")\nCONFIG=Path(\"/build-hwen-91bf/r7-rpmh-clock-display-hwen-91bf-01/out/.config\")\nCONFIG_BYTES=223595\nCONFIG_SHA=\"db7c3c966f87f03a21664282ec2dd284ec53a2d8c5612df97b3e3090e1109381\"\nEXPLICIT=(\"samples/Makefile\",\"kernel/bpf/preload/Makefile\",\"kernel/Makefile\",\n          \"arch/arm64/kernel/vdso/Makefile\",\"arch/arm64/kernel/vdso32/Makefile\",\n          \"scripts/Makefile.clang\")\nSTAT_KEYS=(\"st_dev\",\"st_ino\",\"st_mode\",\"st_uid\",\"st_gid\",\"st_nlink\",\"st_size\",\"st_mtime_ns\",\"st_ctime_ns\")\nFILE_LIMIT=256*1024\nTOTAL_LIMIT=32*1024**2\nENTRY_LIMIT=120000\nFILE_COUNT_LIMIT=10000\nOUTPUT_LIMIT=48*1024**2\nWORK_SECONDS=590\nHARD_SECONDS=600\nSTART=time.monotonic()\nDEADLINE=START+WORK_SECONDS\nopened={}\nraw_cache={}\nencoded_account=0\nrecord={\"schema\":\"tb371fc-kernel-userprogs-public-closure-read-v1\",\n        \"started_utc\":datetime.datetime.now(datetime.timezone.utc).isoformat(),\n        \"complete\":False,\"passed\":False,\"read_only\":True,\"source_root\":str(ROOT),\n        \"config_path\":str(CONFIG),\"limits\":{\"file_bytes\":FILE_LIMIT,\"all_read_bytes\":TOTAL_LIMIT,\n        \"walk_entries\":ENTRY_LIMIT,\"construction_files\":FILE_COUNT_LIMIT,\n        \"worker_seconds\":HARD_SECONDS,\"working_seconds\":WORK_SECONDS,\n        \"encoded_capture_bytes\":OUTPUT_LIMIT},\n        \"entries_seen\":1,\"directories_seen\":0,\"construction_files_read\":0,\n        \"public_bytes_read\":0,\"scanned_files\":[],\"explicit_entries\":[],\n        \"matched_files\":[],\"captured_files\":[],\"symlink_entries_skipped\":[],\n        \"config\":None,\"construct_files_opened_only_by_basename_or_explicit_entry\":True,\n        \"c_or_h_payloads_read\":False,\"private_key_or_archive_read\":False,\n        \"old_work_path_accessed\":False,\"make_clang_or_other_subprocess_executed\":False,\n        \"symlink_following_enabled\":False,\"process_enumeration_performed\":False}\n\ndef require(ok,message):\n    if not ok:raise RuntimeError(message)\n\ndef stamp(path):\n    value=Path(path).lstat()\n    return {k:getattr(value,k) for k in STAT_KEYS}\n\ndef budget():\n    require(time.monotonic()<DEADLINE,\"read-only scan working deadline reached\")\n    require(record[\"entries_seen\"]<=ENTRY_LIMIT,\"walk entry count exceeded\")\n    require(record[\"construction_files_read\"]<=FILE_COUNT_LIMIT,\"construction file count exceeded\")\n    require(record[\"public_bytes_read\"]<=TOTAL_LIMIT,\"public input byte budget exceeded\")\n\ndef alarm_handler(number,frame):\n    raise TimeoutError(\"read-only worker hard 600-second deadline\")\n\ndef account(value):\n    global encoded_account\n    encoded_account+=len(json.dumps(value,sort_keys=True,ensure_ascii=True).encode())+8\n    require(encoded_account<=OUTPUT_LIMIT-1024**2,\"capture output accounting bound reached\")\n\ndef canonical_regular(path):\n    require(path.is_absolute() and path.resolve(strict=True)==path,\"noncanonical construction input\")\n    value=stamp(path)\n    require(stat.S_ISREG(value[\"st_mode\"]) and value[\"st_nlink\"]==1,\n            \"construction input must be ordinary single-link file\")\n    require(0<value[\"st_size\"]<=FILE_LIMIT,\"individual public file limit exceeded\")\n    return value\n\ndef read_one(path,role):\n    budget()\n    key=str(path)\n    if key in opened:return opened[key],raw_cache[key]\n    if role==\"config\":\n        require(path==CONFIG,\"config path differs\")\n    else:\n        relative=path.relative_to(ROOT)\n        require(\"..\" not in relative.parts and\n                (path.name in (\"Makefile\",\"Kbuild\") or str(relative) in EXPLICIT),\n                \"only authorized construction metadata can be opened\")\n        require(record[\"construction_files_read\"]<FILE_COUNT_LIMIT,\"construction file count limit reached\")\n    before=canonical_regular(path)\n    require(record[\"public_bytes_read\"]+before[\"st_size\"]<=TOTAL_LIMIT,\"cumulative public byte budget would exceed limit\")\n    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW)\n    with os.fdopen(fd,\"rb\") as stream:\n        start={k:getattr(os.fstat(stream.fileno()),k) for k in STAT_KEYS}\n        require(start==before,\"construction input changed during open\")\n        raw=stream.read(before[\"st_size\"]+1)\n        finish={k:getattr(os.fstat(stream.fileno()),k) for k in STAT_KEYS}\n    after=stamp(path)\n    require(start==finish==after==before and len(raw)==before[\"st_size\"],\n            \"construction input bytes or metadata changed during read\")\n    digest=hashlib.sha256(raw).hexdigest()\n    row={\"path\":key,\"relative_path\":None if role==\"config\" else str(path.relative_to(ROOT)),\n         \"role\":role,\"bytes\":len(raw),\"sha256\":digest,\"stat_before\":before,\"stat_after\":after,\n         \"stat_final\":None,\"scan_enumerated\":False,\"matched_userprogs\":b\"userprogs\" in raw}\n    record[\"public_bytes_read\"]+=len(raw)\n    if role!=\"config\":record[\"construction_files_read\"]+=1\n    opened[key]=row;raw_cache[key]=raw\n    account(row)\n    budget()\n    return row,raw\n\ndef keep_raw(row,raw,reason):\n    if any(r[\"path\"]==row[\"path\"] for r in record[\"captured_files\"]):return\n    saved={\"path\":row[\"path\"],\"relative_path\":row[\"relative_path\"],\"bytes\":row[\"bytes\"],\n           \"sha256\":row[\"sha256\"],\"capture_reason\":reason}\n    try:\n        text=raw.decode(\"utf-8\",errors=\"strict\")\n        require(text.encode(\"utf-8\")==raw,\"public UTF-8 roundtrip differs\")\n        saved.update(encoding=\"utf-8-original-bytes\",raw_utf8=text)\n    except UnicodeDecodeError:\n        saved.update(encoding=\"base64-original-bytes\",raw_base64=base64.b64encode(raw).decode(\"ascii\"))\n    account(saved);record[\"captured_files\"].append(saved)\n\ndef walk_error(error):\n    raise error\n\nsignal.signal(signal.SIGALRM,alarm_handler)\nsignal.alarm(HARD_SECONDS)\ntry:\n    require(ROOT.resolve(strict=True)==ROOT and stat.S_ISDIR(ROOT.lstat().st_mode),\n            \"fixed surviving kernel source root is not a canonical directory\")\n    record[\"root_stat_before\"]=stamp(ROOT)\n    config,raw=read_one(CONFIG,\"config\")\n    require(config[\"bytes\"]==CONFIG_BYTES and config[\"sha256\"]==CONFIG_SHA,\"frozen public config identity differs\")\n    record[\"config\"]=config\n    keep_raw(config,raw,\"fixed-complete-public-config\")\n    for relative in EXPLICIT:\n        budget()\n        path=ROOT/relative\n        wanted={\"relative_path\":relative,\"path\":str(path),\"present\":False}\n        record[\"explicit_entries\"].append(wanted)\n        try:\n            path.lstat()\n        except FileNotFoundError:\n            wanted[\"absence\"]=\"ENOENT\";continue\n        row,data=read_one(path,\"explicit-construction-entry\")\n        wanted.update(present=True,bytes=row[\"bytes\"],sha256=row[\"sha256\"])\n        keep_raw(row,data,\"fixed-explicit-construction-entry\")\n    for current,dirs,files in os.walk(ROOT,topdown=True,onerror=walk_error,followlinks=False):\n        budget()\n        current=Path(current)\n        record[\"directories_seen\"]+=1\n        record[\"entries_seen\"]+=len(dirs)+len(files)\n        budget()\n        kept=[]\n        for name in sorted(dirs):\n            path=current/name\n            info=path.lstat()\n            if stat.S_ISLNK(info.st_mode):\n                item={\"path\":str(path),\"kind\":\"directory-symlink-not-followed\"}\n                account(item);record[\"symlink_entries_skipped\"].append(item)\n            else:\n                require(stat.S_ISDIR(info.st_mode),\"walk directory type changed\")\n                kept.append(name)\n        dirs[:]=kept\n        for name in sorted(files):\n            if name not in (\"Makefile\",\"Kbuild\"):continue\n            budget()\n            path=current/name\n            if stat.S_ISLNK(path.lstat().st_mode):\n                item={\"path\":str(path),\"kind\":\"construction-symlink-not-opened\"}\n                account(item);record[\"symlink_entries_skipped\"].append(item)\n                continue\n            row,data=read_one(path,\"walk-construction-entry\")\n            row[\"scan_enumerated\"]=True\n            record[\"scanned_files\"].append(row)\n            if row[\"matched_userprogs\"]:\n                hits=[]\n                for number,line in enumerate(data.splitlines(),1):\n                    if b\"userprogs\" in line:\n                        hits.append({\"line\":number,\"text\":line.decode(\"utf-8\",errors=\"backslashreplace\")})\n                match={\"path\":str(path),\"relative_path\":str(path.relative_to(ROOT)),\n                       \"bytes\":len(data),\"sha256\":row[\"sha256\"],\"matched_lines\":hits}\n                account(match);record[\"matched_files\"].append(match)\n                keep_raw(row,data,\"userprogs-or-Makefile.userprogs-match\")\n    record[\"construction_inputs\"]=list(opened.values())\n    for path,row in opened.items():\n        budget()\n        row[\"stat_final\"]=stamp(path)\n        require(row[\"stat_final\"]==row[\"stat_before\"],\"construction input changed before capture end\")\n    record[\"root_stat_after\"]=stamp(ROOT)\n    require(record[\"root_stat_after\"]==record[\"root_stat_before\"],\"source root metadata changed during scan\")\n    record[\"complete\"]=True\n    record[\"passed\"]=True\nexcept BaseException:\n    record[\"error\"]=traceback.format_exc()\n    record[\"construction_inputs\"]=list(opened.values())\nfinally:\n    record[\"elapsed_seconds\"]=time.monotonic()-START\n    record[\"finished_utc\"]=datetime.datetime.now(datetime.timezone.utc).isoformat()\n    if record[\"elapsed_seconds\"]>=HARD_SECONDS:\n        record[\"complete\"]=False;record[\"passed\"]=False\n        record.setdefault(\"error\",\"worker hard time bound exceeded\")\n    record[\"matching_construction_file_count\"]=len(record[\"matched_files\"])\n    record[\"captured_file_count\"]=len(record[\"captured_files\"])\n    record[\"opened_input_count\"]=len(opened)\n    output=(json.dumps(record,sort_keys=True,ensure_ascii=True)+\"\\n\").encode()\n    if len(output)>OUTPUT_LIMIT:\n        record={\"schema\":record[\"schema\"],\"complete\":False,\"passed\":False,\n                \"error\":\"encoded capture exceeded bound; full requested capture not produced\",\n                \"encoded_attempt_bytes\":len(output),\"encoded_attempt_sha256\":hashlib.sha256(output).hexdigest(),\n                \"entries_seen\":record[\"entries_seen\"],\"construction_files_read\":record[\"construction_files_read\"],\n                \"public_bytes_read\":record[\"public_bytes_read\"],\"elapsed_seconds\":record[\"elapsed_seconds\"],\n                \"read_only\":True,\"make_clang_or_other_subprocess_executed\":False}\n        output=(json.dumps(record,sort_keys=True)+\"\\n\").encode()\n    sys.stdout.buffer.write(output);sys.stdout.buffer.flush()\n    signal.alarm(0)\nraise SystemExit(0 if record[\"complete\"] and record[\"passed\"] else 1)\n"

def require(ok,message):
 if not ok:raise RuntimeError(message)

def now():return datetime.datetime.now(datetime.timezone.utc).isoformat()

def save():
 raw=(json.dumps(record,sort_keys=True,indent=2)+'\n').encode()
 tmp=OUT/'host-result.json.writing'
 with tmp.open('xb') as f:f.write(raw);f.flush();os.fsync(f.fileno())
 os.replace(tmp,OUT/'host-result.json')

def wait_client(proc,row,timeout):
 event={'called':'Popen.wait','timeout_seconds':timeout}
 row.setdefault('wait_calls',[]).append(event)
 try:code=proc.wait(timeout=timeout)
 except BaseException as error:
  event['error']=repr(error);raise
 event['returned_exit_code']=code
 row.update(exit_code=code,child_reaped=True)
 return code

def signal_client(proc,row,number):
 event={'signal':number}
 row.setdefault('signal_events',[]).append(event)
 if proc.returncode is not None:
  event['result']='skipped-already-reaped';return
 try:os.killpg(proc.pid,number);event['result']='sent'
 except ProcessLookupError:event['result']='group-gone'

def finish_client(proc,row):
 errors=[]
 try:signal_client(proc,row,signal.SIGTERM)
 except BaseException as error:errors.append(repr(error))
 try:wait_client(proc,row,1 if proc.returncode is not None else 5)
 except subprocess.TimeoutExpired:
  try:signal_client(proc,row,signal.SIGKILL)
  except BaseException as error:errors.append(repr(error))
  try:wait_client(proc,row,1)
  except BaseException as error:errors.append(repr(error))
 except BaseException as error:errors.append(repr(error))
 if errors:row['cleanup_error']='; '.join(errors)
 if row.get('child_reaped') is not True:
  row.update(child_reaped=False,exit_code=None)
  row.setdefault('cleanup_error','owned host client was not reaped within bounded waits')

def run(name,argv,*,input_text=None,timeout=45):
 row={'name':name,'argv':argv,'started_utc':now(),'timeout_seconds':timeout,
      'child_started':False,'child_reaped':False,'exit_code':None}
 record['commands'].append(row);save()
 log=OUT/(name+'.log');proc=None;inp=None
 try:
  if input_text is not None:
   input_path=OUT/(name+'.input.py')
   with input_path.open('xb') as f:f.write(input_text.encode());f.flush();os.fsync(f.fileno())
   inp=input_path.open('rb')
  with log.open('xb') as stream:
   proc=subprocess.Popen(argv,stdin=inp if inp is not None else subprocess.DEVNULL,
                         stdout=stream,stderr=subprocess.STDOUT,start_new_session=True)
   row.update(child_started=True,pid=proc.pid);save()
   deadline=time.monotonic()+timeout
   # Polling does the ordinary waitpid without accumulating repeated one-second
   # timeout rows. One explicit bounded Popen.wait confirms the final status.
   while proc.poll() is None:
    if time.monotonic()>=deadline:raise TimeoutError('owned host client deadline exceeded')
    if os.fstat(stream.fileno()).st_size>64*1024**2:raise RuntimeError('host client log exceeded 64 MiB')
    time.sleep(0.2)
   wait_client(proc,row,1)
   stream.flush();os.fsync(stream.fileno())
  require(row['exit_code']==0,'host orchestration command failed: '+name)
  raw=log.read_bytes()
  require(len(raw)<=64*1024**2,'bounded host output required')
  row.update(stdout_bytes=len(raw),stdout_sha256=hashlib.sha256(raw).hexdigest())
  return raw
 except BaseException as error:
  row['error']=repr(error)
  if proc is not None:
   row['remote_state_requires_inspection']=True
   finish_client(proc,row)
  raise
 finally:
  if inp is not None:inp.close()
  row['finished_utc']=now();save()


def remaining_seconds(cap):
 require(time.monotonic()<HOST_DEADLINE,"host overall 900-second budget exhausted")
 return min(cap,HOST_DEADLINE-time.monotonic())

def inspect(name):
 raw=run(name,PREFIX+["docker","inspect","--type","container","--format",INSPECT_FORMAT,CONTAINER_ID],
         timeout=remaining_seconds(90))
 require(len(raw)<=256*1024,"bounded fixed-container inspection required")
 value=json.loads(raw)
 require(value.get("Id")==CONTAINER_ID and value.get("Name")==CONTAINER_NAME
         and value.get("Image")==IMAGE and value.get("State",{}).get("Running") is True
         and value["State"].get("Status")=="running"
         and type(value["State"].get("Pid")) is int and value["State"]["Pid"]==EXPECTED_PID
         and value["State"].get("StartedAt")==EXPECTED_STARTED_AT
         and type(value.get("Mounts")) is list,"fixed C1 instance/name/PID/start/image differs")
 return value

def write_original(path,raw):
 require(not os.path.lexists(path),"preserve existing read-only capture output")
 with path.open("xb") as f:f.write(raw);f.flush();os.fsync(f.fileno())
 return {"path":str(path),"bytes":len(raw),"sha256":hashlib.sha256(raw).hexdigest()}

def stats_ok(value):
 return type(value) is dict and set(value)==set(STAT_KEYS) and all(type(v) is int for v in value.values())

def keep_capture(raw):
 require(len(raw)<=JOB_OUTPUT_LIMIT,"read-only capture exceeds encoded limit")
 value=json.loads(raw)
 if "capture_identity" not in record:
  record["capture_identity"]=write_original(OUT/"kernel-userprogs-public-inputs.json",raw)
 return value

def qualify_capture(value):
 require(value.get("schema")=="tb371fc-kernel-userprogs-public-closure-read-v1"
         and value.get("complete") is True and value.get("passed") is True
         and value.get("read_only") is True and "error" not in value,"public metadata scan incomplete")
 require(value.get("source_root")==SOURCE_ROOT and value.get("config_path")==CONFIG_PATH,
         "read-only scan namespace differs")
 require(type(value.get("elapsed_seconds")) in (int,float) and 0<=value["elapsed_seconds"]<600,
         "worker time bound differs")
 require(type(value.get("entries_seen")) is int and value["entries_seen"]<=120000
         and type(value.get("construction_files_read")) is int and value["construction_files_read"]<=10000
         and type(value.get("public_bytes_read")) is int and value["public_bytes_read"]<=32*1024**2,
         "read-only scan count/byte bounds differ")
 for name in ("c_or_h_payloads_read","private_key_or_archive_read","old_work_path_accessed",
              "make_clang_or_other_subprocess_executed","symlink_following_enabled","process_enumeration_performed"):
  require(value.get(name) is False,"forbidden read or execution scope: "+name)
 require(value["root_stat_before"]==value["root_stat_after"],"root metadata changed")
 inputs=value["construction_inputs"]
 require(len(inputs)==value["construction_files_read"]+1
         and len({r["path"] for r in inputs})==len(inputs),"opened-file closure differs")
 lookup={}
 for row in inputs:
  before=row.get("stat_before")
  require(stats_ok(before) and before==row.get("stat_after")==row.get("stat_final"),
          "captured full nine-field source metadata changed")
  require(type(row.get("bytes")) is int and 0<row["bytes"]<=256*1024
          and re.fullmatch("[0-9a-f]{64}",row.get("sha256","")) is not None
          and row["bytes"]==before["st_size"],"source payload identity malformed")
  path=Path(row["path"])
  if row["path"]==CONFIG_PATH:
   require(row["bytes"]==CONFIG_BYTES and row["sha256"]==CONFIG_SHA,"config changed")
  else:
   rel=path.relative_to(SOURCE_ROOT)
   require(".." not in rel.parts and str(rel)==row["relative_path"]
           and (path.name in ("Makefile","Kbuild") or str(rel)=="scripts/Makefile.clang"),
           "captured file outside construction whitelist")
  lookup[row["path"]]=row
 require(sum(r["bytes"] for r in inputs)==value["public_bytes_read"],"unique bytes count differs")
 require(CONFIG_PATH in lookup and value["config"]==lookup[CONFIG_PATH],"config row closure differs")
 require(len(value["matched_files"])==value["matching_construction_file_count"],"match count differs")
 captures=value["captured_files"]
 require(len(captures)==value["captured_file_count"] and len({r["path"] for r in captures})==len(captures),
         "captured-original set differs")
 require({r["path"] for r in value["matched_files"]}<={r["path"] for r in captures},
         "a matching construction file was not preserved")
 public=OUT/"public-files";public.mkdir(mode=0o700)
 identities=[]
 for saved in captures:
  require(saved["path"] in lookup,"unexpected captured-original path")
  if saved.get("encoding")=="utf-8-original-bytes":payload=saved["raw_utf8"].encode("utf8")
  elif saved.get("encoding")=="base64-original-bytes":payload=base64.b64decode(saved["raw_base64"],validate=True)
  else:raise RuntimeError("unexpected original byte encoding")
  require(len(payload)==saved["bytes"]==lookup[saved["path"]]["bytes"]
          and hashlib.sha256(payload).hexdigest()==saved["sha256"]==lookup[saved["path"]]["sha256"],
          "captured original did not survive transport exactly")
  relative=Path("candidate.config") if saved["path"]==CONFIG_PATH else Path(saved["relative_path"])
  require(not relative.is_absolute() and ".." not in relative.parts,"unsafe public output relative path")
  target=public/relative
  target.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
  current=write_original(target,payload)
  identities.append({"original_path":saved["path"],"original_stat":lookup[saved["path"]]["stat_before"],
                     "public_copy":current,"capture_reason":saved["capture_reason"]})
 manifest={"schema":"tb371fc-kernel-construction-scan-manifest-v1",
           "source_root":SOURCE_ROOT,"scanned_files":value["scanned_files"],
           "construction_inputs":inputs,"explicit_entries":value["explicit_entries"],
           "symlink_entries_skipped":value["symlink_entries_skipped"],
           "entries_seen":value["entries_seen"],"construction_files_read":value["construction_files_read"],
           "public_bytes_read":value["public_bytes_read"],"capture":record["capture_identity"]}
 manifest_raw=(json.dumps(manifest,sort_keys=True,indent=2)+"\n").encode()
 record["scan_manifest"]=write_original(OUT/"construction-scan-manifest.json",manifest_raw)
 record["public_original_copies"]=identities
 record["scan_summary"]={k:value[k] for k in ("entries_seen","directories_seen","construction_files_read",
     "public_bytes_read","matching_construction_file_count","captured_file_count","elapsed_seconds")}
 record["matched_file_identities"]=[{k:r[k] for k in ("path","relative_path","bytes","sha256","matched_lines")}
                                     for r in value["matched_files"]]
 return value

def main():
 global record,HOST_DEADLINE
 parser=argparse.ArgumentParser(description=__doc__)
 parser.add_argument("--recipe-sha256",required=True)
 args=parser.parse_args()
 require(re.fullmatch("[0-9a-f]{64}",args.recipe_sha256) is not None,"explicit host source SHA required")
 require(os.geteuid()==1000 and ROOT.resolve(strict=True)==ROOT
         and Path(__file__).resolve(strict=True)==SELF,"fixed host orchestration namespace required")
 before=SELF.lstat();own=SELF.read_bytes();after=SELF.lstat()
 require(stat.S_ISREG(before.st_mode) and before.st_nlink==1
         and all(getattr(before,k)==getattr(after,k) for k in STAT_KEYS)
         and hashlib.sha256(own).hexdigest()==args.recipe_sha256,"host source identity changed")
 require(not os.path.lexists(OUT),"preserve unique read-only userprogs attempt")
 started=time.monotonic();HOST_DEADLINE=started+HOST_SECONDS
 os.umask(0o077);OUT.mkdir(mode=0o700)
 record={"schema":"tb371fc-kernel-userprogs-public-closure-host-v1","started_utc":now(),
         "recipe":{"path":str(SELF),"bytes":len(own),"sha256":args.recipe_sha256},
         "commands":[],"complete":False,"passed":False,"read_only":True,
         "fixed_container_id":CONTAINER_ID,"fixed_name":CONTAINER_NAME,"fixed_pid":EXPECTED_PID,
         "fixed_started_at":EXPECTED_STARTED_AT,"fixed_image":IMAGE,
         "host_budget_seconds":HOST_SECONDS,"worker_budget_seconds":600,
         "single_docker_exec_requested":True,"commands_retried":False,
         "old_timed_out_actions_replayed":False,
         "source_or_out_writes":False,"guest_build_make_clang_or_media_started":False,
         "unknown_remote_state_requires_inspection_without_retry":True,
         "source_root":SOURCE_ROOT,"config_identity":{"path":CONFIG_PATH,"bytes":CONFIG_BYTES,"sha256":CONFIG_SHA},
         "worker_source":{"bytes":len(JOB.encode()),"sha256":hashlib.sha256(JOB.encode()).hexdigest()}}
 try:
  save()
  first=inspect("c1-inspect-before");record["instance_before"]=first;save()
  raw=run("kernel-userprogs-read",PREFIX+["docker","exec","-i","-w","/build-hwen-91bf",
          CONTAINER_ID,"python3","-u","-B","-"],input_text=JOB,timeout=remaining_seconds(720))
  value=keep_capture(raw);qualify_capture(value);save()
  final=inspect("c1-inspect-after");record["instance_after"]=final
  require(final==first,"fixed C1 instance or mounts changed during scan")
  remaining_seconds(1)
  require(len(record["commands"])==3 and all(r.get("child_started") is True
          and r.get("child_reaped") is True and r.get("exit_code")==0
          and not r.get("cleanup_error") for r in record["commands"]),
          "all read-only host clients must actually exit and reap")
  record.update(complete=True,passed=True)
 except BaseException:
  record["error"]=traceback.format_exc()
  # Preserve an already-produced failed/partial JSON reply without rerunning the job.
  capture_log=OUT/"kernel-userprogs-read.log"
  if "capture_identity" not in record and capture_log.is_file():
   try:keep_capture(capture_log.read_bytes())
   except BaseException as error:record["failed_capture_preservation_error"]=repr(error)
 finally:
  record["elapsed_seconds"]=time.monotonic()-started
  if record["elapsed_seconds"]>=HOST_SECONDS:
   record.update(complete=False,passed=False)
   record.setdefault("error","host overall time bound exceeded")
  record["finished_utc"]=now();save()
  raw=(OUT/"host-result.json").read_bytes()
  print(json.dumps({"host_result":str(OUT/"host-result.json"),"bytes":len(raw),
       "sha256":hashlib.sha256(raw).hexdigest(),"complete":record["complete"],"passed":record["passed"],
       "error":record.get("error"),"scan_summary":record.get("scan_summary")},sort_keys=True),flush=True)
 return 0 if record["complete"] and record["passed"] and "error" not in record else 1

if __name__=="__main__":
 raise SystemExit(main())
