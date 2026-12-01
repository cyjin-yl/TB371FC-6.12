#!/usr/bin/env python3
"""One fixed-C1 inventory-based read-only complement; original01 remains failed."""
from pathlib import Path
import argparse,base64,datetime,hashlib,json,os,re,signal,stat,subprocess,time,traceback
ROOT=Path("/home/ezra/tmp/tb371fc-publish-91bf")
SELF=ROOT/"hwen-userprogs-closure-read02.py"
OUT=ROOT/"hwen-userprogs-closure-read02"
PREFIX=["sudo","-n","/usr/sbin/pct","exec","102","--"]
CONTAINER_ID="c1b39497c162b3d43f2dad1f85ccc8627f88f91df7a4d76def482143178176d9"
CONTAINER_NAME="/tb371fc-build-ssd-20261123"
IMAGE="sha256:ec92d6b34c6a7e6372d87dc9ef2fd6e8ca8125353fe7d033c676f51cf923a13b"
EXPECTED_PID=2043602
EXPECTED_STARTED_AT="2026-11-25T18:00:08.385204118Z"
SOURCE_ROOT="/build-hwen-91bf/r7-rpmh-clock-display-hwen-91bf-01/linux"
CONFIG_PATH="/build-hwen-91bf/r7-rpmh-clock-display-hwen-91bf-01/out/.config"
PRIOR_PATH=ROOT/"hwen-userprogs-closure-read01/kernel-userprogs-public-inputs.json"
PRIOR_BYTES=2822526
PRIOR_SHA="b56b790121f73faf4781f0f2e7c4ad3ae2e4fc6639df9f19c039da76860faef6"
PRIOR_HOST=ROOT/"hwen-userprogs-closure-read01/host-result.json"
PRIOR_HOST_BYTES=6339
PRIOR_HOST_SHA="51735a8ce1ef61d185751b78b08953b63ab3b848e1da646dad0d71aa4cbdb3b2"
INVENTORY_SHA="7a6c83e1e86291a0377a0cf6d5d9725a97fa0221d4c96c957bb4d6c8a50a6105"
STAT_KEYS=("st_dev","st_ino","st_mode","st_uid","st_gid","st_nlink","st_size","st_mtime_ns","st_ctime_ns")
INSPECT_FORMAT='{"Id":{{json .Id}},"Name":{{json .Name}},"Image":{{json .Image}},"State":{"Running":{{json .State.Running}},"Status":{{json .State.Status}},"Pid":{{json .State.Pid}},"StartedAt":{{json .State.StartedAt}}},"Mounts":{{json .Mounts}}}'
HOST_SECONDS=2100
STREAM_LIMIT=48*1024**2
JOB_TEMPLATE="\"\"\"Read only the inventory-pinned construction-file difference; never walk or build.\"\"\"\nfrom pathlib import Path\nimport base64,datetime,hashlib,json,os,re,signal,stat,sys,time,traceback\nROOT=Path(\"/build-hwen-91bf/r7-rpmh-clock-display-hwen-91bf-01/linux\")\nINVENTORY=Path(\"/build-hwen-91bf/r7-rpmh-clock-display-hwen-91bf-01/source-inventory.json\")\nINVENTORY_BYTES=17407395\nINVENTORY_SHA=\"7a6c83e1e86291a0377a0cf6d5d9725a97fa0221d4c96c957bb4d6c8a50a6105\"\nPRIOR=json.loads(__PRIOR_LITERAL__)\nSTAT_KEYS=(\"st_dev\",\"st_ino\",\"st_mode\",\"st_uid\",\"st_gid\",\"st_nlink\",\"st_size\",\"st_mtime_ns\",\"st_ctime_ns\")\nFILE_LIMIT=256*1024\nTOTAL_LIMIT=32*1024**2\nENTRY_LIMIT=120000\nFILE_COUNT_LIMIT=10000\nOUTPUT_LIMIT=48*1024**2\nWORK_SECONDS=1790\nHARD_SECONDS=1800\nSTART=time.monotonic()\nDEADLINE=START+WORK_SECONDS\nwritten=0\nevent_number=0\ndone=[]\nremaining=[]\nselected=[]\nsymlinks=[]\nprior_paths=set()\nread_bytes=0\ncurrent_path=None\ninventory_id=None\ninventory_before=None\n\ndef require(ok,message):\n    if not ok:raise RuntimeError(message)\n\ndef stamp(path):\n    st=Path(path).lstat()\n    return {k:getattr(st,k) for k in STAT_KEYS}\n\ndef budget():\n    require(time.monotonic()<DEADLINE,\"construction-difference working deadline reached\")\n\ndef alarm_handler(number,frame):\n    raise TimeoutError(\"construction-difference hard 1800-second deadline\")\n\ndef emit(kind,value,*,terminal=False):\n    global written,event_number\n    event={\"schema\":\"tb371fc-userprogs-difference-stream-v1\",\"event\":event_number,\"kind\":kind,**value}\n    raw=(json.dumps(event,sort_keys=True,ensure_ascii=True)+\"\\n\").encode()\n    reserve=0 if terminal else 4*1024**2\n    require(written+len(raw)<=OUTPUT_LIMIT-reserve,\"bounded progress stream output limit\")\n    sys.stdout.buffer.write(raw);sys.stdout.buffer.flush()\n    written+=len(raw);event_number+=1\n\ndef read_public(path,expected_size,expected_sha,limit):\n    global read_bytes\n    budget()\n    require(path.is_absolute() and path.resolve(strict=True)==path,\"canonical fixed input required\")\n    before=stamp(path)\n    require(stat.S_ISREG(before[\"st_mode\"]) and before[\"st_nlink\"]==1\n            and before[\"st_size\"]==expected_size and 0<=expected_size<=limit,\"ordinary bounded input identity required\")\n    require(read_bytes+expected_size<=TOTAL_LIMIT,\"cumulative bytes would exceed 32MiB\")\n    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW)\n    with os.fdopen(fd,\"rb\") as f:\n        begin={k:getattr(os.fstat(f.fileno()),k) for k in STAT_KEYS}\n        require(begin==before,\"input changed while opening\")\n        raw=f.read(expected_size+1)\n        finish={k:getattr(os.fstat(f.fileno()),k) for k in STAT_KEYS}\n    after=stamp(path)\n    require(begin==finish==after==before and len(raw)==expected_size,\"input changed while reading\")\n    digest=hashlib.sha256(raw).hexdigest()\n    require(digest==expected_sha,\"inventory-pinned input digest mismatch\")\n    read_bytes+=len(raw)\n    return raw,{\"path\":str(path),\"bytes\":len(raw),\"sha256\":digest,\"stat_before\":before,\"stat_after\":after}\n\ndef file_row(row):\n    require(type(row) is dict and set(row)=={\"type\",\"executable\",\"bytes\",\"sha256\"}\n            and row[\"type\"]==\"file\" and type(row[\"executable\"]) is bool\n            and type(row[\"bytes\"]) is int and row[\"bytes\"]>=0\n            and type(row[\"sha256\"]) is str and re.fullmatch(\"[0-9a-f]{64}\",row[\"sha256\"]),\n            \"exact regular inventory row required\")\n    return row\n\nsignal.signal(signal.SIGALRM,alarm_handler)\nsignal.alarm(HARD_SECONDS)\nerror=None\ncomplete=False\nstarted_utc=datetime.datetime.now(datetime.timezone.utc).isoformat()\ntry:\n    require(ROOT.resolve(strict=True)==ROOT and stat.S_ISDIR(ROOT.lstat().st_mode),\"fixed surviving source root differs\")\n    require(PRIOR[\"schema\"]==\"tb371fc-userprogs-prior-partial-set-v1\"\n            and PRIOR[\"attempt_complete\"] is False and PRIOR[\"attempt_passed\"] is False\n            and PRIOR[\"capture\"]=={\"bytes\":2822526,\"sha256\":\"b56b790121f73faf4781f0f2e7c4ad3ae2e4fc6639df9f19c039da76860faef6\"}\n            and PRIOR[\"config\"]=={\"bytes\":223595,\"sha256\":\"db7c3c966f87f03a21664282ec2dd284ec53a2d8c5612df97b3e3090e1109381\"}\n            and len(PRIOR[\"construction_files\"])==1702,\"exact failed01 public prior input set required\")\n    raw,inventory_id=read_public(INVENTORY,INVENTORY_BYTES,INVENTORY_SHA,INVENTORY_BYTES)\n    inventory_before=inventory_id[\"stat_before\"]\n    inventory=json.loads(raw)\n    require(type(inventory) is dict and 0<len(inventory)<=ENTRY_LIMIT,\"flat bounded source inventory required\")\n    for relative,row in inventory.items():\n        require(type(relative) is str and not Path(relative).is_absolute()\n                and \"..\" not in Path(relative).parts and type(row) is dict,\"unsafe inventory metadata path\")\n        if Path(relative).name not in (\"Makefile\",\"Kbuild\"):continue\n        if row.get(\"type\")==\"file\":\n            file_row(row)\n            require(row[\"bytes\"]<=FILE_LIMIT,\"construction input exceeds 256KiB\")\n            selected.append({\"relative_path\":relative,\"inventory_row\":row})\n        elif row.get(\"type\")==\"symlink\":\n            symlinks.append({\"relative_path\":relative,\"inventory_row\":row})\n        else:\n            raise RuntimeError(\"same-basename entry has unexpected inventory type\")\n    selected.sort(key=lambda r:r[\"relative_path\"])\n    symlinks.sort(key=lambda r:r[\"relative_path\"])\n    require(len(selected)<=FILE_COUNT_LIMIT,\"regular construction queue exceeds 10000 files\")\n    for prior in PRIOR[\"construction_files\"]:\n        relative=prior[\"relative_path\"]\n        require(relative not in prior_paths and relative in inventory,\"prior path missing/duplicated in complete inventory\")\n        row=file_row(inventory[relative])\n        require(row==prior[\"inventory_row\"],\"failed01 read bytes differ from pinned complete inventory\")\n        require(Path(relative).name in (\"Makefile\",\"Kbuild\") or relative==\"scripts/Makefile.clang\",\n                \"prior constructed path outside approved scope\")\n        prior_paths.add(relative)\n    remaining=[r for r in selected if r[\"relative_path\"] not in prior_paths]\n    require(read_bytes+sum(r[\"inventory_row\"][\"bytes\"] for r in remaining)<=TOTAL_LIMIT,\n            \"inventory plus full remaining queue would exceed 32MiB\")\n    queue={\"source_root\":str(ROOT),\"inventory\":inventory_id,\"inventory_entries\":len(inventory),\n           \"selected_regular\":selected,\"same_basename_symlinks\":symlinks,\n           \"prior_partial_capture\":PRIOR[\"capture\"],\"prior_construction_file_count\":len(prior_paths),\n           \"prior_regular_selected_count\":sum(r[\"relative_path\"] in prior_paths for r in selected),\n           \"prior_attempt_relabelled_success\":False,\"prior_files_reopened\":False,\n           \"remaining_regular\":remaining,\"remaining_count\":len(remaining),\n           \"remaining_expected_bytes\":sum(r[\"inventory_row\"][\"bytes\"] for r in remaining),\n           \"walk_performed\":False,\"source_code_c_h_or_private_payload_read\":False,\n           \"limits\":{\"working_seconds\":WORK_SECONDS,\"hard_seconds\":HARD_SECONDS,\n                     \"file_bytes\":FILE_LIMIT,\"total_bytes\":TOTAL_LIMIT,\"entries\":ENTRY_LIMIT,\n                     \"files\":FILE_COUNT_LIMIT,\"output_bytes\":OUTPUT_LIMIT}}\n    emit(\"queue\",queue)\n    for index,item in enumerate(remaining):\n        budget()\n        current_path=item[\"relative_path\"]\n        row=item[\"inventory_row\"]\n        path=ROOT/current_path\n        require(path.name in (\"Makefile\",\"Kbuild\"),\"only remaining construction basenames admitted\")\n        data,identity=read_public(path,row[\"bytes\"],row[\"sha256\"],FILE_LIMIT)\n        require(bool(identity[\"stat_before\"][\"st_mode\"] & 0o111)==row[\"executable\"],\"executable mode differs from inventory\")\n        result={\"index\":index,\"relative_path\":current_path,\"identity\":identity,\"matched_userprogs\":b\"userprogs\" in data}\n        if result[\"matched_userprogs\"]:\n            result[\"matched_lines\"]=[{\"line\":n,\"text\":line.decode(\"utf8\",errors=\"backslashreplace\")}\n                                     for n,line in enumerate(data.splitlines(),1) if b\"userprogs\" in line]\n            try:\n                text=data.decode(\"utf8\",errors=\"strict\")\n                require(text.encode()==data,\"UTF-8 original roundtrip differs\")\n                result.update(encoding=\"utf-8-original-bytes\",raw_utf8=text)\n            except UnicodeDecodeError:\n                result.update(encoding=\"base64-original-bytes\",raw_base64=base64.b64encode(data).decode(\"ascii\"))\n        emit(\"item\",result)\n        done.append(current_path)\n        current_path=None\n    budget()\n    inventory_final=stamp(INVENTORY)\n    require(inventory_final==inventory_before,\"pinned inventory metadata changed before finish\")\n    complete=True\nexcept BaseException:\n    error=traceback.format_exc()\nfinally:\n    elapsed=time.monotonic()-START\n    if elapsed>=HARD_SECONDS:\n        complete=False\n        error=error or \"worker hard time bound exceeded\"\n    done_set=set(done)\n    final={\"complete\":complete,\"passed\":complete and error is None,\"error\":error,\n           \"started_utc\":started_utc,\"finished_utc\":datetime.datetime.now(datetime.timezone.utc).isoformat(),\n           \"elapsed_seconds\":elapsed,\"read_only\":True,\"inventory\":inventory_id,\n           \"inventory_stat_final\":locals().get(\"inventory_final\"),\"read_bytes\":read_bytes,\n           \"completed_paths\":done,\"remaining_unread_paths\":[r[\"relative_path\"] for r in remaining if r[\"relative_path\"] not in done_set],\n           \"current_attempted_path\":current_path,\"selected_regular_count\":len(selected),\n           \"prior_file_count\":len(prior_paths),\"new_completed_count\":len(done),\n           \"same_basename_symlink_count\":len(symlinks),\"walk_performed\":False,\n           \"prior_files_reopened\":False,\"config_reopened\":False,\"project_code_or_subprocess_executed\":False,\n           \"c_h_private_key_or_archive_payload_read\":False,\"prior_attempt_relabelled_success\":False,\n           \"prior_global_final_stat_claimed\":False}\n    try:emit(\"terminal\",final,terminal=True)\n    finally:signal.alarm(0)\nraise SystemExit(0 if complete and error is None else 1)\n"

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
 require(time.monotonic()<HOST_DEADLINE,"host overall 2100-second budget exhausted")
 return min(cap,HOST_DEADLINE-time.monotonic())

