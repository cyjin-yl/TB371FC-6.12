#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Focused new-media contract tests; no old image/archive or VM is opened."""
from __future__ import annotations
import copy
import errno
import hashlib
import json
import os
from pathlib import Path
import select
import signal
import stat
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock
import build_native_display_hwen_media as media

HERE=Path(__file__).resolve().parent
HELPER=media.load_pinned(HERE/"build_native_display_media.py",media.MEDIA_HELPER_SHA,"hwen_media_test_algorithms")
MANIFEST=media.read_json(HERE/"native-display-initramfs-sources.json")
media.pin(HERE/"native-display-initramfs-sources.json",media.WHITELIST_SHA)
PATHS=media.read_json(HERE/"hwen-module-paths.json")
media.pin(HERE/"hwen-module-paths.json","475a7e0e910618d540c7690eea60c7085e4c725d2c099a3eeda64ec65758eb97")
def value(text):
    raw=text.encode()
    return {"bytes":len(raw),"sha256":hashlib.sha256(raw).hexdigest()}
def cohort():
    rows={name:{**value(name),"mode":0o600} for name in sorted(set(PATHS)|media.KBUILD_METADATA)}
    build={"construction_profile":media.PROFILE,"expected_module_paths":PATHS,
        "modules":{media.BUILD_PREFIX+n:media.payload_id(rows[n]) for n in PATHS},
        "module_metadata":{n:{"installed":media.payload_id(rows[n])} for n in media.KBUILD_METADATA},
        "artifacts":{"Image":value("fresh-image"),"kernel.btf":value("fresh-btf"),
                     "signing-cert.der":value("public-certificate")}}
    contract={"release":media.RELEASE,"diagnostic_dtb_role":"diagnostic-only-not-native-board-model",
        "relative_modules":PATHS,"files":{media.BUILD_PREFIX+n:r for n,r in rows.items()}}
    return build,contract,rows
def dt_record():
    return {"schema":"tb371fc-native-hwen-dtb-v1","dtb":media.RUNTIME_DTB_ID,
        "base_dtb":{"bytes":126965,"sha256":"e3e23375aa81d35433c3186a7f612c232f58c05b513d7bdead2fc3c0f17c90a1"}}
def binding(build):
    return media.media_binding(build,{"path":"/new/build-result.json",**value("new-build-receipt")},
          dt_record(),{"path":"/new/dt-result.json",**value("new-dt-receipt")})
def terminal_record():
    build,unused,rows=cohort();bound=binding(build)
    return {"schema":media.SCHEMA,"input_profile":media.PROFILE,
        "kernel_build":bound["kernel_build"],"runtime_dt_derivation":bound["runtime_dt_derivation"],
        "runtime_dt_binding":bound,"public_signing_certificate":bound["public_signing_certificate"],
        "image":bound["kernel_image"],"initrd":dict(value("new-initrd"),bytes=4096),
        "rootfs":{"bytes":4*1024**3,"sha256":"1"*64,"label":"tb371fc-r7-f45"},
        "dtb":media.RUNTIME_DTB_ID,
        "commands":[{"name":n,"child_started":True,"child_reaped":True,"exit_code":0} for n in media.PHASES],
        "copied_base_verified_before_any_image_write":True,
        "copied_base_verification":{"bytes":4*1024**3,"sha256":media.ROOT_BASE_SHA},
        "source_inputs_unchanged":True,"kernel_requalified":True,"runtime_dtb_requalified":True,
        "root_module_count":84,"archive_contract":{"paths":574,"regular_files":409},
        "initrd_inventory":{"included_module_count":24},
        **{k:False for k in ("guest_executed","module_signature_runtime_verified",
             "old_initramfs_archives_read","private_key_read","old_native_acceptance_inherited",
             "diagnostic_board_dtb_used_as_runtime_input")}}

