#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Receipt/derivation regressions; these fixtures do not claim an R7 build."""
import ast
import copy
import importlib.util
import json
import os
import re
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("rpmh_rootfs", HERE / "build_rpmh_rootfs.py")
rootfs = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rootfs)
REPO = Path(os.environ.get("TB371FC_R7_TEST_REPO", str(HERE.parents[3])))


def evidence_fixture():
    # Deliberately synthetic identities exercise receipt binding only. No
    # compiler, signature verifier, module or guest is executed by this test.
    r6 = json.loads((REPO / "docs/research/2026-11-26/evidence/tianma-r6-build/build-result.json").read_text())
    names = [name.split("/" + rootfs.R6_RELEASE + "/", 1)[1] for name in r6["modules"]]
    prefix = "modules/lib/modules/" + rootfs.RELEASE + "/"
    pin = {"bytes": 1, "sha256": "0" * 64}
    build = {"passed": True, "kernel_release": rootfs.RELEASE,
        "recipe": {"sha256": rootfs.BUILD_RECIPE_SHA}, "retained_inputs_reverified": True,
        "offline_modules_qualified": True, "old_objects_copied": False, "old_private_key_copied": False,
        "native_hardware_passes_added": 0, "module_count": 84,
        "modules": {prefix + name: dict(pin) for name in names},
        "artifacts": {name: dict(pin) for name in rootfs.ARTIFACTS},
        "module_metadata": {name: {"installed": dict(pin)} for name in rootfs.METADATA}}
    build["artifacts"]["kernel.config"]["sha256"] = rootfs.CONFIG_SHA
    build["artifacts"]["board.dtb"]["sha256"] = rootfs.NATIVE_DTB_SHA
    sig = {"passed": True, "input_snapshot_stable": True, "module_count": 84,
        "public_certificate": {"der_sha256": pin["sha256"]}, "modules": [
            {"path": "lib/modules/" + rootfs.RELEASE + "/" + name, **pin, "passed": True,
             "verified_content_matches": True, "verified_signer_der_sha256": pin["sha256"]} for name in names]}
    abi = {"passed": True, "input_snapshot_stable": True, "module_count": 84,
        "kernel_release": rootfs.RELEASE, "module_symvers": dict(pin), "modules": [
            {"path": name, **pin, "imported_symbol_crcs_match": True, "debug_info_stripped": True} for name in names]}
    return build, sig, abi


