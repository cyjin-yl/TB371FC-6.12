#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Execute the fixed source-only recipe under its reviewed bounded outer."""
from __future__ import annotations
import argparse,hashlib,json,math,os,stat,sys,time
from pathlib import Path

# Verify the fixed shared component bytes before importing local Python code.
_component_root=Path("/build-hwen-ssd-91bf/control")
_component_pins=[('source_profile.py', 3265, '72d6e7e590af0604e0ec122173272e1e72c3eb2f46c9ccf5b071fdc5494482f2'), ('source_runtime.py', 14494, '9bab5d3e7ba91dcc1384ab9cc01e068b4d7c147e4c1853447c1bf2c3de8ee732'), ('hwen_recipe_support.py', 9459, '9a030900a6cfa5903c2801b7465ea716b6032e5880b9f2fc434b607e8fc2a81e'), ('source_contract.py', 25888, '9d5c3b03cbe5fc9f548b23d683a16c8b2c7d80abe9eaf5673963b61ee8b0523e'), ('source_outer_runtime.py', 15439, '77111b8f8807eec3021a319b7e01b0125d138f491bf5b92f49d7a0c0ad84d2e3'), ('owned_tree.py', 13904, '5769e81824199956c3cda9d1f6be15a47e97191fabe124dbc648b5e1b378edd6')]
for _name,_size,_sha in _component_pins:
    _raw=(_component_root/_name).read_bytes()
    if len(_raw)!=_size or hashlib.sha256(_raw).hexdigest()!=_sha:
        raise ValueError("reviewed source component differs: "+_name)

from source_contract import *
from source_runtime import ContinuationRunner,publish_producer

def admit_launch(args):
    require(Path(__file__).resolve(strict=True)==SELF and os.geteuid()==0,
            "source producer must run at its fixed new SSD path as container root")
    for name in ("recipe_sha256","wrapper_sha256","binding_sha256","launch_sha256"):
        digest(getattr(args,name))
    raw,claim_id=public(CLAIM,args.launch_sha256,limit=65536);claim=json.loads(raw)
    require(claim.get("schema")==CLAIM_SCHEMA
            and claim.get("wrapper_identity")==process_identity(os.getppid())
            and claim.get("recipe_sha256")==args.recipe_sha256
            and claim.get("wrapper_sha256")==args.wrapper_sha256
            and claim.get("binding_sha256")==args.binding_sha256
            and claim.get("work")==str(WORK) and claim.get("candidate_source")==str(CANDIDATE)
            and claim.get("retained_baseline_source")==str(BASELINE)
            and claim.get("budget_seconds")==TOTAL_SECONDS,"dedicated live outer claim differs")
    require(type(claim.get("deadline_monotonic_ns")) is int
            and time.monotonic_ns()<claim["deadline_monotonic_ns"]<=time.monotonic_ns()+TOTAL_SECONDS*10**9,
            "bounded shared source deadline required")
    require(os.getpriority(os.PRIO_PROCESS,0)==10,"producer must run at nice 10")
    for path in (WORK,BASELINE.parent,CANDIDATE.parent,DOWNLOAD):
        require(not os.path.lexists(path),"preserve existing source attempt: "+str(path))
    return claim,receipt_id(claim_id)

def copy_public(step,root):
    source=PUBLIC/step["source"]["path"]
    raw,origin=public(source,payload(step["source"]))
    target=safe_owned(root,step["target"])
    before=stamp(target) if os.path.lexists(target) else None
    require(before is None or stat.S_ISREG(before["st_mode"]),"public source replacement must be ordinary")
    fd=os.open(target,os.O_WRONLY|os.O_CREAT|os.O_TRUNC|os.O_NOFOLLOW,0o644)
    with os.fdopen(fd,"wb") as stream:stream.write(raw);stream.flush();os.fsync(stream.fileno())
    unused,after=public(target,payload(step["source"]))
    return {"source":receipt_id(origin),"target":str(target),"target_before":before,"target_after":after}

