#!/usr/bin/env python3
"""Explicit native console development run with same-build kernel and media."""
import json,sys,hashlib,os,argparse
from pathlib import Path
ROOT=Path("/work/r7-native-psci-init-1248-20261129-11")
parser=argparse.ArgumentParser()
parser.add_argument("--qemu",required=True)
parser.add_argument("--qemu-sha256",required=True)
parser.add_argument("--run-seconds",type=int,default=600)
options=parser.parse_args()
SCRIPTS=ROOT/"runtime-source/scripts/research"
sys.path.insert(0,str(SCRIPTS))
import launch_second_stage as launch
from second_stage_inputs import read_file, fingerprint, checked_path
from native_dt import _parse_tree
def need(ok,message):
 if not ok: raise ValueError(message)
stamps={}
def bind(path,maximum,capture=False,expected=None):
 p=Path(path)
 value,stamp,raw=read_file(p,maximum=maximum,capture=capture)
 if expected:
  need(value["bytes"]==expected["bytes"] and value["sha256"]==expected["sha256"],"changed input: "+str(p))
 stamps[str(p)]=stamp
 return value,raw
libraries_receipt,libraries_raw=bind("/work/qemu-psci-full02-1248-20261129-01/runtime-libraries.json",1024**2,True)
for library in json.loads(libraries_raw)["libraries"].values():
 bind(library["path"],4*1024**2,expected=library)
os.environ["LD_LIBRARY_PATH"]="/work/qemu-psci-full02-1248-20261129-01/lib"
kernel_receipt,kernel_raw=bind("/work/r7-uart-icc-1248-20261129-01/validated-result.json",16*1024**2,True)
kernel=json.loads(kernel_raw)
need(kernel["status"]=="built-and-modules-verified","new kernel build incomplete")
need(all(kernel.get(k) is True for k in ("original_artifacts_unchanged","certificate_unchanged","dependency_sources_unchanged")),"kernel artifact/certificate/module compatibility missing")
init_receipt,init_raw=bind("/work/r7-init-bootstrap-1248-20261129-02/build-result.json",1024**2,True)
init=json.loads(init_raw)
need(init["status"]=="built" and init["changed_archive_members"]==["init"],"unexpected initramfs derivation")
need(init["selinux_enforcement_changed"] is False and init["module_signature_enforcement_changed"] is False,"security policy changed")
media_receipt,media_raw=bind("/work/r7-uart-icc-media-1248-20261129-02/result.json",4*1024**2,True)
media=json.loads(media_raw)
need(media["status"]=="built-same-kernel-modules" and media["module_count"]==kernel["module_count"] and media["initrd_module_count"]==media["previous_initrd_module_count"]-len(media["initrd_removed_builtin_module_members"]),"same-build media incomplete")
need(media["newly_builtin_modules"]==kernel["newly_builtin_modules"],"builtin module conversion differs")
need(media["module_payloads_labels_and_modes_readback_verified"] and media["original_rootfs_unchanged"] and media["non_module_archive_members_unchanged"],"same-build media validation incomplete")
proof_receipt,proof_raw=bind("/work/r7-native-userspace-proof-1248-01/result.json",4*1024**2,True)
proof=json.loads(proof_raw)
need(proof["status"]=="derived-and-readback-verified","native proof root incomplete")
need(proof["source_rootfs"]==media["rootfs"],"native proof root has a different base")
need(proof["original_rootfs_unchanged"] and proof["existing_module_and_runtime_metadata_unchanged"] and proof["kernel_initrd_and_modules_rebuilt"] is False,"native proof derivation changed existing payloads")
need(proof["module_count"]==media["module_count"]==80,"native proof module metadata differs")
original_manifest,_=bind("/work/native-board-reference-90de-20261129-01/prepared/input-manifest.json",1024**2)
manifest=json.loads(Path(original_manifest["path"]).read_text())
fixed_receipt,fixed_raw=bind("/work/r7-native-psci-init-1248-20261129-11/bootargs-diagnostic.json",1024**2,True)
fixed=json.loads(fixed_raw)
dt_receipt,dt_raw=bind("/work/r7-debug-uart-dtb-1248-20261129-02/result.json",1024**2,True)
dt=json.loads(dt_raw)
need(dt["status"]=="derived-and-exact-delta-verified" and dt["all_other_properties_and_nodes_unchanged"],"debug UART DT delta missing")
roles={"kernel":kernel["artifacts"]["Image"],"config":kernel["artifacts"]["kernel.config"],"certificate":kernel["artifacts"]["signing-cert.der"],"initrd":media["initrd"],"dtb":dt["dtb"],"qemu":{"path":str(Path(options.qemu).resolve())},"rootfs":proof["rootfs"]}
paths={};raw={};identities={}
for role,expected in roles.items():
 p=expected["path"];maximum=(4*1024**3 if role=="rootfs" else 512*1024**2)
 item,data=bind(p,maximum,role in ("kernel","config","certificate","initrd","dtb"),expected if "sha256" in expected else None)
 paths[role]=Path(p);identities[role]=item
 if data is not None: raw[role]=data
_parse_tree(raw["dtb"])  # Strict padding before spawning the child.
need(raw["certificate"] in raw["kernel"],"launch Image does not contain the module certificate")
need(b"CONFIG_ARM_PSCI_CPUIDLE=y\n" in raw["config"] and b"CONFIG_ARM_PSCI_CPUIDLE_DOMAIN=y\n" in raw["config"],"PSCI domain configuration absent")
for symbol in ("INTERCONNECT_QCOM","INTERCONNECT_QCOM_SM8250","INTERCONNECT_QCOM_BCM_VOTER","INTERCONNECT_QCOM_RPMH_POSSIBLE","INTERCONNECT_QCOM_RPMH","SERIAL_QCOM_GENI","SERIAL_QCOM_GENI_CONSOLE"):
 need(("CONFIG_"+symbol+"=y\n").encode() in raw["config"],"native console builtin missing: "+symbol)
