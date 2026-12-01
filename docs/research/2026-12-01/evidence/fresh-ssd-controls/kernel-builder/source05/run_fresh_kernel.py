#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Owned bounded outer for the independent fresh SSD kernel profile."""
from __future__ import annotations
import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import signal
import sys
import time
import traceback

OWNED_TREE_REVIEW = None
PROFILE_SHA = '21a96f1e5addd6c68616a10ad0c1b2659a701c695f8d0c46821aeee6acdbe88d'
BASE_SHA = '8498804aec03dced1850f22ed4bba760334a89913a3f68f3da2029f45bcab854'
PRODUCER_UNBOUND_SHA = 'd1c9a45a281075b7b3ae1e502cebe76c56cfc1150cc854df3c515b52bb38c564'
CONTROL=Path("/build-hwen-ssd-91bf/control-source02-1c9330")
SELF=CONTROL/"run_fresh_kernel.py"
PRODUCER=CONTROL/"build_fresh_kernel.py"
sys.dont_write_bytecode=True
if hashlib.sha256((CONTROL/"fresh_profile.py").read_bytes()).hexdigest()!=PROFILE_SHA:
    raise ValueError("fresh profile identity differs")
from fresh_profile import *
public(CONTROL/"kernel_outer_runtime.py",BASE_SHA,1024**2)
public(PATHS["owned_tree"],FIXED["owned_tree"],1024**2)
from kernel_outer_runtime import LaunchBase, utc, process_info, write_new

