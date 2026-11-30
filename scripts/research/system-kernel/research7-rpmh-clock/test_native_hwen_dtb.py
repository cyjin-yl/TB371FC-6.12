#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Pure DT contract/header negatives; no dtc invocation or new runtime DT."""
import copy
from pathlib import Path
import struct
import unittest
import derive_native_hwen_dtb as recipe

def fixture():
    n = {
        "/": {"model": recipe.strlist("retained runtime board")},
        recipe.TLMM: {"compatible": recipe.strlist("qcom,sm8250-pinctrl"),
                      "#gpio-cells": recipe.packed(2), "gpio-controller": b"", "phandle":recipe.packed(60)},
        recipe.PANEL_PINS: {"pins":recipe.strlist("gpio33","gpio54","gpio77","gpio78"),
                           "phandle":recipe.packed(224), "output-high":b""},
        recipe.PANEL: {"compatible":recipe.strlist("lenovo,tb371fc-tianma-nt36532","novatek,nt36523"),
                       "pinctrl-0":recipe.packed(224),"backlight":recipe.packed(223),
                       "vddio-supply":recipe.packed(200)},
        recipe.KTZ[0]: {"compatible":recipe.strlist("lenovo,tb371fc-ktz8866"),
                        "reg":recipe.packed(17),"lenovo,primary-backlight":b"","phandle":recipe.packed(223)},
        recipe.KTZ[1]: {"compatible":recipe.strlist("lenovo,tb371fc-ktz8866"),"reg":recipe.packed(17)},
        "/vddio": {"phandle":recipe.packed(200),"regulator-name":recipe.strlist("vreg_l14a_1p8")},
    }
    for path in list(n):
        parts=path.strip("/").split("/")
        for i in range(1,len(parts)):
            n.setdefault("/"+"/".join(parts[:i]),{})
    return n

def header(boot=0,reservations=()):
    reserved=b"".join(struct.pack(">QQ",*pair) for pair in [*reservations,(0,0)])
    structure=struct.pack(">I",1)+b"\0"*4+struct.pack(">II",2,9)
    offset=40+len(reserved);strings_offset=offset+len(structure)
    return struct.pack(">10I",0xd00dfeed,strings_offset,offset,strings_offset,40,
                       17,16,boot,0,len(structure))+reserved+structure

