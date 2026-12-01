#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Bind the reviewed source05 kernel to the actual completed source02 pair."""
from pathlib import Path
import argparse
import hashlib
import importlib.util
import json
import os
import sys

B=Path("/build-hwen-ssd-91bf")
C=B/"control-source02-1c9330"
T=B/"kernel-source05-1c9330"
EXPECTED_TEMPLATE="d1c9a45a281075b7b3ae1e502cebe76c56cfc1150cc854df3c515b52bb38c564"
def require(ok,message):
 if not ok:raise ValueError(message)
def identity(raw):return {"bytes":len(raw),"sha256":hashlib.sha256(raw).hexdigest()}
def read(path,wanted=None):
 raw=path.read_bytes()
 if wanted:require(identity(raw)==wanted,"exact prepared bytes differ: "+str(path))
 return raw
def write(path,raw):
 with path.open("xb") as stream:stream.write(raw);stream.flush();os.fsync(stream.fileno())
def replace_one(text,old,new):
 require(text.count(old)==1,"one exact reviewed literal required")
 return text.replace(old,new,1)
def main():
 os.umask(0o077)
 require(os.geteuid()==0,"container root binding required")
 for name in ("kernel-inputs.json","build_fresh_kernel.py","run_fresh_kernel.py","kernel-binding-result.json"):
  require(not os.path.lexists(C/name),"retain existing kernel binding; no replay")
 manifest=json.loads(read(T/"prepared-source.json"))
 require(manifest["bound"] is False and manifest["kernel_started"] is False
         and manifest["files"]["build_fresh_kernel.py"]["sha256"]==EXPECTED_TEMPLATE,
         "reviewed source05 unbound template required")
 templates={name:read(T/name,wanted) for name,wanted in manifest["files"].items()}
 for name in ("fresh_profile.py","kernel_runtime.py","kernel_outer_runtime.py","hwen_recipe_support.py","owned_tree.py"):
  read(C/name,manifest["files"][name])
 sys.path.insert(0,str(C))
 import fresh_profile as p
 require(p.SCHEMA=="tb371fc-hwen-fresh-ssd-kernel-v2"
         and p.PROFILE=="r7-native-display-hwen-fresh-ssd-v2"
         and p.SOURCE==B/"reconstructed-hwen02-1c9330/linux"
         and p.BASELINE==B/"reconstructed-baseline02-1c9330/linux"
         and p.WORK==B/"kernel-build02-1c9330", "closed source02/kernel02 namespace required")
 rows={role:p.public(path,p.FIXED.get(role),32*1024**2) for role,path in p.PATHS.items()}
 records={role:p.read_json(p.PATHS[role],rows[role])[0] for role in
          ("provision_receipt","tool_receipt","tool_host_receipt","source_receipt","source_outer")}
 tool_api=p.load_public("kernel02_tool_api",p.PATHS["tool_qualifier"],rows["tool_qualifier"])
 source_api=p.load_public("kernel02_source_api",p.PATHS["source_qualifier"],rows["source_qualifier"])
 provision=tool_api.validate_provision(records["provision_receipt"],rows["provision_receipt"])
 tool=tool_api.validate_tools_qualification(records["tool_receipt"],rows["tool_receipt"])
 tool_host=tool_api.validate_tools_host_qualification(records["tool_host_receipt"],records["tool_receipt"],
                                                      rows["tool_host_receipt"],rows["tool_receipt"])
 source=source_api.validate_source_reconstruction(records["source_receipt"],records["source_outer"],
                                                   p.identifier(rows["source_receipt"]))
 require(source["instance"]==tool["instance"]==tool_host["instance"]==provision["instance"],
         "actual original provision/tools/source02 identities do not close")
 binding={"schema":"tb371fc-hwen-fresh-ssd-build-inputs-v2","complete":True,"passed":True,
          "instance":provision["instance"],"ssd_root_identity":provision["ssd_root_identity"],
          "resource_policy":provision["resource_policy"],"inputs":rows,
          "source_qualification":source,"tool_qualification":tool,"tool_host_qualification":tool_host}
 raw=(json.dumps(binding,sort_keys=True,indent=2)+"\n").encode()
 write(p.BINDING,raw)
 binding_id=identity(raw)
 qualified=p.Inputs(binding_id["sha256"])
 outer_text=replace_one(templates["run_fresh_kernel.py"].decode(),
                        "OWNED_TREE_REVIEW = None","OWNED_TREE_REVIEW = "+repr("retiring-pidfds-v1"))
 outer_raw=outer_text.encode();outer_id=identity(outer_raw)
 producer_text=replace_one(templates["build_fresh_kernel.py"].decode(),
                          "REVIEWED_OUTER_SHA = None","REVIEWED_OUTER_SHA = "+repr(outer_id["sha256"]))
 producer_text=replace_one(producer_text,"REVIEWED_INPUT_BINDING_SHA = None",
                          "REVIEWED_INPUT_BINDING_SHA = "+repr(binding_id["sha256"]))
 producer_raw=producer_text.encode();producer_id=identity(producer_raw)
 compile(outer_text,str(C/"run_fresh_kernel.py"),"exec")
 compile(producer_text,str(C/"build_fresh_kernel.py"),"exec")
 write(C/"run_fresh_kernel.py",outer_raw)
 write(C/"build_fresh_kernel.py",producer_raw)
 for name in ("TMPDIR","TMP","TEMP"):os.environ[name]=str(B/"tmp")
 import run_fresh_kernel as outer
 args=argparse.Namespace(producer_sha256=producer_id["sha256"],outer_sha256=outer_id["sha256"],
                         binding_sha256=binding_id["sha256"])
 launch=outer.Launch(args);launch.preflight()
 require(not any(os.path.lexists(path) for path in (p.WORK,p.CLAIM,p.OUTER_RESULT,p.OUTER_LOG)),
         "read-only kernel preflight unexpectedly acquired output")
 proof={"schema":"tb371fc-source02-kernel02-binding-v1","complete":True,"passed":True,
        "kernel_started":False,"kernel_output_claimed":False,"read_only_outer_preflight_passed":True,
        "actual_source_qualifier_invoked":True,"actual_tools_qualifiers_invoked":True,
        "source02_producer_receipt":p.identifier(rows["source_receipt"]),
        "source02_outer_receipt":p.identifier(rows["source_outer"]),
        "template":manifest["files"]["build_fresh_kernel.py"],
        "bound_producer":{"path":str(C/"build_fresh_kernel.py"),**producer_id},
        "bound_outer":{"path":str(C/"run_fresh_kernel.py"),**outer_id},
        "binding":{"path":str(p.BINDING),**binding_id},"instance":binding["instance"],
        "closed_role_count":len(rows),"input_qualification":qualified.projection(),
        "launch_argv":["python3","-u","-B",str(C/"run_fresh_kernel.py"),
                       "--producer-sha256",producer_id["sha256"],
                       "--outer-sha256",outer_id["sha256"],"--binding-sha256",binding_id["sha256"]],
        "outer_environment":{name:str(B/"tmp") for name in ("TMPDIR","TMP","TEMP")},
        "source04_and_original_source01_preserved":True,
        "only_two_producer_literals_bound":True,"only_outer_owned_tree_review_literal_bound":True}
 write(C/"kernel-binding-result.json",(json.dumps(proof,sort_keys=True,indent=2)+"\n").encode())
 print(json.dumps({k:proof[k] for k in ("complete","passed","kernel_started","read_only_outer_preflight_passed",
                                       "bound_producer","bound_outer","binding","source02_producer_receipt",
                                       "source02_outer_receipt","closed_role_count","instance")},sort_keys=True))
if __name__=="__main__":main()