def inspect(name):
 raw=run(name,PREFIX+["docker","inspect","--type","container","--format",INSPECT_FORMAT,CONTAINER_ID],
         timeout=remaining_seconds(60))
 require(len(raw)<=256*1024,"bounded fixed-container inspection required")
 v=json.loads(raw)
 require(v.get("Id")==CONTAINER_ID and v.get("Name")==CONTAINER_NAME and v.get("Image")==IMAGE
         and v.get("State",{}).get("Running") is True and v["State"].get("Status")=="running"
         and type(v["State"].get("Pid")) is int and v["State"]["Pid"]==EXPECTED_PID
         and v["State"].get("StartedAt")==EXPECTED_STARTED_AT and type(v.get("Mounts")) is list,
         "fixed C1 instance/name/PID/start/image differs")
 return v

def identity(path,expected_bytes=None,expected_sha=None):
 before=path.lstat()
 require(path.resolve(strict=True)==path and stat.S_ISREG(before.st_mode) and before.st_nlink==1,
         "ordinary single-link public host input required")
 raw=path.read_bytes();after=path.lstat()
 require(all(getattr(before,k)==getattr(after,k) for k in STAT_KEYS),"public host input changed")
 digest=hashlib.sha256(raw).hexdigest()
 if expected_bytes is not None:require(len(raw)==expected_bytes,"public host byte size differs")
 if expected_sha is not None:require(digest==expected_sha,"public host digest differs")
 return raw,{"path":str(path),"bytes":len(raw),"sha256":digest,"stat":{k:getattr(after,k) for k in STAT_KEYS}}

