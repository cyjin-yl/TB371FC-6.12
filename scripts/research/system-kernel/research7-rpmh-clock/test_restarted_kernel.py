#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Regression checks for the one observed restart; all file fixtures are retained."""
import copy
import hashlib
import importlib.util
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
HERE=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location("restart_contract",HERE/"qualify_restarted_kernel.py")
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
OLD={"st_ctime_ns":1796104377463481921,"st_dev":171,"st_gid":0,"st_ino":22078131,
     "st_mode":33261,"st_mtime_ns":1749934299000000000,"st_nlink":1,"st_size":132352,"st_uid":0}
ROOT={"st_ctime_ns":1796105885706050165,"st_dev":236,"st_gid":0,"st_ino":22085209,
      "st_mode":16877,"st_mtime_ns":1796105885706050165,"st_nlink":1,"st_size":3,"st_uid":0}


def epoch_fixture():
 host={"schema":"tb371fc-c2-post-restart-host-snapshot-v3","host_boot_id":m.HOST_BOOT_ID,
       "host_boot_id_path":"/proc/sys/kernel/random/boot_id","container_boot_id":m.CONTAINER_BOOT_ID,
       "container_boot_id_path":"/proc/18169/root/proc/sys/kernel/random/boot_id",
       "observer_namespace":"CT102 docker host",
       "init_start_ticks":m.INIT_START_TICKS,"container_root_stat":copy.deepcopy(ROOT),
       "container":{"Id":m.CONTAINER,"Image":m.IMAGE,"ReadonlyRootfs":True,
        "Memory":12884901888,"MemorySwap":12884901888,
        "Mounts":[{"Type":"bind","Source":m.HOST_BIND,"Destination":str(m.B),"Mode":"","Propagation":"rprivate","RW":True}],
        "State":{"Running":True,"Status":"running","Pid":m.INIT_PID,"StartedAt":m.STARTED,
          "Dead":False,"Paused":False,"Restarting":False,"OOMKilled":False,"Error":"","ExitCode":0}}}
 live={"init_start_ticks":m.INIT_START_TICKS,"boot_id":host["container_boot_id"],"root_stat":copy.deepcopy(ROOT),
       "root_readonly":True,"memory_max":12884901888,"memory_swap_max":0}
 return host,live


