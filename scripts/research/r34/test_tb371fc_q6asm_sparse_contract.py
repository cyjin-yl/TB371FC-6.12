#!/usr/bin/env python3
"""Source-contract/model checks; no kernel or test-program compilation."""
import pathlib,re,sys,unittest

patch=pathlib.Path(sys.argv.pop(1)).read_text()
src=pathlib.Path(sys.argv.pop(1)).read_text()
match=re.search(r"(?ms)^diff --git a/sound/soc/qcom/qdsp6/q6asm-dai\.c b/sound/soc/qcom/qdsp6/q6asm-dai\.c\n(.*?)(?=^diff --git |\Z)",patch)
if not match: raise AssertionError("missing q6asm-only diff")
plus="\n".join(line[1:] for line in match.group(1).splitlines() if line.startswith("+") and not line.startswith("+++"))
def need(ok,msg):
    if not ok: raise AssertionError(msg)
for marker in ('args->args_count != 1 || args->args[0] >= MAX_SESSIONS',
               'dai->driver->id != args->args[0]',
               '*dai_name = snd_soc_dai_name_get(dai)',
               '.of_xlate_dai_name\t= q6asm_fe_dai_of_xlate_name,',
               'of_machine_is_compatible("lenovo,tb371fc-mic-diagnostic")'):
    need(marker in plus,marker)
need("return -ENOTSUPP;" in plus,"legacy fallback")
need("capture" not in plus.lower() and "playback" not in plus.lower(),"resolver must not modify streams")
need("pdata->dais[idx++]" in src and "q6asm_fe_dais_template[id]" in src,"expected compact registration")
need("dai_drv->playback = empty_stream;" in src,"existing TX-only gate")

def result(diag,cells,registered):
    # Independent boundary model of the source contract.
    if not diag: return ("fallback",None)
    if len(cells)!=1 or not 0<=cells[0]<8: return ("invalid",None)
    return next((("match",name) for id,name in registered if id==cells[0]),("invalid",None))

def old_result(cells,registered):
    if len(cells)!=1 or not 0<=cells[0]<len(registered): return ("invalid",None)
    return ("match",registered[cells[0]][1])

class Contract(unittest.TestCase):
    def test_exact_failure_and_repair(self):
        single=[(1,"MultiMedia2")]
        self.assertEqual(old_result([1],single),("invalid",None))
        self.assertEqual(result(True,[1],single),("match","MultiMedia2"))
        self.assertEqual(result(True,[0],single),("invalid",None))
    def test_legacy_dense(self):
        dense=[(0,"MultiMedia1"),(1,"MultiMedia2")]
        self.assertEqual(result(False,[1],dense),("fallback",None))
        self.assertEqual(old_result([1],dense),("match","MultiMedia2"))
    def test_reordered_and_bounded(self):
        rev=[(7,"MultiMedia8"),(1,"MultiMedia2"),(0,"MultiMedia1")]
        self.assertEqual(result(True,[7],rev),("match","MultiMedia8"))
        self.assertEqual(result(True,[1],rev),("match","MultiMedia2"))
        for invalid in ([],[0,1],[8],[2],[0xffffffff]):
            self.assertEqual(result(True,invalid,rev),("invalid",None))
if __name__=="__main__": unittest.main()
