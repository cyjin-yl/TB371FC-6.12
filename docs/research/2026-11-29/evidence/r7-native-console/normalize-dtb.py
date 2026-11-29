from pathlib import Path
import sys,json,hashlib,subprocess
sys.path.insert(0,'/work/r7-native-psci-init-1248-20261129-07/runtime-source/scripts/research')
from native_dt import _parse_tree
root=Path('/work/r7-debug-uart-dtb-1248-20261129-02');root.mkdir(exist_ok=False)
previous=Path('/work/r7-debug-uart-dtb-1248-20261129-01/board-debug-uart.dtb')
original=Path('/work/native-board-reference-90de-20261129-01/inputs/board.dtb')
target=root/'board-debug-uart.dtb'
argv=['dtc','-q','-I','dtb','-O','dtb','-o',str(target),str(previous)]
subprocess.run(argv,check=True)
oldnodes,oldmeta=_parse_tree(previous.read_bytes(),allow_nonzero_padding=True)
newnodes,newmeta=_parse_tree(target.read_bytes())
assert oldnodes==newnodes
original_nodes,original_meta=_parse_tree(original.read_bytes())
print('NODE_TYPE',type(newnodes).__name__,str(newnodes.get('/soc@0/geniqup@ac0000/serial@a90000'))[:1000])
def identity(p):
 b=p.read_bytes();return {'path':str(p),'bytes':len(b),'sha256':hashlib.sha256(b).hexdigest()}
result=json.loads(Path('/work/r7-debug-uart-dtb-1248-20261129-01/result.json').read_text())
result.update(dtb=identity(target),serialization='dtc canonical zero padding',normalization_command=argv,previous_noncanonical_dtb=identity(previous),strict_native_dt_parser_passed=True,semantic_tree_identical_to_previous=True,normalization_parser_source=identity(Path('/work/r7-native-psci-init-1248-20261129-07/runtime-source/scripts/research/native_dt.py')))
assert result['original_dtb']==identity(original)
(root/'result.json').write_text(json.dumps(result,indent=2)+'\n')
print(json.dumps(result,indent=2))