class RestartContractTests(unittest.TestCase):
 def fixture(self,raw=b"sealed public receipt\n"):
  root=Path("/work/restart-consumer-fixtures01-1c9330");root.mkdir(exist_ok=True)
  directory=Path(tempfile.mkdtemp(prefix="case-",dir=root))
  path=directory/"input";path.write_bytes(raw)
  return path,{"bytes":len(raw),"sha256":hashlib.sha256(raw).hexdigest()}

 def test_observed_device_transition_accepts_exact_other_fields(self):
  current={**OLD,"st_dev":236}
  self.assertEqual(m.fixed_device_transition(OLD,current),{"st_dev":[171,236]})

 def test_arbitrary_or_unchanged_device_numbers_rejected(self):
  for olddev,newdev in ((171,237),(172,236),(171,171),(236,236)):
   with self.subTest(old=olddev,new=newdev),self.assertRaises(ValueError):
    m.fixed_device_transition({**OLD,"st_dev":olddev},{**OLD,"st_dev":newdev})

 def test_each_other_metadata_field_is_strict(self):
  for field in set(m.STAT_KEYS)-{"st_dev"}:
   with self.subTest(field=field),self.assertRaises(ValueError):
    m.fixed_device_transition(OLD,{**OLD,"st_dev":236,field:OLD[field]+1})

 def test_boolean_or_missing_stat_field_rejected(self):
  with self.assertRaises(ValueError):m.fixed_device_transition(OLD,{**OLD,"st_dev":236,"st_uid":False})
  broken={**OLD,"st_dev":236};del broken["st_nlink"]
  with self.assertRaises(ValueError):m.fixed_device_transition(OLD,broken)

 def test_exact_host_and_live_epoch_accepted(self):
  host,live=epoch_fixture()
  self.assertEqual(m.validate_host_snapshot(host,live)["started_at"],m.STARTED)

 def test_container_image_identity_and_readonly_changes_rejected(self):
  for key,value in (("Id","0"*64),("Image","sha256:"+"0"*64),("ReadonlyRootfs",False),
                    ("Memory",1024),("MemorySwap",12884901889)):
   host,live=epoch_fixture();host["container"][key]=value
   with self.subTest(field=key),self.assertRaises(ValueError):m.validate_host_snapshot(host,live)

 def test_mount_source_target_mode_and_rw_changes_rejected(self):
  for key,value in (("Source","/different"),("Destination","/different"),("RW",False),
                    ("Mode","ro"),("Propagation","shared"),("Type","volume")):
   host,live=epoch_fixture();host["container"]["Mounts"][0][key]=value
   with self.subTest(field=key),self.assertRaises(ValueError):m.validate_host_snapshot(host,live)

 def test_second_restart_and_dead_instance_rejected(self):
  for key,value in (("StartedAt","2026-12-01T11:06:00Z"),("Pid",m.INIT_PID+1),("Running",False),
                    ("Paused",True),("Restarting",True),("OOMKilled",True),("Dead",True)):
   host,live=epoch_fixture();host["container"]["State"][key]=value
   with self.subTest(field=key),self.assertRaises(ValueError):m.validate_host_snapshot(host,live)

 def test_boot_init_ticks_or_current_root_resources_changed_rejected(self):
  for key,value in (("boot_id","another-boot"),("init_start_ticks",m.INIT_START_TICKS+1),
                    ("root_readonly",False),("memory_max",1024),("memory_swap_max",1),
                    ("root_stat",{**ROOT,"st_dev":237})):
   host,live=epoch_fixture();live[key]=value
   with self.subTest(field=key),self.assertRaises(ValueError):m.validate_host_snapshot(host,live)

 def test_boot_id_collection_namespaces_and_paths_are_pinned(self):
  for key,value in (("container_boot_id",m.HOST_BOOT_ID),("host_boot_id",m.CONTAINER_BOOT_ID),
                    ("observer_namespace","container"),("host_boot_id_path","/different"),
                    ("container_boot_id_path","/proc/sys/kernel/random/boot_id")):
   host,live=epoch_fixture();host[key]=value
   with self.subTest(field=key),self.assertRaises(ValueError):m.validate_host_snapshot(host,live)

 def test_real_public_byte_pin_and_mutation(self):
  path,wanted=self.fixture();self.assertEqual(m.ordinary_payload(path,wanted)[1]["identity"],wanted)
  path.write_bytes(b"changed public receipt\n")
  with self.assertRaises(ValueError):m.ordinary_payload(path,wanted)

 def test_real_hardlinked_input_rejected(self):
  path,wanted=self.fixture();os.link(path,path.with_name("retained-hardlink"))
  with self.assertRaises(ValueError):m.ordinary_payload(path,wanted)

 def test_real_symlink_input_rejected(self):
  path,wanted=self.fixture();link=path.with_name("deliberate-negative-symlink");link.symlink_to(path.name)
  with self.assertRaises(ValueError):m.ordinary_payload(link,wanted)

 def test_real_same_byte_rename_replacement_during_read_rejected(self):
  path,wanted=self.fixture();original_open=Path.open
  class Reader:
   def __enter__(self):
    self.stream=original_open(path,"rb");return self
   def read(self,n):
    raw=self.stream.read(n);path.rename(path.with_name("original-retained"))
    with original_open(path,"wb") as stream:stream.write(raw)
    return raw
   def __exit__(self,*args):self.stream.close()
  def open_file(current,*args,**kwargs):
   return Reader() if current==path and args==("rb",) else original_open(current,*args,**kwargs)
  with patch.object(Path,"open",open_file),self.assertRaises(ValueError):m.ordinary_payload(path,wanted)
  self.assertTrue(path.with_name("original-retained").exists())

 def test_real_growth_during_read_rejected(self):
  path,wanted=self.fixture();original_open=Path.open;read_sizes=[]
  class Reader:
   def __enter__(self):
    with original_open(path,"ab") as stream:stream.write(b"growth")
    self.stream=original_open(path,"rb");return self
   def read(self,n):read_sizes.append(n);return self.stream.read(n)
   def __exit__(self,*args):self.stream.close()
  def open_file(current,*args,**kwargs):
   return Reader() if current==path and args==("rb",) else original_open(current,*args,**kwargs)
  with patch.object(Path,"open",open_file),self.assertRaises(ValueError):m.ordinary_payload(path,wanted)
  self.assertEqual(read_sizes,[wanted["bytes"]+1])


if __name__=="__main__":unittest.main()
