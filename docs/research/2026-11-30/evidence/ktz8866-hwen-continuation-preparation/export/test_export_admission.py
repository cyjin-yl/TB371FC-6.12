#!/usr/bin/env python3
"""Synthetic source-admission cases only; no export, worker process or payload read."""
import ast
import copy
import hashlib
import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace

ROOT = Path("/work/continue-91bf-linux/hwen-continuation-media-preparation01")
EXPORT = ROOT / "export_native_hwen_continuation_media.py"
EXPORT_SHA = "c5a68ea7691bd1488575be3a7089a2e81d3942bc722d00f3bb54e909699e953b"
MEDIA = ROOT / "build_native_display_hwen_continuation_media.py"
SOURCE_SHA = "1fa12bd965446c71de7a94537f2a682f5e2b0fd36dd6dd7a8c1b90ac1941582d"

def imported(path, wanted, name):
    data = path.read_bytes()
    assert hashlib.sha256(data).hexdigest() == wanted
    spec = importlib.util.spec_from_file_location(name, path)
    result = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(result)
    return result, data

e, export_raw = imported(EXPORT, EXPORT_SHA, "export_admission_test_source")
m, raw = imported(MEDIA, SOURCE_SHA, "export_admission_test_media")
fixture = ROOT / "test_media_admission.py"
fixture_raw = fixture.read_bytes()
assert hashlib.sha256(fixture_raw).hexdigest() == "fd339797c87dc72ddb51ab79393bf9844a7b838958d34fab9cdc72c0094994aa"
nodes = [n for n in ast.parse(fixture_raw).body if isinstance(n, ast.FunctionDef) and n.name in {"pid","pair"}]
assert len(nodes) == 2
env = {"Path":Path,"copy":copy,"m":m,"raw":raw,"SOURCE_SHA":SOURCE_SHA}
exec(compile(ast.Module(body=nodes,type_ignores=[]),"<existing-media-fixture-pair>","exec"),env)
checks = []

def exercise(name, mutate=None, reject=False):
    values = list(env["pair"]())
    media, outer, mid, unused, build, dt = values
    actual_oid = {"path":e.MEDIA_OUTER_RECIPE,**e.MEDIA_OUTER_ID}
    outer["wrapper_recipe"] = actual_oid
    for group in ("source_before","source_after"):
        outer[group][e.MEDIA_OUTER_RECIPE] = {**actual_oid,"stat":{"st_mtime_ns":1796000000000000999}}
    media.update(support_recipe={"bytes":1,"sha256":m.SUPPORT_SHA},
                 source_algorithms={"bytes":1,"sha256":m.MEDIA_HELPER_SHA},
                 source_whitelist={"bytes":1,"sha256":m.WHITELIST_SHA})
    contract = {"continuation_outer":copy.deepcopy(media["continuation_outer"])}
    receipt_ids = {
        "kernel-build.json":media["kernel_build"],"media-result.json":mid,
        "runtime-dt.json":media["runtime_dt_derivation"],
        "continuation-build-wrapper.json":media["continuation_outer"],
        "media-wrapper.json":{"path":e.RECEIPTS["media-wrapper.json"],"bytes":10000,"sha256":"a"*64}}
    packet = {k:v["sha256"] for k,v in receipt_ids.items()}
    objects = {"kernel-build.json":build,"media-result.json":media,"runtime-dt.json":dt,
               "continuation-build-wrapper.json":{"synthetic_fixture_only":True},
               "media-wrapper.json":outer}
    controls = {e.MEDIA_OUTER_RECIPE:actual_oid,
                e.CONTINUATION_OUTER_RECIPE:{"path":e.CONTINUATION_OUTER_RECIPE,**m.CONTINUATION_OUTER_ID}}
    state = {"media":media,"outer":outer,"build":build,"contract":contract,"packet":packet,"controls":controls}
    if mutate:
        mutate(state)
    calls = []
    ns = {"__name__":"synthetic_export_worker"}
    exec(compile(e.worker_program(),"<export-worker-admission-only>","exec"),ns)
    ns["check_lease"] = lambda: None
    def load(path,wanted,module_name):
        path = str(path)
        if path == e.CANDIDATE_RECIPE:
            assert wanted == e.PINS["candidate"]
            def qualify(repo, work, sha):
                assert str(repo)==e.REPO and str(work)==e.KERNEL and sha==packet["kernel-build.json"]
                calls.append("candidate-qualifier")
                return build, contract
            return SimpleNamespace(qualify_candidate=qualify)
        if path == str(Path(e.REPO)/"scripts/research/system-kernel/research7-rpmh-clock/derive_native_hwen_dtb.py"):
            assert wanted == e.PINS["dt"]
            return SimpleNamespace(qualify_runtime_dtb=lambda repo,work,sha:(dt,Path(e.FILES["dtb"])))
        assert path == e.MEDIA_RECIPE and wanted == e.PINS["media"]
        return m
    def small(path,wanted):
        key = next(k for k,v in e.RECEIPTS.items() if v==str(path))
        assert wanted == packet[key] == receipt_ids[key]["sha256"]
        calls.append("small:"+key)
        return objects[key], {**receipt_ids[key],"stat":{"st_mtime_ns":1796000000000000001},
                              "raw_utf8":json.dumps(objects[key],sort_keys=True)}
    def regular(path,expected=None,hash_data=True,stream=False,check=None):
        assert stream is False
        path = str(path)
        if path in controls:
            calls.append("control-source")
            return {**controls[path],"stat":{"st_mtime_ns":1796000000000000001}}
        key = next(k for k,v in e.FILES.items() if v==path)
        calls.append("payload-identity:"+key)
        assert expected==media[key]
        return copy.deepcopy(media[key])
    ns.update(load=load,small=small,regular=regular)
    try:
        result = ns["work"]("source-admit",packet)
    except (ValueError,KeyError):
        assert reject, name
        assert not any(x.startswith("payload-identity:") for x in calls), name
    else:
        assert not reject, name
        assert set(result["files"])==set(e.FILES) and len(result["files"])==4
        assert set(result["receipts"])==set(e.RECEIPTS) and len(result["receipts"])==5
        assert result["qualification"]["both_bounded_outers_qualified"] is True
        assert calls.count("candidate-qualifier")==1
        assert sum(x.startswith("payload-identity:") for x in calls)==4
    checks.append(name)