class EvidenceTests(unittest.TestCase):
    def test_consistent_receipts_are_bound_to_the_exact_profile(self):
        prefix, names = rootfs.validate_evidence(*evidence_fixture())
        self.assertIn(rootfs.RELEASE, prefix)
        self.assertEqual(len(names), 84)
        self.assertTrue(rootfs.SUPPLIERS <= set(names))

    def test_old_release_cannot_be_relabelled(self):
        b, s, a = evidence_fixture(); b["kernel_release"] = rootfs.R5_RELEASE
        with self.assertRaisesRegex(ValueError, "exact completed R7"):
            rootfs.validate_evidence(b, s, a)

    def test_another_recipe_cannot_claim_qualification(self):
        b, s, a = evidence_fixture(); b["recipe"]["sha256"] = "f" * 64
        with self.assertRaisesRegex(ValueError, "exact completed R7"):
            rootfs.validate_evidence(b, s, a)

    def test_unfinished_build_cannot_construct_a_root(self):
        for field in ("passed", "retained_inputs_reverified", "offline_modules_qualified"):
            b, s, a = evidence_fixture(); b[field] = False
            with self.subTest(field=field), self.assertRaises(ValueError):
                rootfs.validate_evidence(b, s, a)

    def test_signature_certificate_mismatch_is_rejected(self):
        b, s, a = evidence_fixture(); s["public_certificate"]["der_sha256"] = "f" * 64
        with self.assertRaisesRegex(ValueError, "different public certificate"):
            rootfs.validate_evidence(b, s, a)

    def test_signature_and_abi_must_cover_the_same_module_bytes(self):
        b, s, a = evidence_fixture(); s["modules"][0]["sha256"] = "f" * 64
        with self.assertRaisesRegex(ValueError, "signed module bytes"):
            rootfs.validate_evidence(b, s, a)
        b, s, a = evidence_fixture(); a["modules"][0]["sha256"] = "f" * 64
        with self.assertRaisesRegex(ValueError, "ABI module bytes"):
            rootfs.validate_evidence(b, s, a)

    def test_duplicate_receipt_rows_cannot_hide_a_missing_module(self):
        b, s, a = evidence_fixture(); s["modules"][-1] = copy.deepcopy(s["modules"][0])
        with self.assertRaisesRegex(ValueError, "signed module bytes"):
            rootfs.validate_evidence(b, s, a)

    def test_metadata_and_crc_export_sources_are_bound(self):
        b, s, a = evidence_fixture(); b["module_metadata"]["modules.order"]["installed"]["sha256"] = "f" * 64
        with self.assertRaisesRegex(ValueError, "Kbuild metadata"):
            rootfs.validate_evidence(b, s, a)
        b, s, a = evidence_fixture(); a["module_symvers"]["sha256"] = "f" * 64
        with self.assertRaisesRegex(ValueError, "CRC export source"):
            rootfs.validate_evidence(b, s, a)

    def test_old_private_key_or_objects_are_rejected(self):
        for field in ("old_private_key_copied", "old_objects_copied"):
            b, s, a = evidence_fixture(); b[field] = True
            with self.subTest(field=field), self.assertRaises(ValueError):
                rootfs.validate_evidence(b, s, a)


class DependencyTests(unittest.TestCase):
    def test_supplier_closure_expands_dependency_chain(self):
        graph = {name: [] for name in rootfs.SUPPLIERS}
        extra = "kernel/lib/example.ko"
        graph[extra] = []
        graph[sorted(rootfs.SUPPLIERS)[0]] = [extra]
        self.assertEqual(set(rootfs.dependency_closure(graph)), rootfs.SUPPLIERS | {extra})

    def test_missing_supplier_fails_closed(self):
        graph = {name: [] for name in rootfs.SUPPLIERS}
        del graph[sorted(graph)[0]]
        with self.assertRaisesRegex(ValueError, "supplier absent"):
            rootfs.dependency_closure(graph)

    def test_foreign_missing_and_duplicate_dependency_rows_fail(self):
        for raw in (b"a.ko: foreign.ko\n", b"a.ko: b.ko b.ko\nb.ko:\n",
                    b"a.ko:\na.ko:\nb.ko:\n", b"a.ko:\n"):
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                rootfs.dependency_graph(raw, {"a.ko", "b.ko"})