class DTContractTests(unittest.TestCase):
    def setUp(self):
        self.before=fixture()
        self.after=recipe.expected_nodes(self.before,1000,1001)
        self.layout=recipe.layout(header())

    def verify(self,after=None,before=None,new_layout=None):
        return recipe.compare(self.before if before is None else before,
                              self.after if after is None else after,
                              self.layout,self.layout if new_layout is None else new_layout)

    def test_exact_output_roots_reject_outside_nested_and_relative(self):
        name = "native-display-hwen-dt-check"
        for root in (Path("/work"), Path("/build-hwen-91bf")):
            self.assertEqual(recipe.output_parent(root / name), root)
        for path in (Path("/tmp") / name, Path("/work/nested") / name,
                     Path("/build-hwen-91bf/nested") / name, Path(name),
                     Path("/work/alias/..") / name, Path("/work/wrong-profile")):
            with self.subTest(path=str(path)):
                with self.assertRaises(ValueError): recipe.output_parent(path)

    def test_exact_allowed_delta(self):
        proof=self.verify()
        self.assertTrue(proof["all_other_existing_properties_byte_identical"])
        self.assertEqual(proof["new_nodes"],[recipe.GATE,recipe.PINS])
        self.assertEqual(proof["gpio54_owners"]["direct_gpio_or_hog"],[recipe.GATE])
        self.assertEqual(proof["gpio54_owners"]["active_pinctrl"],[recipe.GATE])

    def test_unknown_old_property_and_node_changes_rejected(self):
        for change in ("property","add-node","remove-node","old-phandle"):
            with self.subTest(change=change):
                n=copy.deepcopy(self.after)
                if change=="property":n["/"]["model"]=b"silently changed\0"
                elif change=="add-node":n["/unexpected"]={}
                elif change=="remove-node":n.pop("/vddio")
                else:n[recipe.PANEL_PINS]["phandle"]=recipe.packed(999)
                with self.assertRaises(ValueError):self.verify(n)

    def test_gate_policy_and_analog_invention_rejected(self):
        for change in ("missing-boot","missing-always","short-delay","vin","voltage","wrong-gpio"):
            with self.subTest(change=change):
                n=copy.deepcopy(self.after)
                if change=="missing-boot":n[recipe.GATE].pop("regulator-boot-on")
                elif change=="missing-always":n[recipe.GATE].pop("regulator-always-on")
                elif change=="short-delay":n[recipe.GATE]["startup-delay-us"]=recipe.packed(149)
                elif change=="vin":n[recipe.GATE]["vin-supply"]=recipe.packed(200)
                elif change=="voltage":n[recipe.GATE]["regulator-min-microvolt"]=recipe.packed(3300000)
                else:n[recipe.GATE]["gpio"]=recipe.packed(60,53,0)
                with self.assertRaises(ValueError):self.verify(n)

    def test_pins_supplies_and_new_phandles_rejected(self):
        for change in ("panel54","lost-panel33","state-output","unequal-supply","colliding-phandle"):
            with self.subTest(change=change):
                n=copy.deepcopy(self.after)
                if change=="panel54":n[recipe.PANEL_PINS]["pins"]=recipe.strlist("gpio33","gpio54","gpio77","gpio78")
                elif change=="lost-panel33":n[recipe.PANEL_PINS]["pins"]=recipe.strlist("gpio77","gpio78")
                elif change=="state-output":n[recipe.PINS]["output-high"]=b""
                elif change=="unequal-supply":n[recipe.KTZ[1]]["hwen-supply"]=recipe.packed(1001)
                else:n[recipe.GATE]["phandle"]=recipe.packed(60)
                with self.assertRaises(ValueError):self.verify(n)

    def test_direct_gpio_and_hog_conflicts_rejected(self):
        for hog in (False,True):
            with self.subTest(hog=hog):
                old=fixture()
                if hog:
                    old[recipe.TLMM+"/hidden-hog"]={"gpio-hog":b"","gpios":recipe.packed(54,0)}
                else:
                    old["/competing-consumer"]={"enable-gpios":recipe.packed(60,54,0)}
                new=recipe.expected_nodes(old,1000,1001)
                with self.assertRaisesRegex(ValueError,"another active owner"):
                    self.verify(new,before=old)

    def test_nested_pinctrl_conflict_and_disabled_parent(self):
        old=fixture()
        old[recipe.TLMM+"/other-pins"]={"phandle":recipe.packed(300)}
        old[recipe.TLMM+"/other-pins/group"]={"pins":recipe.strlist("gpio54")}
        old["/consumer"]={"pinctrl-0":recipe.packed(300)}
        with self.assertRaisesRegex(ValueError,"another active owner"):
            self.verify(recipe.expected_nodes(old,1000,1001),before=old)
        old["/consumer"]["status"]=recipe.strlist("disabled")
        self.verify(recipe.expected_nodes(old,1000,1001),before=old)

    def test_reservation_boot_cpu_and_format_preserved(self):
        for changed in (
            recipe.layout(header(boot=2)),
            recipe.layout(header(reservations=((0x90000000,4096),))),
        ):
            with self.assertRaisesRegex(ValueError,"reservations/boot CPU/version"):
                self.verify(new_layout=changed)
        wide=2**53+1
        self.assertEqual(recipe.layout(header(reservations=((wide,4096),)))["memory_reservations"],
                         [[wide,4096]])

    def test_header_bounds_and_reservation_termination(self):
        raw=header()
        for field,value in ((0,0),(1,len(raw)+1),(2,40),(4,41),(5,18),(6,17)):
            with self.subTest(field=field):
                bad=bytearray(raw);struct.pack_into(">I",bad,field*4,value)
                with self.assertRaises(ValueError):recipe.layout(bytes(bad))
        bad=bytearray(raw);struct.pack_into(">QQ",bad,40,0x90000000,4096)
        with self.assertRaises(ValueError):recipe.layout(bytes(bad))

    def test_exact_input_base_must_not_already_be_hwen(self):
        with self.assertRaisesRegex(ValueError,"already present"):recipe.base_contract(self.after)
        n=fixture();n[recipe.KTZ[1]]["hwen-supply"]=recipe.packed(200)
        with self.assertRaises(ValueError):recipe.base_contract(n)

    def test_actual_retained_runtime_input_semantics_readonly(self):
        if not recipe.BASE_DTB.is_file():
            self.skipTest("retained DT is not present in this environment")
        recipe.pin(recipe.BASE_DTB,recipe.BASE_ID)
        reader=recipe.load_reader(recipe.REPO)
        before=reader.read_fdt(recipe.BASE_DTB)
        old_layout=recipe.layout(recipe.BASE_DTB.read_bytes())
        ids=recipe.phandles(before);fresh=max(ids)+1
        after=recipe.expected_nodes(before,fresh,fresh+1)
        proof=recipe.compare(before,after,old_layout,old_layout)
        self.assertEqual(proof["panel_pins"],["gpio33","gpio77","gpio78"])
        self.assertEqual(proof["new_nodes"],[recipe.GATE,recipe.PINS])
        self.assertTrue(proof["old_phandles_byte_identical"])

if __name__=="__main__":
    unittest.main(verbosity=2)
