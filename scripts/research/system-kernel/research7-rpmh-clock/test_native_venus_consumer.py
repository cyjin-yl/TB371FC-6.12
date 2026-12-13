#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Owned native Venus observation fixtures; no guest or real module insertion.

The bundle uses the existing authored signature-shaped fixture, not CMS.
Real admission/plan/header/parser/retention run. The host C observer runs with
authored syscall/sysfs boundary stubs; no probe, firmware or hardware is tested.
"""
import copy
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

import mm8013_ktz_consumer as consumer

HERE = Path(__file__).resolve().parent
C_SOURCE = HERE / "mm8013_ktz_consumer_init.c"
BASE_C = (155703, "a63732ac2caee0b8bbbebc6d8022cc08bb199246badc6d442eb32ceda900361d")
NEW_C = (170003, "35e8cecb2fe88e12d5fc0e3b258ea2366fa96e7c4648008ff47b1c17f4d713c3")
# Exact b102 inputs to the pre-existing OPEN-retry inverse: full b102 C,
# and b102 after the original census slice/call have already been removed.
RETRY_HISTORY = (BASE_C, (136084, "967d8bbb87df5e8887e17ecf485e07505b888a66168977d727e46f9f51a09294"))
NATIVE_C_REPLACEMENTS = (
    ("macro", "#ifndef CONSUMER_NATIVE_VENUS\n#define CONSUMER_NATIVE_VENUS 0\n#endif\n#if CONSUMER_NATIVE_VENUS != 0 && CONSUMER_NATIVE_VENUS != 1\n#error \"Native Venus observation selection must be zero or one\"\n#endif\n#if CONSUMER_NATIVE_VENUS && (!CONSUMER_CPUFREQ_REFERENCE || !CONSUMER_NATIVE_MDSS || !CONSUMER_L3_ICC_MEMORY_EXTRACT)\n#error \"Native Venus observations require CPUFreq, MDSS and the existing read-only primitives\"\n#endif\n", ""),
    ("shared", "\n#if CONSUMER_NATIVE_VENUS\n/* Same syscalls as the old MDSS loop; only the new opt-in shares this helper. */\nstatic void native_attempt_module(const struct native_module_definition *module,\n                                  unsigned long ready, long result[3])\n{\n    result[0] = result[1] = result[2] = -125;\n    if ((ready & module->dependencies) == module->dependencies) {\n        char path[ADC5_PATH_CAP];\n        if (!adc5_path(path, \"/lib/modules\", module->filename)) result[0] = -7;\n        else {\n            long fd = open_path(path, O_RDONLY | ADC5_ARM64_O_CLOEXEC);\n            result[0] = fd < 0 ? fd : 0;\n            if (fd >= 0) {\n                result[1] = S3(273, fd, \"\", 0);\n                result[2] = S1(57, fd);\n            }\n        }\n    }\n}\n#endif\n", ""),
    ("mdss", "#if CONSUMER_NATIVE_VENUS\n        native_attempt_module(module, ready, result);\n#else\n        result[0] = result[1] = result[2] = -125;\n        if ((ready & module->dependencies) == module->dependencies) {\n            char path[ADC5_PATH_CAP];\n            if (!adc5_path(path, \"/lib/modules\", module->filename)) result[0] = -7;\n            else {\n                long fd = open_path(path, O_RDONLY | ADC5_ARM64_O_CLOEXEC);\n                result[0] = fd < 0 ? fd : 0;\n                if (fd >= 0) {\n                    result[1] = S3(273, fd, \"\", 0);\n                    result[2] = S1(57, fd);\n                }\n            }\n        }\n#endif\n", "        result[0] = result[1] = result[2] = -125;\n        if ((ready & module->dependencies) == module->dependencies) {\n            char path[ADC5_PATH_CAP];\n            if (!adc5_path(path, \"/lib/modules\", module->filename)) result[0] = -7;\n            else {\n                long fd = open_path(path, O_RDONLY | ADC5_ARM64_O_CLOEXEC);\n                result[0] = fd < 0 ? fd : 0;\n                if (fd >= 0) {\n                    result[1] = S3(273, fd, \"\", 0);\n                    result[2] = S1(57, fd);\n                }\n            }\n        }\n"),
    ("block", "\n/*\n * Unwired native Venus observation slice. Build/run still reject the\n * input-only Venus profile. No bind/unbind, firmware, PM or state_synced writes.\n * sysfs identity is not probe entry/return; the existing outer deadline applies.\n */\n#if CONSUMER_NATIVE_VENUS\n#ifndef CONSUMER_VENUS_ROOT_ROWS\n#error \"Native Venus requires the verified root and predecessor header\"\n#endif\n_Static_assert(CONSUMER_VENUS_PREVIOUS_COUNT ==\n               CONSUMER_USB_MODULE_COUNT + CONSUMER_NATIVE_MODULE_COUNT + CONSUMER_MDSS_MODULE_COUNT &&\n               CONSUMER_VENUS_PREVIOUS_COUNT <= 28 &&\n               CONSUMER_VENUS_USB_COUNT == CONSUMER_USB_MODULE_COUNT &&\n               CONSUMER_VENUS_QBW_COUNT == CONSUMER_NATIVE_MODULE_COUNT &&\n               CONSUMER_VENUS_MDSS_COUNT == CONSUMER_MDSS_MODULE_COUNT,\n               \"Venus predecessor segments must match the same compiled cohort\");\n_Static_assert(CONSUMER_VENUS_ROOT_COUNT >= 1 && CONSUMER_VENUS_ROOT_COUNT <= 64,\n               \"bounded Venus root closure\");\nstruct venus_root_definition {\n    struct native_module_definition module;\n    unsigned slot;\n    long previous_index;\n};\nstatic const struct native_module_definition venus_previous[] = {CONSUMER_VENUS_PREVIOUS_ROWS};\nstatic const struct venus_root_definition venus_roots[] = {CONSUMER_VENUS_ROOT_ROWS};\n_Static_assert(sizeof(venus_previous) / sizeof(venus_previous[0]) == CONSUMER_VENUS_PREVIOUS_COUNT &&\n               sizeof(venus_roots) / sizeof(venus_roots[0]) == CONSUMER_VENUS_ROOT_COUNT,\n               \"Venus header counts\");\nstatic unsigned venus_records, venus_bytes;\nstatic const char venus_of[] = \"/sys/firmware/devicetree/base/soc@0/video-codec@aa00000\";\nstatic const char venus_driver[] = \"/sys/bus/platform/drivers/qcom-venus\";\nstatic const char venus_module[] = \"/sys/module/venus_core\";\nstatic const char *venus_init_values[] = {\"live\\n\", \"coming\\n\", \"going\\n\"};\n\nstatic void venus_begin(const char *kind)\n{\n    adc5_line_used = 0;\n    adc5_append(\"TB371FC_NATIVE_VENUS_V1 record=\"); adc5_append(kind);\n}\n\nstatic int venus_emit(void)\n{\n    adc5_append(\"\\n\");\n    if (venus_records >= 192U || adc5_line_used > 960U ||\n        adc5_line_used > 128U * 1024U - venus_bytes) return 0;\n    if (!protocol_record_write(adc5_line, adc5_line_used)) return 0;\n    venus_records++;\n    venus_bytes += adc5_line_used;\n    return 1;\n}\n\n/* Read the original result arrays; never manufacture success from EEXIST. */\nstatic int venus_previous_receipt(unsigned index, long result[3])\n{\n    const struct native_module_definition *expected = &venus_previous[index];\n    const char *name, *filename, *digest;\n    const long *actual;\n    unsigned long dependencies = expected->dependencies;\n    if (index < CONSUMER_USB_MODULE_COUNT) {\n        const struct usb_module_definition *module = &usb_modules[index];\n        name = module->name; filename = module->filename; digest = module->sha256;\n        actual = usb_module_results[index];\n    } else if (index < CONSUMER_USB_MODULE_COUNT + CONSUMER_NATIVE_MODULE_COUNT) {\n        unsigned local = index - CONSUMER_USB_MODULE_COUNT;\n        const struct native_module_definition *module = &native_modules[local];\n        name = module->name; filename = module->filename; digest = module->sha256;\n        dependencies = module->dependencies; actual = native_module_results[local];\n    } else {\n        unsigned local = index - CONSUMER_USB_MODULE_COUNT - CONSUMER_NATIVE_MODULE_COUNT;\n        const struct native_module_definition *module = &mdss_modules[local];\n        name = module->name; filename = module->filename; digest = module->sha256;\n        dependencies = module->dependencies; actual = mdss_module_results[local];\n    }\n    for (unsigned i = 0; i < 3; i++) result[i] = actual[i];\n    return equal(expected->name, name) && equal(expected->filename, filename) &&\n           equal(expected->sha256, digest) && expected->dependencies == dependencies;\n}\n\nstatic int venus_identity(const char *phase, const char *kind, long rc, const char *path)\n{\n    venus_begin(\"identity\"); adc5_field(\"phase\", phase); adc5_field(\"kind\", kind);\n    adc5_signed(\"rc\", rc); adc5_field(\"path\", path);\n    return venus_emit();\n}\n\n/* Independent pre/post reads: not the final census's two link-scan phases. */\nstatic int venus_observe_identity(const char *phase)\n{\n    static const char root[] = \"/sys/bus/platform/devices\";\n    struct adc5_directory dir;\n    struct l3_census_scan scan;\n    struct l3_census_attr state;\n    char name[256], path[ADC5_PATH_CAP], node[ADC5_PATH_CAP];\n    char first[ADC5_PATH_CAP], current_of[ADC5_PATH_CAP], driver[ADC5_PATH_CAP], owner[ADC5_PATH_CAP];\n    long of_rc = -125, driver_rc = -125, owner_rc;\n    unsigned matches = 0, calls = 0;\n    l3_census_scan_init(&scan);\n    (void)adc5_copy(first, sizeof(first), \"unavailable\");\n    (void)adc5_copy(current_of, sizeof(current_of), \"unavailable\");\n    (void)adc5_copy(driver, sizeof(driver), \"unavailable\");\n    long rc = adc5_dir_open(&dir, root);\n    scan.open_rc = rc < 0 ? rc : 0;\n    if (rc >= 0) {\n        while (calls++ < 4096U && (rc = adc5_dir_next(&dir, name, sizeof(name))) > 0) {\n            scan.entries++;\n            int valid = l3_census_discovery_name(name);\n            if (!valid) continue;\n            if (valid < 0) { scan.errors++; continue; }\n            long target = l3_census_discovery_target(root, name, path);\n            if (target != 1 || !adc5_prefix(path, \"/sys/devices/\")) { scan.errors++; continue; }\n            target = l3_census_discovery_target(path, \"of_node\", node);\n            if (target == -2) continue;\n            if (target != 1) { scan.errors++; continue; }\n            if (equal(node, venus_of)) {\n                if (!l3_census_discovery_output_path(path, 1)) {\n                    scan.errors++; rc = -22; /* Unrepresentable match: stop incomplete. */\n                    break;\n                }\n                matches++;\n                if (matches == 1) (void)adc5_copy(first, sizeof(first), path);\n            }\n        }\n        if (rc > 0) rc = -7; /* Bounded incomplete scan; never a unique-proof success. */\n        scan.read_rc = rc; scan.eof = rc == 0; scan.close_rc = S1(57, dir.fd);\n        if (matches == 1 && scan.eof && !scan.close_rc && !scan.errors) {\n            of_rc = l3_census_target_path(first, \"of_node\", current_of);\n            driver_rc = l3_census_target_path(first, \"driver\", driver);\n        }\n    }\n    owner_rc = l3_census_target_path(venus_driver, \"module\", owner);\n    l3_census_read_attr(venus_module, \"initstate\", venus_init_values, 3, &state);\n    venus_begin(\"observation\"); adc5_field(\"phase\", phase);\n    adc5_signed(\"open_rc\", scan.open_rc); adc5_signed(\"read_rc\", scan.read_rc);\n    adc5_signed(\"close_rc\", scan.close_rc); adc5_integer(\"entries\", scan.entries);\n    adc5_integer(\"errors\", scan.errors); adc5_integer(\"matches\", matches); adc5_integer(\"eof\", scan.eof);\n    adc5_signed(\"init_rc\", state.rc); adc5_signed(\"init_state\", state.value);\n    return venus_emit() &&\n           venus_identity(phase, \"device\", matches ? 1 : -125, first) &&\n           venus_identity(phase, \"of\", of_rc, current_of) &&\n           venus_identity(phase, \"driver\", driver_rc, driver) &&\n           venus_identity(phase, \"owner\", owner_rc, owner);\n}\n\nstatic void observe_native_venus(void)\n{\n    unsigned long ready = 0;\n    venus_records = venus_bytes = 0;\n    venus_begin(\"begin\"); adc5_field(\"manifest_sha256\", CONSUMER_VENUS_MANIFEST_SHA);\n    adc5_field(\"plan_sha256\", CONSUMER_VENUS_PLAN_SHA);\n    adc5_integer(\"previous_count\", CONSUMER_VENUS_PREVIOUS_COUNT);\n    adc5_integer(\"root_count\", CONSUMER_VENUS_ROOT_COUNT);\n    if (!venus_emit()) return;\n    for (unsigned i = 0; i < CONSUMER_VENUS_PREVIOUS_COUNT; i++) {\n        long result[3];\n        int matched = venus_previous_receipt(i, result);\n        const struct native_module_definition *module = &venus_previous[i];\n        if (matched && !result[0] && !result[1] && !result[2] &&\n            (ready & module->dependencies) == module->dependencies) ready |= 1UL << i;\n        venus_begin(\"previous\"); adc5_integer(\"index\", i); adc5_integer(\"same_definition\", matched);\n        adc5_signed(\"open_rc\", result[0]); adc5_signed(\"load_rc\", result[1]); adc5_signed(\"close_rc\", result[2]);\n        if (!venus_emit()) return;\n    }\n    if (!venus_observe_identity(\"before\")) return;\n    for (unsigned i = 0; i < CONSUMER_VENUS_ROOT_COUNT; i++) {\n        const struct venus_root_definition *def = &venus_roots[i];\n        const struct native_module_definition *module = &def->module;\n        long result[3] = {-125, -125, -125};\n        int eligible = (ready & module->dependencies) == module->dependencies;\n        if (def->slot >= 64 || def->previous_index >= CONSUMER_VENUS_PREVIOUS_COUNT ||\n            def->previous_index < -1) return;\n        const char *action = def->previous_index >= 0 ? \"reuse\" : eligible ? \"load\" : \"skip\";\n        venus_begin(\"module_begin\"); adc5_integer(\"index\", i); adc5_field(\"action\", action);\n        adc5_integer(\"slot\", def->slot); adc5_signed(\"previous_index\", def->previous_index);\n        if (!venus_emit()) return; /* No syscall when its begin record could not be retained. */\n        if (def->previous_index >= 0) {\n            const struct native_module_definition *previous = &venus_previous[def->previous_index];\n            if (!equal(module->name, previous->name) || !equal(module->filename, previous->filename) ||\n                !equal(module->sha256, previous->sha256) || module->dependencies != previous->dependencies ||\n                def->slot != (unsigned)def->previous_index) return;\n            (void)venus_previous_receipt((unsigned)def->previous_index, result);\n        } else {\n            native_attempt_module(module, ready, result);\n            if (!result[0] && !result[1] && !result[2]) ready |= 1UL << def->slot;\n        }\n        venus_begin(\"module_end\"); adc5_integer(\"index\", i);\n        adc5_signed(\"open_rc\", result[0]); adc5_signed(\"load_rc\", result[1]); adc5_signed(\"close_rc\", result[2]);\n        if (!venus_emit()) return;\n    }\n    if (!venus_observe_identity(\"after\")) return;\n    venus_begin(\"end\"); adc5_integer(\"ready_mask\", ready);\n    adc5_integer(\"required_mask\", CONSUMER_VENUS_REQUIRED_MASK);\n    adc5_integer(\"probe_result_available\", 0); adc5_integer(\"probe_errno_available\", 0);\n    adc5_integer(\"native_probe_qualified\", 0); adc5_integer(\"firmware_loading_qualified\", 0);\n    adc5_integer(\"pas9_qualified\", 0); adc5_integer(\"hfi_initialization_qualified\", 0);\n    adc5_integer(\"physical_or_guest_qualification\", 0);\n    (void)venus_emit();\n}\n#endif\n\n", ""),
    ("call", "#if CONSUMER_NATIVE_VENUS\n\tobserve_native_venus();\n#endif\n", ""),
    ("discovery-core", "/*\n * Discovery consumes bounded Linux path bytes, not output tokens. These helpers\n * do not change the shared ADC5 callers or the later link-collection grammar.\n * A matched path still has to fit its existing output grammar before commit.\n */\nstatic int l3_census_discovery_name(const char *name)\n{\n\tif (equal(name, \".\") || equal(name, \"..\")) return 0;\n\tif (!*name) return -1;\n\tfor (const char *p = name; *p; p++) if (*p == '/') return -1;\n\treturn 1;\n}\n\nstatic long l3_census_discovery_target(const char *dir, const char *leaf, char *out)\n{\n\tchar path[ADC5_PATH_CAP], raw[ADC5_PATH_CAP];\n\tif (!adc5_path(path, dir, leaf)) return -7;\n\tlong n = -4;\n\tfor (unsigned calls = 0; calls < 64; calls++) {\n\t\tn = S4(78, AT_FDCWD, path, raw, sizeof(raw));\n\t\tif (n != -4) break;\n\t}\n\tif (n <= 0) return n < 0 ? n : -22;\n\tif ((usize)n >= sizeof(raw)) return -7;\n\tfor (long i = 0; i < n; i++) if (!raw[i]) return -22;\n\traw[n] = 0;\n\tconst char *parts[2] = {raw[0] == '/' ? \"/\" : dir, raw};\n\tusize used = 1;\n\tout[0] = '/'; out[1] = 0;\n\tfor (unsigned part = 0; part < 2; part++) {\n\t\tconst char *p = parts[part];\n\t\tif (part == 0 && *p != '/') return -22;\n\t\twhile (*p) {\n\t\t\twhile (*p == '/') p++;\n\t\t\tconst char *first = p;\n\t\t\twhile (*p && *p != '/') p++;\n\t\t\tusize size = (usize)(p - first);\n\t\t\tif (!size || (size == 1 && first[0] == '.')) continue;\n\t\t\tif (size == 2 && first[0] == '.' && first[1] == '.') {\n\t\t\t\tif (used == 1) return -22;\n\t\t\t\twhile (used > 1 && out[used - 1] != '/') used--;\n\t\t\t\tif (used > 1) used--;\n\t\t\t} else {\n\t\t\t\tif (used + size + 2 > ADC5_PATH_CAP) return -22;\n\t\t\t\tif (used > 1) out[used++] = '/';\n\t\t\t\tfor (usize i = 0; i < size; i++) out[used++] = first[i];\n\t\t\t}\n\t\t\tout[used] = 0;\n\t\t}\n\t}\n\treturn 1;\n}\n\nstatic int l3_census_discovery_output_path(const char *path, int native_venus)\n{\n\tfor (const char *p = path; *p; p++) {\n\t\tu8 c = (u8)*p;\n\t\tif (c <= 32 || c >= 127 || c == '=') return 0;\n\t\tif (native_venus && !((c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z') ||\n\t\t    (c >= '0' && c <= '9') || c == '_' || c == '+' || c == '.' ||\n\t\t    c == ',' || c == '@' || c == ':' || c == '/' || c == '-')) return 0;\n\t}\n\treturn 1;\n}\n\n", ""),
    ("census-discovery", "static void l3_census_discover(void)\n{\n\tstatic const char root[] = \"/sys/bus/platform/devices\";\n\tstruct adc5_directory dir;\n\tchar name[256], path[ADC5_PATH_CAP], of_node[ADC5_PATH_CAP];\n\tlong rc = adc5_dir_open(&dir, root);\n\tl3_census_platform.open_rc = rc < 0 ? rc : 0;\n\tif (rc < 0) return;\n\twhile ((rc = adc5_dir_next(&dir, name, sizeof(name))) > 0) {\n\t\tint valid = l3_census_discovery_name(name);\n\t\tif (!valid) continue;\n\t\tl3_census_platform.entries++;\n\t\tif (valid < 0) { l3_census_platform.errors++; continue; }\n\t\tlong target = l3_census_discovery_target(root, name, path);\n\t\tif (target != 1 || !adc5_prefix(path, \"/sys/devices/\")) {\n\t\t\tl3_census_platform.errors++;\n\t\t\tcontinue;\n\t\t}\n\t\ttarget = l3_census_discovery_target(path, \"of_node\", of_node);\n\t\tif (target == -2) continue; /* Non-OF platform entries are not targets. */\n\t\tif (target != 1) { l3_census_platform.errors++; continue; }\n\t\tfor (unsigned i = 0; i < L3_CENSUS_TARGETS; i++)\n\t\t\tif (equal(of_node, l3_census_targets[i].of_node)) {\n\t\t\t\tif (!l3_census_discovery_output_path(path, 0)) {\n\t\t\t\t\t/* This is an incomplete prefix, never a skipped matching device. */\n\t\t\t\t\tl3_census_platform.errors++;\n\t\t\t\t\trc = -22;\n\t\t\t\t\tgoto finished;\n\t\t\t\t}\n\t\t\t\tstruct l3_census_node *n = &l3_census_nodes[i];\n\t\t\t\tn->matches++;\n\t\t\t\tif (n->matches == 1)\n\t\t\t\t\t(void)adc5_copy(n->path, sizeof(n->path), path);\n\t\t\t}\n\t}\nfinished:\n\tl3_census_platform.read_rc = rc;\n\tl3_census_platform.eof = rc == 0;\n\tl3_census_platform.close_rc = S1(57, dir.fd);\n}\n", "static void l3_census_discover(void)\n{\n\tstatic const char root[] = \"/sys/bus/platform/devices\";\n\tstruct adc5_directory dir;\n\tchar name[256], path[ADC5_PATH_CAP], of_node[ADC5_PATH_CAP];\n\tlong rc = adc5_dir_open(&dir, root);\n\tl3_census_platform.open_rc = rc < 0 ? rc : 0;\n\tif (rc < 0) return;\n\twhile ((rc = adc5_dir_next(&dir, name, sizeof(name))) > 0) {\n\t\tint valid = l3_census_entry_name(name);\n\t\tif (!valid) continue;\n\t\tl3_census_platform.entries++;\n\t\tif (valid < 0) { l3_census_platform.errors++; continue; }\n\t\tlong target = l3_census_target_path(root, name, path);\n\t\tif (target != 1 || !adc5_prefix(path, \"/sys/devices/\")) {\n\t\t\tl3_census_platform.errors++;\n\t\t\tcontinue;\n\t\t}\n\t\ttarget = l3_census_target_path(path, \"of_node\", of_node);\n\t\tif (target == -2) continue; /* Non-OF platform entries are not targets. */\n\t\tif (target != 1) { l3_census_platform.errors++; continue; }\n\t\tfor (unsigned i = 0; i < L3_CENSUS_TARGETS; i++)\n\t\t\tif (equal(of_node, l3_census_targets[i].of_node)) {\n\t\t\t\tstruct l3_census_node *n = &l3_census_nodes[i];\n\t\t\t\tn->matches++;\n\t\t\t\tif (n->matches == 1)\n\t\t\t\t\t(void)adc5_copy(n->path, sizeof(n->path), path);\n\t\t\t}\n\t}\n\tl3_census_platform.read_rc = rc;\n\tl3_census_platform.eof = rc == 0;\n\tl3_census_platform.close_rc = S1(57, dir.fd);\n}\n"),
)


def text_identity(text):
    raw = text.encode("utf-8")
    return len(raw), hashlib.sha256(raw).hexdigest()


def strip_native_venus_source(text, *, source_path=None, retry_history=False):
    """Exact new C -> b102 C projection before any old historical source gate."""
    raw = (C_SOURCE if source_path is None else Path(source_path)).read_bytes()
    from test_l3_icc_trace_window import TRACE_C, project_trace_window_source
    if (len(raw), hashlib.sha256(raw).hexdigest()) != TRACE_C:
        raise ValueError("native Venus full source identity differs")
    projected = project_trace_window_source(raw.decode("utf-8"))
    if type(text) is str and text == raw.decode("utf-8"):
        text = projected
    raw = projected.encode("utf-8")
    if ((len(raw), hashlib.sha256(raw).hexdigest()) != NEW_C or
            type(text) is not str or type(retry_history) is not bool):
        raise ValueError("native Venus full source identity differs")
    if retry_history and text_identity(text) in RETRY_HISTORY:
        return text
    if raw.decode("utf-8") != text or text_identity(text) != NEW_C:
        raise ValueError("native Venus full source identity differs")
    for name, added, original in NATIVE_C_REPLACEMENTS:
        if text.count(added) != 1:
            raise ValueError("native Venus exact slice differs: " + name)
        text = text.replace(added, original, 1)
    if text_identity(text) != BASE_C:
        raise ValueError("native Venus projection did not restore the exact b102 C")
    return text


def wire(record_kind, **values):
    return (consumer.NATIVE_VENUS_MARKER + "record=" + record_kind + "".join(
        " " + key + "=" + str(value) for key, value in values.items()) + "\n").encode("ascii")


def old_receipts(plan, changed=None):
    changed = changed or {}
    prefixes = {"usb": consumer.USB_MARKER, "qbw": consumer.NATIVE_QBW_MARKER,
                "mdss": consumer.NATIVE_MDSS_MARKER}
    output = bytearray()
    for index, row in enumerate(plan["previous_modules"]):
        values = changed.get(index, (0, 0, 0))
        output.extend((prefixes[row["segment"]] + "record=module index=" + str(row["segment_index"]) +
            " name=" + row["name"] + " filename=" + row["filename"] +
            " sha256=" + row["identity"]["sha256"] +
            " open_rc=%d load_rc=%d close_rc=%d\n" % values).encode("ascii"))
    return bytes(output)


def observation(phase, *, driver=False, owner=True, init=0, missing=False):
    output = wire("observation", phase=phase, open_rc=0, read_rc=0, close_rc=0,
                  entries=1, errors=0, matches=0 if missing else 1, eof=1,
                  init_rc=5 if init == 0 else -2, init_state=init)
    paths = {
        "device": (1, "/sys/devices/platform/authored-venus") if not missing else (-125, "unavailable"),
        "of": (1, consumer.NATIVE_VENUS_OF) if not missing else (-125, "unavailable"),
        "driver": (1, consumer.NATIVE_VENUS_DRIVER) if driver and not missing else
                  (-125, "unavailable") if missing else (-2, "unavailable"),
        "owner": (1, consumer.NATIVE_VENUS_MODULE) if owner else (-2, "unavailable"),
    }
    for kind, (rc, path) in paths.items():
        output += wire("identity", phase=phase, kind=kind, rc=rc, path=path)
    return output


def transcript(plan, pin, *, previous=None, module_error=None, before_driver=False,
               after_driver=False, pending=None):
    previous, module_error = previous or {}, module_error or {}
    output = old_receipts(plan, previous)
    output += wire("begin", manifest_sha256=pin, plan_sha256=plan["sha256"],
                   previous_count=len(plan["previous_modules"]), root_count=len(plan["root_modules"]))
    ready = 0
    for index, row in enumerate(plan["previous_modules"]):
        values = previous.get(index, (0, 0, 0))
        output += wire("previous", index=index, same_definition=1,
                       open_rc=values[0], load_rc=values[1], close_rc=values[2])
        if values == (0, 0, 0) and ready & row["dependency_mask"] == row["dependency_mask"]:
            ready |= 1 << row["slot"]
    output += observation("before", driver=before_driver, init=-1, owner=False)
    for index, row in enumerate(plan["root_modules"]):
        prior = row["previous_index"]
        eligible = ready & row["dependency_mask"] == row["dependency_mask"]
        action = "reuse" if prior >= 0 else "load" if eligible else "skip"
        output += wire("module_begin", index=index, action=action, slot=row["slot"], previous_index=prior)
        if pending == index:
            return output
        values = previous.get(prior, (0, 0, 0)) if prior >= 0 else (
            (0, module_error.get(index, 0), 0) if eligible else (-125, -125, -125))
        output += wire("module_end", index=index, open_rc=values[0], load_rc=values[1], close_rc=values[2])
        if prior < 0 and values == (0, 0, 0):
            ready |= 1 << row["slot"]
    output += observation("after", driver=after_driver)
    output += wire("end", ready_mask=ready, required_mask=plan["required_mask"],
                   probe_result_available=0, probe_errno_available=0, native_probe_qualified=0,
                   firmware_loading_qualified=0, pas9_qualified=0, hfi_initialization_qualified=0,
                   physical_or_guest_qualification=0)
    return output


HOST_SYSCALLS = r"""
#define CONSUMER_NATIVE_VENUS 1
static unsigned module_open, module_load, module_close;
static void emit_result(void)
{
    CHECK(fwrite(wire, 1, wire_used, stdout) == wire_used);
    CHECK(fflush(stdout) == 0);
    fprintf(stderr, "{\"opens\":%u,\"loads\":%u,\"closes\":%u,"
        "\"opened\":%u,\"closed\":%u,\"live_fds\":%u,\"getdents\":%u,"
        "\"attribute_reads\":%u,\"readlinks\":%u,\"writes\":%u,"
        "\"accepted\":%u,\"max_write\":%u,\"bytes\":%lu,\"partial\":%d,"
        "\"output_started\":%d}\n",
        module_open, module_load, module_close, opened, closed, live_fds,
        getdents_calls, attribute_reads, readlink_calls, writes, accepted,
        max_write, wire_used, partial_returned, output_started);
    CHECK(fflush(stderr) == 0);
}
static long test_syscall5(long number, long a, long b, long c, long d, long e)
{
    if (number == 56) {
        CHECK(a == AT_FDCWD && d == 0 && e == 0);
        CHECK(c == 0 || c == 02000000 || c == (040000 | 02000000));
        if (c == 02000000) {
            CHECK(!strncmp((const char *)b, "/lib/modules/", 13));
            module_open++;
        }
        struct item *item = find_item((const char *)b);
        if (!item) return -2;
        CHECK((item->kind == 1 && c == (040000 | 02000000)) ||
              (item->kind == 2 && c == 0) ||
              (item->kind == 4 && c == 02000000));
        struct answer *answer = next_answer(item);
        if (answer->open_error) return answer->open_error;
        CHECK(next_fd < FD_LIMIT);
        struct handle *h = &handles[next_fd];
        h->item = item; h->answer = answer; h->live = 1;
        live_fds++; opened++;
        return (long)next_fd++;
    }
    if (number == 273) {
        CHECK(*(const char *)b == 0 && c == 0 && d == 0 && e == 0);
        struct handle *h = get_handle(a);
        CHECK(h->item->kind == 4);
        module_load++;
        if (!strcmp(mode, "finit-no-return")) {
            emit_result();
            _Exit(73);
        }
        return !strcmp(mode, "load-error") ? -22 : 0;
    }
    if (number == 61 || number == 63) {
        CHECK(d == 0 && e == 0 && c > 0);
        struct handle *h = get_handle(a);
        struct answer *answer = h->answer;
        CHECK((number == 61 && h->item->kind == 1) ||
              (number == 63 && h->item->kind == 2));
        if (number == 61) getdents_calls++; else attribute_reads++;
        uint32_t call = h->calls++;
        if (call < answer->eintrs) return -4;
        if (answer->io_error && answer->fail_after >= 0 &&
            call - answer->eintrs >= (uint32_t)answer->fail_after) return answer->io_error;
        if (h->at == answer->bytes) return 0;
        CHECK(h->at < answer->bytes);
        const u8 *bytes = pool + answer->offset + h->at;
        uint32_t n;
        if (number == 61) {
            CHECK(answer->bytes - h->at >= 4);
            n = (uint32_t)bytes[0] | (uint32_t)bytes[1] << 8 |
                (uint32_t)bytes[2] << 16 | (uint32_t)bytes[3] << 24;
            CHECK(n > 0 && n <= (uint32_t)c && n <= answer->bytes - h->at - 4);
            h->at += 4; bytes += 4;
        } else {
            n = answer->bytes - h->at;
            if (n > (uint32_t)c) n = (uint32_t)c;
            if (n > 2) n = 2; /* authored short reads; actual read_all must reach EOF */
        }
        memcpy((void *)b, bytes, n); h->at += n;
        return (long)n;
    }
    if (number == 57) {
        CHECK(b == 0 && c == 0 && d == 0 && e == 0);
        struct handle *h = get_handle(a);
        if (h->item->kind == 4) module_close++;
        h->live = 0; live_fds--; closed++;
        return h->answer->close_error;
    }
    if (number == 78) {
        CHECK(a == AT_FDCWD && d == 512 && e == 0);
        readlink_calls++;
        struct item *item = find_item((const char *)b);
        if (!item) return -2;
        CHECK(item->kind == 3);
        struct answer *answer = next_answer(item);
        if (answer->io_error) return answer->io_error;
        uint32_t n = answer->bytes;
        if (n > (uint32_t)d) n = (uint32_t)d;
        memcpy((void *)c, pool + answer->offset, n);
        return (long)n;
    }
    if (number == 64) {
        CHECK(a == console_fd && c > 0 && c <= 960 && d == 0 && e == 0);
        CHECK(live_fds == 0 && !partial_returned);
        output_started = 1; writes++;
        if ((uint32_t)c > max_write) max_write = (uint32_t)c;
        char line[961];
        memcpy(line, (const void *)b, (usize)c); line[c] = 0;
        uint32_t n = (uint32_t)c;
        if (!strcmp(mode, "module-begin-short") &&
            strstr(line, "record=module_begin") && strstr(line, "action=load")) {
            n /= 2; partial_returned = 1;
        }
        CHECK(n <= sizeof(wire) - wire_used);
        memcpy(wire + wire_used, (const void *)b, n); wire_used += n;
        if (!partial_returned) accepted++;
        return (long)n;
    }
    die("unexpected Venus syscall or write interface");
}
#define S1(n, a) test_syscall5(n, (long)(a), 0, 0, 0, 0)
#define S3(n, a, b, c) test_syscall5(n, (long)(a), (long)(b), (long)(c), 0, 0)
#define S4(n, a, b, c, d) test_syscall5(n, (long)(a), (long)(b), (long)(c), (long)(d), 0)
static __attribute__((noreturn)) void adc5_output_failure(void)
{
    die("actual ADC builder reached its failure boundary");
}
"""


def owned_sysfs(mode, plan):
    """Only syscall answers are authored; real C parses their getdents/readlink/read bytes."""
    import test_l3_icc_provider_census as census
    fs=census.Sysfs()
    platform="/sys/bus/platform/devices"
    device="/sys/devices/platform/authored-venus"
    names=["authored-venus"]
    if mode=="duplicate-of":
        names.append("authored-venus-2")
    if mode=="scan-limit":
        names=["authored-venus"]*4097
    if mode=="discovery-opaque-non-targets":
        names.extend([b"owned unused space", b"owned=unused", b"owned-\xff"])
    elif mode=="discovery-opaque-duplicate":
        names.append(b"owned alias=\xff")
    elif mode in ("discovery-unrepresentable-first","discovery-unrepresentable-after"):
        bad=b"owned!matched"
        names=([bad]+names if mode.endswith("first") else names+[bad])
    errors={}
    if mode=="directory-open-error":
        errors["open_error"]=-13
    elif mode=="directory-read-error":
        errors.update(io_error=-5,fail_after=1)
    elif mode=="directory-close-error":
        errors["close_error"]=-5
    if mode=="directory-call-limit":
        packets=census.directory_packets(["authored-venus"]*65,packet_bytes=40)
        fs.put(1,platform,census.response(packets))
    else:
        fs.directory(platform,names,**errors)
    # Relative targets exercise actual discovery and post-observation normalization.
    fs.link(platform+"/authored-venus","../../../devices/platform/authored-venus")
    fs.link(device+"/of_node","../../../firmware/devicetree/base/soc@0/video-codec@aa00000")
    if mode=="duplicate-of":
        fs.link(platform+"/authored-venus-2",device+"-2")
        fs.link(device+"-2/of_node",consumer.NATIVE_VENUS_OF)
    if mode=="discovery-opaque-non-targets":
        for index,name in enumerate(names[1:]):
            raw_path=b"/sys/devices/platform/"+name
            fs.link(platform.encode("ascii")+b"/"+name,b"../../../devices/platform/"+name)
            if index:
                fs.link(raw_path+b"/of_node",
                        b"../../../firmware/devicetree/base/authored-"+name)
    elif mode=="discovery-opaque-duplicate":
        fs.link(platform.encode("ascii")+b"/owned alias=\xff",device+"-alias")
        fs.link(device+"-alias/of_node",consumer.NATIVE_VENUS_OF)
    elif mode in ("discovery-unrepresentable-first","discovery-unrepresentable-after"):
        fs.link(platform+"/owned!matched",device+"!matched")
        fs.link(device+"!matched/of_node",consumer.NATIVE_VENUS_OF)
    if mode=="transient":
        fs.put(3,device+"/driver",
               census.response("../../../bus/platform/drivers/qcom-venus"),
               census.response(io_error=-2))
    fs.link(consumer.NATIVE_VENUS_DRIVER+"/module","../../../../module/venus_core")
    fs.file(consumer.NATIVE_VENUS_MODULE+"/initstate",b"live\n",
            close_error=-5 if mode=="attribute-close-error" else 0)
    for row in plan["root_modules"]:
        if row["previous_index"]<0:
            fs.put(4,"/lib/modules/"+row["filename"],
                   census.response(open_error=-13 if mode=="open-error" else 0,
                                   close_error=-5 if mode=="close-error" else 0))
    return fs



class NativeVenusObservationTests(unittest.TestCase):
    def setUp(self):
        # Lazy fixture import keeps the exact source projection reusable by old
        # transport/census tests without importing their own fixture graph.
        import test_cpufreq_venus_core_bundle as fixture
        self.fixture = fixture
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.bundle = self.root / "bundle"
        self.bundle.mkdir()
        self.record, self.pin = fixture.fixture(self.bundle, helper_count=3)
        self.summary, self.raw = consumer.read_cpufreq_bundle(
            self.bundle, self.pin, venus_core_inputs=True, l3_icc_memory_snapshot_inputs=True)
        self.plan = consumer.native_venus_root_plan(self.record, self.pin)

    def parse(self, raw, plan=None):
        return consumer.validate_native_venus_log(raw, self.record, self.plan if plan is None else plan, self.pin)

    def test_root_union_filter_and_shared_identity_are_derived(self):
        selection = self.record["venus_core_inputs"]["selection"]
        wanted = [p for p in selection["load_order"] if p in selection["root_modinfo_reachable"]]
        self.assertEqual([r["installed_path"] for r in self.plan["root_modules"]], wanted)
        self.assertEqual(self.plan["selected_module_count"], 32)  # authored three helper leaves
        self.assertEqual(self.plan["module_profile"], self.record["module_profile"])
        self.assertEqual(self.record["module_profile"], self.fixture.PROFILE)
        shared = next(r for r in self.plan["root_modules"] if r["filename"] == "mdt_loader.ko")
        prior = self.plan["previous_modules"][shared["previous_index"]]
        self.assertEqual(prior["segment"], "mdss")
        for key in ("name", "filename", "identity", "dependency_mask", "slot"):
            self.assertEqual(shared[key], prior[key])
        self.assertNotIn("tb371fc-ktz8866.ko", [r["filename"] for r in self.plan["previous_modules"]])
        self.assertFalse(self.plan["runtime_wired"])
        header = consumer.native_venus_root_header(self.record, self.plan, self.pin)
        self.assertIn(self.pin.encode("ascii"), header)
        self.assertIn(self.record["module_profile"].encode("ascii"), header)

    def test_dynamic_root_budget_and_unrelated_base_modules_are_not_preloaded(self):
        directory = self.root / "maximum"
        directory.mkdir()
        record, pin = self.fixture.fixture(directory, helper_count=35, chain=False)
        consumer.read_cpufreq_bundle(directory, pin, venus_core_inputs=True, l3_icc_memory_snapshot_inputs=True)
        plan = consumer.native_venus_root_plan(record, pin)
        self.assertEqual(plan["selected_module_count"], 64)
        self.assertGreater(plan["root_module_count"], 5)
        self.assertLessEqual(max(r["slot"] for r in plan["root_modules"]), 63)
        self.assertLess(len(plan["previous_modules"]), 28)
        result = consumer.validate_native_venus_log(transcript(plan, pin), record, plan, pin)
        self.assertTrue(result["protocol_complete"])
        self.assertLess(len(json.dumps(result, sort_keys=True, separators=(",", ":")).encode("ascii")), 128*1024)

    def test_plan_header_reject_mutated_order_identity_mask_scope_and_typed_fields(self):
        mutations = (
            lambda p: p["root_modules"].reverse(),
            lambda p: p["root_modules"][0]["identity"].__setitem__("sha256", "f"*64),
            lambda p: p["root_modules"][-1].__setitem__("dependency_mask", 0),
            lambda p: p.__setitem__("module_profile", consumer.MSM_MODULE_PROFILE),
            lambda p: p.__setitem__("runtime_wired", True),
            lambda p: p.__setitem__("selected_module_count", True),
        )
        for change in mutations:
            bad = copy.deepcopy(self.plan)
            change(bad)
            unsigned = {k:v for k,v in bad.items() if k!="sha256"}
            bad["sha256"] = consumer.sha(json.dumps(unsigned,sort_keys=True,separators=(",",":")).encode("ascii"))
            with self.subTest(change=change), self.assertRaisesRegex(ValueError, "root plan changed"):
                consumer.native_venus_root_header(self.record, bad, self.pin)
        bad = copy.deepcopy(self.record)
        selected = bad["venus_core_inputs"]["selection"]
        selected["load_order"] = list(reversed(selected["load_order"]))
        with self.assertRaises(ValueError):
            consumer.native_venus_root_plan(bad, self.pin)

    def test_old_input_only_and_runtime_guards_remain_closed(self):
        from types import SimpleNamespace
        for call in (consumer.build_cpufreq, consumer.build, consumer.run_guest):
            with self.subTest(call=call.__name__), self.assertRaisesRegex(ValueError,"input-only"):
                call(SimpleNamespace(venus_core_inputs=True))
        with self.assertRaises(ValueError):
            consumer.usb_module_plan(self.record, native_qce_bwmon=True, native_mdss=True,
                                     l3_icc_memory_snapshot_inputs=True)
        report = consumer.validate_native_venus_log(transcript(self.plan,self.pin), self.record,self.plan,self.pin)
        self.assertFalse(report["runtime_wired"])
        self.assertFalse(report["native_probe_qualified"])

    def test_load_zero_and_live_module_with_missing_driver_does_not_prove_probe(self):
        result = self.parse(transcript(self.plan,self.pin))
        self.assertTrue(result["protocol_complete"])
        self.assertTrue(result["required_module_receipts_zero"])
        self.assertTrue(result["all_module_records_returned"])
        after = result["identity_observations"]["after"]
        self.assertEqual(after["init_state"],0)
        self.assertEqual(after["paths"]["driver"]["rc"],-2)
        self.assertFalse(after["expected_driver_observed"])
        self.assertFalse(result["probe_result_available"])
        self.assertIsNone(result["probe_errno"])
        self.assertFalse(result["driver_probe_succeeded_inferred"])

    def test_transient_driver_link_and_enoent_remain_observations(self):
        result = self.parse(transcript(self.plan,self.pin,before_driver=True,after_driver=False))
        self.assertTrue(result["identity_observations"]["before"]["expected_driver_observed"])
        self.assertFalse(result["identity_observations"]["after"]["expected_driver_observed"])
        self.assertEqual(result["identity_observations"]["after"]["paths"]["driver"]["rc"],-2)
        self.assertIsNone(result["probe_errno"])
        self.assertFalse(result["seq0_associated"])
        self.assertFalse(result["sysfs_observations_atomic"])

    def test_begin_without_return_never_fills_zero_and_extra_records_reject(self):
        index = next(i for i,r in enumerate(self.plan["root_modules"]) if r["previous_index"]<0)
        raw = transcript(self.plan,self.pin,pending=index)
        result = self.parse(raw)
        self.assertFalse(result["protocol_complete"])
        self.assertFalse(result["all_module_records_returned"])
        self.assertFalse(result["pending_module"]["returned"])
        self.assertIsNone(result["pending_module"]["load_rc"])
        with self.assertRaises(ValueError):
            self.parse(raw+observation("after"))
        with self.assertRaises(ValueError):
            self.parse(transcript(self.plan,self.pin)+wire("module_end",index=0,open_rc=0,load_rc=0,close_rc=0))
        with self.assertRaises(ValueError):
            self.parse(raw[:-1])

    def test_same_serial_predecessor_and_eexist_are_not_successful_reuse(self):
        row = next(r for r in self.plan["root_modules"] if r["filename"]=="mdt_loader.ko")
        index = row["previous_index"]
        raw = transcript(self.plan,self.pin,previous={index:(0,-17,0)})
        result = self.parse(raw)
        self.assertTrue(result["protocol_complete"])
        self.assertFalse(result["required_module_receipts_zero"])
        shared = next(r for r in result["root_modules"] if r["filename"]=="mdt_loader.ko")
        self.assertEqual(shared["action"],"reuse")  # reference to a failed receipt, not successful reuse
        self.assertEqual(shared["load_rc"],-17)
        self.assertFalse(result["ready_mask"] & (1<<row["slot"]))
        self.assertEqual(result["root_modules"][-1]["action"],"skip")
        original = old_receipts(self.plan)
        for changed in (b"", original.replace(b"sha256=",b"sha256=f",1), original+original.splitlines(True)[0]):
            with self.subTest(changed=changed[:60]), self.assertRaises(ValueError):
                self.parse(changed+transcript(self.plan,self.pin)[len(original):])

    def test_wire_unknown_duplicate_noncanonical_and_scope_fields_reject(self):
        raw = transcript(self.plan,self.pin)
        replacements = (
            (b"record=begin ",b"record=begin unknown=1 "),
            (b"previous_count=",b"previous_count=0 previous_count="),
            (b"record=previous index=0 ",b"record=previous index=-0 "),
            (b"record=module_end index=0 ",b"record=module_end index=00 "),
            (b"probe_result_available=0",b"probe_result_available=1"),
            (b"record=observation phase=after ",b"record=observation phase=before "),
        )
        for old,new in replacements:
            self.assertIn(old,raw)
            with self.subTest(old=old),self.assertRaises(ValueError):
                self.parse(raw.replace(old,new,1))
        self.assertEqual(self.parse(raw)["serial"]["bytes"],len(raw))
        self.assertTrue(self.parse(raw.replace(b"\n",b"\r\n"))["protocol_complete"])

    def test_real_named_retention_rejects_tail_byte_inode_and_symlink_change(self):
        for kind in ("tail","replace","symlink"):
            path = self.root / ("serial-"+kind)
            raw = transcript(self.plan,self.pin)
            path.write_bytes(raw)
            capture = consumer.native_venus_observation_capture(path,raw)
            consumer.verify_native_venus_observation_capture(path,raw,capture)
            if kind=="tail":
                path.write_bytes(raw+b"late\n")
            else:
                other=path.with_name(path.name+"-other")
                other.write_bytes(raw)
                if kind=="replace":
                    other.replace(path)
                else:
                    path.unlink()
                    path.symlink_to(other)
            with self.subTest(kind=kind),self.assertRaises((ValueError,OSError)):
                consumer.verify_native_venus_observation_capture(path,raw,capture)

    def test_exact_native_projection_preserves_old_c_and_rejects_any_mutation(self):
        text=C_SOURCE.read_text()
        baseline=strip_native_venus_source(text)
        self.assertEqual(text_identity(baseline),BASE_C)
        self.assertNotIn("CONSUMER_NATIVE_VENUS",baseline)
        from test_l3_icc_trace_window import project_trace_window_source
        historical=project_trace_window_source(text)
        self.assertEqual(text_identity(historical),NEW_C)
        self.assertEqual(strip_native_venus_source(historical),baseline)
        for name,added,original in NATIVE_C_REPLACEMENTS:
            with self.subTest(part=name):
                self.assertEqual(historical.count(added),1)
                mutated=historical.replace(added,original,1)
                self.assertNotEqual(mutated,historical)
                with self.assertRaises(ValueError):
                    strip_native_venus_source(mutated)
        with self.assertRaises(ValueError):
            strip_native_venus_source(text.replace("observe_native_mdss();","observe_native_mdss(); ",1))
        with self.assertRaises(ValueError):
            strip_native_venus_source(text+NATIVE_C_REPLACEMENTS[0][1])
        # read_text normalization must not conceal changed on-disk bytes.
        alternate=self.root/"changed-init.c"
        alternate.write_bytes(text.replace("\n","\r\n").encode("utf-8"))
        with self.assertRaises(ValueError):
            strip_native_venus_source(text,source_path=alternate)
        import test_l3_icc_memory_transport as transport
        import test_l3_icc_provider_census as census
        self.assertEqual(text_identity(transport.source_parts(text)[2]),
                         (transport.BASELINE_BYTES,transport.BASELINE_SHA256))
        self.assertEqual(text_identity(census.source_parts(text)[1]),(census.BASE_BYTES,census.BASE_SHA))
        restored_retry=transport.source_without_open_retry(text)
        self.assertEqual(text_identity(restored_retry),
                         (154686,"d5e8ff4633837b499376ecd179ccba22c8b18d20646742884b7c1ca8244b7342"))
        self.assertEqual(strip_native_venus_source(baseline,retry_history=True),baseline)
        with self.assertRaises(ValueError):
            strip_native_venus_source(baseline+"\n",retry_history=True)

    def test_actual_c_observer_uses_syscall_results_and_never_promotes_probe(self):
        cc=shutil.which("cc")
        self.assertIsNotNone(cc,"host cc is required; no skip")
        source=C_SOURCE.read_text()
        strip_native_venus_source(source)
        import test_l3_icc_provider_census as census
        import test_l3_icc_memory_transport as transport
        pieces={name:added for name,added,_ in NATIVE_C_REPLACEMENTS}
        # Reuse the existing owned syscall-answer loader, not its census logic.
        boundary="static long test_syscall5(long number, long a, long b, long c, long d, long e)\n"
        self.assertEqual(census.HARNESS_PREFIX.count(boundary),1)
        host_prefix=census.HARNESS_PREFIX.split(boundary,1)[0]
        self.assertEqual(host_prefix.count("item->kind <= 3"),1)
        host_prefix=host_prefix.replace("item->kind <= 3","item->kind <= 4",1)  # authored module FD answers
        def exact_between(begin,end):
            self.assertEqual(source.count(begin),1)
            self.assertEqual(source.count(end),1)
            first,last=source.index(begin),source.index(end)
            self.assertLess(first,last)
            return source[first:last]
        directory_types=exact_between("#define ADC5_PATH_CAP 512\n","struct adc5_identity {")
        census_types=exact_between("struct l3_census_attr { long rc, value; };\n","struct l3_census_node {")
        constants=[]
        for name in ("L3_CENSUS_ATTR_CAP","L3_CENSUS_UNREAD"):
            found=[line for line in source.splitlines(True) if line.startswith("#define "+name+" ")]
            self.assertEqual(len(found),1)
            constants.extend(found)
        helpers=("protocol_record_write","length","equal","open_path","adc5_append",
                 "adc5_unsigned","adc5_field","adc5_integer","adc5_signed","adc5_copy",
                 "adc5_path","adc5_prefix","adc5_normalize","adc5_read_all",
                 "adc5_read_link","adc5_target","adc5_dir_open","adc5_dir_next",
                 "l3_census_scan_init","l3_census_target_path")
        actual="".join(transport.real_function(source,name) for name in helpers)
        # This original function has a multiline signature; use exact C boundaries.
        actual+=exact_between("static void l3_census_read_attr(","static int l3_census_entry_name(")
        module_types=[]
        for name in ("native_module_definition","usb_module_definition"):
            marker="struct "+name+" {"
            self.assertEqual(source.count(marker),1)
            first=source.index(marker)
            module_types.append(source[first:source.index("};",first)+3])
        previous=self.plan["previous_modules"]
        def definitions(rows,native):
            result=[]
            for r in rows:
                fields=", ".join(json.dumps(v) for v in (r["name"],r["filename"],r["identity"]["sha256"]))
                if native: fields+=", "+str(r["dependency_mask"])+"UL"
                result.append("{"+fields+"}")
            return ",\n".join(result)
        declarations=[]
        names={"usb":("USB","usb"),"qbw":("NATIVE","native"),"mdss":("MDSS","mdss")}
        for segment,(macro,prefix) in names.items():
            rows=self.plan["base_segments"][segment]
            declarations += [
                "#define CONSUMER_"+macro+"_MODULE_COUNT "+str(len(rows)),
                "static const struct "+("usb" if segment=="usb" else "native")+
                    "_module_definition "+prefix+"_modules[]={"+definitions(rows,segment!="usb")+"};",
                "static long "+prefix+"_module_results["+str(len(rows))+"][3];"]
        mdt=next(r for r in previous if r["filename"]=="mdt_loader.ko")
        previous_errors={}
        assignments=[]
        for mode,field,error in (("previous-load-error",1,-22),("previous-close-error",2,-5)):
            ready=0
            changed={}
            for row in previous:
                values=[0,0,0]
                if row["slot"]==mdt["slot"]:
                    values[field]=error
                elif ready & row["dependency_mask"] != row["dependency_mask"]:
                    values=[-125,-125,-125]
                else:
                    ready|=1<<row["slot"]
                if values != [0,0,0]:
                    changed[row["slot"]]=tuple(values)
                    prefix=names[row["segment"]][1]
                    for column,value in enumerate(values):
                        assignments.append('if(equal(mode,"'+mode+'")) '+prefix+
                            "_module_results["+str(row["segment_index"])+"]["+str(column)+"]="+str(value)+";")
            previous_errors[mode]=changed
        header=consumer.native_venus_root_header(self.record,self.plan,self.pin).decode("ascii")
        main=r"""
