def compiler_payload(raw):
    require(type(raw) is bytes, "compiler evidence must retain original bytes")
    return {"bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()}

def compiler_stat(value, kind, size=None):
    require(type(value) is dict and set(value) == set(RECOVERY_STAT_KEYS)
            and all(type(value[k]) is int for k in RECOVERY_STAT_KEYS)
            and value["st_dev"] >= 0 and value["st_ino"] > 0
            and value["st_nlink"] > 0 and value["st_size"] >= 0
            and value["st_uid"] == value["st_gid"] == 0,
            "compiler evidence requires full current integer metadata")
    mode_ok = {"file": stat.S_ISREG, "directory": stat.S_ISDIR, "symlink": stat.S_ISLNK}
    require(kind in mode_ok and mode_ok[kind](value["st_mode"])
            and (size is None or value["st_size"] == size),
            "compiler evidence metadata type/size differs")
    return value

def compiler_read_row(row, path, wanted):
    require(type(row) is dict and row.get("path") == str(path)
            and payload_id(row) == wanted,
            "sampled compiler input path/byte identity differs")
    before = compiler_stat(row.get("stat_before"), "file", wanted["bytes"])
    after = compiler_stat(row.get("stat_after"), "file", wanted["bytes"])
    require(before == after, "sampled compiler input changed during read")
    return before

def compiler_utf8(row, path, wanted):
    require(type(row) is dict and row.get("path") == str(path)
            and payload_id(row) == wanted and type(row.get("raw_utf8")) is str,
            "complete original compiler text required")
    raw = row["raw_utf8"].encode("utf-8")
    require(compiler_payload(raw) == wanted, "compiler raw text/identity differs")
    return row["raw_utf8"]

def validate_compiler_probe(probe, inventory):
    require(type(probe) is dict
            and probe.get("schema") == "tb371fc-hwen-compiler-tools-resource-probe-v1"
            and probe.get("complete") is True and probe.get("passed") is True
            and probe.get("cancelled_signal") is None
            and probe.get("complete_sysroot_closure_claimed") is False
            and probe.get("cc_argument") == COMPILER_CC
            and probe.get("source_inventory_reference") == SOURCE_ID
            and probe.get("historical_binary_hashes_available") is False
            and probe.get("query_count") == 5 and probe.get("query_seconds") == 45
            and probe.get("worker_budget_seconds") == 600
            and type(probe.get("elapsed_seconds")) in (int, float)
            and math.isfinite(probe["elapsed_seconds"]) and 0 <= probe["elapsed_seconds"] < 600
            and probe.get("total_executable_content_bytes_read") ==
                2 * sum(row["bytes"] for row in COMPILER_TOOL_IDS.values()),
            "exact completed finite compiler probe required")
    for key in ("compile_or_make_executed", "full_source_inventory_performed",
                "include_file_contents_read", "missing_sysroot_recreated",
                "old_initramfs_read", "private_key_read", "automatic_retry_permitted"):
        require(probe.get(key) is False, "compiler probe scope differs: " + key)
    require(probe.get("historical_recorded_versions") == TOOLCHAIN
            and probe.get("current_version_first_lines") == TOOLCHAIN
            and probe.get("exact_env") == {"PATH": COMPILER_PATH, "LC_ALL": "C",
                "TZ": "UTC", "PYTHONDONTWRITEBYTECODE": "1"},
            "compiler version observations/environment differ")
    missing = probe.get("missing_sysroot_stat", {})
    require(missing.get("path") == str(COMPILER_MISSING_SYSROOT)
            and missing.get("observation") == "ENOENT" and type(missing.get("errno")) is int
            and missing["errno"] == 2, "actual missing sysroot observation required")
    tools = probe.get("resolved_tools_after")
    require(type(tools) is dict and set(tools) == set(COMPILER_TOOL_IDS)
            and tools == probe.get("resolved_tools_before")
            and probe.get("tool_identities_before_after_equal") is True,
            "current tool before/after identities differ")
    for name, wanted in COMPILER_TOOL_IDS.items():
        tool = tools[name]
        selected = "/usr/lib/llvm-19/bin/ld.lld" if name == "ld.lld" else wanted["path"]
        require(tool.get("name") == name and tool.get("PATH") == COMPILER_PATH
                and tool.get("selected_path") == selected
                and tool.get("requested_path") == selected
                and tool.get("canonical_path") == wanted["path"]
                and payload_id(tool) == payload_id(wanted),
                "probe's actual executable identity differs: " + name)
        mode = compiler_stat(tool.get("stat"), "file", wanted["bytes"])
        require(mode["st_mode"] & 0o111, "compiler executable is not executable")
        links = tool.get("symlink_chain")
        require(type(links) is list and len(links) == (1 if name == "ld.lld" else 0),
                "compiler symlink chain differs")
        for link in links:
            require(set(link) == {"path", "target", "stat"}
                    and link["path"] == selected and link["target"] == "lld",
                    "ld.lld symlink target differs")
            compiler_stat(link["stat"], "symlink", 3)
    sources = probe.get("source_inputs_after")
    expected_sources = {
        str(CONTROL_ROOT / "hwen-compiler-tools-closure-read01-preparation/probe.py"):
            {"bytes": 18964, "sha256": "e2bc63242728df5a693dfd077c8153fad9aff03092ce96333fab49116c8e5984"},
        str(CONTROL_ROOT / "hwen-owned-tree-fd-preparation01/owned_tree.py"):
            {"bytes": 13904, "sha256": "5769e81824199956c3cda9d1f6be15a47e97191fabe124dbc648b5e1b378edd6"},
        str(CACHE / ".config"): {"bytes": 223595, "sha256": CONFIG_SHA},
    }
    for rel in ("arch/arm64/Makefile", "arch/arm64/kernel/vdso32/Makefile"):
        require(rel in inventory, "compiler lookup source absent from inventory")
        expected_sources[str(SOURCE / rel)] = payload_id(inventory[rel])
    require(type(sources) is dict and set(sources) == set(expected_sources)
            and sources == probe.get("source_inputs_before")
            and probe.get("source_identities_before_after_equal") is True,
            "compiler probe public source before/after differs")
    for path, wanted in expected_sources.items():
        validate_descriptor(sources[path], path, wanted)
    require(probe.get("cc_compat_definition") == {
        "CLANG_FLAGS_added_to_lookup": False, "added_argv": ["--target=arm-linux-gnueabi"],
        "inherits_main_CC": True,
        "source_path": str(SOURCE / "arch/arm64/kernel/vdso32/Makefile"),
        "source_sha256": "04e158ea1d56c6c4269a3a0d0afa1cb93222d447d4f0669f8c53e4503a7acd92"},
        "CC_COMPAT must retain the exact inherited sysroot lookup")
    rows = probe.get("commands")
    require(type(rows) is list and [r.get("name") for r in rows] == COMPILER_QUERY_NAMES
            and [r.get("argv") for r in rows] == COMPILER_QUERY_ARGV,
            "both exact CC resource queries and three actual version queries required")
    for index, row in enumerate(rows):
        require(row.get("child_started") is True and row.get("child_reaped") is True
                and row.get("already_reaped_ECHILD") is True
                and type(row.get("exit_code")) is int and row["exit_code"] == 0
                and row.get("forced_cleanup") is False and not row.get("error")
                and row.get("timeout_seconds") == 45
                and type(row.get("pid")) is int and row["pid"] > 0,
                "compiler query did not complete with actual wait/reap")
        executable = COMPILER_TOOL_IDS[COMPILER_QUERY_ARGV[index][0]]["path"]
        require(row.get("resolved_executable") == executable,
                "query used a different resolved executable")
        tree = row.get("process_tree", {})
        validate_pidfd_lifecycle(tree)
        require(tree.get("backend") == "Linux-subreaper-and-pidfd"
                and tree.get("root_pid") == row["pid"]
                and tree.get("root_actually_reaped") is True
                and tree.get("remaining_owned") == [] and tree.get("signals") == []
                and tree.get("adopted_actual_reaps") == []
                and tree.get("root_waits") == [
                    {"called": "Popen.wait", "exit_code": 0, "timeout_seconds": 1}]
                and tree.get("historical_node_count") == 1,
                "compiler query ownership/wait proof differs")
        for stream in ("stdout", "stderr"):
            item = row.get(stream, {})
            require(item.get("path") == str(COMPILER_PROBE.parent / (row["name"] + "." + stream))
                    and type(item.get("text")) is str,
                    "query output path/original text missing")
            require(compiler_payload(item["text"].encode()) == payload_id(item),
                    "query output text/identity differs")
        require(row["stderr"]["text"] == "", "unexpected compiler query diagnostics")
        if index < 3:
            require(row["stdout"]["text"].splitlines()[0] == TOOLCHAIN[COMPILER_QUERY_ARGV[index][0]],
                    "query version text differs")
        else:
            require(row["stdout"]["text"] == COMPILER_INCLUDE + "\n",
                    "resource query did not return the reviewed canonical directory")
    directories, after = probe.get("include_directories"), probe.get("include_directories_after")
    require(type(directories) is dict and type(after) is dict
            and set(directories) == set(after) == set(COMPILER_QUERY_NAMES[3:])
            and probe.get("include_directory_metadata_stable") is True,
            "both independently observed include directories required")
    common = ("requested_path", "canonical_path", "stat", "symlink_chain")
    for index, name in enumerate(COMPILER_QUERY_NAMES[3:], 3):
        row = directories[name]
        require(all(row.get(key) == after[name].get(key) for key in common)
                and row.get("requested_path") == row.get("canonical_path") == COMPILER_INCLUDE
                and row.get("stdout_path") == COMPILER_INCLUDE
                and row.get("lookup_argv") == COMPILER_QUERY_ARGV[index]
                and row.get("include_file_contents_read") is False
                and row.get("symlink_chain") == [],
                "CC include lookup and its before/after directory metadata differ")
        compiler_stat(row.get("stat"), "directory")
    return {"tools": tools, "include_directories": after}

def validate_compiler_coverage(partial, events, terminal, inventory):
    require(type(inventory) is dict and len(inventory) == 92484,
            "exact full preserved source inventory required")
    selected = {path: row for path, row in inventory.items()
                if type(row) is dict and row.get("type") == "file"
                and Path(path).name in ("Makefile", "Kbuild")}
    links = [path for path, row in inventory.items()
             if type(row) is dict and row.get("type") == "symlink"
             and Path(path).name in ("Makefile", "Kbuild")]
    require(len(selected) == 3165 and links == [], "construction source closure differs")
    require(type(partial) is dict
            and partial.get("schema") == "tb371fc-kernel-userprogs-public-closure-read-v1"
            and partial.get("complete") is False and partial.get("passed") is False
            and partial.get("source_root") == str(SOURCE)
            and "read-only scan working deadline reached" in str(partial.get("error"))
            and partial.get("construction_files_read") == 1702
            and partial.get("matched_files") == []
            and partial.get("matching_construction_file_count") == 0,
            "partial first scan must remain its actual failed observation")
    rows = partial.get("construction_inputs")
    require(type(rows) is list and len(rows) == 1703, "partial read rows differ")
    prior = {}
    config_rows = []
    for row in rows:
        rel = row.get("relative_path")
        if rel is None:
            config_rows.append(row)
            compiler_read_row(row, CACHE / ".config", {"bytes": 223595, "sha256": CONFIG_SHA})
        else:
            require(type(rel) is str and rel in inventory and rel not in prior,
                    "unknown/duplicate partial source path")
            before = compiler_read_row(row, SOURCE / rel, payload_id(inventory[rel]))
            require(bool(before["st_mode"] & 0o111) == inventory[rel]["executable"],
                    "partial executable metadata differs")
            prior[rel] = row
        require(row.get("matched_userprogs") is False and row.get("stat_final") is None,
                "partial scan cannot acquire later final-stat or hit claims")
    require(len(config_rows) == 1 and set(prior) - set(selected) == {"scripts/Makefile.clang"},
            "only the explicit non-basename Makefile.clang observation is outside the queue")
    prior_selected = set(prior) & set(selected)
    remaining = sorted(set(selected) - prior_selected)
    require(len(prior_selected) == 1701 and len(remaining) == 1464,
            "prior and remaining source-set sizes differ")
    require(type(events) is list and len(events) == len(remaining) + 2
            and all(type(row) is dict and row.get("schema") == "tb371fc-userprogs-difference-stream-v1"
                    and type(row.get("event")) is int and row["event"] == i
                    for i, row in enumerate(events)),
            "complete contiguous difference stream required")
    queue, last = events[0], events[-1]
    expected_selected = [{"relative_path": rel, "inventory_row": selected[rel]} for rel in sorted(selected)]
    expected_remaining = [{"relative_path": rel, "inventory_row": selected[rel]} for rel in remaining]
    require(queue.get("kind") == "queue" and queue.get("source_root") == str(SOURCE)
            and queue.get("inventory_entries") == len(inventory)
            and queue.get("selected_regular") == expected_selected
            and queue.get("remaining_regular") == expected_remaining
            and queue.get("same_basename_symlinks") == []
            and queue.get("prior_regular_selected_count") == len(prior_selected)
            and queue.get("prior_construction_file_count") == len(prior)
            and queue.get("remaining_count") == len(remaining)
            and queue.get("remaining_expected_bytes") == sum(selected[r]["bytes"] for r in remaining)
            and queue.get("prior_partial_capture") == {
                "bytes": 2822526, "sha256": COMPILER_EVIDENCE_SPECS["partial_scan"][2]},
            "difference queue is not the exact inventory minus observed prior set")
    compiler_read_row(queue.get("inventory"), PARENT / "source-inventory.json", SOURCE_ID)
    matches = {}
    for index, (row, rel) in enumerate(zip(events[1:-1], remaining)):
        require(row.get("kind") == "item" and type(row.get("index")) is int
                and row["index"] == index and row.get("relative_path") == rel,
                "difference item ordering/path differs")
        before = compiler_read_row(row.get("identity"), SOURCE / rel, payload_id(selected[rel]))
        require(bool(before["st_mode"] & 0o111) == selected[rel]["executable"]
                and type(row.get("matched_userprogs")) is bool,
                "difference executable/hit metadata differs")
        if row["matched_userprogs"]:
            require(row.get("encoding") == "utf-8-original-bytes"
                    and type(row.get("raw_utf8")) is str,
                    "matched construction file needs complete original text")
            text = row["raw_utf8"]
            require(compiler_payload(text.encode()) == payload_id(selected[rel]),
                    "matched construction raw bytes differ from inventory")
            found = [{"line": n, "text": line} for n, line in enumerate(text.splitlines(), 1)
                     if re.search(r"\buserprogs", line)]
            require(found and found == row.get("matched_lines"),
                    "userprogs matches must be independently derived from raw text")
            matches[rel] = found
        else:
            require("raw_utf8" not in row and "matched_lines" not in row,
                    "non-hit item carries contradictory hit data")
    require(set(matches) == set(COMPILER_SAMPLES), "userprogs hits outside disabled samples or missing hits")
    require(last == terminal and last.get("kind") == "terminal"
            and last.get("complete") is True and last.get("passed") is True
            and last.get("error") is None and last.get("current_attempted_path") is None
            and last.get("completed_paths") == remaining
            and last.get("remaining_unread_paths") == []
            and last.get("selected_regular_count") == 3165
            and last.get("prior_file_count") == 1702
            and last.get("new_completed_count") == 1464
            and last.get("same_basename_symlink_count") == 0
            and last.get("inventory") == queue["inventory"]
            and last.get("inventory_stat_final") == queue["inventory"]["stat_before"],
            "difference scan final completeness/identity proof differs")
    for flag in ("walk_performed", "prior_files_reopened", "config_reopened",
                 "project_code_or_subprocess_executed", "c_h_private_key_or_archive_payload_read",
                 "prior_attempt_relabelled_success", "prior_global_final_stat_claimed"):
        require(last.get(flag) is False, "difference scan scope differs: " + flag)
    require(type(last.get("read_bytes")) is int
            and last["read_bytes"] == SOURCE_ID["bytes"] + sum(selected[r]["bytes"] for r in remaining)
            and type(last.get("elapsed_seconds")) in (int, float)
            and math.isfinite(last["elapsed_seconds"]) and 0 <= last["elapsed_seconds"] < 1790,
            "difference scan finite byte/time evidence differs")
    return {"inventory_entries": len(inventory), "regular_construction_files": 3165,
            "prior_regular": 1701, "new_regular": 1464, "remaining_unread_paths": [],
            "same_basename_symlinks": [], "matched_files": sorted(matches),
            "partial01_remains_failed": True, "global_final_source_stat_claimed": False}

def validate_compiler_source_texts(public, partial, inventory, configuration,
                                   root_kbuild, bpf_makefile):
    require(compiler_payload(configuration) == {"bytes": 223595, "sha256": CONFIG_SHA},
            "actual db7 configuration bytes required")
    config = configuration.decode("utf-8")
    lines = config.splitlines()
    for setting in ("# CONFIG_SAMPLES is not set", "# CONFIG_BPF_PRELOAD is not set",
                    "CONFIG_COMPAT_VDSO=y", "CONFIG_CC_IS_CLANG=y"):
        require(lines.count(setting) == 1, "exact configuration reachability setting missing")
    require(re.search(r"^obj-\$\(CONFIG_SAMPLES\)\s*\+=\s*samples/$",
                      root_kbuild.decode(), re.M)
            and re.search(r"^obj-\$\(CONFIG_BPF_PRELOAD\)\s*\+=\s*preload/$",
                          bpf_makefile.decode(), re.M),
            "exact root samples/BPF branch gates are absent")
    require(compiler_payload(root_kbuild) == payload_id(inventory["Kbuild"])
            and compiler_payload(bpf_makefile) == payload_id(inventory["kernel/bpf/Makefile"]),
            "reviewed primary Kbuild text does not match actual source inventory")
    captures = partial.get("captured_files")
    require(type(captures) is list and len(captures) == 7, "config and six explicit source texts required")
    captured = {}
    for row in captures:
        rel = row.get("relative_path")
        require(rel not in captured and row.get("encoding") == "utf-8-original-bytes",
                "duplicate/misencoded explicit compiler source")
        path, wanted = (CACHE / ".config", {"bytes": 223595, "sha256": CONFIG_SHA}) if rel is None else (
            SOURCE / rel, payload_id(inventory[rel]))
        text = compiler_utf8(row, path, wanted)
        captured[rel] = text
    require(set(captured) == set(COMPILER_EXPLICIT_ENTRIES) | {None}
            and captured[None].encode() == configuration,
            "captured configuration or explicit source set differs")
    require(type(public) is dict and public.get("schema") == "tb371fc-compiler-closure-public-read-v1"
            and public.get("complete") is True and public.get("passed") is True
            and public.get("read_only") is True
            and public.get("compiler_or_build_executed") is False
            and public.get("private_key_or_old_initrd_read") is False
            and public.get("unconfirmed_driver_sources_read") is False
            and set(public.get("source_files", {})) == set(COMPILER_SOURCE_NAMES),
            "finite actual Kbuild source capture differs")
    source_ids = {}
    for rel, row in public["source_files"].items():
        wanted = payload_id(inventory[rel])
        compiler_read_row(row, SOURCE / rel, wanted)
        compiler_utf8(row, SOURCE / rel, wanted)
        require(row.get("exists") is True and row.get("contents_opened") is True
                and row.get("stat_stable") is True, "compiler source capture incomplete")
        source_ids[rel] = wanted
    commands = public.get("cache_command_files", {})
    require(set(commands) == set(COMPILER_COMMAND_IDS) | {".vmlinux.cmd"},
            "only the two actual existing command files are source evidence")
    for rel, wanted in COMPILER_COMMAND_IDS.items():
        row = commands[rel]
        compiler_read_row(row, CACHE / rel, wanted)
        text = compiler_utf8(row, CACHE / rel, wanted)
        first = text.splitlines()[0]
        require(":= clang --sysroot=/work/research5-services/target-sysroot " in first
                and " -nostdinc " in first,
                "actual preserved C command does not retain reviewed CC/nostdinc")
    require(commands[".vmlinux.cmd"].get("exists") is False
            and commands[".vmlinux.cmd"].get("contents_opened") is False,
            "missing vmlinux command may not become invented evidence")
    return {"configuration": {"bytes": 223595, "sha256": CONFIG_SHA},
            "samples": "disabled-by-CONFIG_SAMPLES",
            "bpf_preload": "disabled-by-CONFIG_BPF_PRELOAD",
            "compat_vdso": "enabled-and-separately-resource-probed",
            "fixed_kbuild_source_identities": source_ids,
            "historical_command_files": COMPILER_COMMAND_IDS,
            "actual_translation_unit_execution_count_claimed": False}

def validate_sysroot_closure(record, evidence):
    require(type(record) is dict
            and record.get("schema") == "tb371fc-hwen-compiler-sysroot-closure-v2"
            and record.get("complete") is True and record.get("passed") is True
            and record.get("decision") == "retain-exact-original-cc-argument"
            and record.get("cc_argument") == COMPILER_CC
            and record.get("source_path") == str(SOURCE)
            and record.get("source_inventory") == SOURCE_ID
            and record.get("config") == {"bytes": 223595, "sha256": CONFIG_SHA}
            and record.get("toolchain") == TOOLCHAIN
            and record.get("kernel_targets") == ["Image", "modules", DTB_TARGET, "modules_install"]
            and record.get("missing_sysroot_path") == str(COMPILER_MISSING_SYSROOT)
            and record.get("missing_sysroot_recreated") is False
            and record.get("target_userprogs_reachable") is False
            and record.get("target_headers_from_missing_sysroot") is False
            and record.get("target_libraries_from_missing_sysroot") is False
            and record.get("private_key_read") is False,
            "completed configuration-specific compiler closure required")
    require(type(evidence) is dict and type(record.get("evidence")) is dict
            and set(evidence) == set(record["evidence"]) == set(COMPILER_EVIDENCE_SPECS),
            "exact compiler evidence roles required; arbitrary evidence list is not closure")
    for role, (path, size, sha) in COMPILER_EVIDENCE_SPECS.items():
        wanted = {"bytes": size, "sha256": sha}
        validate_descriptor(record["evidence"][role], path, wanted)
        require(compiler_payload(evidence[role]) == wanted,
                "compiler evidence original bytes differ: " + role)
    inventory = json.loads(evidence["source_inventory"])
    partial = json.loads(evidence["partial_scan"])
    events = [json.loads(line) for line in evidence["difference_stream"].decode().splitlines()]
    terminal = json.loads(evidence["difference_terminal"])
    host = json.loads(evidence["difference_host"])
    require(host.get("schema") == "tb371fc-kernel-userprogs-difference-host-v1"
            and host.get("complete") is True and host.get("passed") is True
            and host.get("commands_retried") is False
            and host.get("source_or_out_writes") is False
            and host.get("guest_build_make_clang_or_media_started") is False
            and host.get("instance_before") == host.get("instance_after")
            and type(host.get("elapsed_seconds")) in (int, float)
            and math.isfinite(host["elapsed_seconds"])
            and 0 <= host["elapsed_seconds"] < host.get("host_budget_seconds", 0) == 2100,
            "actual completed bounded difference-scan host evidence required")
    clients = host.get("commands")
    require(type(clients) is list and [r.get("name") for r in clients] == [
        "c1-inspect-before", "construction-difference-read", "c1-inspect-after"]
        and all(r.get("child_started") is True and r.get("child_reaped") is True
                and type(r.get("exit_code")) is int and r["exit_code"] == 0
                and r.get("wait_calls") == [
                    {"called": "Popen.wait", "timeout_seconds": 1, "returned_exit_code": 0}]
                and not r.get("signal_events") and not r.get("cleanup_error")
                and not r.get("error") and not r.get("remote_state_requires_inspection")
                for r in clients), "difference host client wait/reap evidence differs")
    coverage = validate_compiler_coverage(partial, events, terminal, inventory)
    source_scope = validate_compiler_source_texts(
        json.loads(evidence["compiler_sources"]), partial, inventory,
        evidence["configuration"], evidence["root_kbuild"], evidence["bpf_makefile"])
    probe = json.loads(evidence["tools_probe"])
    live = validate_compiler_probe(probe, inventory)
    require(record.get("coverage") == coverage and record.get("source_scope") == source_scope,
            "compiler closure projection must be derived from actual evidence")
    return {"schema": "tb371fc-hwen-compiler-admission-v2",
            "evidence": record["evidence"], "coverage": coverage,
            "source_scope": source_scope, "current_tools": live["tools"],
            "include_directories": live["include_directories"],
            "tool_byte_hashes_actually_computed_by_probe": True,
            "tool_binary_bytes_rehashed_at_live_admission": False,
            "live_admission_scope": "full-nine-integer-stat-and-link-targets-only",
            "version_checks_remain_required_construction_phases": EXPECTED_PHASES[:3],
            "include_file_contents_read": False,
            "historical_tool_binary_hashes_claimed": False,
            "full_recompilation_claimed": False}

def verify_live_compiler_metadata(admission):
    # No binary/header content read and no subprocess. Query results remain
    # actual probe evidence; the 13 construction phases still run versions.
    require(admission.get("schema") == "tb371fc-hwen-compiler-admission-v2",
            "validated compiler admission required before live metadata")
    observed = {}
    for name, row in admission["current_tools"].items():
        selected, target = Path(row["selected_path"]), Path(row["canonical_path"])
        require(str(selected) == row["requested_path"]
                and selected.resolve(strict=True) == target
                and target.resolve(strict=True) == target,
                "current executable resolution differs from probe")
        require(stamp(target) == row["stat"], "current executable metadata differs: " + name)
        for link in row["symlink_chain"]:
            path = Path(link["path"])
            require(stamp(path) == link["stat"] and path.is_symlink()
                    and os.readlink(path) == link["target"],
                    "current compiler link differs from probe")
        observed[name] = row
    directories = {}
    for name, row in admission["include_directories"].items():
        path = Path(row["requested_path"])
        require(path.resolve(strict=True) == Path(row["canonical_path"])
                and not path.is_symlink() and stamp(path) == row["stat"]
                and row["symlink_chain"] == [],
                "current include directory metadata differs from probe")
        directories[name] = row
    try:
        COMPILER_MISSING_SYSROOT.lstat()
    except FileNotFoundError as error:
        require(error.errno == 2, "missing sysroot observation changed")
    else:
        raise ValueError("historical sysroot path reappeared; reviewed absent+unused contract differs")
    return {"tools": observed, "include_directories": directories,
            "missing_sysroot": "ENOENT", "tool_binary_bytes_read": False,
            "include_file_contents_read": False, "compiler_queries_executed": False}

class RecoveryResolver:
    """Closed public-copy resolver with an explicit non-readable loss variant."""

    def __init__(self, read=None):
        require_recovery_gates()
        self.reader = read_current if read is None else read
        self.actual_reads = {}
        self.origins_read = set()
        raw, self.manifest_id = self._read(RECOVERY_INPUTS, REVIEWED_RECOVERY_SHA)
        self.manifest = validate_recovery_manifest(json.loads(raw))
        raw, self.closure_id = self._read(SYSROOT_CLOSURE, REVIEWED_SYSROOT_CLOSURE_SHA)
        self.closure = json.loads(raw)
        require(type(self.closure) is dict and type(self.closure.get("evidence")) is dict
                and set(self.closure["evidence"]) == set(COMPILER_EVIDENCE_SPECS),
                "fixed compiler evidence role map required before any evidence read")
        evidence = {}
        for role, (path, size, sha) in COMPILER_EVIDENCE_SPECS.items():
            wanted = {"bytes": size, "sha256": sha}
            validate_descriptor(self.closure["evidence"][role], path, wanted)
            evidence[role], actual = self._read(path, wanted)
            require(actual == self.closure["evidence"][role],
                    "actual compiler evidence copy/full stat differs: " + role)
        self.compiler_admission = validate_sysroot_closure(self.closure, evidence)
        # Discard the decoded full inventory/raw evidence after pure validation.
        # Metadata and pinned evidence descriptors suffice for later live checks.
        del evidence
        self.compiler_live = verify_live_compiler_metadata(self.compiler_admission)
        baseline = self.manifest["baseline_source_recovery"]
        for name, path in (("qualifier", BASELINE_QUALIFIER),
                           ("producer_receipt", BASELINE_RESULT),
                           ("outer_receipt", BASELINE_OUTER_RESULT),
                           ("inventory", BASELINE_INVENTORY)):
            raw, actual = self._read(path, payload_id(baseline[name]))
            require(actual == baseline[name], "recovered baseline public input changed: " + name)
            if name == "producer_receipt":
                producer = json.loads(raw)
            elif name == "outer_receipt":
                outer = json.loads(raw)
        # Only the fixed reviewed public qualifier can be imported.
        module_name = "hwen_recovered_baseline_metadata_qualifier"
        require(module_name not in sys.modules, "baseline qualifier already loaded")
        spec = importlib.util.spec_from_file_location(module_name, BASELINE_QUALIFIER)
        module = importlib.util.module_from_spec(spec)
        sys.modules[module_name] = module
        try:
            spec.loader.exec_module(module)
            module.validate_recovery(producer, outer,
                                     {"path": str(BASELINE_RESULT), **payload_id(baseline["producer_receipt"])})
        finally:
            del sys.modules[module_name]
        unused, after = self._read(BASELINE_QUALIFIER, payload_id(baseline["qualifier"]))
        require(after == baseline["qualifier"], "public baseline qualifier changed during import")
        self.baseline_jointly_qualified = True

    def _read(self, path, wanted):
        raw, row = self.reader(Path(path), wanted)
        validate_descriptor(row, path, wanted)
        old = self.actual_reads.get(str(path))
        require(old is None or old == row, "actual public input changed between reads")
        self.actual_reads[str(path)] = row
        return raw, row

    def read_origin(self, origin, wanted):
        origin = str(origin)
        require(origin in ORIGIN_BINDINGS and str(Path(origin)) == origin,
                "unknown or aliased historical origin")
        spec = ORIGIN_BINDINGS[origin]
        require(spec["identity"] == wanted if type(wanted) is dict
                else spec["identity"]["sha256"] == wanted, "historical input pin differs")
        declared = self.manifest["origin_bindings"][origin]
        if spec["actual_path"] is None:
            self.origins_read.add(origin)
            return None, historical_certificate_loss()
        raw, actual = self._read(spec["actual_path"], spec["identity"])
        require(actual == declared["actual_file"], "recovered public copy/full stat changed")
        self.origins_read.add(origin)
        return raw, declared

    def json_origin(self, origin, wanted):
        raw, unused = self.read_origin(origin, wanted)
        require(raw is not None, "historically unavailable payload is not readable")
        return json.loads(raw)

    def read_all(self):
        for origin, spec in ORIGIN_BINDINGS.items():
            self.read_origin(origin, spec["identity"])

    def projection(self):
        require(self.origins_read == set(ORIGIN_BINDINGS), "all actual historical inputs must be read before projection")
        self.compiler_live = verify_live_compiler_metadata(self.compiler_admission)
        return {
            "schema": "tb371fc-hwen-recovery-admission-v3",
            "recovery_manifest": self.manifest_id,
            "compiler_closure": self.closure_id,
            "compiler_admission": self.compiler_admission,
            "compiler_live_metadata": self.compiler_live,
            "origin_bindings": self.manifest["origin_bindings"],
            "unavailable_inputs": self.manifest["unavailable_inputs"],
            "baseline_source_recovery": self.manifest["baseline_source_recovery"],
            "baseline_joint_producer_outer_qualified": self.baseline_jointly_qualified,
            "historical_paths_are_origins_not_current_namespace_claims": True,
            "original_namespace_continuity_claimed": False,
            "old_certificate_payload_reverified": False,
            "baseline_receipt_bytes_reverified": True,
            "old_baseline_module_payloads_reverified": False,
            "current_signature_certificate": ATTEMPT_CERT_ID,
            "incremental_unqualified_cache_reused": True,
            "full_recompilation_claimed": False,
        }

def validate_recovery_projection(record, recovery):
    require_recovery_gates()
    require(type(recovery) is dict and record.get("recovery") == recovery
            and recovery.get("schema") == "tb371fc-hwen-recovery-admission-v3"
            and recovery.get("baseline_joint_producer_outer_qualified") is True
            and recovery.get("unavailable_inputs") == [historical_certificate_loss()]
            and recovery.get("original_namespace_continuity_claimed") is False
            and recovery.get("old_certificate_payload_reverified") is False
            and recovery.get("baseline_receipt_bytes_reverified") is True
            and recovery.get("old_baseline_module_payloads_reverified") is False
            and recovery.get("current_signature_certificate") == ATTEMPT_CERT_ID
            and recovery.get("incremental_unqualified_cache_reused") is True
            and recovery.get("full_recompilation_claimed") is False,
            "recovered input, historical loss, or current cryptographic scope differs")
    validate_descriptor(recovery["recovery_manifest"], RECOVERY_INPUTS, REVIEWED_RECOVERY_SHA)
    validate_descriptor(recovery["compiler_closure"], SYSROOT_CLOSURE, REVIEWED_SYSROOT_CLOSURE_SHA)
    admission = recovery.get("compiler_admission", {})
    require(admission.get("schema") == "tb371fc-hwen-compiler-admission-v2"
            and admission.get("tool_byte_hashes_actually_computed_by_probe") is True
            and admission.get("tool_binary_bytes_rehashed_at_live_admission") is False
            and admission.get("version_checks_remain_required_construction_phases") == EXPECTED_PHASES[:3]
            and admission.get("full_recompilation_claimed") is False
            and recovery.get("compiler_live_metadata") == verify_live_compiler_metadata(admission),
            "compiler probe/source evidence and actual live metadata scope differ")
    require(set(recovery.get("origin_bindings", {})) == set(ORIGIN_BINDINGS),
            "recovery projection omits or adds a historical origin")
    for origin, spec in ORIGIN_BINDINGS.items():
        row = recovery["origin_bindings"][origin]
        require(row["origin_path"] == origin and row["historical_identity"] == spec["identity"]
                and row["resolution"] == spec["resolution"], "origin projection differs")
        if spec["actual_path"] is None:
            require(row["actual_file"] is None, "lost payload cannot be reported as read")
        else:
            validate_descriptor(row["actual_file"], spec["actual_path"], spec["identity"])