class Launch(LaunchBase):
    def __init__(self,args):
        self.args=args
        self.started_ns=time.monotonic_ns()
        self.started=self.started_ns/10**9
        self.deadline_ns=self.started_ns+TOTAL_SECONDS*10**9
        self.deadline=self.deadline_ns/10**9
        self.cancelled=None
        self.tracked={}
        self.result_stamp=None
        self.output_claimed=False
        self.terminal_sealed=False
        self.record={"schema":"tb371fc-hwen-fresh-ssd-outer-v2","complete":False,"passed":False,
             "started_utc":utc(),"wrapper_pid":os.getpid(),"child_started":False,
             "child_reaped":False,"exit_code":None,"construction_budget_seconds":TOTAL_SECONDS,
             "owned_cleanup_grace_seconds":10,"owned_kill_grace_seconds":5,"owned_final_wait_seconds":2,
             "guest_executed":False,"full_media_export_executed":False,"private_key_read_by_wrapper":False,
             "available_inputs_unchanged":False}

    def preflight(self):
        require(OWNED_TREE_REVIEW=="retiring-pidfds-v1","actual reviewed owned-tree gate is unbound")
        digest(self.args.producer_sha256); digest(self.args.outer_sha256); digest(self.args.binding_sha256)
        require(Path(__file__).resolve()==SELF and os.geteuid()==0 and os.getpriority(os.PRIO_PROCESS,0)==0,
                "fixed root outer execution context required")
        require(all(os.environ.get(k)==str(B/"tmp") for k in ("TMPDIR","TMP","TEMP")),
                "explicit SSD outer TMPDIR/TMP/TEMP required")
        canonical_dir(B/"tmp")
        unused,self_id=self.read(SELF,self.args.outer_sha256)
        raw,self.producer_id=self.read(PRODUCER,self.args.producer_sha256)
        restored=raw.decode()
        for name,value in (("REVIEWED_OUTER_SHA",self.args.outer_sha256),
                           ("REVIEWED_INPUT_BINDING_SHA",self.args.binding_sha256)):
            expected=name+" = "+repr(value)
            require(restored.count(expected)==1,"producer literal binding differs: "+name)
            restored=restored.replace(expected,name+" = None")
        require(hashlib.sha256(restored.encode()).hexdigest()==PRODUCER_UNBOUND_SHA,
                "only the two reviewed producer literal replacements are allowed")
        self.api=self.load("ssd_fresh_builder",PRODUCER,self.args.producer_sha256)
        self.api.reviewed()
        require(self.api.REVIEWED_OUTER_SHA==self.args.outer_sha256
                and self.api.REVIEWED_INPUT_BINDING_SHA==self.args.binding_sha256,
                "producer reviewed bindings differ")
        for name,wanted in self.api.control_sources(self.args.producer_sha256,self.args.outer_sha256).items():
            unused,current=self.read(CONTROL/name,payload(wanted))
            require(current==wanted,"outer control full descriptor changed")
        self.inputs=Inputs(self.args.binding_sha256)
        self.read(BINDING,self.args.binding_sha256)
        for role,row in self.inputs.rows.items():
            unused,current=self.read(PATHS[role],payload(row),limit=32*1024**2)
            require(current==row,"outer dependency full descriptor changed")
        require(not any(os.path.lexists(p) for p in (WORK,CLAIM,OUTER_RESULT,OUTER_LOG,
                OUTER_RESULT.with_name(OUTER_RESULT.name+".writing"))),"fresh exclusive kernel attempt required")
        require(not any(os.path.lexists(OUTER_RESULT.with_name(OUTER_RESULT.name+".terminal-draft-%02d"%n))
                        for n in range(1,4)),"outer terminal drafts already exist")
        self.check(floor=True)
        self.record.update(recipe=identifier(self_id),producer_recipe=identifier(self.producer_id),
             input_qualification=self.inputs.projection(),public_inputs_before=dict(self.tracked))
        return self_id

    def validate_build(self):
        raw,record_id=self.read(WORK/"build-result.json",track=False)
        record=json.loads(raw)
        sig_raw,unused=self.read(WORK/"module-signatures.json",record["offline_signature_result"],track=False)
        abi_raw,unused=self.read(WORK/"module-abi.json",record["offline_abi_result"],track=False)
        validate_artifact_evidence(record,json.loads(sig_raw),json.loads(abi_raw))
        require(record.get("input_qualification")==self.inputs.projection()
                and record.get("recipe")==identifier(self.producer_id)
                and record.get("outer_recipe")==self.record["recipe"]
                and record.get("launch_claim")==self.record["launch_claim"],
                "fresh producer output does not bind this outer")
        require(record.get("control_sources")==self.api.control_sources(
                    self.args.producer_sha256,self.args.outer_sha256),"producer controls changed")
        for name,pin in (("source-inventory.json",SOURCE_ID),("final-source-inventory.json",SOURCE_ID),
                         ("baseline-source-inventory.json",BASE_ID),("retained-source-inventory.json",BASE_ID)):
            self.read(WORK/name,pin,track=False,limit=32*1024**2)
        self.read(WORK/"expected-module-paths.json",MODULE_PATHS_ID,track=False)
        self.read(WORK/"artifacts/kernel.config",CONFIG_ID,track=False)
        cert_raw,unused=self.read(WORK/"artifacts/signing-cert.der",record["new_signing_certificate"],track=False)
        require(hashlib.sha256(cert_raw).hexdigest() not in OLD_CERTS,"fresh cert cohort differs")
        require(record.get("public_inputs_before")==self.inputs.rows==record.get("public_inputs_after"),
                "producer public input stability differs")
        self.inputs.recheck()
        self.api.validate_pidfd_lifecycle(self.record["process_tree"])
        self.record.update(build_receipt=identifier(record_id),phase_count=len(EXPECTED_PHASES))

    def run(self):
        os.umask(0o077)
        def latch(number,unused):
            if not self.terminal_sealed and self.cancelled is None:
                self.cancelled=number
        handlers={s:signal.signal(s,latch) for s in (signal.SIGINT,signal.SIGTERM,signal.SIGHUP)}
        try:
            self.preflight()
            claim={"schema":"tb371fc-hwen-fresh-ssd-launch-v2",
                   "producer":identifier(self.producer_id),"outer":self.record["recipe"],
                   "binding_sha256":self.args.binding_sha256,"work":str(WORK),
                   "construction_budget_seconds":TOTAL_SECONDS,"deadline_monotonic_ns":self.deadline_ns,
                   "outer_process":self.api.process_identity(os.getpid()),
                   "input_qualification":self.inputs.projection(),"created_utc":utc()}
            write_new(CLAIM,(json.dumps(claim,sort_keys=True,indent=2)+"\n").encode())
            self.output_claimed=True
            unused,claim_id=self.read(CLAIM,track=False)
            self.record["launch_claim"]=identifier(claim_id)
            argv=self.api.producer_argv(self.args.producer_sha256,self.args.outer_sha256,self.args.binding_sha256)
            self.record["argv"]=argv
            self.checkpoint(first=True)
            self.run_child(argv)
            self.validate_build()
            after={}
            for path,before in self.tracked.items():
                unused,row=self.read(Path(path),payload(before),track=False,limit=32*1024**2)
                require(row==before,"outer tracked public input changed")
                after[path]=row
            self.record.update(public_inputs_after=after,available_inputs_unchanged=True,
                               complete=True,passed=True)
        except BaseException as error:
            self.record.update(complete=False,passed=False,error=repr(error),
                               traceback=traceback.format_exc())
            if not self.output_claimed:
                # Admission failed before this attempt acquired any output.
                print(json.dumps(self.record,sort_keys=True),flush=True)
                return 1
        finally:
            if self.output_claimed:
                if self.result_stamp is None:
                    try:
                        self.checkpoint(first=True)
                    except BaseException as error:
                        self.record.update(complete=False,passed=False,initial_receipt_error=repr(error))
                published=self.publish_terminal() if self.result_stamp is not None else False
            else:
                published=False
            for number,handler in handlers.items():
                signal.signal(number,handler)
        print(json.dumps({"complete":self.record.get("complete"),"passed":self.record.get("passed"),
                          "receipt_published":published,"result":str(OUTER_RESULT)}),flush=True)
        return 0 if published and self.record.get("complete") and self.record.get("passed") else 1

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--producer-sha256",required=True)
    parser.add_argument("--outer-sha256",required=True)
    parser.add_argument("--binding-sha256",required=True)
    return Launch(parser.parse_args()).run()

if __name__=="__main__":
    raise SystemExit(main())
