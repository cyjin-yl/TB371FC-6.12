#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Pure contract fixtures and original ledger/inventory regressions; no runtime qualification."""
import argparse,copy,hashlib,importlib.util,json
from pathlib import Path
import unittest
spec=importlib.util.spec_from_file_location("fresh_guest_tested",Path(__file__).with_name("run_fresh_minimal_record_reference.py"))
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
def line(phase,value,passed=True):
 return (m.MARKER+json.dumps({"phase":phase,"passed":passed,"value":value})+"\n").encode()
class LedgerTests(unittest.TestCase):
 def test_complete_virt_ledger_with_printk_duplicates(self):
  ledger=m.MarkerLedger("virt",6)
  for phase,value in ledger.expected:
   data=line(phase,value);ledger.feed(data[:9]);ledger.feed(data[9:]);ledger.feed(b"[    2.0] "+data)
  self.assertTrue(ledger.complete);self.assertEqual(ledger.duplicates,9)
 def test_terminal_marker_alone_cannot_pass(self):
  ledger=m.MarkerLedger("virt",6)
  with self.assertRaises(ValueError):ledger.feed(line("passed-virt",84))
 def test_false_guest_phase_rejected(self):
  ledger=m.MarkerLedger("virt",6)
  with self.assertRaises(ValueError):ledger.feed(line("pid1",1,False))
 def test_wrong_unsigned_errno_rejected(self):
  ledger=m.MarkerLedger("virt",6)
  for phase,value in ledger.expected[:6]:ledger.feed(line(phase,value))
  with self.assertRaises(ValueError):ledger.feed(line("unsigned-module-rejection",-126))
 def test_wrong_machine_marker_rejected(self):
  ledger=m.MarkerLedger("virt",6)
  for phase,value in ledger.expected[:2]:ledger.feed(line(phase,value))
  with self.assertRaises(ValueError):ledger.feed(line("machine-tb371fc",1))
 def test_native_requires_exact_supplier_count(self):
  ledger=m.MarkerLedger("tb371fc",6)
  for phase,value in ledger.expected[:5]:ledger.feed(line(phase,value))
  with self.assertRaises(ValueError):ledger.feed(line("early-suppliers",5))
 def test_contradictory_duplicate_rejected(self):
  ledger=m.MarkerLedger("virt",6);ledger.feed(line("pid1",1))
  with self.assertRaises(ValueError):ledger.feed(line("pid1",2))
 def test_fixture_cannot_substitute_boolean_for_integer(self):
  ledger=m.MarkerLedger("virt",6)
  with self.assertRaises(ValueError):ledger.feed(line("pid1",True))

class CpuInventoryTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  cls.fixture=json.loads(Path(__file__).with_name("fresh_minimal_qmp_cpu_inventories.json").read_text())
 def native(self):return copy.deepcopy(self.fixture["native01"]["cpus"])
 def virt(self):return copy.deepcopy(self.fixture["virt03"]["cpus"])
 def test_real_native01_inventory_has_eight_application_and_one_gmu(self):
  source=self.fixture["native01"]
  self.assertEqual(source["error"],"ValueError('QMP vCPU count differs')")
  self.assertFalse(source["guest_cont_requested"])
  result=m.qualify_qmp_cpu_inventory("tb371fc",self.native())
  self.assertEqual(result["application_cpu_count"],8)
  self.assertEqual(result["auxiliary_cpu_count"],1)
  self.assertTrue(result["all_realized_cpus_accounted_for"])
  self.assertEqual(result["auxiliary_cpus"][0]["qom-path"],"/machine/gmu/armv7m/cpu")
 def test_real_virt03_inventory_remains_two_a77_without_auxiliary(self):
  self.assertTrue(self.fixture["virt03"]["passed"])
  result=m.qualify_qmp_cpu_inventory("virt",self.virt())
  self.assertEqual(result["application_cpu_count"],2)
  self.assertEqual(result["auxiliary_cpus"],[])
 def test_native_missing_application_cpu_rejected(self):
  rows=self.native();rows.pop(3)
  with self.assertRaises(ValueError):m.qualify_qmp_cpu_inventory("tb371fc",rows)
 def test_native_missing_gmu_rejected(self):
  rows=self.native();rows.pop()
  with self.assertRaises(ValueError):m.qualify_qmp_cpu_inventory("tb371fc",rows)
 def test_native_unknown_extra_cpu_rejected(self):
  rows=self.native();extra=copy.deepcopy(rows[-1])
  extra.update({"cpu-index":9,"qom-path":"/machine/unknown/cpu","thread-id":999})
  rows.append(extra)
  with self.assertRaises(ValueError):m.qualify_qmp_cpu_inventory("tb371fc",rows)
 def test_gmu_wrong_type_path_index_or_target_rejected(self):
  for field,value in (("qom-type","cortex-a55-arm-cpu"),("qom-path","/machine/other/armv7m/cpu"),("cpu-index",9),("target","arm")):
   with self.subTest(field=field):
    rows=self.native();rows[-1][field]=value
    with self.assertRaises(ValueError):m.qualify_qmp_cpu_inventory("tb371fc",rows)
 def test_native_big_little_core_type_swap_rejected(self):
  rows=self.native();rows[0]["qom-type"],rows[4]["qom-type"]=rows[4]["qom-type"],rows[0]["qom-type"]
  with self.assertRaises(ValueError):m.qualify_qmp_cpu_inventory("tb371fc",rows)
 def test_duplicate_cpu_index_rejected(self):
  rows=self.native();rows[-1]["cpu-index"]=7
  with self.assertRaises(ValueError):m.qualify_qmp_cpu_inventory("tb371fc",rows)
 def test_duplicate_or_invalid_host_thread_rejected(self):
  for value in (86,0,-1,True):
   with self.subTest(value=value):
    rows=self.native();rows[-1]["thread-id"]=value
    with self.assertRaises(ValueError):m.qualify_qmp_cpu_inventory("tb371fc",rows)
 def test_boolean_index_or_topology_cannot_replace_integer(self):
  rows=self.native();rows[0]["cpu-index"]=False
  with self.assertRaises(ValueError):m.qualify_qmp_cpu_inventory("tb371fc",rows)
  rows=self.native();rows[0]["props"]["core-id"]=False
  with self.assertRaises(ValueError):m.qualify_qmp_cpu_inventory("tb371fc",rows)
 def test_missing_or_added_topology_property_rejected(self):
  for remove in (True,False):
   with self.subTest(remove=remove):
    rows=self.native()
    if remove:rows[0]["props"].pop("socket-id")
    else:rows[-1]["props"]["core-id"]=8
    with self.assertRaises(ValueError):m.qualify_qmp_cpu_inventory("tb371fc",rows)
 def test_virt_extra_gmu_or_wrong_cpu_type_rejected(self):
  rows=self.virt();rows.append(self.native()[-1])
  with self.assertRaises(ValueError):m.qualify_qmp_cpu_inventory("virt",rows)
  rows=self.virt();rows[0]["qom-type"]="cortex-a76-arm-cpu"
  with self.assertRaises(ValueError):m.qualify_qmp_cpu_inventory("virt",rows)
 def test_unknown_machine_or_response_field_rejected(self):
  with self.assertRaises(ValueError):m.qualify_qmp_cpu_inventory("other",self.virt())
  rows=self.native();rows[0]["unknown"]=1
  with self.assertRaises(ValueError):m.qualify_qmp_cpu_inventory("tb371fc",rows)


class ReferenceScopeTests(unittest.TestCase):
 def test_virt_cannot_use_the_native_reference_entry_point(self):
  with self.assertRaisesRegex(ValueError,"PDC, LLCC and SPMI reference entry point"):
   m.run(argparse.Namespace(machine="virt"))
 def test_reference_run_cannot_reuse_the_default_native_output_namespace(self):
  args=argparse.Namespace(machine="tb371fc",work=m.B/"fresh-minimal-qemu-tb371fc-fixture-default")
  with self.assertRaisesRegex(ValueError,"fresh record-PID1 PDC, LLCC and SPMI reference output"):
   m.run(args)

 def test_combined_reference_cannot_reuse_pdc_only_output_namespace(self):
  args=argparse.Namespace(machine="tb371fc",work=m.B/"fresh-minimal-qemu-tb371fc-pdc-v2-reference-fixture")
  with self.assertRaisesRegex(ValueError,"fresh record-PID1 PDC, LLCC and SPMI reference output"):
   m.run(args)

 def test_spmi_reference_cannot_reuse_pdc_llcc_only_output_namespace(self):
  args=argparse.Namespace(machine="tb371fc",work=m.B/"fresh-minimal-qemu-tb371fc-pdc-llcc-reference-fixture")
  with self.assertRaisesRegex(ValueError,"fresh record-PID1 PDC, LLCC and SPMI reference output"):
   m.run(args)


