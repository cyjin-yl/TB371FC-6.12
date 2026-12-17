#!/usr/bin/env python3
# Extract register sequences from a CamX sensormodule .bin (device-local use).
import struct,sys
d=open(sys.argv[1],'rb').read()
q=lambda o: struct.unpack_from('<Q',d,o)[0]
n=len(d)//8
W=[q(8*i) for i in range(n)]
# address record: id, addr, cnt ; id+1, atype, dtype, op, x ; id+2, delay
recs=[]
i=0
while i < n-10:
    a=W[i]
    if 0x10<a<0x100000 and W[i+3]==a+1 and W[i+8]==a+2 and W[i+2]>=1 and W[i+2]<=64 and W[i+4] in (1,2) and W[i+5] in (1,2):
        recs.append((8*i,a,W[i+1],W[i+2],W[i+4],W[i+5],W[i+6],W[i+9])); i+=10; continue
    i+=1
# group into blocks of consecutive records
blocks=[];cur=[]
for r in recs:
    if cur and r[0]!=cur[-1][0]+80: blocks.append(cur);cur=[]
    cur.append(r)
if cur: blocks.append(cur)
print('records',len(recs),'blocks',len(blocks))
for b in blocks: print(' block @%#x n=%d first=%#x'%(b[0][0],len(b),b[0][2]))
for bi,b in enumerate(blocks):
    p=b[-1][0]+80-8
    vals=[struct.unpack_from('<Q',d,p+16*k)[0] for k in range(len(b))]
    print('== block %d @%#x n=%d'%(bi,b[0][0],len(b)))
    print('   '+' '.join('%04x=%02x%s'%(r[2],v,('/d%d'%r[7]) if r[7] else '') for r,v in zip(b,vals)))
