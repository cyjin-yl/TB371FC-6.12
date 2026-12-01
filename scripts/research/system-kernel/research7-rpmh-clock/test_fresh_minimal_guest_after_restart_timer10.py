#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Reject misleading terminal markers before the actual guest runner is used."""
import importlib.util,json
from pathlib import Path
import unittest
spec=importlib.util.spec_from_file_location("fresh_guest_tested",Path(__file__).with_name("run_fresh_minimal_guest_after_restart_timer10.py"))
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
if __name__=="__main__":unittest.main()
