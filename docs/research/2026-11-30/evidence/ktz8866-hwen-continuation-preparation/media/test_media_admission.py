#!/usr/bin/env python3
"""Pure continuation media/outer admission cases; no media or exporter is run."""
import ast
import copy
import hashlib
import importlib.util
import json
from pathlib import Path
from unittest import mock
from types import SimpleNamespace

ROOT = Path("/work/continue-91bf-linux/hwen-continuation-media-preparation01")
SOURCE = ROOT / "build_native_display_hwen_continuation_media.py"
SOURCE_SHA = "1fa12bd965446c71de7a94537f2a682f5e2b0fd36dd6dd7a8c1b90ac1941582d"
raw = SOURCE.read_bytes()
assert hashlib.sha256(raw).hexdigest() == SOURCE_SHA
spec = importlib.util.spec_from_file_location("continuation_media_pure_test", SOURCE)
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
checks = []

def pid(path, size, sha):
    return {"path": str(path), "bytes": size, "sha256": sha}

def pair():
    build_id = pid(m.KERNEL_WORK / "build-result.json", 20000, "b" * 64)
    cont_outer = pid(m.CONTINUATION_OUTER_RESULT, 40000, "c" * 64)
    dt_id = pid(m.DT_WORK / "dt-result.json", 11000, m.DT_RECEIPT_SHA)
    image = {"bytes": 42000000, "sha256": "1" * 64}
    cert = {"bytes": 1324, "sha256": "738331b7e46f1eebb192080c46d34ba66ab6432179ef5b36635b0be2e45b1d8d"}
    build = {"schema": "tb371fc-rpmh-hwen-continuation-v1",
             "construction_profile": m.PROFILE, "complete": True, "passed": True,
             "recipe": dict(m.CANDIDATE_ID), "bounded_outer_recipe": dict(m.CONTINUATION_OUTER_ID),
             "parent_failure": pid("/synthetic/failed-build.json", 1000, "5" * 64),
             "parent_outer_failure": pid("/synthetic/failed-outer.json", 1000, "6" * 64),
             "artifacts": {"Image": image, "signing-cert.der": cert}}
    dt = {"schema": "tb371fc-native-hwen-dtb-v1", "dtb": dict(m.RUNTIME_DTB_ID),
          "base_dtb": {"bytes": 126965, "sha256": "e3e23375aa81d35433c3186a7f612c232f58c05b513d7bdead2fc3c0f17c90a1"}}
    binding = m.media_binding(build, build_id, dt, dt_id, cont_outer)
    media = {"schema": m.SCHEMA, "input_profile": m.PROFILE, "complete": True, "passed": True,
             "finished_utc": "2026-11-30T00:00:00+00:00", "cancelled_signal": None,
             "recipe": {"bytes": len(raw), "sha256": SOURCE_SHA},
             "kernel_build": build_id, "runtime_dt_derivation": dt_id, "runtime_dt_binding": binding,
             "continuation_outer": cont_outer,
             "continuation_recipe": pid(m.CANDIDATE_RECIPE, m.CANDIDATE_ID["bytes"], m.CANDIDATE_SHA),
             "public_signing_certificate": cert,
             "commands": [{"name": n, "child_started": True, "child_reaped": True, "exit_code": 0}
                          for n in m.PHASES],
             "copied_base_verified_before_any_image_write": True,
             "copied_base_verification": {"bytes": 4 * 1024**3, "sha256": m.ROOT_BASE_SHA},
             "source_inputs_unchanged": True, "kernel_requalified": True, "runtime_dtb_requalified": True,
             "root_module_count": 84, "archive_contract": {"paths": 574, "regular_files": 409},
             "initrd_inventory": {"included_module_count": 24}}
    for name in ("guest_executed", "module_signature_runtime_verified", "old_initramfs_archives_read",
                 "private_key_read", "old_native_acceptance_inherited", "diagnostic_board_dtb_used_as_runtime_input"):
        media[name] = False
    paths = {"image": m.KERNEL_WORK / "artifacts/Image", "initrd": m.MEDIA_WORK / "initramfs-native-display.img",
             "rootfs": m.MEDIA_WORK / "fedora45-native-display.ext4",
             "dtb": m.DT_WORK / "board-model-geni-console-rpmh-cx-hwen-v1.dtb"}
    vals = {"image": image, "initrd": {"bytes": 33000000, "sha256": "2" * 64},
            "rootfs": {"bytes": 4 * 1024**3, "sha256": "3" * 64}, "dtb": dict(m.RUNTIME_DTB_ID)}
    for i, key in enumerate(paths):
        st = {"st_dev": 100, "st_ino": 200 + i, "st_mode": 0o100600, "st_uid": 0,
              "st_gid": 0, "st_nlink": 1, "st_size": vals[key]["bytes"],
              "st_mtime_ns": 1796000000000000123 + i, "st_ctime_ns": 1796000000000000456 + i}
        media[key] = {"path": str(paths[key]), **vals[key], "stat": st}
    media["rootfs"]["label"] = "tb371fc-r7-f45"
    mid = pid(m.MEDIA_WORK / "media-result.json", 21000, "7" * 64)
    oid = pid(m.MEDIA_OUTER_RECIPE, 40000, "8" * 64)
    sources = {v["path"]: copy.deepcopy(v) for v in
               (oid, {"path": str(m.SELF), **media["recipe"]}, build_id,
                media["continuation_recipe"], cont_outer)}
    for i, row in enumerate(sources.values()):
        row["stat"] = {"st_mtime_ns": 1796000000000000123 + i}
    outer = {"schema": m.MEDIA_OUTER_SCHEMA, "complete": True, "passed": True,
             "ended_utc": "2026-11-30T00:01:00+00:00", "cancelled_signal": None,
             "child_started": True, "child_reaped": True, "exit_code": 0,
             "already_reaped_ECHILD": True, "owned_tree_recovered": True,
             "process_tree": {"backend": "Linux-subreaper-and-pidfd", "root_actually_reaped": True,
                              "remaining_owned": [], "signals_to_preexisting_processes": False},
             "construction_budget_seconds": 7200, "elapsed_seconds": 60.5,
             "source_before_after_equal": True, "source_before": sources, "source_after": copy.deepcopy(sources),
             "root_base_metadata_unchanged": True,
             "root_base_stat_before": {"st_ino": 100, "st_mtime_ns": 1796000000000000999},
             "root_base_stat_after": {"st_ino": 100, "st_mtime_ns": 1796000000000000999},
             "wrapper_recipe": oid, "media_receipt_contract_validated": True, "media_phase_count": 13,
             "media_receipt": mid, "completed_candidate_receipt": copy.deepcopy(build_id),
             "completed_continuation_outer_receipt": copy.deepcopy(cont_outer),
             "argv": m.media_argv(build_id["sha256"]),
             "public_outputs": {k: copy.deepcopy(media[k]) for k in paths}}
    return media, outer, mid, oid, build, dt