def append_public(step,root):
    target=safe_owned(root,step["target"]);raw,before=public(target,limit=1024**2)
    extra=step["text"].encode()
    require(extra.strip() not in raw,"source Makefile line already exists")
    fd=os.open(target,os.O_WRONLY|os.O_APPEND|os.O_NOFOLLOW)
    with os.fdopen(fd,"wb") as stream:
        require(stamp(target)==before["stat"],"append target changed")
        stream.write(extra);stream.flush();os.fsync(stream.fileno())
    after_raw,after=public(target,limit=1024**2)
    require(after_raw==raw+extra,"exact public Makefile append differs")
    return {"target":str(target),"before":before,"after":after,"text":step["text"]}

def verify_copy_worker(args):
    who={"pid":args.producer_pid,"starttime_ticks":args.producer_starttime}
    require(who==process_identity(os.getppid()),"copy worker must belong to the live source producer")
    raw,admission_id=public(WORK/"copy-admission.json",digest(args.admission_sha256),limit=1024**2)
    admission=json.loads(raw)
    require(admission.get("schema")=="tb371fc-hwen-ssd-copy-admission-v1"
            and admission.get("producer_identity")==who and admission.get("source")==str(BASELINE)
            and admission.get("target")==str(CANDIDATE) and admission.get("baseline_inventory")==BASELINE_ID,
            "fixed immutable actual-copy admission differs")
    copied=admission.get("copy_command",{})
    require(copied.get("argv")==["cp","-a","--reflink=auto",str(BASELINE),str(CANDIDATE)]
            and copied.get("name")=="copy-qualified-baseline"
            and copied.get("child_started") is True and copied.get("child_reaped") is True
            and type(copied.get("exit_code")) is int and copied["exit_code"]==0 and "error" not in copied,
            "actual successful copy must precede isolation")
    raw,_=public(CLAIM,admission["launch_sha256"],limit=65536);claim=json.loads(raw)
    require(claim.get("schema")==CLAIM_SCHEMA
            and claim["wrapper_identity"]==process_identity(admission["outer_identity"]["pid"])
            and claim["deadline_monotonic_ns"]==admission["deadline_monotonic_ns"],
            "live bounded outer required for copy isolation")
    raw,_=public(WORK/"baseline-source-inventory.json",BASELINE_ID);inventory=json.loads(raw)
    source_before=stamp(BASELINE);target_before=stamp(CANDIDATE)
    result=isolated_copy(BASELINE,CANDIDATE,inventory)
    require(stamp(BASELINE)==source_before and stamp(CANDIDATE)==target_before
            and process_identity(os.getppid())==who,"copy roots or producer changed during isolation")
    value={"schema":"tb371fc-hwen-ssd-copy-isolation-v1","complete":True,"passed":True,
           "source":str(BASELINE),"target":str(CANDIDATE),"baseline_inventory":BASELINE_ID,
           "inventory_entry_count":len(inventory),**result,"source_root":source_before,
           "target_root":target_before,"admission":receipt_id(admission_id),"finished_utc":utc()}
    write_new_json(WORK/"copy-isolation.json",value)
    print(json.dumps({"passed":True,"inventory_entry_count":len(inventory)}),flush=True)
    return 0