def write_original(path,raw):
 require(not os.path.lexists(path),"preserve unique evidence output")
 with path.open("xb") as f:f.write(raw);f.flush();os.fsync(f.fileno())
 return {"path":str(path),"bytes":len(raw),"sha256":hashlib.sha256(raw).hexdigest()}

def prepare_prior():
 raw,cap_id=identity(PRIOR_PATH,PRIOR_BYTES,PRIOR_SHA)
 host_raw,host_id=identity(PRIOR_HOST,PRIOR_HOST_BYTES,PRIOR_HOST_SHA)
 v=json.loads(raw);h=json.loads(host_raw)
 require(v["complete"] is False and v["passed"] is False and h["complete"] is False
         and h["passed"] is False and v["construction_files_read"]==1702,
         "failed01 must remain explicitly failed")
 require(v["config"]["bytes"]==223595 and v["config"]["sha256"]=="db7c3c966f87f03a21664282ec2dd284ec53a2d8c5612df97b3e3090e1109381",
         "prior config identity differs")
 rows=[]
 for row in v["construction_inputs"]:
  if row["path"]==CONFIG_PATH:continue
  rel=Path(row["path"]).relative_to(SOURCE_ROOT)
  require(str(rel)==row["relative_path"] and ".." not in rel.parts
          and (rel.name in ("Makefile","Kbuild") or str(rel)=="scripts/Makefile.clang"),
          "prior constructor path outside allowed namespace")
  before=row["stat_before"]
  require(set(before)==set(STAT_KEYS) and all(type(n) is int for n in before.values())
          and before==row["stat_after"] and row["bytes"]==before["st_size"],"prior per-read stat differs")
  rows.append({"relative_path":str(rel),"inventory_row":{"type":"file","bytes":row["bytes"],
               "sha256":row["sha256"],"executable":bool(before["st_mode"]&0o111)}})
 require(len(rows)==1702 and len({r["relative_path"] for r in rows})==1702,"prior input closure differs")
 rows.sort(key=lambda r:r["relative_path"])
 packet={"schema":"tb371fc-userprogs-prior-partial-set-v1","attempt_complete":False,"attempt_passed":False,
         "capture":{"bytes":PRIOR_BYTES,"sha256":PRIOR_SHA},
         "config":{"bytes":223595,"sha256":"db7c3c966f87f03a21664282ec2dd284ec53a2d8c5612df97b3e3090e1109381"},
         "construction_files":rows}
 packet_raw=(json.dumps(packet,sort_keys=True,indent=2)+"\n").encode()
 record["prior_input_identities"]={"host":host_id,"capture":cap_id}
 record["prior_read_set"]=write_original(OUT/"prior-read-set.json",packet_raw)
 # Recover only the seven already captured public originals, never reread C1 paths.
 public=OUT/"prior-public-originals";public.mkdir(mode=0o700)
 copied=[]
 for row in v["captured_files"]:
  require(row["encoding"]=="utf-8-original-bytes","unexpected prior public encoding")
  payload=row["raw_utf8"].encode("utf8")
  require(len(payload)==row["bytes"] and hashlib.sha256(payload).hexdigest()==row["sha256"],"prior raw original differs")
  rel=Path("candidate.config") if row["path"]==CONFIG_PATH else Path(row["relative_path"])
  require(not rel.is_absolute() and ".." not in rel.parts,"unsafe prior output path")
  dest=public/rel;dest.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
  copied.append({"original_path":row["path"],"copy":write_original(dest,payload)})
 record["prior_public_copies"]=copied
 require(JOB_TEMPLATE.count("__PRIOR_LITERAL__")==1,"single prior literal slot required")
 job=JOB_TEMPLATE.replace("__PRIOR_LITERAL__",repr(packet_raw.decode("utf8")))
 compile(job,"inventory-construction-difference-worker","exec")
 return packet,job

