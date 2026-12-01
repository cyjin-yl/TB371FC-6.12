#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Prepare source05 templates for source02; do not bind or start the kernel."""
from pathlib import Path
import ast
import base64
import difflib
import hashlib
import json
import os

B=Path("/build-hwen-ssd-91bf")
ORIGINAL=B/"kernel-source04-preserved-1c9330"
TEMPLATES=B/"kernel-source05-1c9330"
CONTROL=B/"control-source02-1c9330"
PINS={"build_fresh_kernel.py":[20896,"0ef2db945c1a22e480c317fe987d39c848cb17cba413347df26d7e57cac7bc15"],"fresh_profile.py":[29901,"5cadce1496b6a4b449cd232fbb39e01bf4009c3b27b87973a6e9fdc93c3183e6"],"run_fresh_kernel.py":[10204,"51a5e0e32058921b6e09e756d3b100088a3fc3bb0f8f92b954f7bcceecbb9199"],"kernel_runtime.py":[13190,"674b5e1f783da765498cb080a2f2fd49ea78f8912e299cae832672eccf76ac41"],"kernel_outer_runtime.py":[13972,"9c1ddbc2671baa1282dde992bf3b4b30fddf15de6624a8fe5e97167d03391339"],"hwen_recipe_support.py":[9459,"9a030900a6cfa5903c2801b7465ea716b6032e5880b9f2fc434b607e8fc2a81e"],"owned_tree.py":[13904,"5769e81824199956c3cda9d1f6be15a47e97191fabe124dbc648b5e1b378edd6"]}
SUPPLEMENT={
 "verify_module_signatures.py":{"bytes":13706,"sha256":"8e7fb179b500bf13cfadd3843fdb3104a5740005f1cd394f2be8112732ee0082"},
 "verify_module_abi.py":{"bytes":8756,"sha256":"3006bbbe427c512cf118f9fd7ffc9c08ae2957f9f629cab19b6c00a9f0bc7bbb"},
 "public-inputs/kernel.config":{"bytes":223595,"sha256":"db7c3c966f87f03a21664282ec2dd284ec53a2d8c5612df97b3e3090e1109381"},
 "public-inputs/module-paths.json":{"bytes":4104,"sha256":"475a7e0e910618d540c7690eea60c7085e4c725d2c099a3eeda64ec65758eb97"},
}
def require(ok,message):
 if not ok:raise ValueError(message)
def identity(raw):return {"bytes":len(raw),"sha256":hashlib.sha256(raw).hexdigest()}
def read(path,wanted=None):
 raw=path.read_bytes()
 if wanted:require(identity(raw)==wanted,"public bytes differ: "+str(path))
 return raw
def change(text,old,new):
 require(text.count(old)==1,"one exact replacement required: "+old[:100])
 return text.replace(old,new,1)
def write(path,raw):
 with path.open("xb") as stream:stream.write(raw);stream.flush();os.fsync(stream.fileno())
def functions(text):
 tree=ast.parse(text)
 return [ast.dump(n,include_attributes=False) for n in tree.body if isinstance(n,(ast.FunctionDef,ast.ClassDef))]