class ContractTests(unittest.TestCase):
    def test_explicit_output_roots_and_rejections(self):
        for root in (Path("/work"),Path("/build-hwen-91bf")):
            self.assertEqual(media.output_parent(root/"native-display-hwen-media-unit"),root)
        for path in (Path("native-display-hwen-media-unit"),Path("/tmp/native-display-hwen-media-unit"),
                     Path("/work/nested/native-display-hwen-media-unit"),Path("/build-hwen-91bf/old-media"),
                     Path("/work/../build-hwen-91bf/native-display-hwen-media-unit")):
            with self.subTest(path=path),self.assertRaises(ValueError):
                media.output_parent(path)

    def test_output_existing_and_alias_rejected(self):
        with tempfile.TemporaryDirectory(prefix="hwen-media-path-") as dirname:
            root=Path(dirname);present=root/"native-display-hwen-media-existing";present.mkdir()
            link=root/"native-display-hwen-media-alias";link.symlink_to(present)
            with mock.patch.object(media,"OUTPUT_PARENTS",frozenset((root,))):
                for path in (present,link):
                    with self.subTest(path=path),self.assertRaises(ValueError):
                        media.output_location(path)
                media.output_location(root/"native-display-hwen-media-fresh")

    def test_exact_new_cohort_adapter(self):
        build,contract,rows=cohort()
        self.assertEqual(media.module_contract(build,contract),rows)
        self.assertEqual(len([n for n in rows if n.endswith(".ko")]),84)
        self.assertTrue(set(MANIFEST["initrd_module_paths"])<=set(rows))

    def test_module_namespace_payload_mode_and_role_rejected(self):
        build,contract,rows=cohort()
        cases=[]
        bad=copy.deepcopy(contract);bad["files"].pop(media.BUILD_PREFIX+PATHS[0]);cases.append(bad)
        bad=copy.deepcopy(contract);bad["files"][media.BUILD_PREFIX+"extra.ko"]=dict(rows[PATHS[0]]);cases.append(bad)
        bad=copy.deepcopy(contract);bad["files"][media.BUILD_PREFIX+PATHS[0]]["sha256"]="0"*64;cases.append(bad)
        bad=copy.deepcopy(contract);bad["files"][media.BUILD_PREFIX+PATHS[0]]["mode"]=0o644;cases.append(bad)
        bad=copy.deepcopy(contract);bad["diagnostic_dtb_role"]="runtime-dtb";cases.append(bad)
        bad=copy.deepcopy(contract);bad["release"]="other";cases.append(bad)
        for bad in cases:
            with self.subTest(bad=bad.get("release")),self.assertRaises(ValueError):
                media.module_contract(build,bad)

    def test_new_kernel_and_exact_runtime_dt_required(self):
        build,unused,rows=cohort()
        self.assertEqual(binding(build)["runtime_dtb"],media.RUNTIME_DTB_ID)
        old=copy.deepcopy(build);old["construction_profile"]="r7-native-display-v1"
        with self.assertRaises(ValueError):
            binding(old)
        bad=dt_record();bad["dtb"]=bad["base_dtb"]
        with self.assertRaises(ValueError):
            media.media_binding(build,{},bad,{})
        bad=dt_record();bad["schema"]="previous-native-dt"
        with self.assertRaises(ValueError):
            media.media_binding(build,{},bad,{})

    def test_archive_contract_uses_new_signed_cohort_and_exact_metadata(self):
        build,contract,rows=cohort()
        indexes={name:value(name) for name in HELPER.INDEX_NAMES}
        expected=HELPER.expected_archive_map(MANIFEST,rows,indexes)
        self.assertEqual(len(expected),574)
        self.assertEqual(sum(v["kind"]=="regular" for v in expected.values()),409)
        entries={}
        for name,wanted in expected.items():
            actual=dict(wanted,uid=0,gid=0,nlink=1)
            if wanted["kind"]=="regular":
                actual["stored_size"]=wanted["size"]
            elif wanted["kind"]=="directory":
                actual["size"]=0
            entries[name]=actual
        parsed=type("Parsed",(),{"entries":entries,"records":len(entries)})()
        archive=type("Archive",(),{"supplier_inventory":staticmethod(lambda unused:{"included_module_count":24})})
        got,inventory=media.verify_new_archive(HELPER,archive,parsed,expected,MANIFEST,rows)
        self.assertEqual(got["paths"],574)
        name=media.PREFIX+MANIFEST["initrd_module_paths"][0]
        for change in ({"sha256":"0"*64},{"mode":stat.S_IFREG|0o644},{"uid":1000},
                       {"kind":"symlink","target":"/old/module"},{"nlink":2}):
            bad=copy.deepcopy(entries);bad[name].update(change)
            parsed_bad=type("Parsed",(),{"entries":bad,"records":len(bad)})()
            with self.subTest(change=change),self.assertRaises(ValueError):
                media.verify_new_archive(HELPER,archive,parsed_bad,expected,MANIFEST,rows)

    def test_runtime_map_keeps_hash_schema_without_mutating_input(self):
        with tempfile.TemporaryDirectory(prefix="hwen-media-runtime-") as name:
            path=Path(name)/"new-public";path.write_bytes(b"new public payload")
            original={"runtime_files":{"boot/Image":"0"*64,"retained/firmware":"1"*64},"schema_version":1}
            before=copy.deepcopy(original)
            got=media.update_runtime(original,{"boot/Image":path},{"schema":media.SCHEMA})
            self.assertEqual(got["runtime_files"]["boot/Image"],media.identity(path)["sha256"])
            self.assertEqual(got["runtime_files"]["retained/firmware"],"1"*64)
            self.assertEqual(got["input_profile"],media.PROFILE)
            self.assertFalse(got["previous_runtime_acceptance_inherited"])
            self.assertEqual(original,before)
            bad={"runtime_files":{"name":{"sha256":"0"*64}}}
            with self.assertRaises(ValueError):
                media.update_runtime(bad,{},{})

    def test_profile_does_not_claim_historical_dtb_or_old_signing_key(self):
        build,unused,rows=cohort()
        old={"board_dtb_sha256":"a"*64,"profile":"old-profile",
             "autofs_module_signature":{"sig_key":"old"},"staging_receipt_sha256":"b"*64,
             "vm_module_signature_enforcement_required":True}
        before=copy.deepcopy(old)
        got=media.update_profile(old,build,{"artifact":value("bootstrap")},binding(build),"c"*64)
        self.assertEqual(got["historical_embedded_board_dtb_sha256"],"a"*64)
        self.assertEqual(got["runtime_board_dtb_sha256"],media.RUNTIME_DTB_ID["sha256"])
        self.assertNotIn("board_dtb_sha256",got)
        self.assertNotIn("autofs_module_signature",got)
        self.assertNotIn("staging_receipt_sha256",got)
        self.assertEqual(got["public_signing_certificate_sha256"],
                         build["artifacts"]["signing-cert.der"]["sha256"])
        self.assertTrue(got["vm_module_signature_enforcement_required"])
        self.assertEqual(old,before)

    def test_terminal_record_requires_all_real_phases(self):
        good=terminal_record();media.validate_final(good)
        for key,val in (("exit_code",True),("exit_code",7),("child_started",False),("child_reaped",False),
                        ("error","failed")):
            bad=copy.deepcopy(good);bad["commands"][3][key]=val
            with self.subTest(key=key,val=val),self.assertRaises(ValueError):
                media.validate_final(bad)
        bad=copy.deepcopy(good);bad["commands"].pop()
        with self.assertRaises(ValueError):
            media.validate_final(bad)

    def test_terminal_binding_base_and_claim_mutations_rejected(self):
        good=terminal_record()
        changes=[("input_profile","r7-native-display-v1"),("source_inputs_unchanged",False),
             ("kernel_requalified",False),("runtime_dtb_requalified",False),
             ("copied_base_verified_before_any_image_write",False),("guest_executed",True),
             ("private_key_read",True),("old_native_acceptance_inherited",True),
             ("diagnostic_board_dtb_used_as_runtime_input",True)]
        for name,value_ in changes:
            bad=copy.deepcopy(good);bad[name]=value_
            with self.subTest(name=name),self.assertRaises(ValueError):
                media.validate_final(bad)
        for name in ("copied_base_verification","public_signing_certificate","image","dtb"):
            bad=copy.deepcopy(good);bad[name]=dict(bad[name],sha256="f"*64)
            with self.subTest(name=name),self.assertRaises(ValueError):
                media.validate_final(bad)

class RunnerTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(prefix="hwen-media-runner-")
        self.work=Path(self.temp.name)
        self.record={"complete":False,"commands":[]}
        self.runner=media.MediaRunner(self.work,self.record,echo=False)
        self.space=mock.patch.object(media.shutil,"disk_usage",return_value=type("Usage",(),{"free":20*1024**3})())
        self.space.start()

    def tearDown(self):
        self.space.stop();self.temp.cleanup()

    def reaped(self):
        row=self.record["commands"][-1]
        self.assertTrue(row["child_started"]);self.assertTrue(row["child_reaped"])
        with self.assertRaises(ChildProcessError):
            os.waitpid(row["pid"],os.WNOHANG)
        self.assertEqual(media.read_json(self.work/"media-result.json")["commands"],self.record["commands"])
        return row

    def test_real_file_backed_stdin_and_artifact_stdout(self):
        raw=b"fresh\0new\npayload"
        target=self.work/"main.cpio"
        result=self.runner.run("binary-stdio",[sys.executable,"-c",
               "import sys; d=sys.stdin.buffer.read(); sys.stdout.buffer.write(d); print('diagnostic',file=sys.stderr)"],
               input_data=raw,stdout_path=target,read_output=False,timeout=10,output_limit=1024)
        self.assertEqual(result,target);self.assertEqual(target.read_bytes(),raw)
        row=self.reaped();self.assertEqual(row["exit_code"],0)
        self.assertEqual((self.work/"001-binary-stdio.stdin").read_bytes(),raw)
        self.assertEqual(row["stdout"],{"path":str(target),**media.identity(target)})

    def test_real_nonzero_child_retains_error_and_output(self):
        with self.assertRaises(ValueError):
            self.runner.run("failed-child",[sys.executable,"-c","print('kept failure');raise SystemExit(7)"],timeout=10)
        row=self.reaped();self.assertEqual(row["exit_code"],7);self.assertIn("error",row)
        self.assertIn(b"kept failure",Path(row["stdout"]["path"]).read_bytes())
        self.assertFalse(self.record["complete"])

    def test_fast_child_output_limit_is_checked_after_exit(self):
        with self.assertRaises(ValueError):
            self.runner.run("fast-output",[sys.executable,"-c","import sys;sys.stdout.buffer.write(b'x'*8192)"],
                            timeout=10,output_limit=1024)
        row=self.reaped();self.assertIn("output limit",row["error"])
        self.assertGreater(row["stdout"]["bytes"],1024)
        self.assertFalse(self.record["complete"])

    def test_real_timeout_reaps_owned_child(self):
        with self.assertRaises(subprocess.TimeoutExpired):
            self.runner.run("timeout",[sys.executable,"-c","import time;time.sleep(60)"],timeout=.15)
        row=self.reaped();self.assertTrue(row["termination_requested"]);self.assertNotEqual(row["exit_code"],0)

    def test_postspawn_checkpoint_enospc_reaps_child_and_closes_descendant_pipe(self):
        ready=self.work/"grandchild-ready"
        rd,wr=os.pipe();original_popen=subprocess.Popen;original_checkpoint=self.runner.checkpoint
        created=[];parent_write_open=True
        child_code=("import os,subprocess,sys,time;from pathlib import Path;"
            "p=subprocess.Popen([sys.executable,'-c','import time;time.sleep(60)'],pass_fds=("+str(wr)+",));"
            "Path("+repr(str(ready))+").write_text(str(p.pid));time.sleep(60)")
        def launch(*args,**kwargs):
            kwargs["pass_fds"]=(wr,)
            proc=original_popen(*args,**kwargs);created.append(proc);return proc
        injected=False
        def checkpoint():
            nonlocal injected,parent_write_open
            if not injected and self.record["commands"] and self.record["commands"][-1]["child_started"]:
                deadline=time.monotonic()+5
                while not ready.exists() and time.monotonic()<deadline:
                    time.sleep(.01)
                self.assertTrue(ready.exists(),"actual grandchild did not start")
                injected=True;os.close(wr);parent_write_open=False
                raise OSError(errno.ENOSPC,"injected receipt storage failure")
            original_checkpoint()
        try:
            with mock.patch.object(media.subprocess,"Popen",side_effect=launch), \
                    mock.patch.object(self.runner,"checkpoint",side_effect=checkpoint):
                with self.assertRaises(OSError):
                    self.runner.run("checkpoint-failure",[sys.executable,"-c",child_code],timeout=10)
            row=self.reaped()
            self.assertTrue(injected);self.assertTrue(row["termination_requested"])
            self.assertIn("injected receipt storage failure",row["error"])
            self.assertTrue(select.select([rd],[],[],3)[0],"descendant pipe did not close")
            self.assertEqual(os.read(rd,1),b"")
        finally:
            if parent_write_open:os.close(wr)
            os.close(rd)
            for proc in created:
                if proc.poll() is None:
                    os.killpg(proc.pid,signal.SIGKILL);proc.wait()

    def test_cancel_space_and_foreign_output_fail_before_spawn(self):
        self.runner.cancelled=signal.SIGTERM
        with mock.patch.object(media.subprocess,"Popen") as popen,self.assertRaises(InterruptedError):
            self.runner.run("cancelled",["false"])
        popen.assert_not_called();self.runner.cancelled=None
        with mock.patch.object(media.shutil,"disk_usage",return_value=type("Usage",(),{"free":0})()), \
                mock.patch.object(media.subprocess,"Popen") as popen,self.assertRaises(ValueError):
            self.runner.run("space",["false"])
        popen.assert_not_called()
        with mock.patch.object(media.subprocess,"Popen") as popen,self.assertRaises(ValueError):
            self.runner.run("foreign",["false"],stdout_path=self.work.parent/"outside.cpio")
        popen.assert_not_called()

if __name__=="__main__":
    unittest.main(verbosity=2)