int main(int argc,char **argv) {
    CHECK(argc==3);
    mode=argv[1];
    load_plan(argv[2]);
AUTHORED_PREVIOUS_RESULTS
    observe_native_venus();
    CHECK(live_fds==0 && opened==closed);
    emit_result();
    return 0;
}
""".replace("AUTHORED_PREVIOUS_RESULTS","\n".join(assignments))
        cpath=self.root/"observer.c";exe=self.root/"observer"
        program=host_prefix+HOST_SYSCALLS+directory_types+census_types+"".join(constants)+actual+\
                "".join(module_types)+header+"\n".join(declarations)+pieces["shared"]+pieces["block"]+main
        cpath.write_text(program)
        compile_result=subprocess.run([cc,"-std=c11","-O2","-Wall","-Wextra","-Werror",str(cpath),"-o",str(exe)],
                                      capture_output=True,timeout=30,check=False)
        self.assertEqual(compile_result.returncode,0,compile_result.stderr.decode("utf-8","replace"))
        modes=("missing","transient","load-error","open-error","close-error",
               "previous-load-error","previous-close-error","duplicate-of","scan-limit",
               "directory-open-error","directory-read-error","directory-close-error",
               "directory-call-limit","attribute-close-error","module-begin-short","finit-no-return",
               "discovery-opaque-non-targets","discovery-opaque-duplicate",
               "discovery-unrepresentable-first","discovery-unrepresentable-after")
        first_new=next(i for i,r in enumerate(self.plan["root_modules"]) if r["previous_index"]<0)
        for mode in modes:
            with self.subTest(mode=mode):
                plan_path=self.root/("syscalls-"+mode+".bin")
                encoded=owned_sysfs(mode,self.plan).encode()
                plan_path.write_bytes(encoded)
                run=subprocess.run([str(exe),mode,str(plan_path)],capture_output=True,timeout=10,check=False)
                self.assertEqual(plan_path.read_bytes(),encoded)
                self.assertEqual(cpath.read_text(),program)
                self.assertEqual(C_SOURCE.read_text(),source)
                # The no-return mode exits inside the authored finit boundary.
                # It does not simulate or claim a real kernel hang.
                self.assertEqual(run.returncode,73 if mode=="finit-no-return" else 0,
                                 run.stderr.decode("utf-8","replace"))
                stats=json.loads(run.stderr)
                counts={key:stats[key] for key in ("opens","loads","closes")}
                self.assertEqual(stats["bytes"],len(run.stdout))
                self.assertLessEqual(stats["max_write"],960)
                self.assertEqual(stats["live_fds"],1 if mode=="finit-no-return" else 0)
                self.assertEqual(stats["opened"]-stats["closed"],stats["live_fds"])
                serial=old_receipts(self.plan,previous_errors.get(mode))+run.stdout
                if mode=="module-begin-short":
                    self.assertEqual(counts,{"opens":0,"loads":0,"closes":0})
                    self.assertFalse(run.stdout.endswith(b"\n"))
                    self.assertNotIn(wire("module_end",index=first_new,open_rc=0,load_rc=0,close_rc=0),run.stdout)
                    with self.assertRaises(ValueError):
                        self.parse(serial)
                    continue
                result=self.parse(serial)
                self.assertFalse(result["probe_result_available"])
                self.assertIsNone(result["probe_errno"])
                if mode=="finit-no-return":
                    self.assertEqual(counts,{"opens":1,"loads":1,"closes":0})
                    self.assertFalse(result["protocol_complete"])
                    self.assertFalse(result["pending_module"]["returned"])
                    for key in ("open_rc","load_rc","close_rc"):
                        self.assertIsNone(result["pending_module"][key])
                    continue
                self.assertTrue(result["protocol_complete"])
                before=result["identity_observations"]["before"]
                after=result["identity_observations"]["after"]
                self.assertFalse(after["expected_driver_observed"])
                # Owner is a separate read of the fixed qcom-venus/module path.
                self.assertTrue(after["driver_module_link_observed"])
                if mode=="discovery-opaque-non-targets":
                    for observed in (before,after):
                        self.assertTrue(observed["unique_complete_of_scan"])
                        self.assertEqual((observed["entries"],observed["errors"],observed["matches"]),(6,0,1))
                    for name in (b"owned unused space",b"owned=unused",b"owned-\xff"):
                        self.assertNotIn(name,run.stdout)
                if mode=="transient":
                    self.assertTrue(before["expected_driver_observed"])
                    self.assertEqual(after["paths"]["driver"]["rc"],-2)
                if mode in ("duplicate-of","scan-limit","directory-open-error",
                            "directory-read-error","directory-close-error","directory-call-limit",
                            "discovery-opaque-duplicate","discovery-unrepresentable-first",
                            "discovery-unrepresentable-after"):
                    for observed in (before,after):
                        self.assertFalse(observed["unique_complete_of_scan"])
                        self.assertEqual(observed["paths"]["of"]["rc"],-125)
                        self.assertEqual(observed["paths"]["driver"]["rc"],-125)
                    if mode.startswith("discovery-unrepresentable-"):
                        for observed in (before,after):
                            self.assertEqual((observed["errors"],observed["read_rc"],observed["eof"]),(1,-22,0))
                            self.assertEqual(observed["matches"],0 if mode.endswith("first") else 1)
                        self.assertNotIn(b"owned!matched",run.stdout)
                        self.assertNotIn(b"authored-venus!matched",run.stdout)
                    elif mode in ("duplicate-of","discovery-opaque-duplicate"):
                        self.assertEqual(after["matches"],2)
                        self.assertEqual(after["eof"],1)
                    elif mode=="scan-limit":
                        self.assertEqual(after["entries"],4096)
                        self.assertEqual(after["read_rc"],-7)
                        self.assertEqual(after["eof"],0)
                    elif mode=="directory-call-limit":
                        self.assertEqual(after["entries"],64)
                        self.assertEqual(after["read_rc"],-7)
                        self.assertEqual(after["eof"],0)
                        self.assertEqual(stats["getdents"],128)
                    elif mode=="directory-open-error":
                        self.assertEqual(after["open_rc"],-13)
                        self.assertEqual(after["read_rc"],-125)
                        self.assertEqual(after["close_rc"],-125)
                    elif mode=="directory-read-error":
                        self.assertEqual(after["read_rc"],-5)
                        self.assertEqual(after["eof"],0)
                    else:
                        self.assertEqual(after["close_rc"],-5)
                        self.assertEqual(after["eof"],1)
                self.assertGreaterEqual(stats["attribute_reads"],8)
                if mode=="attribute-close-error":
                    self.assertEqual((after["init_rc"],after["init_state"]),(-5,-1))
                else:
                    self.assertEqual((after["init_rc"],after["init_state"]),(5,0))
                if mode=="open-error":
                    self.assertGreater(counts["opens"],0)
                    self.assertEqual(counts["loads"],0)
                    self.assertEqual(counts["closes"],0)
                    first=result["root_modules"][first_new]
                    self.assertEqual((first["open_rc"],first["load_rc"],first["close_rc"]),(-13,-125,-125))
                else:
                    self.assertEqual(counts["opens"],counts["loads"])
                    self.assertEqual(counts["loads"],counts["closes"])
                if mode in ("load-error","open-error","close-error","previous-load-error","previous-close-error"):
                    self.assertFalse(result["required_module_receipts_zero"])
                    self.assertEqual(result["root_modules"][-1]["action"],"skip")
                    if mode=="close-error":
                        first=result["root_modules"][first_new]
                        self.assertEqual((first["open_rc"],first["load_rc"],first["close_rc"]),(0,0,-5))
                    if mode.startswith("previous-"):
                        reused=next(r for r in result["root_modules"] if r["filename"]=="mdt_loader.ko")
                        self.assertEqual(reused["action"],"reuse")
                        self.assertFalse(result["ready_mask"] & (1<<mdt["slot"]))
                        self.assertEqual((reused["open_rc"],reused["load_rc"],reused["close_rc"]),
                                         previous_errors[mode][mdt["slot"]])
                else:
                    self.assertEqual(counts["loads"],self.plan["new_module_count"])
                    self.assertTrue(result["required_module_receipts_zero"])


if __name__=="__main__":
    unittest.main(verbosity=2)