exercise("all five receipt identities and both bounded outers admitted")
exercise("producer pass cannot override failed media outer",lambda s:s["outer"].update(passed=False),True)
exercise("late media outer cancellation rejected",lambda s:s["outer"].update(cancelled_signal=15),True)
exercise("unreaped media outer rejected",lambda s:s["outer"].update(child_reaped=False),True)
exercise("media outer candidate cross-binding rejected",lambda s:s["outer"]["completed_candidate_receipt"].update(sha256="9"*64),True)
exercise("media outer continuation cross-binding rejected",lambda s:s["outer"]["completed_continuation_outer_receipt"].update(sha256="9"*64),True)
exercise("candidate qualifier outer differs from supplied fourth receipt",lambda s:s["contract"]["continuation_outer"].update(sha256="9"*64),True)
exercise("wrong pinned media outer source rejected",lambda s:s["controls"][e.MEDIA_OUTER_RECIPE].update(sha256="9"*64),True)
exercise("old three-receipt packet rejected",lambda s:(s["packet"].pop("media-wrapper.json"),s["packet"].pop("continuation-build-wrapper.json")),True)
exercise("extra receipt packet rejected",lambda s:s["packet"].update(unexpected="9"*64),True)
exercise("different producer command rejected",lambda s:s["outer"]["argv"].append("--foreign"),True)
exercise("one nanosecond public-source drift rejected",lambda s:s["outer"]["source_after"][str(m.SELF)]["stat"].update(st_mtime_ns=s["outer"]["source_before"][str(m.SELF)]["stat"]["st_mtime_ns"]+1),True)
assert EXPORT.read_bytes()==export_raw and MEDIA.read_bytes()==raw
print(json.dumps({"schema":"tb371fc-hwen-continuation-export-admission-tests-v1","passed":True,
 "checks":checks,"check_count":len(checks),"source":{"path":str(EXPORT),"bytes":len(export_raw),"sha256":EXPORT_SHA},
 "actual_media_validator_sha256":SOURCE_SHA,
 "scope":"Existing small/regular and completed-candidate qualifier are in-memory stubs; actual new media/outer pairing validator runs. No real input acceptance is claimed.",
 "payloads_read_or_copied":0,"subprocesses_created":0,"export_executed":False,"guest_executed":False},sort_keys=True))
