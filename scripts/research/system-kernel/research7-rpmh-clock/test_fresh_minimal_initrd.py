#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Format/dependency fixtures, not qualified signatures or guest observations."""
import importlib.util
from pathlib import Path
import struct
import sys
import tempfile
import importlib
import unittest

HERE=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location("fresh_minimal_builder_tested",HERE/"build_fresh_minimal_initrd.py")
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)


def signed_fixture(name,deps=(),extra=b""):
    # A minimal ELF64 relocatable object with a real section table. The
    # appended bytes deliberately are NOT a cryptographic signature.
    strings=b"\0.shstrtab\0.modinfo\0"
    info=b"name="+name.encode()+b"\0depends="+",".join(deps).encode()+b"\0"+extra
    header=bytearray(64)
    header[:16]=b"\x7fELF\x02\x01\x01"+b"\0"*9
    struct.pack_into("<HHI",header,16,1,183,1)
    struct.pack_into("<H",header,52,64)
    strings_off=64;info_off=strings_off+len(strings)
    table_off=(info_off+len(info)+7)&~7
    struct.pack_into("<Q",header,40,table_off)
    struct.pack_into("<HHH",header,58,64,3,1)
    null=b"\0"*64
    shstr=struct.pack("<IIQQQQIIQQ",1,3,0,0,strings_off,len(strings),0,0,1,0)
    modinfo=struct.pack("<IIQQQQIIQQ",11,1,0,0,info_off,len(info),0,0,1,0)
    elf=bytes(header)+strings+info
    elf+=b"\0"*(table_off-len(elf))+null+shstr+modinfo
    sig=b"not-a-real-PKCS7-fixture"
    footer=struct.pack(">BBBBB3sI",0,0,2,0,0,b"\0"*3,len(sig))
    return elf+sig+footer+m.SIGNATURE_MAGIC,elf


