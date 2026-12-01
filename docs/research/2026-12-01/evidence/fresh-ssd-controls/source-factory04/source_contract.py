#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Build two public kernel source trees from one pinned official archive.

Thirty ordered source-generation steps reproduce the retained e53 baseline
and the exact three-path 7a HWEN candidate delta. No kernel build, output cache,
private key, old source tree, media image, or guest is used. A paired bounded
outer and explicit actual provision/tools binding are mandatory.
"""
from __future__ import annotations
import argparse,hashlib,importlib.util,json,math,os,re,shutil,stat,sys,time
from pathlib import Path,PurePosixPath

# Verify the fixed shared component bytes before importing local Python code.
_component_root=Path("/build-hwen-ssd-91bf/control-source02-1c9330")
_component_pins=[('source_profile.py', 3399, 'c0f4138c9a10478537595f31c67d08f748b70bb14890e3dbf0d130c52ea918b2'), ('source_runtime.py', 14494, '9bab5d3e7ba91dcc1384ab9cc01e068b4d7c147e4c1853447c1bf2c3de8ee732'), ('hwen_recipe_support.py', 9459, '9a030900a6cfa5903c2801b7465ea716b6032e5880b9f2fc434b607e8fc2a81e')]
for _name,_size,_sha in _component_pins:
    _raw=(_component_root/_name).read_bytes()
    if len(_raw)!=_size or hashlib.sha256(_raw).hexdigest()!=_sha:
        raise ValueError("reviewed source component differs: "+_name)

from source_profile import *
from source_runtime import *
STEPS=json.loads('[{"order":1,"operation":"qualify then extract public seed","stage":"R1"},{"order":2,"operation":"copy specified public file","stage":"R1","target":"drivers/video/backlight/tb371fc-ktz8866.c","source":{"path":"mainline-port/backports/linux-6.12/tb371fc-ktz8866.c","bytes":5088,"sha256":"411274490ba052ce942a08db0fa900d2fc342c69be7364423b934fd7d162f127"}},{"order":3,"operation":"copy specified public file","stage":"R1","target":"drivers/gpu/drm/panel/panel-novatek-nt36523.c","source":{"path":"mainline-port/backports/linux-6.12/panel-novatek-nt36523.c","bytes":75627,"sha256":"dadab139e6ea0a0e8cf58da0020d9182fd7a604aebd58c54efb2e4182fdb6c33"}},{"order":4,"operation":"copy specified public file","stage":"R1","target":"arch/arm64/boot/dts/qcom/sm8250-lenovo-tb371fc.dts","source":{"path":"mainline-port/arch/arm64/boot/dts/qcom/sm8250-lenovo-tb371fc.dts","bytes":22590,"sha256":"80b9dbbe56e2ea892d553c756308ec516b9eb45a9dec2d19dc7edf91db1abe97"}},{"order":5,"operation":"apply specified public patch","stage":"R1","source":{"path":"experimental/community-handoff/reference/kernel-6.12.114/working-tree.patch","bytes":34416,"sha256":"896bed8375817890c13cfd58b0c55b16228bcf85ff42e29d9d0adab561c22618"},"historical_tool_options":"git apply: --recount --check, then --recount"},{"order":6,"operation":"apply specified public patch","stage":"R1","source":{"path":"mainline-port/patches/0002-input-touchscreen-add-nt36523-spi-pen.patch","bytes":106728,"sha256":"7ce384059a725714cfc82ebf77bcac17f4d327c060947a202abd142a7dbede14"},"historical_tool_options":"git apply: --recount --check, then --recount"},{"order":7,"operation":"apply specified public patch","stage":"R1","source":{"path":"mainline-port/patches/0006-backlight-add-tb371fc-dual-ktz8866.patch","bytes":1319,"sha256":"cf1c2d9f4ab9790efc5817d885c4fa325f766a03747f9e8fea1535bc2b46302b"},"historical_tool_options":"git apply: --recount --check, then --recount"},{"order":8,"operation":"apply specified public patch","stage":"R1","source":{"path":"mainline-port/backports/linux-6.12/0013-input-nt36523-preserve-gpio-irq-errors.patch","bytes":1354,"sha256":"7915efcbed2eb6e230524529b33a90588380788769ed8d15f9422c7cc35a11a6"},"historical_tool_options":"git apply: --recount --check, then --recount"},{"order":9,"operation":"apply specified public patch","stage":"R1","source":{"path":"mainline-port/backports/linux-6.12/0014-backlight-tb371fc-unwind-failed-probe.patch","bytes":2029,"sha256":"2e3e6fabe529d0d971639f3551a27cdafdd10735db726be3b9f8eb30ea46aa6a"},"historical_tool_options":"git apply: --recount --check, then --recount"},{"order":10,"operation":"apply specified public patch","stage":"R1","source":{"path":"mainline-port/backports/linux-6.12/0015-drm-msm-balance-headless-node-reference.patch","bytes":1429,"sha256":"6734a5b8d1667a9e87f2c224b9217c86a731dfbeb7f49825d4dcdb67f5eaea07"},"historical_tool_options":"git apply: --recount --check, then --recount"},{"order":11,"operation":"apply specified public patch","stage":"R1","source":{"path":"mainline-port/backports/linux-6.12/0016-dts-tb371fc-linux-6.12-compat.patch","bytes":1606,"sha256":"1dfc5caa09ae5f7bb6b93198331abde812e878e5b9f82c13467bdade1e74a105"},"historical_tool_options":"git apply: --recount --check, then --recount"},{"order":12,"operation":"apply specified public patch","stage":"R1","source":{"path":"mainline-port/patches/0017-hid-i2c-add-optional-wake-gpio.patch","bytes":3816,"sha256":"013a11e7a647095f98a5b7b9e94c1c30b37374d5b955cfdef3b78ae455a3cc67"},"historical_tool_options":"git apply: --recount --check, then --recount"},{"order":13,"operation":"apply specified public patch","stage":"R1","source":{"path":"mainline-port/backports/linux-6.12/0017-arm64-scope-tb371fc-early-page-table-pool.patch","bytes":1947,"sha256":"d47f00e8cb4c9d90f5d56a07a3e362cadddfbcfc8d2f802985b5abbba04ea8c5"},"historical_tool_options":"git apply: --recount --check, then --recount"},{"order":14,"operation":"append exact text","stage":"R1","target":"arch/arm64/boot/dts/qcom/Makefile","text":"\\ndtb-$(CONFIG_ARCH_QCOM) += sm8250-lenovo-tb371fc.dtb\\n"},{"order":15,"operation":"apply specified public patch","stage":"R2","source":{"path":"mainline-port/backports/linux-6.12/0002-tb371fc-phy-wideplane.patch","bytes":4783,"sha256":"839699e055d8959232f2912895cbd71f5fd85f3e07a1d3f033a1fd728e08ce56"},"historical_tool_options":"git apply: --recount --check, then --recount"},{"order":16,"operation":"copy specified public file","stage":"R2","target":"arch/arm64/boot/dts/qcom/sm8250-lenovo-tb371fc-display-test.dts","source":{"path":"mainline-port/arch/arm64/boot/dts/qcom/sm8250-lenovo-tb371fc-display-test.dts","bytes":2426,"sha256":"cbb4a34fb144d01f2df5804049b6de1fc58cd3fdb0417cec04ee44b01a5b0cef"}},{"order":17,"operation":"copy specified public file","stage":"R2","target":"arch/arm64/boot/dts/qcom/sm8250-lenovo-tb371fc-display-test-6.12.dts","source":{"path":"mainline-port/backports/linux-6.12/sm8250-lenovo-tb371fc-display-test-6.12.dts","bytes":1587,"sha256":"8cac3ffe34d6eaf3ee43ea1c63b4395fd6a38325ccb5f289283da3e234bfe1f7"}},{"order":18,"operation":"append exact text","stage":"R2","target":"arch/arm64/boot/dts/qcom/Makefile","text":"\\ndtb-$(CONFIG_ARCH_QCOM) += sm8250-lenovo-tb371fc-display-test-6.12.dtb\\n"},{"order":19,"operation":"apply specified public patch","stage":"Input/R5","source":{"path":"mainline-port/backports/linux-6.12/0018-input-nt36523-use-declared-physical-dimensions.patch","bytes":4559,"sha256":"790d13667f3ced31152f55a7e74db3517f8e0410a7a699d231ba6f7a9a621d7f"},"historical_tool_options":"git apply: --check, then apply"},{"order":20,"operation":"apply specified public patch","stage":"Input/R5","source":{"path":"mainline-port/backports/linux-6.12/0019-input-nt36523-fail-closed-and-release-resources.patch","bytes":14096,"sha256":"42739b19a7fd2a9797056b3fb93ba90fc49ea141162da5bc42e83f2078b42da6"},"historical_tool_options":"git apply: --check, then apply"},{"order":21,"operation":"copy specified public file","stage":"Input/R5","target":"arch/arm64/boot/dts/qcom/sm8250-lenovo-tb371fc-display-input-test-6.12.dts","source":{"path":"mainline-port/backports/linux-6.12/sm8250-lenovo-tb371fc-display-input-test-6.12.dts","bytes":1177,"sha256":"9c90d87b527dd52b7195190328effaea321dd5ec717f983dcf2dd9c58876f758"}},{"order":22,"operation":"append exact text","stage":"Input/R5","target":"arch/arm64/boot/dts/qcom/Makefile","text":"\\ndtb-$(CONFIG_ARCH_QCOM) += sm8250-lenovo-tb371fc-display-input-test-6.12.dtb\\n"},{"order":23,"operation":"apply specified public patch","stage":"R6","source":{"path":"mainline-port/backports/linux-6.12/0022-drm-panel-tb371fc-tianma-off-sequence.patch","bytes":3662,"sha256":"071a4fa269a539023bbbd41e0298418c351b64bdb2c3dc8ac8c3b82a061183ea"},"historical_tool_options":"patch: --batch --fuzz=0 -p1"},{"order":24,"operation":"verify panel content","stage":"R6","expected":{"bytes":76971,"sha256":"9bc1c7fb376af05823bc933bbd730f0dcdc45807da383dc47e266509f75ed149"}},{"order":25,"operation":"apply specified public patch","stage":"R7","source":{"path":"mainline-port/backports/linux-6.12/0023-arm64-tb371fc-explicit-memblock-page-tables.patch","bytes":3991,"sha256":"1f324128bb37ace6c682c7e152cf6674f019aa5bfdc8f28b82ad724bd38c4702"},"historical_tool_options":"patch: --batch --fuzz=0 --no-backup-if-mismatch -p1"},{"order":26,"operation":"verify mmu content and complete source inventory","stage":"R7","mmu":{"bytes":46501,"sha256":"916dc632ea8f337dc4ca3a0fe86e692e76cdea1daa1e93a386a0e2ba58997d55"},"inventory":{"bytes":17407164,"sha256":"e53f5933bb470b3388da103dd3e4af25ed50d0389425dcda4c7f12e27e3dea31"}},{"order":27,"operation":"preserve qualified baseline and create isolated candidate tree on SSD","stage":"HWEN"},{"order":28,"operation":"apply specified public patch","stage":"HWEN","source":{"path":"mainline-port/backports/linux-6.12/0024-backlight-tb371fc-own-shared-hwen.patch","bytes":5513,"sha256":"139207c80713231965c90ac7238aa38f3b670e60d05e94641c297056ee87b13f"},"historical_tool_options":"patch: --batch --fuzz=0 --no-backup-if-mismatch -p1"},{"order":29,"operation":"copy specified public file","stage":"HWEN","target":"arch/arm64/boot/dts/qcom/sm8250-lenovo-tb371fc-display-hwen-test-6.12.dts","source":{"path":"mainline-port/backports/linux-6.12/sm8250-lenovo-tb371fc-display-hwen-test-6.12.dts","bytes":1492,"sha256":"a713934b7ba75861b7bac6a262a5d1d623eb10bae6e16627d10b52e7ed4ea8a2"}},{"order":30,"operation":"verify exact three-path delta and complete candidate inventory","stage":"HWEN","inventory":{"bytes":17407395,"sha256":"7a6c83e1e86291a0377a0cf6d5d9725a97fa0221d4c96c957bb4d6c8a50a6105"},"changed":["drivers/video/backlight/tb371fc-ktz8866.c","drivers/video/backlight/Kconfig"],"added":["arch/arm64/boot/dts/qcom/sm8250-lenovo-tb371fc-display-hwen-test-6.12.dts"]}]')
STATIC_SOURCE_NAMES=("hwen_recipe_support.py","build_rpmh_candidate.py","owned_tree.py")
INSTANCE_KEYS={"Id","Pid","StartedAt","Image"}
ROOT_KEYS=("st_dev","st_ino","st_mode","st_uid","st_gid")

def receipt_id(row):
    return {key:row[key] for key in ("path","bytes","sha256")}

def safe_owned(root,relative):
    rel=PurePosixPath(relative)
    require(relative and not rel.is_absolute() and ".." not in rel.parts,"unsafe source-relative path")
    result=root/relative
    require(result.parent.resolve(strict=True)==result.parent and result.parent.is_relative_to(root)
            and not result.is_symlink(),"source edit leaves canonical owned tree")
    return result

def load_module(name,path,wanted):
    raw,before=public(path,wanted)
    if name in sys.modules:
        module=sys.modules[name]
        require(Path(module.__file__).resolve(strict=True)==path,"qualification import path changed")
    else:
        spec=importlib.util.spec_from_file_location(name,path)
        module=importlib.util.module_from_spec(spec);sys.modules[name]=module;spec.loader.exec_module(module)
    require(public(path,wanted)[1]==before,"qualification module changed during import")
    return module

def controls(recipe_sha,outer_sha,binding_sha):
    raw,binding_id=public(BINDING,digest(binding_sha),limit=1024**2)
    binding=json.loads(raw)
    require(binding.get("schema")==BINDING_SCHEMA and binding.get("complete") is True,
            "exact completed source binding required")
    instance=binding.get("instance")
    require(type(instance) is dict and set(instance)==INSTANCE_KEYS
            and type(instance["Pid"]) is int and instance["Pid"]>0
            and re.fullmatch("[0-9a-f]{64}",instance["Id"])
            and re.fullmatch("sha256:[0-9a-f]{64}",instance["Image"])
            and type(instance["StartedAt"]) is str,"new actual container identity required")
    wanted=binding.get("source_modules")
    require(type(wanted) is dict and set(wanted)==set(NEW_MODULES),"exact source-module closure required")
    require(wanted[SELF.name]["sha256"]==digest(recipe_sha)
            and wanted[OUTER.name]["sha256"]==digest(outer_sha),"source entrypoints differ")
    tracked={str(BINDING):binding_id};raws={str(BINDING):raw}
    def read(path,pin):
        content,info=public(path,pin);tracked[str(path)]=info;raws[str(path)]=content;return content
    for name,pin in wanted.items():
        require(type(pin) is dict and set(pin)=={"bytes","sha256"} and type(pin["bytes"]) is int
                and 0<pin["bytes"]<256*1024,"bounded exact module descriptor")
        digest(pin["sha256"]);read(CONTROL/name,pin)
    for path,pin in ((CONTROL/"hwen_recipe_support.py",SUPPORT_ID),
                     (CONTROL/"build_rpmh_candidate.py",LEGACY_ID),
                     (FD_SOURCE,FD_SOURCE_ID),(FD_PROOF,FD_PROOF_ID),(CHAIN,CHAIN_ID)):
        read(path,pin)
    chain=json.loads(raws[str(CHAIN)])
    projected=[]
    for row in chain["ordered_generation_chain"]:
        entry={k:row[k] for k in ("order","operation","stage","target","text","expected","mmu","inventory","changed","added") if k in row}
        if "source" in row:entry["source"]={k:row["source"][k] for k in ("path","bytes","sha256")}
        if "historical_tool_options" in row:entry["historical_tool_options"]=row["historical_tool_options"]
        projected.append(entry)
    require(projected==STEPS,"public source-generation sequence differs")
    sources={row["source"]["path"]:payload(row["source"]) for row in STEPS if "source" in row}
    require(len(sources)==22,"exact public patch/copy input count")
    for relative,pin in sources.items():
        rel=PurePosixPath(relative)
        require(not rel.is_absolute() and ".." not in rel.parts,"unsafe public control path")
        read(PUBLIC/relative,pin)
    for key,path in (("provision_receipt",PROVISION),("tool_qualification",TOOLS_RESULT),("tool_host_qualification",TOOLS_HOST),("tool_qualifier",TOOLS)):
        desc=binding.get(key)
        require(type(desc) is dict and set(desc)=={"path","bytes","sha256"} and desc["path"]==str(path),
                "fixed actual qualification path required: "+key)
        read(path,payload(desc))
    module=load_module("source_factory_tool_qualifier",TOOLS,payload(binding["tool_qualifier"]))
    prov=module.validate_provision(json.loads(raws[str(PROVISION)]),tracked[str(PROVISION)])
    tools=module.validate_tools_qualification(json.loads(raws[str(TOOLS_RESULT)]),tracked[str(TOOLS_RESULT)])
    module.validate_tools_host_qualification(json.loads(raws[str(TOOLS_HOST)]),json.loads(raws[str(TOOLS_RESULT)]),
                                             tracked[str(TOOLS_HOST)],tracked[str(TOOLS_RESULT)])
    require(prov["instance"]==tools["instance"]==instance
            and tools["provision_receipt"]==tracked[str(PROVISION)],"actual provision/tools instance mismatch")
    canonical_dir(B);canonical_dir(TMP)
    require({k:stamp(B)[k] for k in ROOT_KEYS}==prov["ssd_root_identity"],
            "actual SSD bind root differs from provision")
    policy=prov["resource_policy"]
    require(policy["precreate_disk_admission_bytes"]==32*1024**3
            and policy["running_disk_floor_bytes"]==SPACE_FLOOR
            and policy["new_container_memory_limit_bytes"]==12*1024**3
            and policy["container_memory_limit_is_new_policy"] is True
            and policy["rootfs_read_only"] is True and policy["single_writable_bind_target"]==str(B),
            "new SSD resource policy differs")
    require(shutil.disk_usage(B).free>=SPACE_FLOOR,"12 GiB running disk floor")
    for name,row in tracked.items():require(stamp(Path(name))==row["stat"],"control changed during admission")
    return binding,tracked,prov,tools

def producer_argv(recipe_sha,wrapper_sha,launch_sha,binding_sha):
    return ["nice","-n","10","ionice","-c","2","-n","7","python3","-u","-B",str(SELF),
            "--recipe-sha256",digest(recipe_sha),"--wrapper-sha256",digest(wrapper_sha),
            "--launch-sha256",digest(launch_sha),"--binding-sha256",digest(binding_sha)]

def inventory_argv(source,output):
    return ["python3","-B",str(CONTROL/"hwen_recipe_support.py"),"inventory",
            "--legacy",str(CONTROL/"build_rpmh_candidate.py"),
            "--source",str(source),"--output",str(WORK/output)]

def worker_argv(script,admission,owner,mode=None):
    args=["python3","-B",str(script)]
    if mode:args+=["--worker",mode]
    return args+["--admission-sha256",digest(admission["sha256"]),
                 "--producer-pid",str(owner["pid"]),"--producer-starttime",str(owner["starttime_ticks"])]

EXTRACT_PROGRAM='from pathlib import Path\nimport json,os,sys,tarfile\narchive=Path(sys.argv[1]);target=Path(sys.argv[2]);parent=target.parent\nunpacked=parent/"linux-6.12.114"\nif os.path.lexists(target) or os.path.lexists(unpacked):\n    raise ValueError("retain existing extraction; a fresh source generation is required")\nwith tarfile.open(archive) as stream:\n    for member in stream.getmembers():\n        if not (member.name.startswith("linux-6.12.114/") or\n                (member.name=="linux-6.12.114" and member.isdir())):\n            raise ValueError("unexpected public archive member")\n    stream.extractall(parent,filter="data")\nunpacked.rename(target)\nlink="tools/testing/selftests/powerpc/primitives/asm/asm-compat.h"\nactual=os.readlink(target/link)\nexpected="../../../../../../arch/powerpc/include/asm/asm-compat.h"\nif actual!=expected:\n    raise ValueError("historical data-filter symlink normalization differs")\nprint(json.dumps({"filter":"data","source":str(target),"canonical_symlink":{"path":link,"target":actual}}))\n'

def command_specs(record,only_order=None):
    result=[]
    def add(name,argv,seconds):result.append({"name":name,"argv":list(map(str,argv)),"limit":seconds})
    for step in STEPS:
        number=step["order"]
        if only_order is not None and number!=only_order:continue
        root=CANDIDATE if number>=28 else BASELINE
        if number==1:
            add("download-public-seed",worker_argv(CONTROL/"fetch_public_seed.py",record["download_admission"],record["producer_identity"]),DOWNLOAD_SECONDS)
            add("extract-public-seed",["python3","-B","-c",EXTRACT_PROGRAM,ARCHIVE,BASELINE],600)
        elif step["operation"]=="apply specified public patch":
            patch=PUBLIC/step["source"]["path"];prefix="source-%02d"%number
            if step["historical_tool_options"].startswith("git apply:"):
                recount=["--recount"] if "--recount" in step["historical_tool_options"] else []
                common=["git","-C",str(root),"apply",*recount]
                add(prefix+"-check",common+["--check",str(patch)],PATCH_SECONDS)
                add(prefix+"-apply",common+[str(patch)],PATCH_SECONDS)
            else:
                options=["patch","--batch","--fuzz=0"]
                if "--no-backup-if-mismatch" in step["historical_tool_options"]:options+=["--no-backup-if-mismatch"]
                add(prefix+"-apply",options+["-p1","-d",str(root),"-i",str(patch)],PATCH_SECONDS)
        elif number==26:
            add("verify-baseline-source",inventory_argv(BASELINE,"baseline-source-inventory.json"),PHASE_SECONDS)
        elif number==27:
            add("copy-qualified-baseline",["cp","-a","--reflink=auto",BASELINE,CANDIDATE],PHASE_SECONDS)
            add("verify-distinct-copy",worker_argv(SELF,record["copy_admission"],record["producer_identity"],"isolation"),PHASE_SECONDS)
        elif number==30:
            add("verify-hwen-source",inventory_argv(CANDIDATE,"source-inventory.json"),PHASE_SECONDS)
            add("verify-retained-baseline",inventory_argv(BASELINE,"retained-baseline-source-inventory.json"),PHASE_SECONDS)
    if only_order is None:require(len(result)==34,"exact external command count")
    return result

def delta_check(baseline,candidate):
    require(set(candidate)-set(baseline)=={DTS_REL} and not set(baseline)-set(candidate),
            "only HWEN DTS may be added")
    changed={k for k in baseline if baseline[k]!=candidate[k]}
    require(changed==set(DELTA)-{DTS_REL},"only two existing files may change")
    for relative,wanted in DELTA.items():
        row=candidate[relative]
        require(row.get("type")=="file" and row.get("executable") is False
                and payload(row)==wanted,"candidate three-path delta content differs")
    return {"added":[DTS_REL],"changed":sorted(changed),"all_other_entries_equal":True}

def validate_producer(record,*,terminal=True):
    require(record.get("schema")==SCHEMA and record.get("work")==str(WORK)
            and record.get("candidate_source")==str(CANDIDATE)
            and record.get("retained_baseline_source")==str(BASELINE),"fixed source contract differs")
    if terminal:
        require(record.get("complete") is True and record.get("passed") is True
                and record.get("cancelled_signal") is None and "error" not in record
                and type(record.get("elapsed_seconds")) in (int,float)
                and math.isfinite(record["elapsed_seconds"]) and 0<=record["elapsed_seconds"]<TOTAL_SECONDS,
                "terminal source success required")
    require(record.get("construction_budget_seconds")==TOTAL_SECONDS
            and record.get("space_floor_bytes")==SPACE_FLOOR
            and record.get("phase_log_limit_bytes")==LOG_LIMIT,"source resource bounds differ")
    require(record.get("source_inventory")=={"path":str(WORK/"source-inventory.json"),**SOURCE_ID}
            and record.get("baseline_inventory")=={"path":str(WORK/"baseline-source-inventory.json"),**BASELINE_ID}
            and record.get("retained_inventory")=={"path":str(WORK/"retained-baseline-source-inventory.json"),**BASELINE_ID},
            "three actual complete source inventories required")
    require(record.get("exact_three_path_delta")=={"added":[DTS_REL],"changed":sorted(set(DELTA)-{DTS_REL}),
                                                 "all_other_entries_equal":True},"three-path delta differs")
    require(record.get("source_controls_before")==record.get("source_controls_after")
            and record.get("source_controls_before"),"source-control identities changed")
    require(record.get("kernel_or_modules_built") is False and record.get("private_key_read") is False
            and record.get("old_source_or_output_used") is False and record.get("guest_executed") is False,
            "source-only public scope differs")
    steps=record.get("generation_steps")
    require(type(steps) is list and len(steps)==30
            and [x.get("order") for x in steps]==list(range(1,31))
            and all(x.get("passed") is True and x.get("operation")==STEPS[i]["operation"]
                    for i,x in enumerate(steps)),"all 30 ordered generation steps must complete")
    specs=command_specs(record);commands=record.get("commands")
    require(type(commands) is list and len(commands)==len(specs),"34 actual external phases required")
    for row,wanted in zip(commands,specs):
        require(row.get("name")==wanted["name"] and row.get("argv")==wanted["argv"]
                and row.get("child_started") is True and row.get("child_reaped") is True
                and type(row.get("exit_code")) is int and row["exit_code"]==0
                and "error" not in row and "termination_requested" not in row
                and 0<row.get("timeout_seconds",0)<=wanted["limit"]
                and row.get("log_limit_bytes")==LOG_LIMIT,"actual ordered phase failed: "+wanted["name"])
    isolation=record.get("copy_isolation",{})
    require(isolation.get("all_inventory_entries_have_distinct_input_inodes") is True
            and type(isolation.get("ordinary_files_with_distinct_input_inodes")) is int
            and isolation["ordinary_files_with_distinct_input_inodes"]>0
            and isolation.get("inventory_entry_count")==record.get("baseline_entry_count"),
            "complete real copy inode isolation required")
    require(record.get("baseline_root_qualified")==record.get("baseline_root_stat"),
            "retained baseline root changed after qualification")
    require(record.get("public_download",{}).get("expected_sha256")==ARCHIVE_SHA
            and record["public_download"].get("complete") is True
            and record["public_download"].get("passed") is True
            and record["public_download"].get("header_admission",{}).get("all_members_contained") is True,
            "actual qualified public archive required")

def validate_source_reconstruction(record,outer,producer_receipt_id):
    validate_producer(record)
    require(producer_receipt_id.get("path")==str(WORK/"result.json")
            and type(producer_receipt_id.get("bytes")) is int and producer_receipt_id["bytes"]>0,
            "fixed actual producer receipt identity required")
    digest(producer_receipt_id["sha256"])
    require(outer.get("schema")==OUTER_SCHEMA and outer.get("complete") is True and outer.get("passed") is True
            and "error" not in outer and outer.get("cancelled_signal") is None
            and outer.get("completed_source_receipt")==producer_receipt_id,
            "paired completed source outer required")
    require(outer.get("child_started") is True and outer.get("child_reaped") is True
            and type(outer.get("exit_code")) is int and outer["exit_code"]==0
            and outer.get("already_reaped_ECHILD") is True and outer.get("owned_tree_recovered") is True
            and outer.get("source_before")==outer.get("source_after")
            and outer.get("source_control_inputs_unchanged") is True,
            "actual outer child/input closure required")
    require(outer.get("construction_budget_seconds")==TOTAL_SECONDS
            and type(outer.get("elapsed_seconds")) in (int,float) and math.isfinite(outer["elapsed_seconds"])
            and 0<=outer["elapsed_seconds"]<TOTAL_SECONDS,"bounded source outer required")
    require(outer.get("producer_recipe")==record.get("recipe")
            and outer.get("wrapper_recipe")==record.get("bounded_outer_recipe")
            and outer.get("launch_claim")==record.get("outer_launch")
            and outer.get("instance")==record.get("instance")
            and outer.get("source_binding")==record.get("source_binding")
            and outer.get("tool_host_qualification")==record.get("tool_host_qualification"),"producer/outer binding differs")
    validate_owned_tree(outer["process_tree"])
    return {key:record[key] for key in ("candidate_source","retained_baseline_source","source_inventory",
            "baseline_inventory","provision_receipt","tool_qualification","tool_host_qualification",
            "candidate_root_stat","baseline_root_stat","instance")}