pspec=importlib.util.spec_from_file_location("record_producer_tested",Path(__file__).with_name("build_fresh_minimal_record_initrd.py"))
p=importlib.util.module_from_spec(pspec);pspec.loader.exec_module(p)
PRODUCER_SHA="96fa3aaeff39681da11672e228fba6329112a248f0d5e28f1b5754b9ca595111"


def contract_fixture():
 # Deliberately synthetic pure-predicate objects. The production caller also
 # performs fixed file-pin reads and executes the unchanged 4116 qualifier.
 # These objects are not actual receipts, signatures, modules or guest events.
 historical={"fixture":"historical pure qualification only"}
 anchor={"schema":"tb371fc-fresh-minimal-initrd-v1","complete":True,"passed":True,
  "module_count":84,"kernel_requalified":True,"public_inputs_unchanged":True,
  "recipe":{"sha256":p.OLD_BUILDER_SHA},
  "negative_sample":{"expected_finit_module_errno":129,"kernel_enforcement_unchanged":True,
    "unsigned":{"bytes":7,"sha256":"2"*64}},
  "dependency_contract":{"load_order":["fixture-supplier-"+str(i) for i in range(6)]},
  "compiled_payload_header":{"bytes":8,"sha256":"3"*64},
  "kernel_image":{"path":"fixture/Image","bytes":9,"sha256":"4"*64},
  "runtime_dtb":{"path":"fixture/runtime.dtb","bytes":10,"sha256":"5"*64},
  "runtime_dt_check":{"fixture":"structural runtime DT"},
  "fresh_kernel_qualification":historical}
 current={"schema":"tb371fc-sealed-kernel-after-c2-restart-consumption-v1",
  "historical_live_qualification_passed":False,"historical_process_continuity":False,
  "original_producer_reexecuted":False,"sealed_artifacts_unchanged":True,
  "current_consumer_binding_valid":True,"historical_pure_source_tool_outer_validators_reexecuted":True,
  "historical_public_role_bytes_and_full_stat_reverified":True,"current_tool_bytes_rehashed":True,
  "private_key_read":False,"guest_executed":False,"historical_qualification":historical,
  "current_epoch":{"fixture_epoch":"current","root_stat":{"st_dev":236}},
  "current_tools":{"fixture-tool":{"sha256":"6"*64,"current_stat":{"st_dev":236,"st_ino":2}}},
  "current_python_mapped_elfs":{"fixture-python":{"identity":{"bytes":11,"sha256":"7"*64},
     "stat":{"st_dev":236,"st_ino":3}}}}
 init={"bytes":12,"sha256":"8"*64,"machine":"AArch64","static_without_interpreter":True}
 identities={
  str(p.INPUTS/p.C_NAME):{"bytes":13368,"sha256":p.C_SHA},
  str(p.OLD_MINIMAL):copy.deepcopy(p.OLD_MINIMAL_ID),
  str(p.RESTART):{"bytes":18062,"sha256":p.RESTART_SHA},
  str(p.OLD_HERE/"fresh_minimal_init.c"):{"bytes":12573,"sha256":p.OLD_C_SHA},
  str(p.OLD_HERE/"build_fresh_minimal_initrd.py"):{"bytes":23330,"sha256":p.OLD_BUILDER_SHA},
  str(p.TRANSPORT_RESULT):copy.deepcopy(p.TRANSPORT_ID)}
 record={"schema":p.SCHEMA,"complete":True,"passed":True,"module_count":84,
  "sealed_kernel_requalified":True,"public_inputs_unchanged":True,"current_binding_unchanged":True,
  "recipe":{"sha256":PRODUCER_SHA},
  "anchor_minimal03":{"path":str(p.OLD_MINIMAL),"identity":copy.deepcopy(p.OLD_MINIMAL_ID)},
  "restart_helper":{"path":str(p.RESTART),"sha256":p.RESTART_SHA},
  "pid1_source":{"path":str(p.INPUTS/p.C_NAME),"identity":identities[str(p.INPUTS/p.C_NAME)]},
  "sealed_kernel_qualification_before":copy.deepcopy(current),
  "sealed_kernel_qualification_after":copy.deepcopy(current),
  "commands":[{"name":name,"child_started":True,"child_reaped":True,"exit_code":0}
     for name in ("compile-static-record-pid1","self-test-aarch64-sha256")],
  "init":init,"archive":{"verification":{"regular_files":{"init":{k:init[k] for k in ("bytes","sha256")}}}},
  "public_inputs":{name:{"identity":identity,"stat":{"fixture":"actual caller rechecks full metadata"}}
                   for name,identity in identities.items()},
  "transport_regression":{"path":str(p.TRANSPORT_RESULT),"identity":copy.deepcopy(p.TRANSPORT_ID),"test_count":17}}
 for name in ("historical_live_qualification_passed","historical_process_continuity",
    "original_kernel_producer_reexecuted","kernel_recompiled","kernel_resigned","private_key_read",
    "guest_executed","module_signature_runtime_verified","fedora_media_built","selinux_runtime_qualified",
    "physical_device_modified","old_boot_acceptance_inherited"):record[name]=False
 for key in ("dependency_contract","negative_sample","compiled_payload_header","kernel_image","runtime_dtb","runtime_dt_check"):
  record[key]=copy.deepcopy(anchor[key])
 return record,anchor,current


