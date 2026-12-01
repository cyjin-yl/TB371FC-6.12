#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Prepare an isolated source02 generation; preserve the complete original v1."""
from pathlib import Path
import ast
import difflib
import hashlib
import json
import os
import stat

B=Path("/build-hwen-ssd-91bf")
OLD=B/"control"
NEW=B/"control-source02-1c9330"
PINS={
 "source_profile.py":(3265,"72d6e7e590af0604e0ec122173272e1e72c3eb2f46c9ccf5b071fdc5494482f2"),
 "source_runtime.py":(14494,"9bab5d3e7ba91dcc1384ab9cc01e068b4d7c147e4c1853447c1bf2c3de8ee732"),
 "source_outer_runtime.py":(15439,"77111b8f8807eec3021a319b7e01b0125d138f491bf5b92f49d7a0c0ad84d2e3"),
 "source_contract.py":(25888,"9d5c3b03cbe5fc9f548b23d683a16c8b2c7d80abe9eaf5673963b61ee8b0523e"),
 "fetch_public_seed.py":(7808,"b657ed59f57cb136ef050440e58d74ccd327aed15fc1170c2faa0743bef2718a"),
 "reconstruct_source.py":(15974,"1f48b03e758e71ed980105c7a68fc88518940b91e6d67686307fd8936131548f"),
 "run_source_reconstruction.py":(11641,"8c4e202e1deb41dfd186e50b1e3c31f4f2a833574df5dce9400abdb84d32122e"),
 "hwen_recipe_support.py":(9459,"9a030900a6cfa5903c2801b7465ea716b6032e5880b9f2fc434b607e8fc2a81e"),
 "build_rpmh_candidate.py":(33925,"de6d56c3db0c8b2c3a31d2ca72de9a0524ebc815a15841918e862aa81202482a"),
 "owned_tree.py":(13904,"5769e81824199956c3cda9d1f6be15a47e97191fabe124dbc648b5e1b378edd6"),
}
EXTRACT_PROGRAM = """from pathlib import Path
import json,os,sys,tarfile
archive=Path(sys.argv[1]);target=Path(sys.argv[2]);parent=target.parent
unpacked=parent/"linux-6.12.114"
if os.path.lexists(target) or os.path.lexists(unpacked):
    raise ValueError("retain existing extraction; a fresh source generation is required")
with tarfile.open(archive) as stream:
    for member in stream.getmembers():
        if not (member.name.startswith("linux-6.12.114/") or
                (member.name=="linux-6.12.114" and member.isdir())):
            raise ValueError("unexpected public archive member")
    stream.extractall(parent,filter="data")
unpacked.rename(target)
link="tools/testing/selftests/powerpc/primitives/asm/asm-compat.h"
actual=os.readlink(target/link)
expected="../../../../../../arch/powerpc/include/asm/asm-compat.h"
if actual!=expected:
    raise ValueError("historical data-filter symlink normalization differs")
print(json.dumps({"filter":"data","source":str(target),"canonical_symlink":{"path":link,"target":actual}}))
"""
def require(ok,message):
 if not ok:raise ValueError(message)
def ident(raw):
 return {"bytes":len(raw),"sha256":hashlib.sha256(raw).hexdigest()}
def read(path,pin=None):
 before=path.lstat()
 require(stat.S_ISREG(before.st_mode) and path.resolve(strict=True)==path,"ordinary canonical public source required")
 raw=path.read_bytes()
 require(path.lstat()==before,"public source changed during read")
 if pin:require(ident(raw)=={"bytes":pin[0],"sha256":pin[1]},"reviewed source differs: "+str(path))
 return raw
def change(text,old,new):
 require(text.count(old)==1,"one exact replacement required: "+old[:100])
 return text.replace(old,new,1)
def write(path,raw):
 with path.open("xb") as out:out.write(raw);out.flush();os.fsync(out.fileno())