def parse_stream(raw):
 require(len(raw)<=STREAM_LIMIT,"bounded read-only stream required")
 lines=raw.splitlines()
 events=[]
 for i,line in enumerate(lines):
  e=json.loads(line)
  require(e.get("schema")=="tb371fc-userprogs-difference-stream-v1" and e.get("event")==i,"progress stream framing differs")
  events.append(e)
 require(events,"empty read-only progress stream")
 record["stream_identity"]=write_original(OUT/"construction-difference-events.jsonl",raw)
 queue=next((e for e in events if e["kind"]=="queue"),None)
 terminal=events[-1] if events[-1].get("kind")=="terminal" else None
 items=[e for e in events if e["kind"]=="item"]
 record["stream_summary"]={"queue_present":queue is not None,"terminal_present":terminal is not None,
     "item_count":len(items),"terminal_complete":terminal.get("complete") if terminal else None,
     "terminal_error":terminal.get("error") if terminal else None}
 if queue is not None:
  qraw=(json.dumps(queue,sort_keys=True,indent=2)+"\n").encode()
  record["fixed_queue_identity"]=write_original(OUT/"fixed-construction-queue.json",qraw)
 if terminal is not None:
  traw=(json.dumps(terminal,sort_keys=True,indent=2)+"\n").encode()
  record["terminal_identity"]=write_original(OUT/"worker-terminal.json",traw)
 return queue,items,terminal

