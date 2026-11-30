#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Tiny-file export tests. No Docker command or real media payload is executed."""
import copy
import errno
import hashlib
import json
import os
from pathlib import Path
import signal
import stat
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock
import export_native_hwen_media as export

def inspected():
    return [{"Id":"1"*64,"Name":"/"+export.SOURCE,"Running":True,"Pid":10,
             "StartedAt":"2026-11-25T18:00:08.385204118Z",
             "Mounts":[{"Destination":"/work","Source":"/tank/hot/build","Type":"bind","RW":True}]},
            {"Id":"2"*64,"Name":"/"+export.CONSUMER,"Running":True,"Pid":11,
             "StartedAt":"2026-11-24T19:34:56.045654615Z",
             "Mounts":[{"Destination":"/work","Source":str(export.VOLUME),"Type":"volume",
                        "Name":"qemu-tb371fc-build","RW":True}]}]

LOCAL=r"""import json,os,sys,time
from pathlib import Path
mode,p=json.loads(json.dumps(sys.argv[1])),json.loads(sys.argv[2])
pid=os.getpid();start=int(Path('/proc/self/stat').read_text().rsplit(') ',1)[1].split()[19])
token={'pid':pid,'starttime_ticks':start}
print('HWEN_START '+json.dumps(token),file=sys.stderr,flush=True)
if sys.stdin.buffer.readline(16)!=b'GO\n':raise SystemExit(9)
if p.get('ready'):Path(p['ready']).write_text('work authorized')
raw=bytes.fromhex(p['hex']);sys.stdout.buffer.write(raw);sys.stdout.buffer.flush()
if p.get('lease'):
 ns={'__name__':'lease-test'};exec(WORKER_CODE,ns)
 while True:ns['check_lease']();time.sleep(.01)
if p.get('sleep'):time.sleep(60)
if p.get('no_done'):raise SystemExit(0)
if p.get('exit'):raise SystemExit(p['exit'])
print('HWEN_DONE '+json.dumps(dict(token,mode=mode,result={'copied':len(raw)})),file=sys.stderr,flush=True)
"""
LOCAL="WORKER_CODE="+repr(export.worker_program())+"\n"+LOCAL
def local(raw,**extra):
    return [sys.executable,"-B","-c",LOCAL,"source-copy",json.dumps(dict(extra,hex=raw.hex()))]

