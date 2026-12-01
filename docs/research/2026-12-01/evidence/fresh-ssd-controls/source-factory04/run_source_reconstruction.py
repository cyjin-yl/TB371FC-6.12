#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""One bounded public source reconstruction; never starts a kernel or guest."""
from __future__ import annotations
import argparse,hashlib,json,os,signal,stat,sys,time
from pathlib import Path

# Verify the fixed shared component bytes before importing local Python code.
_component_root=Path("/build-hwen-ssd-91bf/control-source02-1c9330")
_component_pins=[('source_profile.py', 3399, 'c0f4138c9a10478537595f31c67d08f748b70bb14890e3dbf0d130c52ea918b2'), ('source_runtime.py', 14494, '9bab5d3e7ba91dcc1384ab9cc01e068b4d7c147e4c1853447c1bf2c3de8ee732'), ('hwen_recipe_support.py', 9459, '9a030900a6cfa5903c2801b7465ea716b6032e5880b9f2fc434b607e8fc2a81e'), ('source_contract.py', 26865, '07fc8fdc822e0d4c0741c33d98fee69198fa8c6e85ceb865b2ab72b685b0c22b'), ('source_outer_runtime.py', 15439, '77111b8f8807eec3021a319b7e01b0125d138f491bf5b92f49d7a0c0ad84d2e3'), ('owned_tree.py', 13904, '5769e81824199956c3cda9d1f6be15a47e97191fabe124dbc648b5e1b378edd6')]
for _name,_size,_sha in _component_pins:
    _raw=(_component_root/_name).read_bytes()
    if len(_raw)!=_size or hashlib.sha256(_raw).hexdigest()!=_sha:
        raise ValueError("reviewed source component differs: "+_name)

from source_profile import *
import source_contract as p
from source_outer_runtime import Launch as ReviewedLaunch,require,utc,stamp,payload,canonical_dir,write_new,process_info