class RecordGenerationContractTests(unittest.TestCase):
 def check(self,record,anchor,current):
  return p.validate_completed(record,anchor,current,PRODUCER_SHA)
 def rejected(self,record,anchor,current):
  with self.assertRaises((ValueError,KeyError,TypeError)):self.check(record,anchor,current)
 def test_synthetic_new_generation_contract_passes_pure_predicate_only(self):
  self.assertTrue(self.check(*contract_fixture()))
 def test_consumer_exact_producer_pin_matches_reviewed_source(self):
  actual=hashlib.sha256(Path(p.__file__).read_bytes()).hexdigest()
  self.assertEqual(actual,PRODUCER_SHA);self.assertEqual(m.RECORD_PRODUCER_SHA,actual)
 def test_original_minimal03_cannot_be_relabelled_as_new_generation(self):
  r,a,c=contract_fixture();r["schema"]=a["schema"];self.rejected(r,a,c)
 def test_new_generation_rejects_unfinished_or_83_module_receipt(self):
  for field,value in (("complete",False),("passed",False),("module_count",83),
                      ("sealed_kernel_requalified",False),("public_inputs_unchanged",False),
                      ("current_binding_unchanged",False)):
   with self.subTest(field=field):
    r,a,c=contract_fixture();r[field]=value;self.rejected(r,a,c)
 def test_exact_original_receipt_anchor_cannot_be_rebound(self):
  r,a,c=contract_fixture();r["anchor_minimal03"]["identity"]["sha256"]="0"*64;self.rejected(r,a,c)
 def test_exact_restart_helper_cannot_be_rebound(self):
  r,a,c=contract_fixture();r["restart_helper"]["sha256"]="0"*64;self.rejected(r,a,c)
 def test_new_record_c_source_cannot_be_old_c_or_another_path(self):
  for field,value in (("sha256",p.OLD_C_SHA),("bytes",12573)):
   with self.subTest(field=field):
    r,a,c=contract_fixture();r["pid1_source"]["identity"][field]=value;self.rejected(r,a,c)
  r,a,c=contract_fixture();r["pid1_source"]["path"]=str(p.OLD_HERE/"fresh_minimal_init.c");self.rejected(r,a,c)
 def test_producer_source_identity_is_independent_of_old_producer(self):
  r,a,c=contract_fixture();r["recipe"]["sha256"]=p.OLD_BUILDER_SHA;self.rejected(r,a,c)
 def test_no_historical_continuity_recompile_resign_or_runtime_claims(self):
  for key in ("historical_live_qualification_passed","historical_process_continuity",
       "original_kernel_producer_reexecuted","kernel_recompiled","kernel_resigned",
       "private_key_read","guest_executed","module_signature_runtime_verified"):
   with self.subTest(key=key):
    r,a,c=contract_fixture();r[key]=True;self.rejected(r,a,c)
 def test_fedora_selinux_physical_and_old_boot_must_explicitly_remain_false(self):
  for key in ("fedora_media_built","selinux_runtime_qualified","physical_device_modified","old_boot_acceptance_inherited"):
   for value in (True,None,0):
    with self.subTest(key=key,value=value):
     r,a,c=contract_fixture();r[key]=value;self.rejected(r,a,c)
 def test_failed_or_relabelled_restart_current_contract_rejected(self):
  for key,value in (("historical_live_qualification_passed",True),("historical_process_continuity",True),
       ("original_producer_reexecuted",True),("sealed_artifacts_unchanged",False),
       ("current_consumer_binding_valid",False),("current_tool_bytes_rehashed",False),
       ("private_key_read",True),("guest_executed",True)):
   with self.subTest(key=key):
    r,a,c=contract_fixture();c[key]=value;self.rejected(r,a,c)
 def test_current_epoch_tools_and_mapped_elfs_must_match_both_producer_sides(self):
  for side in ("sealed_kernel_qualification_before","sealed_kernel_qualification_after"):
   for key in ("current_epoch","current_tools","current_python_mapped_elfs"):
    with self.subTest(side=side,key=key):
     r,a,c=contract_fixture();r[side][key]={"different":"binding"};self.rejected(r,a,c)
 def test_original_historical_cohort_must_be_the_same_anchor(self):
  r,a,c=contract_fixture();a["fresh_kernel_qualification"]={"other":"history"};self.rejected(r,a,c)
 def test_signature_negative_errno_must_stay_ekeyrejected(self):
  r,a,c=contract_fixture();a["negative_sample"]["expected_finit_module_errno"]=126
  r["negative_sample"]=copy.deepcopy(a["negative_sample"]);self.rejected(r,a,c)
 def test_original_module_header_negative_dt_and_image_contracts_cannot_drift(self):
  for key in ("dependency_contract","negative_sample","compiled_payload_header","kernel_image","runtime_dtb","runtime_dt_check"):
   with self.subTest(key=key):
    r,a,c=contract_fixture();r[key]={"different":"payload"};self.rejected(r,a,c)
 def test_original_six_supplier_closure_cannot_be_shortened(self):
  r,a,c=contract_fixture();a["dependency_contract"]["load_order"].pop()
  r["dependency_contract"]=copy.deepcopy(a["dependency_contract"]);self.rejected(r,a,c)
 def test_two_actual_owned_children_are_required(self):
  for key,value in (("child_started",False),("child_reaped",False),("exit_code",1)):
   for index in (0,1):
    with self.subTest(key=key,index=index):
     r,a,c=contract_fixture();r["commands"][index][key]=value;self.rejected(r,a,c)
  r,a,c=contract_fixture();r["commands"][0]["name"]="compile-static-pid1";self.rejected(r,a,c)
 def test_compiled_static_init_must_match_the_archive(self):
  r,a,c=contract_fixture();r["archive"]["verification"]["regular_files"]["init"]["sha256"]="0"*64
  self.rejected(r,a,c)
  r,a,c=contract_fixture();r["init"]["static_without_interpreter"]=False;self.rejected(r,a,c)
 def test_old_new_sources_anchor_helper_and_transport_must_stay_in_input_map(self):
  for path in contract_fixture()[0]["public_inputs"]:
   with self.subTest(path=path):
    r,a,c=contract_fixture();r["public_inputs"].pop(path);self.rejected(r,a,c)
 def test_transport_receipt_must_be_the_actual_fixed_seventeen_case_generation(self):
  r,a,c=contract_fixture();r["transport_regression"]["test_count"]=16;self.rejected(r,a,c)
  r,a,c=contract_fixture()
  r["transport_regression"]["identity"]["sha256"]="0"*64
  r["public_inputs"][str(p.TRANSPORT_RESULT)]["identity"]["sha256"]="0"*64
  self.rejected(r,a,c)
 def test_old_spmi_reference_namespace_cannot_host_new_initrd_run(self):
  args=argparse.Namespace(machine="tb371fc",work=m.B/"fresh-minimal-qemu-tb371fc-pdc-llcc-spmi-reference-fixture")
  with self.assertRaisesRegex(ValueError,"fresh record-PID1"):m.run(args)


if __name__=="__main__":unittest.main()

