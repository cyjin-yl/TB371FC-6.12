#!/usr/bin/env python3
"""Read-only, fixed-layer plan for the original bootstrap compiler closure."""
import datetime,json,os,pathlib,posixpath,stat,struct,sys
LAYERS=[
'/tank/docker/doescontainer/docker/overlay2/af1e8d1b0b43bd828ff8759c878c17f267180be32717537b0249777b15c15390/diff',
'/tank/docker/doescontainer/docker/overlay2/af1e8d1b0b43bd828ff8759c878c17f267180be32717537b0249777b15c15390-init/diff',
'/tank/docker/doescontainer/docker/overlay2/b21a03a05d277675de1538095de253b18e6bee7f0d9a14f2270179c7b4b24587/diff']
TREES=['/usr/aarch64-linux-gnu/include','/usr/aarch64-linux-gnu/lib','/usr/lib/gcc-cross/aarch64-linux-gnu/14/include']
TOOLS=['/usr/bin/aarch64-linux-gnu-gcc','/usr/bin/aarch64-linux-gnu-gcc-14',
'/usr/libexec/gcc-cross/aarch64-linux-gnu/14/cc1',
'/usr/libexec/gcc-cross/aarch64-linux-gnu/14/collect2',
'/usr/libexec/gcc-cross/aarch64-linux-gnu/14/lto-wrapper',
'/usr/lib/gcc-cross/aarch64-linux-gnu/14/liblto_plugin.so',
'/usr/libexec/gcc-cross/aarch64-linux-gnu/14/liblto_plugin.so',
'/usr/bin/aarch64-linux-gnu-as','/usr/bin/aarch64-linux-gnu-ld',
'/usr/bin/aarch64-linux-gnu-ld.bfd','/usr/bin/aarch64-linux-gnu-readelf']
OPTIONAL_TOOLS=['/usr/aarch64-linux-gnu/bin/as','/usr/aarch64-linux-gnu/bin/ld','/usr/aarch64-linux-gnu/bin/ld.bfd']
GCC_FILES=['/usr/lib/gcc-cross/aarch64-linux-gnu/14/'+n for n in ['crtbeginS.o','crtendS.o','libgcc.a','libgcc_eh.a','libgcc_s.so']]
LIB_DIRS=['/lib/x86_64-linux-gnu','/usr/lib/x86_64-linux-gnu','/lib64','/usr/lib64','/lib','/usr/lib']
BENIGN={'uuid','origin','impure'}
cache={};selections={};graph={};directories=set();missing=[];lookups=[]
result={'schema':'tb371fc-bootstrap-overlay-plan-v1','scope':'fixed stopped C1 compiler/binutils/native ELF closure and three target/header trees; no file writes or tool execution','layers':LAYERS,'completed':False,'started_utc':datetime.datetime.now(datetime.timezone.utc).isoformat()}
def read_meta(layer,relative):
 path=pathlib.Path(LAYERS[layer])/relative
 try:s=path.lstat()
 except FileNotFoundError:return {'layer':layer,'relative':relative,'exists':False}
 item={'layer':layer,'relative':relative,'exists':True,'stat':{n:getattr(s,n) for n in ['st_dev','st_ino','st_mode','st_size','st_mtime_ns','st_ctime_ns']},
       'uid':s.st_uid,'gid':s.st_gid,'rdev':s.st_rdev,
       'xattrs':{n:os.getxattr(path,n,follow_symlinks=False).hex() for n in os.listxattr(path,follow_symlinks=False)}}
 if stat.S_ISLNK(s.st_mode):item['link_target']=os.readlink(path)
 return item
def meta(layer,relative):
 key=str(layer)+':'+relative
 if key not in cache:cache[key]=read_meta(layer,relative)
 return cache[key]
def validate(item):
 if not item['exists']:return
 for name,value in item['xattrs'].items():
  for prefix in ['trusted.overlay.','user.overlay.']:
   if name.startswith(prefix):
    suffix=name[len(prefix):]
    if suffix=='opaque' and value=='79' and stat.S_ISDIR(item['stat']['st_mode']):continue
    if suffix=='origin' and value:raise RuntimeError('nonempty origin handle requires separate reviewed policy')
    if suffix not in BENIGN:
     raise RuntimeError('unsupported overlay semantic: '+repr((item['layer'],item['relative'],name,value)))
 if 'security.capability' in item['xattrs']:
  raise RuntimeError('source file capability cannot be flattened')
def is_opaque(item):
 return any(item['xattrs'].get(p+'opaque')=='79' for p in ['trusted.overlay.','user.overlay.'])
