import pathlib,sys,json,hashlib
root=pathlib.Path('/work/bootstrap-recovery-20261201-001')
raw=sys.stdin.buffer.read(20*1024*1024+1)
assert len(raw)<=20*1024*1024
p=root/'overlay-plan003-post001.json'
with p.open('xb') as f:f.write(raw)
d=json.loads(raw)
print(json.dumps({'path':str(p),'bytes':len(raw),'sha256':hashlib.sha256(raw).hexdigest(),**{k:d.get(k) for k in ['completed','error','file_count','copy_bytes','unique_source_count','metadata_after_unchanged','partial_file_count']}}),flush=True)
raise SystemExit(0 if d['completed'] else 1)