def qualify_stream(queue,items,terminal,prior):
 require(queue is not None and terminal is not None and terminal.get("complete") is True
         and terminal.get("passed") is True and terminal.get("error") is None,
         "complete successful difference capture required")
 require(queue["source_root"]==SOURCE_ROOT
         and queue["inventory"]["path"]=="/build-hwen-91bf/r7-rpmh-clock-display-hwen-91bf-01/source-inventory.json"
         and queue["inventory"]["bytes"]==17407395 and queue["inventory"]["sha256"]==INVENTORY_SHA
         and queue["inventory"]["stat_before"]==queue["inventory"]["stat_after"]==terminal["inventory_stat_final"],
         "complete inventory identity/stat differs")
 require(queue["prior_partial_capture"]==prior["capture"] and queue["prior_construction_file_count"]==1702,
         "prior partial lineage differs")
 for flag in ("walk_performed","prior_files_reopened","prior_attempt_relabelled_success"):
  require(queue[flag] is False and terminal[flag] is False,"prohibited continuation behavior")
 require(terminal["c_h_private_key_or_archive_payload_read"] is False
         and terminal["config_reopened"] is False and terminal["project_code_or_subprocess_executed"] is False,
         "forbidden input or execution scope")
 require(type(terminal["elapsed_seconds"]) in (int,float) and 0<=terminal["elapsed_seconds"]<1800
         and terminal["read_bytes"]<=32*1024**2,"worker bounds differ")
 selected=queue["selected_regular"];remaining=queue["remaining_regular"]
 require(terminal["read_bytes"]==17407395+sum(r["inventory_row"]["bytes"] for r in remaining),
         "actual public byte count differs")
 require(len(selected)<=10000 and len(items)==len(remaining)==queue["remaining_count"]
         and terminal["new_completed_count"]==len(items) and terminal["remaining_unread_paths"]==[],
         "exact remaining queue not completed")
 prior_paths={r["relative_path"] for r in prior["construction_files"]}
 require(remaining==[r for r in selected if r["relative_path"] not in prior_paths],"queue is not exact set difference")
 public=OUT/"matched-public-originals";public.mkdir(mode=0o700)
 matches=[]
 for index,(wanted,row) in enumerate(zip(remaining,items)):
  require(row["index"]==index and row["relative_path"]==wanted["relative_path"],"completed item order differs")
  actual=row["identity"];expected=wanted["inventory_row"]
  require(actual["path"]==str(Path(SOURCE_ROOT)/wanted["relative_path"]) and actual["bytes"]==expected["bytes"]
          and actual["sha256"]==expected["sha256"],"completed input differs from exact inventory")
  before=actual["stat_before"]
  require(set(before)==set(STAT_KEYS) and all(type(n) is int for n in before.values())
          and before==actual["stat_after"] and actual["bytes"]==before["st_size"]
          and bool(before["st_mode"]&0o111)==expected["executable"],"per-file full metadata differs")
  if row["matched_userprogs"]:
   data=row["raw_utf8"].encode("utf8") if row["encoding"]=="utf-8-original-bytes" else base64.b64decode(row["raw_base64"],validate=True)
   require(len(data)==actual["bytes"] and hashlib.sha256(data).hexdigest()==actual["sha256"],"matched original bytes differ")
   rel=Path(row["relative_path"]);require(not rel.is_absolute() and ".." not in rel.parts,"unsafe matched output path")
   target=public/rel;target.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
   matches.append({"relative_path":str(rel),"source_identity":actual,"matched_lines":row["matched_lines"],
                   "public_copy":write_original(target,data)})
 require(terminal["completed_paths"]==[r["relative_path"] for r in remaining],"terminal completion list differs")
 record["matched_files"]=matches
 record["combined_scope"]={"selected_regular_count":len(selected),"new_completed":len(items),
       "prior_regular_selected":queue["prior_regular_selected_count"],"prior_attempt_complete":False,
       "same_basename_symlinks":queue["same_basename_symlinks"],"all_selected_regular_bytes_match_inventory":True,
       "whole_source_tree_payload_reverified":False,"prior_files_reopened":False,
       "prior_global_final_stat_claimed":False}
 record["worker_elapsed_seconds"]=terminal["elapsed_seconds"]

