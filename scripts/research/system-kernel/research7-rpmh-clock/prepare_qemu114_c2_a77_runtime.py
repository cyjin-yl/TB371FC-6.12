#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Extract and qualify the explicit PR114 QEMU runtime inside the existing C2."""
from pathlib import Path,PurePosixPath
import hashlib,importlib.util,io,json,os,re,sys,tarfile,time
B=Path("/build-hwen-ssd-91bf")
HERE=B/"minimal-inputs03-1c9330/repo/scripts/research/system-kernel/research7-rpmh-clock"
BUNDLE=B/"qemu-pr114-a77-runtime01-1c9330"
WORK=B/"qemu114-a77-prepare01-1c9330"
MANIFEST_SHA="9fee48310e444b531840598e87ff9f5f889da40956caa7fda9a2368e5b1f9080"
ARCHIVE_SHA="3be03f202485da940d0ab8bee78be85757af29da823a8c61d3fdfe791d656556"
BUILDER_SHA="97951a5fee353e3803bc1349de70062fa2712732e056fd39bc0a2f9e455562f4"
assert hashlib.sha256((HERE/"build_fresh_minimal_initrd.py").read_bytes()).hexdigest()==BUILDER_SHA
sys.path.insert(0,str(HERE))
spec=importlib.util.spec_from_file_location("minimal_public_file_checks",HERE/"build_fresh_minimal_initrd.py")
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
v2=m.load(HERE/"build_native_display_fresh_hwen_media_v2.py",m.V2_SHA,"qemu_prepare_owned_runner")
os.umask(0o077);WORK.mkdir(mode=0o700);BUNDLE.mkdir(mode=0o700)
record={"schema":"tb371fc-qemu114-c2-a77-runtime-preparation-v1","complete":False,"passed":False,
 "started_utc":v2.utc(),"commands":[],"guest_executed":False,"system_packages_changed":False,
 "container_mounts_modified":False,"private_key_read":False}
class PrepareRunner(v2.MediaRunner):
 def checkpoint(self):v2.save(WORK/"runtime-result.json",self.record)
runner=PrepareRunner(WORK,record);runner.install();tracked={}
def track(p,wanted=None):
 raw,entry=m.read_payload(p,wanted)
 tracked[str(p)]=entry;return raw
try:
 record["recipe"]=m.pid(track(Path(__file__)))
 source=B/"qemu-pr114-a77-runtime001.tar"
 raw=track(source,{"bytes":73277440,"sha256":ARCHIVE_SHA})
 with tarfile.open(fileobj=io.BytesIO(raw),mode="r:") as tar:
  rows=tar.getmembers()
  m.require(len(rows)==29 and len({r.name for r in rows})==29,"exact public runtime member set required")
  manifest_raw=tar.extractfile("runtime-manifest001.json").read()
  m.require(m.pid(manifest_raw)=={"bytes":9395,"sha256":MANIFEST_SHA},"runtime manifest differs")
  manifest=json.loads(manifest_raw)
  m.require(manifest["schema"]=="tb371fc-pr114-a77-portable-runtime-v1"
      and manifest["binary"]["sha256"]=="c57704914d6188472d099f9340a6771e0542df7d80b81abd105968b87d2918f3"
      and manifest["all_members_regular_files"] is True and manifest["symlinks"] is False,
      "fixed PR114 public runtime required")
  expected={row["member"]:{"bytes":row["bytes"],"sha256":row["sha256"]} for row in manifest["members"]}
  expected["runtime-manifest001.json"]={"bytes":9395,"sha256":MANIFEST_SHA}
  m.require(len(expected)==29 and set(expected)=={r.name for r in rows},"manifest/archive set differs")
  for row in rows:
   rel=PurePosixPath(row.name)
   m.require(row.isfile() and not rel.is_absolute() and ".." not in rel.parts and str(rel)==row.name
             and row.size==expected[row.name]["bytes"],"ordinary bounded runtime member required")
   data=tar.extractfile(row).read();m.require(m.pid(data)==expected[row.name],"runtime member identity differs")
   target=BUNDLE/row.name;target.parent.mkdir(parents=True,exist_ok=True)
   with target.open("xb") as f:f.write(data)
   target.chmod(0o700 if row.name=="qemu-system-aarch64" or row.name.startswith("runtime-libs001/") else 0o600)
   track(target,expected[row.name])
 record["runtime_manifest"]={"path":str(BUNDLE/"runtime-manifest001.json"),"bytes":9395,"sha256":MANIFEST_SHA}
 libs=BUNDLE/"runtime-libs001";binary=BUNDLE/"qemu-system-aarch64";loader=libs/"ld-linux-x86-64.so.2"
 prefix=[str(loader),"--inhibit-cache","--library-path",str(libs)]
 output=runner.run("loader-closure",prefix+["--list",str(binary)],timeout=30)
 seen={}
 for line in output.decode().splitlines():
  line=line.strip()
  if line.startswith("linux-vdso.so.1 "):continue
  match=re.fullmatch(r"(\S+) => (\S+) \(0x[0-9a-f]+\)",line)
  if match:soname,target=match.groups()
  else:
   match=re.fullmatch(r"(\S+) \(0x[0-9a-f]+\)",line)
   m.require(match is not None,"unrecognized loader output: "+line)
   target=match.group(1);soname=Path(target).name
  p=Path(target)
  m.require(p.parent==libs and p.resolve(strict=True)==p and str(p) in tracked,"loader resolved outside fixed ordinary runtime")
  seen[p.name]=target
 m.require(set(seen)=={Path(x).name for x in expected if x.startswith("runtime-libs001/")},
           "loader closure is incomplete")
 version=runner.run("qemu-version",prefix+[str(binary),"--version"],timeout=30).decode()
 m.require(version.startswith("QEMU emulator version "),"QEMU version phase failed")
 machines=runner.run("qemu-machines",prefix+[str(binary),"-machine","help"],timeout=30).decode()
 m.require(any(line.startswith("virt ") for line in machines.splitlines())
           and not any(line.startswith("tb371fc ") for line in machines.splitlines()),
           "dedicated virt machine set required")
 cpus=runner.run("qemu-cpus",prefix+[str(binary),"-cpu","help"],timeout=30).decode()
 m.require(any(line.strip()=="cortex-a77" for line in cpus.splitlines()),"Cortex-A77 CPU required")
 for p,value in tracked.items():
  runner.check();_,now=m.read_payload(Path(p),value["identity"]);m.require(now==value,"runtime changed during preparation")
 record.update(complete=True,passed=True,explicit_loader_closure=seen,version=version,
               board_machine_available=False,virt_machine_available=True,cortex_a77_available=True,
               machine_scope="virt-cortex-a77-only",public_inputs_unchanged=True,public_inputs=tracked,
               qemu={"path":str(binary),**expected["qemu-system-aarch64"]},
               invocation_prefix=prefix+[str(binary)],
               dynamic_plugin_scope="No plugin/device beyond the selected builtin initrd-only TCG machines is admitted.")
except BaseException as error:
 record["error"]=repr(error);raise
finally:
 record["finished_utc"]=v2.utc();runner.close();runner.checkpoint()