class ContractTests(unittest.TestCase):
    def test_actual_mapping_shape_and_overlay_source(self):
        rows=inspected();got=export.mounts_for(rows)
        self.assertEqual(got[export.CONSUMER]["Mounts"][0]["Source"],str(export.VOLUME))
        self.assertEqual(export.DESTINATION,export.VOLUME/"continue-91bf/hwen-media-inputs-01")
        self.assertEqual(export.CONSUMER_ROOT,Path("/work/continue-91bf/hwen-media-inputs-01"))
        self.assertEqual(set(export.FILES),{"image","initrd","rootfs","dtb"})
        self.assertEqual(len(set(export.NAMES.values())),4)

    def test_wrong_volume_shadow_mount_and_container_rejected(self):
        changes=[]
        rows=inspected();rows[1]["Mounts"][0]["Source"]="/tank/other";changes.append(rows)
        rows=inspected();rows[1]["Mounts"][0]["RW"]=False;changes.append(rows)
        rows=inspected();rows[1]["Mounts"][0]["Type"]="bind";changes.append(rows)
        rows=inspected();rows[1]["Mounts"].append({"Destination":"/work/continue-91bf","Source":"/other","Type":"bind","RW":True});changes.append(rows)
        rows=inspected();rows[0]["Mounts"].append({"Destination":"/build-hwen-91bf","Source":"/old/hot","Type":"bind","RW":True});changes.append(rows)
        rows=inspected();rows[0]["Running"]=False;changes.append(rows)
        rows=inspected();rows[0]["Id"]="short";changes.append(rows)
        rows=inspected();rows[0]["Pid"]=True;changes.append(rows)
        rows=inspected();rows[0]["Name"]="/foreign";changes.append(rows)
        for i,rows in enumerate(changes):
            with self.subTest(case=i),self.assertRaises(ValueError):export.mounts_for(rows)

    def test_destination_freshness_and_alias(self):
        with tempfile.TemporaryDirectory(prefix="hwen-export-path-") as name:
            root=Path(name);dest=root/"hwen-media-inputs-01"
            with mock.patch.object(export,"DESTINATION",dest), \
                 mock.patch.object(export.shutil,"disk_usage",return_value=type("Space",(),{"free":20*1024**3})()):
                export.fresh_destination()
                self.assertEqual(stat.S_IMODE(dest.stat().st_mode),0o700)
                with self.assertRaises(ValueError):export.fresh_destination()
            alias=root/"alias";alias.symlink_to(dest)
            with mock.patch.object(export,"DESTINATION",alias),self.assertRaises(ValueError):
                export.fresh_destination()

    def test_explicit_hashes_and_wrong_recipe_rejected_before_docker(self):
        args=type("Args",(),{"build_result_sha256":"a"*64,"media_result_sha256":"b"*64,
            "dt_result_sha256":"c"*64,"recipe_sha256":"0"*64})()
        with mock.patch.object(export.subprocess,"Popen") as popen,self.assertRaises(ValueError):
            export.export(args)
        popen.assert_not_called()
        for value in ("","A"*64,"0"*63,None):
            with self.subTest(value=value),self.assertRaises(ValueError):export.digest(value)

    def test_source_only_four_fixed_keys(self):
        ns={"__name__":"unit"};exec(export.worker_program(),ns)
        with self.assertRaises(ValueError):
            ns["work"]("source-copy",{"key":"out/certs/signing_key.pem","expected":{}})
        with self.assertRaises(ValueError):
            ns["work"]("source-copy",{"key":"image","expected":{"path":"/foreign/Image"}})
        with self.assertRaises(ValueError):ns["work"]("unknown",{})
        with self.assertRaises(ValueError):ns["work"]("source-final",{"files":{},"receipts":{}})

    def test_small_receipt_wrong_pin_and_original_ns_bytes(self):
        ns={"__name__":"unit"};exec(export.worker_program(),ns);ns["check_lease"]=lambda:None
        with tempfile.TemporaryDirectory(prefix="hwen-export-receipt-") as name:
            p=Path(name)/"receipt.json"
            raw=b'{\n  "mtime_ns": 1796021769436675295,\n  "complete": true\n}\n'
            p.write_bytes(raw);wanted=hashlib.sha256(raw).hexdigest()
            data,row=ns["small"](p,wanted)
            self.assertEqual(data["mtime_ns"],1796021769436675295)
            self.assertEqual(row["raw_utf8"].encode(),raw)
            dst=Path(name)/"copy.json";export.write_new(dst,row["raw_utf8"].encode())
            self.assertEqual(dst.read_bytes(),raw)
            with self.assertRaises(ValueError):ns["small"](p,"0"*64)
            with self.assertRaises(FileExistsError):export.write_new(dst,b"overwrite")
            self.assertEqual(dst.read_bytes(),raw)

    def test_regular_file_rejects_symlink_hardlink_and_changed_stat(self):
        ns={"__name__":"unit"};exec(export.worker_program(),ns)
        with tempfile.TemporaryDirectory(prefix="hwen-export-regular-") as name:
            root=Path(name);p=root/"payload";p.write_bytes(b"four")
            info=ns["regular"](p)
            self.assertEqual(info["sha256"],hashlib.sha256(b"four").hexdigest())
            with self.assertRaises(ValueError):ns["regular"](p,expected=dict(info,sha256="0"*64))
            alias=root/"alias";alias.symlink_to(p)
            with self.assertRaises(ValueError):ns["regular"](alias)
            link=root/"hardlink";os.link(p,link)
            with self.assertRaises(ValueError):ns["regular"](p)
            link.unlink()
            p.write_bytes(b"changed")
            with self.assertRaises(ValueError):ns["regular"](p,expected=info)

    def test_final_payload_check_is_stat_only(self):
        ns={"__name__":"unit"};exec(export.worker_program(),ns)
        with tempfile.TemporaryDirectory(prefix="hwen-export-stat-") as name:
            p=Path(name)/"payload";p.write_bytes(b"tiny")
            before=ns["regular"](p)
            with mock.patch.object(hashlib,"sha256",side_effect=AssertionError("unexpected full rehash")):
                after=ns["regular"](p,expected=before,hash_data=False)
            self.assertNotIn("sha256",after);self.assertEqual(after["stat"],before["stat"])

    def test_exact_completed_phase_contract(self):
        names=["inspect-before","source-admit",*[("source-copy-"+k) for k in export.FILES],
               "consumer-verify","source-final","inspect-after"]
        record={"commands":[{"name":n,"child_started":True,"child_reaped":True,"exit_code":0,
                  "container":None if n.startswith("inspect") else "1"*64,
                  "remote_completion_observed":True,"remote_work_authorized":True} for n in names]}
        export.verify_completed_phases(record)
        for key,val in (("exit_code",True),("exit_code",7),("child_reaped",False),
                        ("remote_completion_observed",False),("remote_work_authorized",False),("error","failed")):
            bad=copy.deepcopy(record);bad["commands"][2][key]=val
            with self.subTest(key=key),self.assertRaises(ValueError):export.verify_completed_phases(bad)
        bad=copy.deepcopy(record);bad["commands"].pop()
        with self.assertRaises(ValueError):export.verify_completed_phases(bad)

class CopyTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(prefix="hwen-export-runner-");self.root=Path(self.temp.name)
        self.record={"complete":False,"commands":[]};self.runner=export.Runner(self.record,self.root)
        self.space=mock.patch.object(export.shutil,"disk_usage",return_value=type("Space",(),{"free":20*1024**3})());self.space.start()
        self.stop=mock.patch.object(self.runner,"remote_stop");self.stopper=self.stop.start()
    def tearDown(self):
        self.stop.stop();self.space.stop();self.temp.cleanup()
    def reaped(self):
        row=self.record["commands"][-1]
        self.assertTrue(row["child_started"]);self.assertTrue(row["child_reaped"])
        with self.assertRaises(ChildProcessError):os.waitpid(row["pid"],os.WNOHANG)
        saved=json.loads((self.root/"export-result.json").read_bytes())
        self.assertEqual(saved["commands"],self.record["commands"])
        return row

    def test_real_exclusive_small_stream_and_handshake(self):
        result=self.runner.run("tiny-copy",local(b"payload"),container="unit",copy_name="Image",limit=7,timeout=5)
        self.assertEqual(result,{"copied":7});self.assertEqual((self.root/"Image").read_bytes(),b"payload")
        row=self.reaped();self.assertEqual(row["exit_code"],0)
        self.assertTrue(row["remote_work_authorized"]);self.assertTrue(row["remote_completion_observed"])
        self.stopper.assert_not_called()

    def test_real_partial_failure_is_retained_and_cannot_overwrite(self):
        with self.assertRaises(ValueError):
            self.runner.run("partial-copy",local(b"part",exit=7),container="unit",copy_name="Image",limit=8,timeout=5)
        row=self.reaped();self.assertEqual(row["exit_code"],7);self.assertFalse(row["remote_completion_observed"])
        self.assertEqual((self.root/"Image").read_bytes(),b"part");self.stopper.assert_called_once()
        with mock.patch.object(export.subprocess,"Popen") as popen,self.assertRaises(FileExistsError):
            self.runner.run("retry-must-fail",local(b"overwrite"),container="unit",copy_name="Image",limit=9,timeout=5)
        popen.assert_not_called();self.assertEqual((self.root/"Image").read_bytes(),b"part")
        self.assertFalse(self.record["complete"])

    def test_real_short_success_and_oversize_both_fail(self):
        for raw,limit,name in ((b"short",8,"Image"),(b"too-long",2,"initramfs-native-display-hwen.img")):
            with self.subTest(raw=raw),self.assertRaises(ValueError):
                self.runner.run("size-"+name.split(".")[0],local(raw),container="unit",copy_name=name,limit=limit,timeout=5)
            self.reaped()
        self.assertFalse(self.record["complete"])

    def test_checkpoint_enospc_never_authorizes_payload_read(self):
        original=self.runner.checkpoint;injected=False;ready=self.root/"should-not-exist"
        def checkpoint():
            nonlocal injected
            if not injected and self.record["commands"] and self.record["commands"][-1]["child_started"]:
                injected=True;raise OSError(errno.ENOSPC,"injected first postspawn checkpoint failure")
            original()
        with mock.patch.object(self.runner,"checkpoint",side_effect=checkpoint),self.assertRaises(OSError):
            self.runner.run("checkpoint-failure",local(b"secret-not-read",ready=str(ready)),
                            container="unit",copy_name="Image",limit=15,timeout=5)
        row=self.reaped();self.assertTrue(injected);self.assertNotIn("remote_work_authorized",row)
        self.assertFalse(ready.exists());self.assertEqual((self.root/"Image").stat().st_size,0)

    def test_real_timeout_reaps_and_keeps_partial_file(self):
        with self.assertRaises(ValueError):
            self.runner.run("timeout",local(b"p",sleep=True),container="unit",copy_name="Image",limit=4,timeout=.3)
        row=self.reaped();self.assertTrue(row["termination_requested"]);self.assertNotEqual(row["exit_code"],0)
        self.assertEqual((self.root/"Image").read_bytes(),b"p");self.stopper.assert_called_once()


    def test_exit_zero_without_done_is_not_success(self):
        with self.assertRaises(ValueError):
            self.runner.run("missing-done",local(b"full",no_done=True),container="unit",copy_name="Image",limit=4,timeout=5)
        row=self.reaped();self.assertEqual(row["exit_code"],0)
        self.assertFalse(row["remote_completion_observed"]);self.assertIn("unobserved",row["error"])
        self.assertEqual((self.root/"Image").read_bytes(),b"full")

    def test_actual_worker_lease_loss_aborts_partial_copy(self):
        ready=self.root/"lease-ready";created=[];errors=[]
        original=export.subprocess.Popen
        def launch(*args,**kwargs):
            proc=original(*args,**kwargs);created.append(proc);return proc
        def close_lease():
            try:
                deadline=time.monotonic()+4
                while not ready.exists() and time.monotonic()<deadline:time.sleep(.01)
                if not ready.exists():raise RuntimeError("worker did not reach the lease check")
                created[0].stdin.close()
            except BaseException as e:errors.append(e)
        thread=threading.Thread(target=close_lease);thread.start()
        try:
            with mock.patch.object(export.subprocess,"Popen",side_effect=launch),self.assertRaises(ValueError):
                self.runner.run("lost-lease",local(b"p",lease=True,ready=str(ready)),
                                container="unit",copy_name="Image",limit=8,timeout=6)
        finally:thread.join(5)
        self.assertFalse(thread.is_alive());self.assertEqual(errors,[])
        row=self.reaped();self.assertEqual(row["exit_code"],1)
        self.assertIn("export owner closed the input lease",row["stderr"])
        self.assertEqual((self.root/"Image").read_bytes(),b"p")

if __name__=="__main__":unittest.main(verbosity=2)