def child(parents,name):
 chosen=None;dirs=[]
 for layer,parent in parents:
  opaque=meta(layer,posixpath.join(parent,'.wh..wh..opq'))
  if opaque['exists']:raise RuntimeError('opaque whiteout marker in selected ancestry')
  whiteout=meta(layer,posixpath.join(parent,'.wh.'+name))
  if whiteout['exists']:
   if chosen is None:return None,[]
   break
  item=meta(layer,posixpath.join(parent,name))
  if not item['exists']:continue
  mode=item['stat']['st_mode']
  if stat.S_ISCHR(mode) and item['rdev']==0:
   if chosen is None:return None,[]
   break
  validate(item)
  if chosen is None:
   chosen=item
   if not stat.S_ISDIR(mode):return item,[]
   dirs.append((layer,item['relative']))
  elif stat.S_ISDIR(mode):dirs.append((layer,item['relative']))
  else:break
  if stat.S_ISDIR(mode) and is_opaque(item):break
 return chosen,dirs
def normalized(path):
 assert path.startswith('/')
 return posixpath.normpath(path)
def resolve(path):
 original=normalized(path);current=original;links=[]
 for hop in range(41):
  parents=[]
  for i in range(len(LAYERS)):
   root=meta(i,'');assert root['exists'] and stat.S_ISDIR(root['stat']['st_mode']);validate(root)
   parents.append((i,''))
   if is_opaque(root):break
  parts=[p for p in current.split('/') if p]
  current_parts=[]
  for index,name in enumerate(parts):
   item,dirs=child(parents,name)
   if item is None:
    lookups.append({'path':original,'resolved':current,'missing_at':'/'+'/'.join(current_parts+[name]),'symlinks':links})
    return None,[],current,links
   mode=item['stat']['st_mode']
   if stat.S_ISLNK(mode):
    target=item['link_target']
    candidate=target if target.startswith('/') else '/'+posixpath.join(*current_parts,target)
    candidate=posixpath.join(candidate,*parts[index+1:])
    links.append({'layer':item['layer'],'relative':item['relative'],'target':target})
    current=normalized(candidate);break
   current_parts.append(name)
   if index==len(parts)-1:
    lookups.append({'path':original,'resolved':current,'selected_layer':item['layer'],'relative':item['relative'],'symlinks':links})
    return item,dirs,current,links
   if not dirs:raise RuntimeError('non-directory ancestor '+current)
   parents=dirs
  else:raise RuntimeError('empty virtual lookup not supported')
 raise RuntimeError('symlink traversal limit')
def source_path(item):return pathlib.Path(LAYERS[item['layer']])/item['relative']
def permitted_source(path):
 return (any(path==p or path.startswith(p+'/') for p in TREES) or
         path in TOOLS+OPTIONAL_TOOLS+GCC_FILES or
         any(path.startswith(d+'/') and '/' not in path[len(d)+1:] for d in LIB_DIRS))
def add_file(path,item=None,resolved=None,links=None):
 path=normalized(path)
 if path in selections:return selections[path]
 if item is None:
  item,_,resolved,links=resolve(path)
 if item is None:raise RuntimeError('missing required input '+path)
 if not stat.S_ISREG(item['stat']['st_mode']):raise RuntimeError('input is not regular '+path)
 if not permitted_source(resolved):raise RuntimeError('resolved source outside bounded closure '+resolved)
 entry={'destination':path,'source_layer':item['layer'],'source_relative':item['relative'],'resolved_virtual_path':resolved,'stat':item['stat'],'symlinks':links}
 selections[path]=entry
 assert len(selections)<=10000 and sum(x['stat']['st_size'] for x in selections.values())<=256*1024*1024
 return entry
def walk_tree(path,ancestry=()):
 item,parents,resolved,links=resolve(path)
 if item is None:raise RuntimeError('required tree entry disappeared '+path)
 if stat.S_ISREG(item['stat']['st_mode']):
  add_file(path,item,resolved,links);return
 if not parents:raise RuntimeError('unsupported tree entry '+path)
 if not any(resolved==p or resolved.startswith(p+'/') for p in TREES):
  raise RuntimeError('directory alias leaves bounded trees '+resolved)
 identity=tuple(parents)
 if identity in ancestry:raise RuntimeError('recursive directory alias')
 directories.add(path)
 names=set()
 for layer,relative in parents:
  names.update(os.listdir(pathlib.Path(LAYERS[layer])/relative))
 for name in sorted(names):
  if name.startswith('.wh.'):
   # Explicit markers are handled at child lookup; keep their metadata.
   for layer,relative in parents:
    marker=meta(layer,posixpath.join(relative,name))
    if name=='.wh..wh..opq' and marker['exists']:
     raise RuntimeError('opaque directory marker')
   continue
  child_item,_,_,_=resolve(path+'/'+name)
  if child_item is not None:walk_tree(path+'/'+name,ancestry+(identity,))