class DerivationTests(unittest.TestCase):
    def test_actual_frozen_sources_derive_without_weakening_acceptance(self):
        stage = rootfs.load_module(REPO / "scripts/research/rootfs/stage_r5_fedora.py", "stage_r5_fedora")
        materializer = rootfs.load_module(REPO / "scripts/research/rootfs/materialize_r5_fedora_recipe.py", "test_r5_materializer")
        before = {name: rootfs.identity(REPO / name) for name in rootfs.FROZEN}
        with tempfile.TemporaryDirectory() as name:
            directory = Path(name)
            derived = rootfs.derive_recipe(REPO, directory / "template", directory / "recipe", materializer, stage)
            self.assertEqual(derived["changed_from_r5_template"], ["assemble_system.py", "boot_system_vm.py", "early_initramfs.py",
                "guest_transient_worker.py", "guest_verify_system.py", "system_common.py", "transient_protocol.py"])
            for file in derived["byte_identical_acceptance_sources"]:
                self.assertEqual((directory / "template" / file).read_bytes(), (directory / "recipe" / file).read_bytes())
            # The R7 failure path may close its evidence filesystem, but all
            # serial/behavior gates and final pass predicates stay unchanged.
            def functions(text, excluded=()):
                return {node.name: ast.dump(node, include_attributes=False)
                        for node in ast.parse(text).body
                        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
                        and node.name not in excluded}

            def pass_assignments(text):
                return [ast.dump(node, include_attributes=False)
                        for node in ast.walk(ast.parse(text))
                        if isinstance(node, ast.Assign) and any(
                            isinstance(target, ast.Subscript)
                            and isinstance(target.value, ast.Name)
                            and target.value.id == "record"
                            and isinstance(target.slice, ast.Constant)
                            and target.slice.value == "passed"
                            for target in node.targets)]

            original_boot = (directory / "template/boot_system_vm.py").read_text()
            repaired_boot = (directory / "recipe/boot_system_vm.py").read_text()
            expected_boot = rootfs.once(original_boot,
                "properties['RuntimeMaxUSec'] == '8s'", "properties['RuntimeMaxUSec'] == '15s'")
            self.assertEqual(functions(expected_boot, ("main",)), functions(repaired_boot, ("main",)))
            self.assertEqual(pass_assignments(original_boot), pass_assignments(repaired_boot))
            self.assertTrue(pass_assignments(original_boot))
            original_guest = (directory / "template/guest_verify_system.py").read_text().replace(
                "profile['root_label'] == 'tb371fc-r5-f45'",
                "profile['root_label'] == '" + rootfs.LABEL + "'")
            self.assertEqual(functions(original_guest), functions(
                (directory / "recipe/guest_verify_system.py").read_text()))
            self.assertEqual(set(derived["failure_shutdown_derivation"]["derived"]),
                             {"boot_system_vm.py", "guest_verify_system.py"})
            worker = (directory / "recipe/guest_transient_worker.py").read_text()
            self.assertEqual(worker.count(rootfs.RELEASE), 2)
            self.assertNotIn(rootfs.R5_RELEASE, worker)
            self.assertIn(rootfs.PROFILE, worker)
            self.assertIn(rootfs.LABEL, worker)
            early = (directory / "recipe/early_initramfs.py").read_text()
            self.assertIn("'--add-drivers'", early)
            for module in rootfs.SUPPLIERS:
                self.assertIn(Path(module).stem, early)
            # Execute the actual derived cleanup suffix with a unit disappearing
            # between the initial query and StopUnit, plus the failed live-unit case.
            protocol_path = directory / "recipe/transient_protocol.py"
            protocol = rootfs.load_module(protocol_path, "r7_cleanup_behavior")
            syntax = ast.parse(protocol_path.read_text())
            # The host observer must enforce the same exact runtime policy as
            # the actual derived protocol, including rejection of the old 8s.
            runtime = next(node.value.rsplit("=", 1)[1] for node in ast.walk(syntax)
                           if isinstance(node, ast.Constant) and isinstance(node.value, str)
                           and node.value.startswith("--property=RuntimeMaxSec="))
            self.assertEqual(runtime, "15s")
            host = next(node for node in ast.parse(repaired_boot).body
                        if isinstance(node, ast.FunctionDef) and node.name == "descriptor_route_matches")
            context, profile_sha = "system_u:system_r:sysadm_t:s0", "b" * 64
            scope = {"re": re, "MANAGEMENT_CONTEXT": context}
            exec(compile(ast.Module(body=[host], type_ignores=[]), "derived-host-comparator", "exec"), scope)
            unit = "tb371fc-r4f-pids-proof.service"
            worker = {"selinux_context": context, "observed_while_waiting_for_go": True,
                      "pid": 42, "starttime_ticks": 1, "cgroup": "0::/system.slice/" + unit,
                      "argv": ["/usr/bin/python3", "/usr/libexec/tb371fc-r4f-worker.py", "pids",
                               "--nonce", "a" * 32, "--profile-sha256", profile_sha], "descriptors": {}}
            proof = {"creator": {"selinux_context": context}, "actual_worker": worker,
                     "actual_client": {"selinux_context": context, "pid": 43, "starttime_ticks": 2,
                                       "observed_while_worker_waiting_for_go": True},
                     "worker_premise_verified_by_actual_readback": True, "installed_worker_sha256": "c" * 64,
                     "unit_properties": {"MainPID": "42", "ControlGroup": "/system.slice/" + unit,
                                         "SELinuxContext": context, "RuntimeMaxUSec": runtime,
                                         "RestrictFileSystems": "~", "TasksMax": "3"}, "forwarded": {}}
            for fd in range(3):
                inode = 100 + fd
                item = {"creator_context": context, "inode_selinux_context": context,
                        "mode": 0o010600, "access_mode": int(fd != 0), "flags": int(fd != 0),
                        "device": 1, "inode": inode}
                proof["forwarded"][str(fd)] = item
                worker["descriptors"][str(fd)] = {**item, "target": "pipe:[" + str(inode) + "]"}
            for actual, expected in ((runtime, True), ("8s", False), ("16s", False), ("", False)):
                with self.subTest(host_runtime=actual):
                    proof["unit_properties"]["RuntimeMaxUSec"] = actual
                    self.assertIs(scope["descriptor_route_matches"](
                        proof, "pids", "~", {"transient_worker_sha256": "c" * 64}, profile_sha), expected)
            operation = next(node for node in syntax.body
                             if isinstance(node, ast.FunctionDef) and node.name == "run_transient")
            final = next(node for node in operation.body if isinstance(node, ast.Try)).finalbody
            body = final[-1].body
            start = next(i for i, node in enumerate(body) if isinstance(node, ast.Assign)
                         and any(isinstance(target, ast.Name) and target.id == "state"
                                 for target in node.targets))
            cleanup = compile(ast.Module(body=body[start:], type_ignores=[]), str(protocol_path), "exec")
            cases = [
                ("collected during stop", 5, ["loaded", "not-found"], False, None, ""),
                ("still loaded after failed stop", 5, ["loaded", "loaded"], False,
                 RuntimeError, "could not be stopped"),
                ("prior failure survives cleanup", 5, ["loaded", "not-found"], True,
                 LookupError, "original probe failure"),
                ("successful stop still requires collection", 0, ["loaded", "loaded"], False,
                 RuntimeError, "was not collected"),
            ]
            for label, stop_code, states, prior_failure, error, message in cases:
                with self.subTest(cleanup=label):
                    reads, clock = iter(states), iter([0.0, 5.0])
                    scope = {"name": "owned.service", "require": protocol.require,
                             "show_unit": lambda *a, **k: {"LoadState": next(reads, states[-1])},
                             "subprocess": SimpleNamespace(run=lambda *a, **k:
                                                           SimpleNamespace(returncode=stop_code)),
                             "time": SimpleNamespace(monotonic=lambda: next(clock, 5.0),
                                                     sleep=lambda unused: None)}
                    def finish():
                        try:
                            if prior_failure:
                                raise LookupError("original probe failure")
                        finally:
                            exec(cleanup, scope)
                    if error:
                        with self.assertRaisesRegex(error, message):
                            finish()
                    else:
                        finish()
            # Run the derived deadline guards around the real single-query/GO
            # statements: available time can end at either enclosing deadline.
            def assigns(node, name):
                return isinstance(node, ast.Assign) and any(
                    isinstance(target, ast.Name) and target.id == name for target in node.targets)
            ready = next(node.body for node in ast.walk(operation) if isinstance(node, ast.If)
                         and any(assigns(child, "qualification_deadline") for child in node.body))
            positions = {target.id: i for i, node in enumerate(ready) if isinstance(node, ast.Assign)
                         for target in node.targets if isinstance(target, ast.Name)}
            timed = (ready[positions["observation_started"]:positions["worker_observation"]]
                     + ready[positions["query_remaining"]:positions["expected_restriction"]]
                     + ready[positions["qualification_finished"]:positions["go_sent"] + 1])
            qualification = compile(ast.Module(body=timed, type_ignores=[]), str(protocol_path), "exec")
            for label, deadline, times, query_timeout, failed in [
                ("qualification bound", 20.0, [3.0, 4.0, 7.9], 4.0, False),
                ("operation bound", 20.0, [18.0, 18.5, 19.9], 1.5, False),
                ("already expired", 20.0, [3.0, 8.0], None, True),
                ("query returned at deadline", 20.0, [3.0, 4.0, 8.0], 4.0, True),
            ]:
                with self.subTest(qualification=label):
                    clock, queries, sent = iter(times), [], []
                    def query(*args, **kwargs):
                        queries.append(kwargs["timeout"])
                        return {}
                    scope = {"name": "owned.service", "mode": "noop", "nonce": "a" * 32,
                             "started": 0.0, "deadline": deadline, "stdin_write": 7, "go_sent": False,
                             "require": protocol.require, "show_unit": query,
                             "time": SimpleNamespace(monotonic=lambda: next(clock)),
                             "progress": lambda *args: None, "close_owned": lambda fd: None,
                             "os": SimpleNamespace(write=lambda fd, raw: sent.append(raw) or len(raw))}
                    if failed:
                        with self.assertRaisesRegex(RuntimeError, "worker GO budget"):
                            exec(qualification, scope)
                    else:
                        exec(qualification, scope)
                    self.assertEqual(len(queries), 0 if query_timeout is None else 1)
                    if queries:
                        self.assertAlmostEqual(queries[0], query_timeout)
                    self.assertEqual(scope["go_sent"], not failed)
                    self.assertEqual(len(sent), int(not failed))
            worker_module = rootfs.load_module(directory / "recipe/guest_transient_worker.py", "r7_go_deadline")
            worker_module.select = SimpleNamespace(select=lambda *args: ([0], [], []))
            worker_module.os = SimpleNamespace(read=lambda *args: b"GO " + b"a" * 32 + b"\n")
            for finish in (5.9, 6.0):
                with self.subTest(worker_go_finish=finish):
                    clock = iter([0.0, 0.1, finish])
                    worker_module.time = SimpleNamespace(monotonic=lambda: next(clock))
                    if finish == 6.0:
                        with self.assertRaisesRegex(RuntimeError, "GO input deadline"):
                            worker_module.await_go("a" * 32)
                    else:
                        worker_module.await_go("a" * 32)
            active = next(node for node in operation.body if isinstance(node, ast.Try)).body
            wait_index = next(i for i, node in enumerate(active) if isinstance(node, ast.Expr)
                              and isinstance(node.value, ast.Call)
                              and isinstance(node.value.func, ast.Attribute)
                              and isinstance(node.value.func.value, ast.Name)
                              and node.value.func.value.id == "child" and node.value.func.attr == "wait")
            final_bound = compile(ast.Module(body=active[wait_index - 2:wait_index + 2],
                                             type_ignores=[]), str(protocol_path), "exec")
            for finish in (19.9, 20.0):
                with self.subTest(operation_finish=finish):
                    clock, waits = iter([19.5, finish]), []
                    scope = {"deadline": 20.0, "require": protocol.require,
                             "time": SimpleNamespace(monotonic=lambda: next(clock)),
                             "child": SimpleNamespace(wait=lambda **kwargs: waits.append(kwargs["timeout"]))}
                    if finish == 20.0:
                        with self.assertRaisesRegex(RuntimeError, "20s deadline"):
                            exec(final_bound, scope)
                    else:
                        exec(final_bound, scope)
                    self.assertEqual(waits, [0.5])
            for file in derived["derived"]:
                if file.endswith(".py"):
                    compile((directory / "recipe" / file).read_bytes(), file, "exec")
        self.assertEqual(before, {name: rootfs.identity(REPO / name) for name in rootfs.FROZEN})

    def test_derivation_anchor_changes_fail_instead_of_guessing(self):
        for text in ("missing", "old old"):
            with self.assertRaisesRegex(ValueError, "anchor differs"):
                rootfs.once(text, "old", "new")


if __name__ == "__main__":
    unittest.main()