def main():
 require(os.geteuid()==0 and not os.path.lexists(NEW),"fresh container control namespace required")
 original={name:read(OLD/name,pin).decode() for name,pin in PINS.items()}
 fixed={name:text for name,text in original.items()}
 p=fixed["source_profile.py"]
 p=change(p,'CONTROL=B/"control"','CONTROL=B/"control-source02-1c9330"\nPUBLIC_CONTROL=B/"control"')
 for old,new in (("source-reconstruction01","source-reconstruction02-1c9330"),
                 ("reconstructed-baseline01","reconstructed-baseline02-1c9330"),
                 ("reconstructed-hwen01","reconstructed-hwen02-1c9330"),
                 ("public-download01","public-download02-1c9330")):
  require(old in p,"missing generation reference");p=p.replace(old,new)
 for token in ('CHAIN=CONTROL/','PUBLIC=CONTROL/','TOOLS=CONTROL/','TOOLS_HOST=CONTROL/',
               'PROVISION=CONTROL/','FD_PROOF=CONTROL/'):
  p=change(p,token,token.replace("=CONTROL/","=PUBLIC_CONTROL/"))
 for kind in ("source-reconstruction","source-reconstruction-outer","source-reconstruction-launch","source-binding"):
  p=change(p,'"tb371fc-hwen-ssd-'+kind+'-v1"','"tb371fc-hwen-ssd-'+kind+'-v2"')
 p=change(p,'"tb371fc-hwen-public-linux-download-v1"','"tb371fc-hwen-public-linux-download-v2"')
 fixed["source_profile.py"]=p
 for name in ("source_contract.py","fetch_public_seed.py","reconstruct_source.py","run_source_reconstruction.py"):
  fixed[name]=change(fixed[name],'_component_root=Path("/build-hwen-ssd-91bf/control")',
                    '_component_root=Path("/build-hwen-ssd-91bf/control-source02-1c9330")')
 c=fixed["source_contract.py"]
 c=change(c,'def command_specs(record,only_order=None):',
          'EXTRACT_PROGRAM='+repr(EXTRACT_PROGRAM)+'\n\ndef command_specs(record,only_order=None):')
 c=change(c,'add("extract-public-seed",["tar","--extract","--xz","--file",ARCHIVE,"--directory",BASELINE,\n                "--strip-components=1","--no-same-owner","--no-same-permissions"],600)',
          'add("extract-public-seed",["python3","-B","-c",EXTRACT_PROGRAM,ARCHIVE,BASELINE],600)')
 fixed["source_contract.py"]=c
 fixed["reconstruct_source.py"]=change(fixed["reconstruct_source.py"],
   'WORK.mkdir(mode=0o700);BASELINE.parent.mkdir(mode=0o700);BASELINE.mkdir(mode=0o700)',
   'WORK.mkdir(mode=0o700);BASELINE.parent.mkdir(mode=0o700)')
 for name in ("source_contract.py","fetch_public_seed.py","reconstruct_source.py","run_source_reconstruction.py"):
  text=fixed[name]
  line=next(line for line in text.splitlines() if line.startswith("_component_pins="))
  oldrows=ast.literal_eval(line.partition("=")[2])
  rows=[]
  for dep,oldsize,oldsha in oldrows:
   require(PINS[dep]==(oldsize,oldsha),"original import closure changed")
   info=ident(fixed[dep].encode());rows.append((dep,info["bytes"],info["sha256"]))
  fixed[name]=change(text,line,"_component_pins="+repr(rows))
 for name,text in fixed.items():compile(text,str(NEW/name),"exec")
 for name in ("source_runtime.py","source_outer_runtime.py","hwen_recipe_support.py","owned_tree.py","build_rpmh_candidate.py"):
  require(fixed[name]==original[name],"frozen runtime/support may not change")
 module_names=["source_profile.py","source_runtime.py","source_outer_runtime.py","source_contract.py",
               "reconstruct_source.py","run_source_reconstruction.py","fetch_public_seed.py"]
 binding_raw=read(OLD/"source-binding.json");binding=json.loads(binding_raw)
 require(binding["schema"]=="tb371fc-hwen-ssd-source-binding-v1" and binding["complete"] is True,
         "completed original public input binding required")
 require(set(binding["source_modules"])==set(module_names),"original exact module set differs")
 for name,row in binding["source_modules"].items():
  require(row==ident(original[name].encode()),"original binding module differs")
 for role in ("provision_receipt","tool_qualification","tool_host_qualification","tool_qualifier"):
  row=binding[role];raw=read(Path(row["path"]))
  require(ident(raw)=={k:row[k] for k in ("bytes","sha256")},"preserved actual receipt differs")
 binding["schema"]="tb371fc-hwen-ssd-source-binding-v2"
 binding["source_modules"]={name:ident(fixed[name].encode()) for name in module_names}
 NEW.mkdir(mode=0o700)
 for name,text in fixed.items():write(NEW/name,text.encode())
 newbinding=(json.dumps(binding,sort_keys=True,indent=2)+"\n").encode()
 write(NEW/"source-binding.json",newbinding)
 diff="".join("".join(difflib.unified_diff(original[name].splitlines(True),fixed[name].splitlines(True),
                fromfile="source-factory03/"+name,tofile="source-factory04/"+name)) for name in fixed if fixed[name]!=original[name])
 write(NEW/"source-generation02.diff",diff.encode())
 manifest={"schema":"tb371fc-historical-extraction-source-preparation-v1",
  "executed":False,"source_only":True,"source_generation":2,"original_controls_preserved":True,
  "frozen_runtime_owned_tree_support_unchanged":True,
  "source_inventory_pins_unchanged":True,"generation_step_count":30,"external_phase_count":34,
  "source_profile_schema":"tb371fc-hwen-ssd-source-reconstruction-v2",
  "new_control_root":str(NEW),"original_binding":ident(binding_raw),
  "files":{name:ident(text.encode()) for name,text in fixed.items()},
  "source_binding":ident(newbinding),"diff":ident(diff.encode()),
  "changes":["historical tarfile.extractall(filter=data) and no precreated final baseline",
             "explicit second-generation source/control/download paths and schemas",
             "actual original public inputs/provision/tools remain at their recorded paths",
             "new component and binding identities; original gates and payload pins retained"]}
 write(NEW/"prepared-source.json",(json.dumps(manifest,sort_keys=True,indent=2)+"\n").encode())
 for name,text in original.items():require(read(OLD/name,PINS[name]).decode()==text,"original source changed")
 print(json.dumps(manifest,sort_keys=True))
if __name__=="__main__":main()
