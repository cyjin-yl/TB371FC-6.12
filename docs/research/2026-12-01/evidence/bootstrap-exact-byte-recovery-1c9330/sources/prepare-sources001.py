#!/usr/bin/env python3
import ast,datetime,hashlib,json,pathlib,sys
root=pathlib.Path('/work/bootstrap-recovery-20261201-001')
receipt={'schema':'tb371fc-bootstrap-independent-source-prepare-v1','repository':'cyjin-yl/TB371FC-6.12','commit':'d46c87844519738eea80080169de460f3eface18','completed':False,'original_parent_receipt_recovered':False,'kernel_qualification_inherited':False,'started_utc':datetime.datetime.now(datetime.timezone.utc).isoformat()}
def sha(data):return hashlib.sha256(data).hexdigest()
def put(path,data):
 path.parent.mkdir(parents=True,exist_ok=True)
 with path.open('xb') as f:f.write(data)
 return {'path':str(path),'bytes':len(data),'sha256':sha(data)}
try:
 saved=pathlib.Path('/work/linux-bootstrap-readonly001.py').read_text()
 tree=ast.parse(saved)
 nodes=[n for n in tree.body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='files' for t in n.targets)]
 assert len(nodes)==1
 call=nodes[0].value
 assert isinstance(call,ast.Call) and len(call.args)==1 and isinstance(call.args[0],ast.Constant)
 files=json.loads(call.args[0].value)
 expected=json.loads((root/'reconstruction-inputs001.json').read_text())
 assert set(files)==set(expected['source_derivation']['files'])
 receipt['public_sources']={}
 for relative,text in files.items():
  data=text.encode();pin=expected['source_derivation']['files'][relative]
  assert len(data)==pin['bytes'] and sha(data)==pin['sha256']
  receipt['public_sources'][relative]=put(root/'public-source'/relative,data)
 base={'__name__':'bootstrap_source_only','__file__':str(root/'public-source/scripts/research/selinux/socket-probe-loader/build_early_init_v4.py')}
 exec(compile(files['scripts/research/selinux/socket-probe-loader/build_early_init_v4.py'],base['__file__'],'exec'),base)
 portable,_=base['derive_source'](files['scripts/research/selinux/early_init.c'].encode(),files['scripts/research/selinux/socket-probe-loader/audit_printk_guard.inc'].encode(),3835468,audit_printk_optional=True)
 assert sha(portable)=='50b09c3b369951dbf2dd1460bc6b0ab262e32b799f3f4e4e388fe17b8ea2e3db'
 old=b'st.st_size != 3835468';assert portable.count(old)==1
 parent=portable.replace(old,b'st.st_size != 3835480',1)
 assert sha(parent)=='3c6361da86b7e1e9be52561d1adb03dc714c467135497682eed46058412eb6ee'
 sub={'__name__':'bootstrap_supplier_source_only','__file__':str(root/'public-source/scripts/research/system-kernel/research7-rpmh-clock/build_early_suppliers.py')}
 exec(compile(files['scripts/research/system-kernel/research7-rpmh-clock/build_early_suppliers.py'],sub['__file__'],'exec'),sub)
 derived=sub['derive_source'](parent,files['scripts/research/system-kernel/research7-rpmh-clock/early_suppliers.inc'].encode(),'oomd-journal-v1')
 waiter=sub['derive_waiter'](files['scripts/research/selinux/tmpfs-root-v2/wait_and_exec.c'].encode(),73176)
 assert sha(derived)=='f46059e485644eeca031d51c55ad278f3983641679af14839b6e48e645ccc01d'
 assert sha(waiter)=='c4b6e18e6bd6d8db2ccd59f76701d5a9586d4a61547e8062d5904708888118ab'
 receipt['derived_sources']={'parent_candidate':put(root/'derived001/parent-candidate.c',parent),'early_init':put(root/'derived001/early_init.c',derived),'waiter':put(root/'derived001/wait_and_exec.c',waiter)}
 recipe=root/'original-header-recipe.py';data=recipe.read_bytes()
 assert sha(data)=='5ed18306782a44b20c6bf022976c6dc029b0829ec5a72352575ae35440fb493d'
 head={'__name__':'bootstrap_header_data_only','__file__':str(recipe)}
 exec(compile(data,str(recipe),'exec'),head)
 rpm=head['fetch'](root/'header-cache001')
 receipt['header_rpm']={'url':head['RPM_URL'],'bytes':len(rpm),'sha256':sha(rpm)}
 receipt['headers']=head['extract_headers'](rpm,root/'headers001')
 assert receipt['headers']==expected['header_pins']
 receipt['decompressor']={'path':'/usr/bin/zstd','sha256':sha(pathlib.Path('/usr/bin/zstd').read_bytes())}
 receipt['derivation_scope']='Only public derive_source/derive_waiter and fixed-RPM extraction functions were called. The original guarded build() and old receipt were not synthesized or used as current qualification.'
 receipt['completed']=True
except BaseException as error:
 receipt['error']={'type':type(error).__name__,'message':str(error)}
finally:
 receipt['finished_utc']=datetime.datetime.now(datetime.timezone.utc).isoformat()
 with (root/'source-preparation001.json').open('x') as f:json.dump(receipt,f,indent=2,sort_keys=True);f.write('\n')
 print(json.dumps(receipt),flush=True)
raise SystemExit(0 if receipt['completed'] else 1)