class Formats(unittest.TestCase):
    def graph(self):
        dependencies={
            m.AUTOFS:[],
            m.SUPPLIERS[0]:["interconnect_qcom"],
            m.SUPPLIERS[1]:["icc_rpmh"],
            m.SUPPLIERS[2]:[],
            "kernel/drivers/interconnect/qcom/interconnect_qcom.ko":[],
            "kernel/drivers/interconnect/qcom/icc-rpmh.ko":["interconnect_qcom"],
        }
        modules={p:signed_fixture(Path(p).stem.replace("-","_"),d)[0] for p,d in dependencies.items()}
        names={Path(p).stem.replace("-","_"):p for p in modules}
        dep="\n".join(p+": "+" ".join(names[x] for x in d) for p,d in dependencies.items())+"\n"
        return modules,dep

    def test_negative_derivative_removes_only_appended_signature(self):
        raw,elf=signed_fixture("autofs4")
        self.assertEqual(m.unsigned_module(raw),elf)
        self.assertTrue(raw.startswith(m.unsigned_module(raw)))
        self.assertNotEqual(raw,elf)

    def test_unsigned_input_is_not_accepted_as_signed(self):
        raw,elf=signed_fixture("autofs4")
        with self.assertRaises(ValueError):
            m.unsigned_module(elf)

    def test_foreign_signature_kind_rejected(self):
        raw,_=signed_fixture("autofs4")
        at=len(raw)-len(m.SIGNATURE_MAGIC)-12
        bad=raw[:at+2]+b"\x01"+raw[at+3:]
        with self.assertRaises(ValueError):
            m.unsigned_module(bad)

    def test_signature_length_escape_rejected(self):
        raw,_=signed_fixture("autofs4")
        at=len(raw)-len(m.SIGNATURE_MAGIC)-4
        bad=raw[:at]+b"\xff"*4+raw[at+4:]
        with self.assertRaises(ValueError):
            m.unsigned_module(bad)

    def test_elf_modinfo_with_non_ascii_author(self):
        raw,_=signed_fixture("qnoc_sm8250",["icc_rpmh"],b"author=Jos\xc3\xa9\0")
        self.assertEqual(m.elf_modinfo(raw),("qnoc_sm8250",["icc_rpmh"]))

    def test_wrong_architecture_rejected(self):
        raw,_=signed_fixture("autofs4")
        bad=raw[:18]+struct.pack("<H",62)+raw[20:]
        with self.assertRaises(ValueError):
            m.elf_modinfo(bad)

    def test_missing_module_name_rejected(self):
        raw,_=signed_fixture("autofs4")
        raw=raw.replace(b"name=autofs4",b"xxxx=autofs4")
        with self.assertRaises(ValueError):
            m.elf_modinfo(raw)

    def test_signed_dependency_closure_matches_index(self):
        modules,dep=self.graph()
        result=m.dependency_contract(modules,dep)
        order=result["load_order"]
        self.assertLess(order.index("kernel/drivers/interconnect/qcom/interconnect_qcom.ko"),order.index(m.SUPPLIERS[0]))
        self.assertLess(order.index("kernel/drivers/interconnect/qcom/icc-rpmh.ko"),order.index(m.SUPPLIERS[1]))
        self.assertNotIn(m.AUTOFS,order)

    def test_forged_depmod_edge_rejected(self):
        modules,dep=self.graph()
        dep=dep.replace(m.SUPPLIERS[2]+": ",m.SUPPLIERS[2]+": "+m.AUTOFS+" ")
        with self.assertRaises(ValueError):
            m.dependency_contract(modules,dep)

    def test_missing_depmod_row_rejected(self):
        modules,dep=self.graph()
        dep="\n".join(x for x in dep.splitlines() if not x.startswith(m.AUTOFS+":"))+"\n"
        with self.assertRaises(ValueError):
            m.dependency_contract(modules,dep)

    def test_cycle_rejected(self):
        with self.assertRaises(ValueError):
            m.closure({"a":["b"],"b":["a"]},["a"])

    def test_incomplete_cohort_cannot_generate_production_header(self):
        modules,_=self.graph()
        with self.assertRaises(ValueError):
            m.header(modules,b"fake negative",[m.SUPPLIERS[0]])

    def test_new_archive_contains_exact_files_and_explicit_devices(self):
        files={"init":b"static-init-fixture","usr/lib/modules/x/a.ko":b"signed-fixture","negative/a.ko":b"unsigned-fixture"}
        raw=m.cpio_archive(files)
        result=m.verify_cpio(raw,files)
        self.assertEqual(set(result["regular_files"]),set(files))
        self.assertEqual(result["device_nodes"]["dev/console"],(5,1,0o600))
        self.assertEqual(result["device_nodes"]["dev/null"],(1,3,0o666))

    def test_archive_payload_corruption_rejected(self):
        files={"init":b"unique-payload-fixture"}
        raw=m.cpio_archive(files).replace(b"unique-payload-fixture",b"Unique-payload-fixture")
        with self.assertRaises(ValueError):
            m.verify_cpio(raw,files)

    def test_archive_parent_escape_rejected(self):
        with self.assertRaises(ValueError):
            m.cpio_archive({"../init":b"bad"})

    def test_archive_file_directory_collision_rejected(self):
        for files in ({"a/file":b"one","a":b"two"}, {"a":b"two","a/file":b"one"}):
            with self.assertRaises(ValueError):
                m.cpio_archive(files)

    def test_hyphenated_kbuild_depends_match_signed_module_names(self):
        modules,dep=self.graph()
        modules[m.SUPPLIERS[1]]=signed_fixture("qnoc_sm8250",["icc-rpmh"])[0]
        contract=m.dependency_contract(modules,dep)
        self.assertEqual(contract["graph"][m.SUPPLIERS[1]],["kernel/drivers/interconnect/qcom/icc-rpmh.ko"])

    def test_normalized_dependency_alias_duplicates_rejected(self):
        raw,_=signed_fixture("qnoc_sm8250",["icc-rpmh","icc_rpmh"])
        with self.assertRaisesRegex(ValueError,"duplicate normalized"):
            m.elf_modinfo(raw)

    def test_truncated_archive_rejected(self):
        files={"init":b"payload"}
        raw=m.cpio_archive(files)
        with self.assertRaises(ValueError):
            m.verify_cpio(raw[:120],files)


class LazySourceNamespace(unittest.TestCase):
    def test_qualifier_can_import_its_pinned_source_namespace_lazily(self):
        root=Path(tempfile.mkdtemp(prefix="tb371fc-lazy-control-")).resolve()
        name="tb371fc_delayed_source_"+root.name.replace("-","_")
        (root/(name+".py")).write_text("RESULT = ('qualified-fixture', 84)\n")
        class Candidate:
            def qualify_candidate(self, value):
                return importlib.import_module(name).RESULT
        candidate=Candidate()
        before=list(sys.path)
        with self.assertRaises(ModuleNotFoundError):
            candidate.qualify_candidate("fixture")
        self.assertEqual(m.qualify_in_control(candidate,"fixture",root),("qualified-fixture",84))
        self.assertEqual(sys.path,before)

    def test_failed_lazy_source_import_restores_the_callers_namespace(self):
        root=Path(tempfile.mkdtemp(prefix="tb371fc-failed-control-")).resolve()
        name="tb371fc_failed_source_"+root.name.replace("-","_")
        (root/(name+".py")).write_text("raise RuntimeError('delayed source failure')\n")
        class Candidate:
            def qualify_candidate(self, value):
                return importlib.import_module(name)
        before=list(sys.path)
        with self.assertRaisesRegex(RuntimeError,"delayed source failure"):
            m.qualify_in_control(Candidate(),"fixture",root)
        self.assertEqual(sys.path,before)


if __name__=="__main__":
    unittest.main()