def verify(values):
    m.validate_media_outer(*values[:4])

def case(name, change=None, reject=False):
    values = pair()
    if change:
        change(values)
    try:
        verify(values)
    except ValueError:
        assert reject, name
    else:
        assert not reject, name
    checks.append(name)

with mock.patch("subprocess.Popen", side_effect=AssertionError("pure cases must not create children")):
    case("completed producer and bounded outer accepted")
    case("invented outer finished_utc cannot replace actual ended_utc",
         lambda v: v[1].update(finished_utc=v[1].pop("ended_utc")), True)
    actual_wrapper = Path("/work/continue-91bf-linux/hwen-media-wrapper-preparation03/run_media.py")
    actual_raw = actual_wrapper.read_bytes()
    assert hashlib.sha256(actual_raw).hexdigest() == "d7a167099064d485439426fc50864ead04898812e45fcc389ed98b8bd26ce8c8"
    actual_tree = ast.parse(actual_raw)
    actual_class = next(n for n in actual_tree.body if isinstance(n, ast.ClassDef) and n.name == "Launch")
    actual_terminal = next(n for n in actual_class.body if isinstance(n, ast.FunctionDef) and n.name == "terminal_outcome")
    env = {"signal": SimpleNamespace(sigpending=lambda: set(), SIGINT=2, SIGTERM=15, SIGHUP=1),
           "time": SimpleNamespace(monotonic=lambda: 100.0), "utc": lambda: "2026-11-30T00:01:00+00:00"}
    exec(compile(ast.Module(body=[actual_terminal], type_ignores=[]), "<actual-terminal-outcome>", "exec"), env)
    actual_pair = pair()
    actual_pair[1].pop("ended_utc")
    env["terminal_outcome"](SimpleNamespace(record=actual_pair[1], cancelled=None, started=40.0, deadline=1000.0))
    assert "ended_utc" in actual_pair[1] and "finished_utc" not in actual_pair[1]
    verify(actual_pair)
    checks.append("actual pinned outer terminal_outcome shape accepted")

    case("failed media outer cannot inherit producer pass", lambda v: v[1].update(passed=False), True)
    case("late outer error rejected", lambda v: v[1].update(error="late signal"), True)
    case("cancelled outer rejected", lambda v: v[1].update(cancelled_signal=15), True)
    case("exit bool does not equal actual zero", lambda v: v[1].update(exit_code=False), True)
    case("unreaped child rejected", lambda v: v[1].update(child_reaped=False), True)
    case("unrecovered owned group rejected", lambda v: v[1]["process_tree"].update(remaining_owned=[{"pid":123}]), True)
    case("budget overrun rejected", lambda v: v[1].update(elapsed_seconds=7200), True)
    case("nonfinite elapsed rejected", lambda v: v[1].update(elapsed_seconds=float("nan")), True)
    case("different media receipt rejected", lambda v: v[1].update(media_receipt=dict(v[2],sha256="9"*64)), True)
    case("different build receipt rejected", lambda v: v[1]["completed_candidate_receipt"].update(sha256="9"*64), True)
    case("different continuation outer receipt rejected", lambda v: v[1]["completed_continuation_outer_receipt"].update(sha256="9"*64), True)
    case("wrong wrapper source rejected", lambda v: v[1].update(wrapper_recipe=dict(v[3],sha256="9"*64)), True)
    case("untracked continuation outer rejected", lambda v: v[1]["source_before"].pop(str(m.CONTINUATION_OUTER_RESULT)), True)
    case("one nanosecond source change rejected", lambda v: v[1]["source_after"][str(m.SELF)]["stat"].update(st_mtime_ns=v[1]["source_before"][str(m.SELF)]["stat"]["st_mtime_ns"]+1), True)
    case("sealed root metadata change rejected", lambda v: v[1]["root_base_stat_after"].update(st_ino=101), True)
    case("output hash mismatch rejected", lambda v: v[1]["public_outputs"]["rootfs"].update(sha256="9"*64), True)
    case("output metadata mismatch rejected", lambda v: v[1]["public_outputs"]["image"]["stat"].update(st_mtime_ns=1), True)
    case("extra public output rejected", lambda v: v[1]["public_outputs"].update(private={"path":"/never-opened"}), True)
    case("foreign producer argv rejected", lambda v: v[1]["argv"].append("--unexpected"), True)
    case("old eighteen phase claim rejected", lambda v: v[1].update(media_phase_count=18), True)
    case("incomplete media rejected", lambda v: v[0].update(complete=False), True)
    case("old media profile rejected", lambda v: v[0].update(input_profile="r7-native-display-hwen-v1"), True)
    values = pair()
    values[4]["schema"] = "tb371fc-rpmh-hwen-candidate-v1"
    try:
        m.media_binding(values[4], values[0]["kernel_build"], values[5], values[0]["runtime_dt_derivation"], values[0]["continuation_outer"])
    except ValueError:
        checks.append("old eighteen-phase candidate schema rejected")
    else:
        raise AssertionError("old candidate admitted")
    original = pair()
    decoded = json.loads(json.dumps(original))
    verify(decoded)
    assert decoded[0]["rootfs"]["stat"]["st_mtime_ns"] == 1796000000000000125
    checks.append("Python JSON preserves nanosecond integers")
assert SOURCE.read_bytes() == raw
print(json.dumps({"schema":"tb371fc-hwen-continuation-media-pure-tests-v1","passed":True,
                  "source":{"path":str(SOURCE),"bytes":len(raw),"sha256":SOURCE_SHA},
                  "checks":checks,"check_count":len(checks),"subprocesses_created_by_cases":0,
                  "media_constructed":False,"export_executed":False,"guest_executed":False},sort_keys=True))