args=fixed["bootargs"].split()
need(args.count(proof["commandline_opt_in"])==1,"native verification opt-in absent")
need("cpuidle.off=1" not in args and "clk_ignore_unused" not in args,"diagnostic bypass still present")
for token in ("selinux=1","enforcing=1","module.sig_enforce=1","rdinit=/init.tmpfs","rd.tb371fc.early-selinux=1","rd.tb371fc.tmpfs-root=1"):
 need(args.count(token)==1,"missing exact boot opt-in "+token)
need("nokaslr" not in args and not any(x.startswith("rd.tb371fc.audit-printk-unlimited") for x in args),"invalid native diagnostic option")
source_receipt,_=bind(str(ROOT/"runtime-source.json"),1024**2)
self_receipt,_=bind(str(Path(__file__).resolve()),1024**2)
inputs={"input_profile":"r7-native-development-v1","release":fixed["release"],"bootargs":fixed["bootargs"],"kernel_load_base":fixed["kernel_load_base"],"paths":paths,"raw":raw,"identities":identities,"kernel_bundle_qualification":{"status":"development-build-bound","module_payloads_from_current_kernel_build":True,"new_generic_vm_qualification":False,"physical_hardware_tested":False},"evidence_bindings":{"development_runner":self_receipt,"runtime_source_snapshot":source_receipt,"qemu_runtime_libraries":libraries_receipt,"kernel_build":kernel_receipt,"initramfs_repack":init_receipt,"same_build_module_media":media_receipt,"original_input_manifest":original_manifest,"corrected_bootargs_manifest":fixed_receipt,"derived_debug_uart_dtb":dt_receipt,"native_userspace_probe_root":proof_receipt,"old_frozen_contract_reused":False,"rootfs_fully_rehashed_for_this_run":True,"full_rootfs_bytes_hashed":identities["rootfs"]["bytes"],"old_qualification_claimed_for_new_artifacts":False}}
def unchanged(_):
 for path,expected in stamps.items():
  need(fingerprint(checked_path(path).lstat())==expected,"input changed: "+path)
snapshot={k:v for k,v in inputs.items() if k not in ("raw","paths")}
snapshot["paths"]={k:str(v) for k,v in paths.items()}
(ROOT/"input-identities.json").write_text(json.dumps(snapshot,indent=2)+"\n")
print("Bound development inputs; starting the unchanged paused-layout API",flush=True)
# Explicit diagnostic property plus actual paused QOM readback.
need(identities["qemu"]["sha256"]==options.qemu_sha256,"unexpected combined QEMU build")
base_profile_arguments=launch.profile_arguments
def extended_profile_arguments(profile):
 suffix,globals=base_profile_arguments(profile)
 return suffix+",psci-extended-state=on,usb-reference=on,geni-i2c-native-se4=on",globals
launch.profile_arguments=extended_profile_arguments
base_check_paused_layout=launch.check_paused_layout
def check_extended_layout(*positional,**keywords):
 report=base_check_paused_layout(*positional,**keywords)
 qmp=positional[2]
 observed=qmp.command("qom-get",{"path":"/machine","property":"psci-extended-state"})
 need(observed is True,"PSCI extended-state property was not enabled")
 report["psci_extended_state"]={"requested":True,"observed":observed,"checked_while_paused":True}
 observed_usb=qmp.command("qom-get",{"path":"/machine","property":"usb-reference"})
 need(observed_usb is True,"USB reference property was not enabled")
 report["usb_reference"]={"requested":True,"observed":observed_usb,"checked_while_paused":True}
 observed_native=qmp.command("qom-get",{"path":"/machine","property":"geni-i2c-native-se4"})
 need(observed_native is True,"native GENI I2C SE4 topology was not enabled")
 se4={name:qmp.command("qom-get",{"path":"/machine/geni-i2c-se4","property":name}) for name in ("reference-identity","physical-base","window-bytes","interrupt-spi","wrapper-index","attached-slaves")}
 need(se4=={"reference-identity":0x47493431,"physical-base":0x990000,"window-bytes":0x4000,"interrupt-spi":605,"wrapper-index":0,"attached-slaves":0},"native SE4 topology identity changed")
 children=qmp.command("qom-list",{"path":"/machine"})
 i2c_names=sorted(x["name"] for x in children if x["name"].startswith("geni-i2c-se"))
 need(i2c_names==sorted("geni-i2c-se"+str(n) for n in (1,3,5,9,11,13,15,16,19,4)),"native SE4 controller count/order changed")
 report["geni_i2c_native_se4"]={"requested":True,"observed":observed_native,"se4":se4,"controllers":i2c_names,"checked_while_paused":True}
 return report
launch.check_paused_layout=check_extended_layout
result=launch.run_prepared(inputs,ROOT/"board-run-01",options.run_seconds,unchanged=unchanged,firmware_profile="linux-native-reference-v2",hyp_timer_ppi=10)
print(json.dumps({"status":result["status"],"exit_code":result["exit_code"],"result":str(ROOT/"board-run-01/result.json"),"input_profile":inputs["input_profile"],"userspace_verified":False}),flush=True)
raise SystemExit(result["exit_code"])
