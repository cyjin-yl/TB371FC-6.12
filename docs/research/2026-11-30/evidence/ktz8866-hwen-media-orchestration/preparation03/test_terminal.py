#!/usr/bin/env python3
"""Terminal-only regression checks; no child, media, large input, or private key."""
from pathlib import Path
import hashlib,json,os,runpy,signal,types
BASE=Path(__file__).resolve().parent
SOURCE=BASE/"run_media.py"
WRAPPER_SHA="d7a167099064d485439426fc50864ead04898812e45fcc389ed98b8bd26ce8c8"
PRIOR=BASE.with_name("hwen-media-wrapper-preparation02")/"selfcheck-01/result.json"
raw=SOURCE.read_bytes()
assert hashlib.sha256(raw).hexdigest()==WRAPPER_SHA
prior_raw=PRIOR.read_bytes()
assert len(prior_raw)==15985
assert hashlib.sha256(prior_raw).hexdigest()=="6e6c1e0be32e9d1b22d87eb3d5dbfb9652185126bf83c35373dfd0fa1aa7c8a9"
prior=json.loads(prior_raw)
assert prior["passed"] and len(prior["cases"])==4 and all(c["passed"] for c in prior["cases"])
ns=runpy.run_path(str(SOURCE),run_name="hwen_outer03_terminal_checks")
g=ns["Launch"].__init__.__globals__
OUT=BASE/"terminal-selfcheck-01"
OUT.mkdir(mode=0o700)
def identity(p):
    b=p.read_bytes();s=p.stat()
    return {"path":str(p),"bytes":len(b),"sha256":hashlib.sha256(b).hexdigest(),
            "stat":{k:getattr(s,k) for k in ("st_dev","st_ino","st_size","st_mtime_ns","st_ctime_ns")}}
def save(p,obj):
    with p.open("x") as f:json.dump(obj,f,indent=2,sort_keys=True);f.write("\n")
before={"wrapper":identity(SOURCE),"test":identity(Path(__file__).resolve()),"prior_lifecycle_receipt":identity(PRIOR)}
report={"schema":"tb371fc-hwen-outer03-terminal-selfcheck-v1","passed":False,
        "source_before":before,"retained_prior_lifecycle_cases":4,
        "prior_lifecycle_cases_rerun":False,"actual_child_processes_started":0,
        "media_constructed":False,"large_payloads_opened":False,"private_key_accessed":False,
        "checks":[]}
try:
    for fail_second in (False,True):
        name="late-signal-failure-draft-enospc" if fail_second else "late-signal-publishes-only-failure"
        work=OUT/name;work.mkdir()
        g["RESULT"]=work/"wrapper-result.json"
        launch=ns["Launch"](types.SimpleNamespace())
        launch.checkpoint(first=True)
        incomplete=g["RESULT"].read_bytes()
        assert json.loads(incomplete)["passed"] is False
        # Synthetic pre-qualified status is used only to exercise publication.
        launch.record.update(complete=True,passed=True)
        old_write=g["write_new"];old_replace=os.replace
        writes=[];publishes=[]
        def instrumented_write(path,data):
            if ".terminal-draft-" not in path.name:
                raise AssertionError("unexpected canonical publication through write_new")
            writes.append({"path":str(path),"passed_in_private_draft":json.loads(data)["passed"]})
            assert g["RESULT"].read_bytes()==incomplete
            if len(writes)==2 and fail_second:
                raise OSError(28,"injected failure-draft ENOSPC")
            old_write(path,data)
            if len(writes)==1:
                assert json.loads(path.read_bytes())["passed"] is True
                signal.raise_signal(signal.SIGTERM)
                assert signal.SIGTERM in signal.sigpending()
        def instrumented_replace(src,dst):
            assert Path(dst)==g["RESULT"] and g["RESULT"].read_bytes()==incomplete
            payload=json.loads(Path(src).read_bytes())
            assert payload["complete"] is False and payload["passed"] is False
            assert payload["cancelled_signal"]==signal.SIGTERM
            publishes.append({"source":str(src),"destination":str(dst),"passed":payload["passed"]})
            return old_replace(src,dst)
        def latch(number,unused):
            if not launch.terminal_sealed and launch.cancelled is None:
                launch.cancelled=number
        old_handler=signal.signal(signal.SIGTERM,latch)
        g["write_new"]=instrumented_write;os.replace=instrumented_replace
        try:
            published=launch.publish_terminal()
        finally:
            g["write_new"]=old_write;os.replace=old_replace
            signal.signal(signal.SIGTERM,old_handler)
        assert len(writes)==2 and launch.cancelled==signal.SIGTERM and launch.terminal_sealed
        assert launch.record["passed"] is False and launch.record["complete"] is False
        assert len(publishes)==(0 if fail_second else 1)
        assert published is (not fail_second)
        final=json.loads(g["RESULT"].read_bytes())
        assert final["complete"] is False and final["passed"] is False
        if fail_second:
            assert g["RESULT"].read_bytes()==incomplete
            assert "ENOSPC" in launch.record["receipt_write_error"]
        else:
            assert final["cancelled_signal"]==signal.SIGTERM
        row={"name":name,"passed":True,"real_SIGTERM_raised":True,
             "private_draft_writes":writes,"canonical_publications":publishes,
             "publication_return":published,"old_incomplete_preserved":g["RESULT"].read_bytes()==incomplete,
             "record":launch.record,"canonical_receipt":identity(g["RESULT"])}
        save(work/"check-result.json",row);report["checks"].append(row)
    report["source_after"]={"wrapper":identity(SOURCE),"test":identity(Path(__file__).resolve()),"prior_lifecycle_receipt":identity(PRIOR)}
    assert report["source_after"]==before and len(report["checks"])==2
    report["passed"]=True
except BaseException as error:
    report["error"]=repr(error)
    raise
finally:
    save(OUT/"result.json",report)
print(json.dumps({"passed":report["passed"],"terminal_checks":len(report["checks"]),
                  "retained_lifecycle_cases":4,"result":identity(OUT/"result.json"),
                  "media_constructed":False},sort_keys=True))