def main():
 require(os.geteuid()==0 and not os.path.lexists(TEMPLATES),"fresh source05 templates required")
 original={name:read(ORIGINAL/name,{"bytes":v[0],"sha256":v[1]}).decode() for name,v in PINS.items()}
 fixed=dict(original)
 p=fixed["fresh_profile.py"]
 p=change(p,'CONTROL = B / "control"','CONTROL = B / "control-source02-1c9330"\nPUBLIC_CONTROL = B / "control"')
 for old,new in (("kernel-build01","kernel-build02-1c9330"),
                 ("reconstructed-hwen01","reconstructed-hwen02-1c9330"),
                 ("reconstructed-baseline01","reconstructed-baseline02-1c9330"),
                 ("source-reconstruction01","source-reconstruction02-1c9330")):
  require(old in p,"original generation missing");p=p.replace(old,new)
 for role in ('"tool_qualifier":CONTROL/','"provision_receipt":CONTROL/','"tool_host_receipt":CONTROL/'):
  p=change(p,role,role.replace(":CONTROL/",":PUBLIC_CONTROL/"))
 for old,new in (('"tb371fc-hwen-fresh-ssd-kernel-v1"','"tb371fc-hwen-fresh-ssd-kernel-v2"'),
                 ('"r7-native-display-hwen-fresh-ssd-v1"','"r7-native-display-hwen-fresh-ssd-v2"'),
                 ('"tb371fc-hwen-fresh-ssd-build-inputs-v1"','"tb371fc-hwen-fresh-ssd-build-inputs-v2"')):
  p=change(p,old,new)
 fixed["fresh_profile.py"]=p
 fixed["kernel_runtime.py"]=change(fixed["kernel_runtime.py"],
   'WORK=LARGE/"kernel-build01"','WORK=LARGE/"kernel-build02-1c9330"')
 fixed["kernel_runtime.py"]=change(fixed["kernel_runtime.py"],
   'SUPPORT=LARGE/"control/hwen_recipe_support.py"','SUPPORT=LARGE/"control-source02-1c9330/hwen_recipe_support.py"')
 fixed["kernel_outer_runtime.py"]=fixed["kernel_outer_runtime.py"].replace("kernel-build01","kernel-build02-1c9330")
 for name in ("build_fresh_kernel.py","run_fresh_kernel.py"):
  text=fixed[name]
  text=change(text,'Path("/build-hwen-ssd-91bf/control")','Path("/build-hwen-ssd-91bf/control-source02-1c9330")')
  text=change(text,'PROFILE_SHA = "5cadce1496b6a4b449cd232fbb39e01bf4009c3b27b87973a6e9fdc93c3183e6"',
              'PROFILE_SHA = '+repr(identity(fixed["fresh_profile.py"].encode())["sha256"]))
  for kind in ("launch","outer","kernel-qualification"):
   token='"tb371fc-hwen-fresh-ssd-'+kind+'-v1"'
   if token in text:text=text.replace(token,'"tb371fc-hwen-fresh-ssd-'+kind+'-v2"')
  fixed[name]=text
 fixed["build_fresh_kernel.py"]=change(fixed["build_fresh_kernel.py"],
   'RUNTIME_SHA = "674b5e1f783da765498cb080a2f2fd49ea78f8912e299cae832672eccf76ac41"',
   'RUNTIME_SHA = '+repr(identity(fixed["kernel_runtime.py"].encode())["sha256"]))
 fixed["run_fresh_kernel.py"]=change(fixed["run_fresh_kernel.py"],
   'BASE_SHA = "9c1ddbc2671baa1282dde992bf3b4b30fddf15de6624a8fe5e97167d03391339"',
   'BASE_SHA = '+repr(identity(fixed["kernel_outer_runtime.py"].encode())["sha256"]))
 fixed["run_fresh_kernel.py"]=change(fixed["run_fresh_kernel.py"],
   'PRODUCER_UNBOUND_SHA = "0ef2db945c1a22e480c317fe987d39c848cb17cba413347df26d7e57cac7bc15"',
   'PRODUCER_UNBOUND_SHA = '+repr(identity(fixed["build_fresh_kernel.py"].encode())["sha256"]))
 for name,text in fixed.items():
  compile(text,str(TEMPLATES/name),"exec")
  if name in ("kernel_runtime.py","kernel_outer_runtime.py"):
   require(functions(text)==functions(original[name]),"reviewed lifecycle function/class AST changed")
  elif name in ("fresh_profile.py","build_fresh_kernel.py","run_fresh_kernel.py"):
   require(functions(text.replace("-v2","-v1"))==functions(original[name]),
           "gate function/class AST changed beyond exact schema namespace")
 for name in ("hwen_recipe_support.py","owned_tree.py"):
  require(fixed[name]==original[name],"frozen helper bytes changed")
  read(CONTROL/name,identity(original[name].encode()))
 package=read(ORIGINAL/"public-files.json",{"bytes":458219,"sha256":"67238fb2bb1e08a529c6f8850947e74b2086f3f15f877fe61a338ded49a9c102"})
 packet=json.loads(package)
 supplemental={}
 for name,wanted in SUPPLEMENT.items():
  row=packet["files"][name]
  require({k:row[k] for k in ("bytes","sha256")}==wanted,"public package identity differs")
  raw=base64.b64decode(row["base64"],validate=True)
  require(identity(raw)==wanted,"public package payload differs")
  require(not os.path.lexists(CONTROL/name),"retain existing control payload")
  supplemental[name]=raw
 TEMPLATES.mkdir(mode=0o700)
 for name,text in fixed.items():write(TEMPLATES/name,text.encode())
 for name in ("fresh_profile.py","kernel_runtime.py","kernel_outer_runtime.py"):
  write(CONTROL/name,fixed[name].encode())
 (CONTROL/"public-inputs").mkdir(mode=0o700)
 for name,raw in supplemental.items():write(CONTROL/name,raw)
 diff="".join("".join(difflib.unified_diff(original[name].splitlines(True),fixed[name].splitlines(True),
          fromfile="kernel-source04/"+name,tofile="kernel-source05/"+name)) for name in fixed if fixed[name]!=original[name])
 write(TEMPLATES/"kernel-generation02.diff",diff.encode())
 manifest={"schema":"tb371fc-source02-kernel-template-preparation-v1",
   "source_only":True,"kernel_started":False,"bound":False,
   "template_root":str(TEMPLATES),"control_root":str(CONTROL),
   "kernel_work":str(B/"kernel-build02-1c9330"),
   "files":{name:identity(text.encode()) for name,text in fixed.items()},
   "supplemental_public_files":SUPPLEMENT,"original_public_package":identity(package),
   "runtime_functions_and_classes_ast_unchanged":True,
   "gate_functions_and_classes_ast_unchanged_except_schema_version":True,
   "original_source04_preserved":True,"producer_binding_literals_remain_none":True,
   "outer_owned_tree_review_remains_none":True,
   "source_inventory_pins_config_release_84_modules_and_dtb_pins_unchanged":True,
   "diff":identity(diff.encode())}
 write(TEMPLATES/"prepared-source.json",(json.dumps(manifest,sort_keys=True,indent=2)+"\n").encode())
 print(json.dumps(manifest,sort_keys=True))
if __name__=="__main__":main()
