#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Reject misleading terminal markers before the actual guest runner is used."""
import argparse,copy,importlib.util,json
from pathlib import Path
import unittest
spec=importlib.util.spec_from_file_location("fresh_guest_tested",Path(__file__).with_name("run_fresh_minimal_guest_pdc_llcc_spmi_reference.py"))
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
  with self.assertRaisesRegex(ValueError,"fresh PDC, LLCC and SPMI reference output"):
   m.run(args)

 def test_combined_reference_cannot_reuse_pdc_only_output_namespace(self):
  args=argparse.Namespace(machine="tb371fc",work=m.B/"fresh-minimal-qemu-tb371fc-pdc-v2-reference-fixture")
  with self.assertRaisesRegex(ValueError,"fresh PDC, LLCC and SPMI reference output"):
   m.run(args)

 def test_spmi_reference_cannot_reuse_pdc_llcc_only_output_namespace(self):
  args=argparse.Namespace(machine="tb371fc",work=m.B/"fresh-minimal-qemu-tb371fc-pdc-llcc-reference-fixture")
  with self.assertRaisesRegex(ValueError,"fresh PDC, LLCC and SPMI reference output"):
   m.run(args)

if __name__=="__main__":unittest.main()