class Launch(ReviewedLaunch):
    def __init__(self,args):
        super().__init__(args)
        self.record.update(schema=OUTER_SCHEMA,construction_budget_seconds=TOTAL_SECONDS,
                           source_only=True,old_source_or_output_used=False)
        self.record.pop("parent_failed_attempt_preserved",None)

    def preflight(self):
        require(os.geteuid()==0 and Path(__file__).resolve(strict=True)==OUTER,
                "fixed new SSD source outer required")
        require(os.getpriority(os.PRIO_PROCESS,0)==0,"outer starts at nice 0; producer uses explicit nice 10")
        p.digest(self.args.recipe_sha256);p.digest(self.args.wrapper_sha256);p.digest(self.args.binding_sha256)
        self.read(OUTER,self.args.wrapper_sha256);self.read(SELF,self.args.recipe_sha256)
        binding,controls,provision,tools=p.controls(self.args.recipe_sha256,self.args.wrapper_sha256,self.args.binding_sha256)
        self.producer=p;self.binding=binding
        for path,row in controls.items():
            unused,current=self.read(Path(path),payload(row))
            require(current==row,"source-control admission changed")
        paths=[WORK,BASELINE.parent,CANDIDATE.parent,DOWNLOAD,LOG,OUTER_RESULT,CLAIM,
               OUTER_RESULT.with_name(OUTER_RESULT.name+".writing")]
        paths += [OUTER_RESULT.with_name(OUTER_RESULT.name+".terminal-draft-%02d"%n) for n in range(1,4)]
        require(not any(os.path.lexists(path) for path in paths),"fresh source attempt required; preserve prior outputs")
        self.check(floor=True)
        self.record.update(work=str(WORK),candidate_source=str(CANDIDATE),retained_baseline_source=str(BASELINE),
            producer_recipe=p.receipt_id(self.tracked[str(SELF)]),wrapper_recipe=p.receipt_id(self.tracked[str(OUTER)]),
            source_binding=p.receipt_id(self.tracked[str(BINDING)]),instance=binding["instance"],
            provision_receipt=binding["provision_receipt"],tool_qualification=binding["tool_qualification"],
            tool_host_qualification=binding["tool_host_qualification"],
            fd_component=p.descriptor(FD_SOURCE,FD_SOURCE_ID),fd_actual_qualification=p.descriptor(FD_PROOF,FD_PROOF_ID),
            source_before=dict(self.tracked),space_floor_bytes=SPACE_FLOOR,
            full_inventories_delegated_to_frozen_helper=True,expected_generation_steps=30,expected_phase_count=34)

    def validate_media(self):
        # Retain the reviewed method slot: this is source-only qualification.
        self.check(floor=True)
        raw,identity=self.read(WORK/"result.json",track=False);value=json.loads(raw)
        p.validate_producer(value)
        require(value["recipe"]==self.record["producer_recipe"]
                and value["bounded_outer_recipe"]==self.record["wrapper_recipe"]
                and value["source_binding"]==self.record["source_binding"]
                and value["outer_launch"]==self.record["launch_claim"]
                and value["instance"]==self.record["instance"]
                and value["tool_host_qualification"]==self.record["tool_host_qualification"],
                "producer belongs to another source attempt")
        self.read(CLAIM,payload(value["outer_launch"]),track=False)
        baseline_raw,unused=self.read(WORK/"baseline-source-inventory.json",BASELINE_ID,track=False)
        candidate_raw,unused=self.read(WORK/"source-inventory.json",SOURCE_ID,track=False)
        retained_raw,unused=self.read(WORK/"retained-baseline-source-inventory.json",BASELINE_ID,track=False)
        require(baseline_raw==retained_raw,"retained baseline serialization changed")
        require(p.delta_check(json.loads(baseline_raw),json.loads(candidate_raw))==value["exact_three_path_delta"],
                "actual inventory delta differs")
        download_raw,unused=self.read(DOWNLOAD/"result.json",payload(value["public_download_receipt"]),track=False)
        require(json.loads(download_raw)==value["public_download"],"actual download receipt differs")
        require(stamp(ARCHIVE)==value["public_download"]["archive"]["stat"],"qualified public archive metadata changed")
        isolation_raw,unused=self.read(WORK/"copy-isolation.json",payload(value["copy_isolation_receipt"]),track=False)
        isolation=json.loads(isolation_raw)
        require(isolation.get("complete") is True and isolation.get("passed") is True
                and {key:isolation.get(key) for key in value["copy_isolation"]}==value["copy_isolation"],
                "actual inode-isolation receipt differs")
        for name in ("download","copy"):
            self.read(WORK/(name+"-admission.json"),payload(value[name+"_admission"]),track=False)
        canonical_dir(BASELINE);canonical_dir(CANDIDATE)
        require(stamp(BASELINE)==value["baseline_root_stat"] and stamp(CANDIDATE)==value["candidate_root_stat"],
                "constructed root metadata changed")
        p.validate_owned_tree(self.record["process_tree"])
        self.record.update(completed_source_receipt=p.receipt_id(identity),phase_count=len(value["commands"]),
            generation_step_count=len(value["generation_steps"]),reconstruction_contract_validated=True,
            candidate_root_stat=value["candidate_root_stat"],baseline_root_stat=value["baseline_root_stat"],
            kernel_or_modules_built=False,media_constructed=False)

    def run(self):
        handlers={};receipt_written=False
        def cancel(number,unused):
            if not self.terminal_sealed and self.cancelled is None:self.cancelled=number
        for number in (signal.SIGINT,signal.SIGTERM,signal.SIGHUP):handlers[number]=signal.signal(number,cancel)
        try:
            self.preflight();os.umask(0o077)
            owner=process_info(os.getpid())
            claim={"schema":CLAIM_SCHEMA,"wrapper_identity":{k:owner[k] for k in ("pid","starttime_ticks")},
                "started_utc":utc(),"deadline_monotonic_ns":self.deadline_ns,"budget_seconds":TOTAL_SECONDS,
                "recipe_sha256":self.args.recipe_sha256,"wrapper_sha256":self.args.wrapper_sha256,
                "binding_sha256":self.args.binding_sha256,"instance":self.binding["instance"],"work":str(WORK),
                "candidate_source":str(CANDIDATE),"retained_baseline_source":str(BASELINE),
                "source_inventory":SOURCE_ID,"baseline_inventory":BASELINE_ID}
            raw=(json.dumps(claim,sort_keys=True,indent=2)+"\n").encode()
            write_new(CLAIM,raw);self.output_claimed=True
            claim_sha=hashlib.sha256(raw).hexdigest()
            self.record["launch_claim"]={"path":str(CLAIM),"bytes":len(raw),"sha256":claim_sha}
            argv=p.producer_argv(self.args.recipe_sha256,self.args.wrapper_sha256,claim_sha,self.args.binding_sha256)
            self.record["argv"]=argv;self.checkpoint(first=True);self.run_child(argv);self.validate_media()
            after={}
            for path,wanted in self.tracked.items():
                unused,current=self.read(Path(path),payload(wanted),track=False)
                require(current==wanted,"immutable source-control input changed");after[path]=current
            self.record.update(source_after=after,source_before_after_equal=after==self.tracked,
                               source_control_inputs_unchanged=after==self.tracked)
            self.check(floor=True);self.record.update(complete=True,passed=True)
        except BaseException as error:
            self.record.update(complete=False,passed=False,error=repr(error))
        finally:
            if self.output_claimed and "source_after" not in self.record:
                after,errors={},{}
                for path in self.tracked:
                    try:unused,after[path]=self.read(Path(path),track=False,bounded=False)
                    except BaseException as error:errors[path]=repr(error)
                unchanged=not errors and after==self.tracked
                self.record.update(source_after=after,source_before_after_equal=unchanged,
                                   source_control_inputs_unchanged=unchanged)
                if errors:self.record["source_after_errors"]=errors
            child_receipt=WORK/"result.json"
            if self.output_claimed and not self.record["passed"] and os.path.lexists(child_receipt):
                try:
                    raw,info=self.read(child_receipt,track=False,bounded=False);failed=json.loads(raw)
                    self.record["producer_receipt_on_failure"]=info
                    self.record["producer_status_on_failure"]={k:failed.get(k) for k in ("complete","passed","error")}
                except BaseException as error:self.record["failed_producer_receipt_read_error"]=repr(error)
            if self.output_claimed:
                try:
                    if LOG.exists():
                        unused,info=self.read(LOG,track=False,bounded=False,limit=LOG_LIMIT)
                        self.record["log_identity"]=info
                except BaseException as error:
                    self.record.update(complete=False,passed=False,log_identity_error=repr(error))
                    self.record.setdefault("error","outer log identity failed")
                receipt_written=self.publish_terminal()
            else:self.terminal_outcome()
            for number,old in handlers.items():signal.signal(number,old)
            print(json.dumps({"schema":OUTER_SCHEMA,"complete":self.record["complete"],"passed":self.record["passed"],
                "child_started":self.record["child_started"],"exit_code":self.record["exit_code"],
                "child_reaped":self.record["child_reaped"],"already_reaped_ECHILD":self.record.get("already_reaped_ECHILD"),
                "result":str(OUTER_RESULT) if self.output_claimed else None,"receipt_written":receipt_written,
                "error":self.record.get("error"),"receipt_write_error":self.record.get("receipt_write_error")}),flush=True)
        return 0 if self.record["passed"] and receipt_written else 1

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ("recipe-sha256","wrapper-sha256","binding-sha256"):parser.add_argument("--"+name,required=True)
    raise SystemExit(Launch(parser.parse_args()).run())
if __name__=="__main__":main()