def reconstruct(args):
    started=time.monotonic();claim,claim_id=admit_launch(args)
    binding,tracked,provision,tools=controls(args.recipe_sha256,args.wrapper_sha256,args.binding_sha256)
    WORK.mkdir(mode=0o700);BASELINE.parent.mkdir(mode=0o700);BASELINE.mkdir(mode=0o700)
    CANDIDATE.parent.mkdir(mode=0o700)
    who=process_identity(os.getpid())
    record={"schema":SCHEMA,"complete":False,"passed":False,"started_utc":utc(),"work":str(WORK),
            "candidate_source":str(CANDIDATE),"retained_baseline_source":str(BASELINE),
            "recipe":descriptor(SELF,payload(tracked[str(SELF)])),
            "bounded_outer_recipe":descriptor(OUTER,payload(tracked[str(OUTER)])),
            "source_binding":receipt_id(tracked[str(BINDING)]),"outer_launch":claim_id,
            "producer_identity":who,"outer_identity":claim["wrapper_identity"],
            "deadline_monotonic_ns":claim["deadline_monotonic_ns"],"instance":binding["instance"],
            "provision_receipt":binding["provision_receipt"],"tool_qualification":binding["tool_qualification"],
            "tool_host_qualification":binding["tool_host_qualification"],
            "source_controls_before":tracked,"generation_steps":[],"commands":[],
            "construction_budget_seconds":TOTAL_SECONDS,"space_floor_bytes":SPACE_FLOOR,
            "phase_log_limit_bytes":LOG_LIMIT,"kernel_or_modules_built":False,
            "private_key_read":False,"old_source_or_output_used":False,"guest_executed":False}
    runner=ContinuationRunner(WORK,record,ENV,claim["deadline_monotonic_ns"])
    published=False;baseline_inventory=None
    def run_spec(spec):
        remaining=(claim["deadline_monotonic_ns"]-time.monotonic_ns())/10**9
        require(remaining>0,"shared source deadline expired")
        runner.run(spec["name"],spec["argv"],timeout=min(spec["limit"],remaining),limit=LOG_LIMIT)
    def run_step(number):
        for spec in command_specs(record,number):run_spec(spec)
    runner.install()
    try:
        runner.checkpoint()
        for step in STEPS:
            runner.check();number=step["order"];root=CANDIDATE if number>=28 else BASELINE
            row={"order":number,"operation":step["operation"],"stage":step["stage"],
                 "started_utc":utc(),"passed":False}
            record["generation_steps"].append(row);runner.checkpoint()
            if number==1:
                admission={"schema":"tb371fc-hwen-ssd-download-admission-v1",
                  "producer_identity":who,"outer_identity":claim["wrapper_identity"],
                  "launch_sha256":args.launch_sha256,"deadline_monotonic_ns":claim["deadline_monotonic_ns"],
                  "url":ARCHIVE_URL,"expected_sha256":ARCHIVE_SHA,"destination":str(ARCHIVE)}
                record["download_admission"]=write_new_json(WORK/"download-admission.json",admission)
                specs=command_specs(record,1);run_spec(specs[0])
                raw,download_id=public(DOWNLOAD/"result.json",limit=1024**2);download=json.loads(raw)
                require(download.get("schema")==DOWNLOAD_SCHEMA and download.get("complete") is True
                        and download.get("passed") is True and download.get("expected_sha256")==ARCHIVE_SHA
                        and download.get("header_admission",{}).get("all_members_contained") is True,
                        "complete public download/header admission required")
                require(download["archive"]["path"]==str(ARCHIVE)
                        and payload(download["archive"])=={"bytes":stamp(ARCHIVE)["st_size"],"sha256":ARCHIVE_SHA}
                        and stamp(ARCHIVE)==download["archive"]["stat"],"actual archive changed before extraction")
                record.update(public_download=download,public_download_receipt=receipt_id(download_id))
                run_spec(specs[1])
                require(stamp(ARCHIVE)==download["archive"]["stat"],"archive changed during extraction")
                row["archive"]=receipt_id(download["archive"])
            elif step["operation"]=="copy specified public file":
                row["copy"]=copy_public(step,root)
            elif step["operation"]=="append exact text":
                row["append"]=append_public(step,root)
            elif step["operation"]=="apply specified public patch":
                run_step(number);row["patch"]=descriptor(PUBLIC/step["source"]["path"],payload(step["source"]))
            elif number==24:
                row["panel"]=public(BASELINE/"drivers/gpu/drm/panel/panel-novatek-nt36523.c",step["expected"])[1]
            elif number==26:
                row["mmu"]=public(BASELINE/"arch/arm64/mm/mmu.c",step["mmu"])[1]
                run_step(number)
                raw,inventory_id=public(WORK/"baseline-source-inventory.json",BASELINE_ID)
                baseline_inventory=json.loads(raw)
                record.update(baseline_inventory=receipt_id(inventory_id),baseline_entry_count=len(baseline_inventory),
                              baseline_root_qualified=stamp(BASELINE))
            elif number==27:
                require(baseline_inventory is not None and not os.path.lexists(CANDIDATE),
                        "qualified baseline/fresh candidate required before copy")
                run_spec({"name":"copy-qualified-baseline",
                          "argv":["cp","-a","--reflink=auto",str(BASELINE),str(CANDIDATE)],"limit":PHASE_SECONDS})
                admission={"schema":"tb371fc-hwen-ssd-copy-admission-v1","producer_identity":who,
                  "outer_identity":claim["wrapper_identity"],"launch_sha256":args.launch_sha256,
                  "deadline_monotonic_ns":claim["deadline_monotonic_ns"],"source":str(BASELINE),
                  "target":str(CANDIDATE),"baseline_inventory":BASELINE_ID,"copy_command":record["commands"][-1]}
                record["copy_admission"]=write_new_json(WORK/"copy-admission.json",admission)
                run_spec(command_specs(record,27)[1])
                raw,isolation_id=public(WORK/"copy-isolation.json",limit=1024**2);isolation=json.loads(raw)
                require(isolation.get("schema")=="tb371fc-hwen-ssd-copy-isolation-v1"
                        and isolation.get("complete") is True and isolation.get("passed") is True
                        and isolation.get("source")==str(BASELINE) and isolation.get("target")==str(CANDIDATE)
                        and isolation.get("baseline_inventory")==BASELINE_ID
                        and isolation.get("inventory_entry_count")==len(baseline_inventory)
                        and isolation.get("all_inventory_entries_have_distinct_input_inodes") is True
                        and isolation.get("ordinary_files_with_distinct_input_inodes")
                        ==sum(r["type"]=="file" for r in baseline_inventory.values()),
                        "all baseline entries must have independent candidate inodes")
                record["copy_isolation"]={key:isolation[key] for key in
                    ("inventory_entry_count","ordinary_files_with_distinct_input_inodes",
                     "all_inventory_entries_have_distinct_input_inodes")}
                record["copy_isolation_receipt"]=receipt_id(isolation_id)
            elif number==30:
                run_step(number)
                raw,current=public(WORK/"source-inventory.json",SOURCE_ID);candidate=json.loads(raw)
                record["exact_three_path_delta"]=delta_check(baseline_inventory,candidate)
                raw,retained=public(WORK/"retained-baseline-source-inventory.json",BASELINE_ID)
                require(json.loads(raw)==baseline_inventory,"retained complete baseline changed")
                record.update(source_inventory=receipt_id(current),retained_inventory=receipt_id(retained),
                              candidate_root_stat=stamp(CANDIDATE),baseline_root_stat=stamp(BASELINE))
            else:
                raise ValueError("unsupported fixed public generation step")
            row.update(passed=True,finished_utc=utc());runner.checkpoint()
        unused,after,unused2,unused3=controls(args.recipe_sha256,args.wrapper_sha256,args.binding_sha256)
        record["source_controls_after"]=after
        validate_producer(record,terminal=False);runner.check()
        record.update(complete=True,passed=True)
    except BaseException as error:
        record.update(complete=False,passed=False,error=repr(error))
    finally:
        record["cancelled_signal"]=runner.cancelled
        published=publish_producer(record,runner,started);runner.close()
        print(json.dumps({"schema":SCHEMA,"complete":record["complete"],"passed":record["passed"],
                          "published":published,"result":str(WORK/"result.json"),
                          "error":record.get("error"),"receipt_write_error":record.get("receipt_write_error")}),flush=True)
    return 0 if published and record["passed"] else 1

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("recipe-sha256","wrapper-sha256","binding-sha256","launch-sha256"):
        p.add_argument("--"+name)
    p.add_argument("--worker",choices=["isolation"])
    p.add_argument("--admission-sha256");p.add_argument("--producer-pid",type=int);p.add_argument("--producer-starttime",type=int)
    args=p.parse_args()
    if args.worker:return verify_copy_worker(args)
    return reconstruct(args)
if __name__=="__main__":raise SystemExit(main())
