from pathlib import Path
import hashlib,json,struct,subprocess
WORK=Path('/work/r7-debug-uart-dtb-1248-20261129-01')
SOURCE=Path('/work/native-board-reference-90de-20261129-01/inputs/board.dtb')
UART='/soc@0/geniqup@ac0000/serial@a90000'
def identity(p):
 b=p.read_bytes();return {'path':str(p),'bytes':len(b),'sha256':hashlib.sha256(b).hexdigest()}
def tree(raw):
 h=struct.unpack_from('>10I',raw)
 assert h[0]==0xd00dfeed and h[1]==len(raw)
 off=h[2];strings=raw[h[3]:h[3]+h[8]];end=h[2]+h[9];stack=[];nodes=set();props={}
 while off<end:
  token=struct.unpack_from('>I',raw,off)[0];off+=4
  if token==1:
   stop=raw.index(0,off);name=raw[off:stop].decode();off=(stop+4)&~3
   stack.append(name);path='/'+'/'.join(stack[1:]);nodes.add(path)
  elif token==2:stack.pop()
  elif token==3:
   size,noff=struct.unpack_from('>2I',raw,off);off+=8
   name=strings[noff:strings.index(0,noff)].decode();path='/'+'/'.join(stack[1:])
   key=(path,name);assert key not in props
   props[key]=raw[off:off+size];off=(off+size+3)&~3
  elif token==4:pass
  elif token==9:break
  else:raise ValueError(token)
 assert not stack
 return nodes,props
before_id=identity(SOURCE)
assert before_id['sha256']=='7092d992582a2f49b65e8eb1a4209fede3b41ccbbacb3abc28d29b649b33423c'
nodes,before=tree(SOURCE.read_bytes())
assert UART in nodes and '/chosen' in nodes and '/aliases' in nodes
assert before[(UART,'status')]==b'disabled\0'
assert before[(UART,'compatible')]==b'qcom,geni-debug-uart\0'
assert before[(UART,'reg')]==struct.pack('>4I',0,0xa90000,0,0x4000)
assert ('/aliases','serial0') not in before
changes={(UART,'status'):'okay',('/aliases','serial0'):UART,('/chosen','stdout-path'):UART+':115200n8'}
WORK.mkdir(exist_ok=False)
target=WORK/'board-debug-uart.dtb'
target.write_bytes(SOURCE.read_bytes())
commands=[]
for (node,name),value in changes.items():
 argv=['fdtput','-t','s',str(target),node,name,value]
 subprocess.run(argv,check=True);commands.append(argv)
after_nodes,after=tree(target.read_bytes())
actual={key for key in before.keys()|after.keys() if before.get(key)!=after.get(key)}
assert actual==set(changes) and after_nodes==nodes
for key,value in changes.items():assert after[key]==value.encode()+b'\0'
assert identity(SOURCE)==before_id
dts=subprocess.run(['dtc','-q','-I','dtb','-O','dts',str(target)],capture_output=True,check=True).stdout
(WORK/'board-debug-uart.dts').write_bytes(dts)
result={'schema':'tb371fc-native-debug-uart-dtb-v1','input_profile':'r7-native-development-v1','status':'derived-and-exact-delta-verified','original_dtb':before_id,'dtb':identity(target),'commands':commands,'changes':[{'node':node,'property':name,'before':before.get((node,name),b'').rstrip(b'\0').decode(),'before_absent':(node,name) not in before,'after':value} for (node,name),value in changes.items()],'all_other_properties_and_nodes_unchanged':True,'original_dtb_unchanged':True,'original_device_tree_claimed':False,'physical_uart_verified':False}
(WORK/'result.json').write_text(json.dumps(result,indent=2)+'\n')
print(json.dumps(result,indent=2))