def elf(entry):
 path=pathlib.Path(LAYERS[entry['source_layer']])/entry['source_relative']
 with path.open('rb') as f:
  raw=f.read(64)
  if raw[:4]!=b'\x7fELF':raise RuntimeError('native tool is not ELF '+entry['destination'])
  assert raw[4:6]==b'\x02\x01'
  hdr=struct.unpack('<16sHHIQQQIHHHHHH',raw)
  assert hdr[2]==62 and hdr[9]==56 and 0<hdr[10]<200
  f.seek(hdr[5]);ph=[struct.unpack('<IIQQQQQQ',f.read(56)) for _ in range(hdr[10])]
  dynamic=[];interpreter=None
  for p in ph:
   if p[0]==3:
    assert p[5]<4096;f.seek(p[2]);interpreter=f.read(p[5]).rstrip(b'\0').decode()
   if p[0]==2:
    assert p[5]<1024*1024;f.seek(p[2]);data=f.read(p[5])
    for at in range(0,len(data),16):
     tag,value=struct.unpack_from('<qQ',data,at)
     if tag==0:break
     dynamic.append((tag,value))
  if not dynamic:return {'needed':[],'interpreter':interpreter}
  table=dict(dynamic);assert 5 in table and 10 in table and table[10]<16*1024*1024
  offset=None
  for p in ph:
   if p[0]==1 and p[3]<=table[5]<p[3]+p[5]:
    offset=p[2]+table[5]-p[3];assert table[5]+table[10]<=p[3]+p[5]
  assert offset is not None
  f.seek(offset);strings=f.read(table[10]);assert len(strings)==table[10]
  def name(value):
   assert 0<=value<len(strings)
   end=strings.index(b'\0',value)
   return strings[value:end].decode()
  needed=[name(value) for tag,value in dynamic if tag==1]
  runpaths=[name(value) for tag,value in dynamic if tag in (15,29)]
  if any(runpaths):raise RuntimeError('native RPATH/RUNPATH requires separate reviewed policy')
  return {'needed':needed,'interpreter':interpreter,'rpath_runpath':runpaths}
try:
 status=pathlib.Path('/proc/self/status').read_text()
 cap=next(l.split()[1] for l in status.splitlines() if l.startswith('CapEff:'))
 result['trusted_xattr_visibility']={'euid':os.geteuid(),'cap_eff':cap,'sys_admin_present':bool(int(cap,16)&(1<<21)),'self_user_namespace':os.readlink('/proc/self/ns/user'),'init_user_namespace':os.readlink('/proc/1/ns/user')}
 identity=result['trusted_xattr_visibility']
 assert identity['euid']==0 and identity['sys_admin_present'] and identity['self_user_namespace']==identity['init_user_namespace']
 for tree in TREES:walk_tree(tree)
 for path in GCC_FILES:add_file(path)
 native=[]
 for path in TOOLS:native.append(add_file(path))
 for path in OPTIONAL_TOOLS:
  item,_,resolved,links=resolve(path)
  if item is None:missing.append(path)
  else:native.append(add_file(path,item,resolved,links))
 for path in ['/usr/lib/gcc-cross/aarch64-linux-gnu/14/specs','/usr/lib/gcc-cross/aarch64-linux-gnu/14/include-fixed']:
  item,_,_,_=resolve(path)
  if item is not None:raise RuntimeError('previously absent compiler configuration now present '+path)
  missing.append(path)
 while native:
  entry=native.pop();path=entry['destination']
  if path in graph:continue
  parsed=elf(entry);graph[path]=parsed
  if parsed['interpreter']:
   assert parsed['interpreter']=='/lib64/ld-linux-x86-64.so.2'
   native.append(add_file(parsed['interpreter']))
  for name in parsed['needed']:
   assert name and '/' not in name and name not in ('.','..')
   found=None
   for directory in LIB_DIRS:
    candidate=directory+'/'+name
    item,_,resolved,links=resolve(candidate)
    if item is not None:
     found=add_file(candidate,item,resolved,links);break
   if found is None:raise RuntimeError('missing native dependency '+name)
   native.append(found)
 result['opaque_y_policy']='Directory opaque=y hides all lower directories at the same virtual path; all other opaque values, redirect and metacopy remain rejected. Linux documentation: https://docs.kernel.org/filesystems/overlayfs.html#whiteouts-and-opaque-directories'
 result['opaque_y_directories']=[{'layer':m['layer'],'relative':m['relative']} for m in cache.values() if m['exists'] and is_opaque(m)]
 result['selected_files']=[selections[p] for p in sorted(selections)]
 result['directory_destinations']=sorted(directories)
 result['native_elf_graph']=graph
 result['confirmed_missing']=missing
 result['lookups']=lookups
 result['metadata_before']=cache
 result['metadata_after_unchanged']=all(read_meta(item['layer'],item['relative'])==item for item in cache.values())
 assert result['metadata_after_unchanged']
 result['file_count']=len(selections)
 result['copy_bytes']=sum(x['stat']['st_size'] for x in selections.values())
 result['unique_source_count']=len({(x['source_layer'],x['source_relative']) for x in selections.values()})
 result['completed']=True
except BaseException as error:
 result['error']={'type':type(error).__name__,'message':str(error)}
 result['partial_file_count']=len(selections)
 result['metadata_before']=cache
finally:
 result['finished_utc']=datetime.datetime.now(datetime.timezone.utc).isoformat()
 print(json.dumps(result,sort_keys=True),flush=True)
sys.exit(0 if result['completed'] else 1)
