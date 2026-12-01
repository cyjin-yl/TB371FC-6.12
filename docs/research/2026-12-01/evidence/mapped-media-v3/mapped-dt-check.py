from pathlib import Path
import importlib.util,json,hashlib,subprocess
here=Path("/work/mapped-v3-repo/scripts/research/system-kernel/research7-rpmh-clock")
repo=here.parents[3]
spec=importlib.util.spec_from_file_location("actual_mapped_dt_v3",here/"map_native_display_inputs_v3.py")
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
work=Path("/work/mapped-dt-qualification02-1c9330")
work.mkdir();(work/"runtime-dt").mkdir()
sources={
 "base.dtb":Path("/work/dt-restore-attempt03-1c9330/base-recompiled.dtb"),
 m.DT_NAME:Path("/work/dt-restore-inputs-1c9330")/m.DT_NAME,
 "dt-result.json":Path("/work/dt-restore-inputs-1c9330/dt-result.json")}
copies={}
for name,source in sources.items():
 before=m.ordinary(source);data=source.read_bytes()
 target=work/"runtime-dt"/name
 with target.open("xb") as f:f.write(data)
 target.chmod(0o600)
 assert m.ordinary(source)==before
 assert (before["st_dev"],before["st_ino"])!=(target.stat().st_dev,target.stat().st_ino)
 copies[name]={"source":str(source),"target":str(target),"identity":m.identity(target),
               "source_stat_unchanged":True,"independent_ordinary_copy":True}
result=m.qualify_mapped_runtime_dt(work,repo)
report={"schema":"tb371fc-mapped-runtime-dt-actual-check-v3","passed":True,
 "recipe":m.identity(here/"map_native_display_inputs_v3.py"),"copies":copies,
 "checks":result,"full_media_map_qualified":False,"guest_executed":False,
 "original_receipt_rewritten":False,"kernel_container_modified":False}
with (work/"result.json").open("x") as f:json.dump(report,f,sort_keys=True,indent=2);f.write("\n")
print(json.dumps(report))