def main():
 global record,HOST_DEADLINE
 p=argparse.ArgumentParser(description=__doc__);p.add_argument("--recipe-sha256",required=True);args=p.parse_args()
 require(re.fullmatch("[0-9a-f]{64}",args.recipe_sha256) is not None,"explicit host recipe SHA required")
 require(os.geteuid()==1000 and ROOT.resolve(strict=True)==ROOT and Path(__file__).resolve(strict=True)==SELF,
         "fixed orchestration host namespace required")
 own,own_id=identity(SELF,expected_sha=args.recipe_sha256)
 require(not os.path.lexists(OUT),"preserve unique difference attempt")
 start=time.monotonic();HOST_DEADLINE=start+HOST_SECONDS
 os.umask(0o077);OUT.mkdir(mode=0o700)
 record={"schema":"tb371fc-kernel-userprogs-difference-host-v1","started_utc":now(),
       "recipe":own_id,"commands":[],"complete":False,"passed":False,"read_only":True,
       "host_budget_seconds":HOST_SECONDS,"worker_hard_seconds":1800,"worker_working_seconds":1790,
       "fixed_container_id":CONTAINER_ID,"fixed_name":CONTAINER_NAME,"fixed_pid":EXPECTED_PID,
       "fixed_started_at":EXPECTED_STARTED_AT,"fixed_image":IMAGE,
       "single_docker_exec_requested":True,"commands_retried":False,"prior_attempt_relabelled_success":False,
       "source_or_out_writes":False,"guest_build_make_clang_or_media_started":False,
       "unknown_remote_state_requires_inspection_without_retry":True}
 try:
  save()
  prior,job=prepare_prior()
  record["worker_source"]={"bytes":len(job.encode()),"sha256":hashlib.sha256(job.encode()).hexdigest(),
                          "template_sha256":hashlib.sha256(JOB_TEMPLATE.encode()).hexdigest()}
  save()
  before=inspect("c1-inspect-before");record["instance_before"]=before;save()
  raw=run("construction-difference-read",PREFIX+["docker","exec","-i","-w","/build-hwen-91bf",
       CONTAINER_ID,"python3","-u","-B","-"],input_text=job,timeout=remaining_seconds(1980))
  queue,items,terminal=parse_stream(raw);qualify_stream(queue,items,terminal,prior)
  after=inspect("c1-inspect-after");record["instance_after"]=after
  require(after==before,"fixed C1 instance or mounts changed")
  for key,path in (("capture",PRIOR_PATH),("host",PRIOR_HOST)):
   require(identity(path)[1]==record["prior_input_identities"][key],"original failed01 evidence changed")
  remaining_seconds(1)
  require(len(record["commands"])==3 and all(r.get("child_started") is True and r.get("child_reaped") is True
          and r.get("exit_code")==0 and not r.get("cleanup_error") for r in record["commands"]),
          "actual successful read-only client exit/reap required")
  record.update(complete=True,passed=True)
 except BaseException:
  record["error"]=traceback.format_exc()
  raw_path=OUT/"construction-difference-read.log"
  if "stream_identity" not in record and raw_path.is_file():
   try:parse_stream(raw_path.read_bytes())
   except BaseException as e:record["partial_stream_preservation_error"]=repr(e)
 finally:
  record["elapsed_seconds"]=time.monotonic()-start
  if record["elapsed_seconds"]>=HOST_SECONDS:
   record.update(complete=False,passed=False);record.setdefault("error","host overall time bound exceeded")
  record["finished_utc"]=now();save()
  raw=(OUT/"host-result.json").read_bytes()
  print(json.dumps({"path":str(OUT/"host-result.json"),"bytes":len(raw),"sha256":hashlib.sha256(raw).hexdigest(),
                   "complete":record["complete"],"passed":record["passed"],"error":record.get("error"),
                   "combined_scope":record.get("combined_scope")},sort_keys=True),flush=True)
 return 0 if record["complete"] and record["passed"] and "error" not in record else 1

if __name__=="__main__":raise SystemExit(main())
