#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Receipt/derivation regressions; these fixtures do not claim an R7 build."""
import ast
import copy
import importlib.util
import json
import os
import re
import stat
import subprocess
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


class TransientDeadlineTests(unittest.TestCase):
    """Execute the derived READY path with a controlled clock and query transport.

    The real property parser, property checks and GO gate run unchanged. These
    fixtures establish deadline behavior only, not a guest or security pass.
    """

    @classmethod
    def setUpClass(cls):
        cls.temporary = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.temporary.cleanup)
        directory = Path(cls.temporary.name)
        stage = rootfs.load_module(REPO / "scripts/research/rootfs/stage_r5_fedora.py", "stage_r5_fedora")
        materializer = rootfs.load_module(REPO / "scripts/research/rootfs/materialize_r5_fedora_recipe.py",
                                        "deadline_r5_materializer")
        rootfs.derive_recipe(REPO, directory / "template", directory / "recipe", materializer, stage)
        path = directory / "recipe/transient_protocol.py"
        cls.protocol = rootfs.load_module(path, "r7_deadline_behavior")
        operation = next(node for node in ast.parse(path.read_text()).body
                         if isinstance(node, ast.FunctionDef) and node.name == "run_transient")
        ready = next(node for node in ast.walk(operation)
                     if isinstance(node, ast.If) and ast.unparse(node.test) == "line.startswith(READY)")
        start = next(i for i, node in enumerate(ready.body)
                     if isinstance(node, ast.Assign) and any(
                         isinstance(target, ast.Name) and target.id == "observation_started"
                         for target in node.targets))
        cls.qualify = compile(ast.Module(body=ready.body[start:], type_ignores=[]), str(path), "exec")

    def exercise(self, *, observation=0.2, query=0.0, deadline=20.0,
                 after_query=0.0, return_late=False, changed_property=None):
        self.now, self.queries, self.writes = 10.0, [], []
        name, pid = self.protocol.UNITS['proc-read'], 501
        fields = {'MainPID': str(pid), 'ControlGroup': '/system.slice/' + name,
                  'SELinuxContext': self.protocol.CONTEXT, 'RestrictFileSystems': '~proc',
                  'TasksMax': '128', 'RuntimeMaxUSec': '15s'}
        if changed_property is not None:
            fields.update(changed_property)

        def observe(*args):
            self.now += observation
            return {'pid': pid, 'starttime_ticks': 22}

        def context(observed_pid):
            if observed_pid == pid:
                self.now += after_query
            return self.protocol.CONTEXT

        def query_unit(argv, **kwargs):
            self.assertEqual(argv, ['/usr/bin/systemctl', 'show', '--no-pager',
                '--property=MainPID,ControlGroup,SELinuxContext,RestrictFileSystems,TasksMax,RuntimeMaxUSec', name])
            self.queries.append(kwargs['timeout'])
            self.now += query
            if not return_late and query > kwargs['timeout']:
                self.query_timeout = subprocess.TimeoutExpired(argv, kwargs['timeout'])
                raise self.query_timeout
            return SimpleNamespace(returncode=0, stderr=b'',
                stdout=''.join(key + '=' + value + '\n' for key, value in fields.items()).encode())

        def write(fd, data):
            self.assertEqual(fd, 42)
            self.writes.append(data)
            return len(data)

        scope = {'time': SimpleNamespace(monotonic=lambda: self.now), 'deadline': deadline,
                 'started': 0.0,
                 'observe_worker': observe, 'ready': {}, 'mode': 'proc-read',
                 'nonce': 'a' * 32, 'profile_sha256': 'b' * 64, 'argv': [], 'forwarded': {},
                 'context': context, 'process_start': lambda unused: 22,
                 'child': SimpleNamespace(pid=77), 'CONTEXT': self.protocol.CONTEXT,
                 'require': self.protocol.require, 'name': name,
                 'show_unit': self.protocol.show_unit, 'properties': ['RestrictFileSystems=~proc'],
                 'os': SimpleNamespace(write=write), 'stdin_write': 42,
                 'close_owned': lambda unused: None, 'progress': lambda *args: None,
                 'creator': {}, 'route': {}, 'go_sent': False}
        saved = self.protocol.subprocess
        self.protocol.subprocess = SimpleNamespace(run=query_unit)
        try:
            exec(self.qualify, scope)
        finally:
            self.protocol.subprocess = saved
            self.scope = scope

    def test_query_can_use_existing_qualification_time_beyond_1_5_seconds(self):
        self.exercise(query=1.6)
        self.assertAlmostEqual(self.queries[0], 4.8)
        self.assertEqual(self.writes, [('GO ' + 'a' * 32 + '\n').encode()])
        self.assertTrue(self.scope['go_sent'])

    def test_worker_observation_consumes_budget_without_refreshing_it(self):
        self.exercise(observation=4.5, query=0.3)
        self.assertAlmostEqual(self.queries[0], 0.5)
        self.assertAlmostEqual(self.scope['qualification_deadline'], 15.0)
        self.assertTrue(self.scope['go_sent'])

    def test_whole_operation_deadline_limits_query_and_go(self):
        self.exercise(deadline=10.9, query=0.3)
        self.assertAlmostEqual(self.queries[0], 0.7)
        self.assertAlmostEqual(self.scope['qualification_deadline'], 10.9)
        with self.assertRaisesRegex(RuntimeError, 'worker GO budget'):
            self.exercise(deadline=10.9, query=0.8, return_late=True)
        self.assertFalse(self.writes)

    def test_expired_qualification_never_queries_or_sends_go(self):
        for observation, deadline in ((5.0, 20.0), (5.1, 20.0), (0.4, 10.3)):
            with self.subTest(observation=observation, deadline=deadline):
                with self.assertRaisesRegex(RuntimeError, 'worker GO budget'):
                    self.exercise(observation=observation, deadline=deadline)
                self.assertEqual(self.queries, [])
                self.assertEqual(self.writes, [])

    def test_late_query_or_final_identity_read_cannot_authorize_go(self):
        for query, after_query in ((4.8, 0.0), (4.9, 0.0), (1.6, 3.3)):
            with self.subTest(query=query, after_query=after_query):
                with self.assertRaisesRegex(RuntimeError, 'worker GO budget'):
                    self.exercise(query=query, after_query=after_query, return_late=True)
                self.assertEqual(len(self.queries), 1)
                self.assertEqual(self.writes, [])
                self.assertFalse(self.scope['go_sent'])

    def test_real_query_timeout_is_propagated_without_retry_or_go(self):
        with self.assertRaises(subprocess.TimeoutExpired) as caught:
            self.exercise(query=5.0)
        self.assertIs(caught.exception, self.query_timeout)
        self.assertAlmostEqual(caught.exception.timeout, 4.8)
        self.assertEqual(len(self.queries), 1)
        self.assertEqual(self.writes, [])

    def test_actual_property_mismatch_still_rejects_before_go(self):
        for changed in ({'RuntimeMaxUSec': '8s'}, {'RuntimeMaxUSec': '12s'},
                        {'MainPID': '502'}, {'RestrictFileSystems': '~'}):
            with self.subTest(changed=changed):
                with self.assertRaisesRegex(RuntimeError, 'actual unit properties'):
                    self.exercise(query=1.6, changed_property=changed)
                self.assertEqual(len(self.queries), 1)
                self.assertEqual(self.writes, [])


class TransientRuntimePolicyTests(unittest.TestCase):
    """Check the actual derived host gate against the protocol and source pins.

    The proof inputs below are synthetic descriptor observations. Deriving and
    executing their validators does not establish a live guest/security pass.
    """

    @classmethod
    def setUpClass(cls):
        cls.temporary = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.temporary.cleanup)
        directory = Path(cls.temporary.name)
        stage = rootfs.load_module(REPO / "scripts/research/rootfs/stage_r5_fedora.py", "stage_r5_fedora")
        materializer = rootfs.load_module(REPO / "scripts/research/rootfs/materialize_r5_fedora_recipe.py",
                                        "runtime_policy_r5_materializer")
        cls.variants = {}
        portable = {"path": "/work/r7-native-initramfs-cf805-01/bootstrap-build-01/early-init",
                    "sha256": "f454b8b3eeaa86d13396ca82b9e1d618741849c2e57e2b35ba2aa2c4a07f925c",
                    "marker": "TB371FC_EARLY_SELINUX_PORTABLE_V1"}
        for name, binding in (("legacy", None), ("portable", portable)):
            recipe = directory / (name + "-recipe")
            derivation = rootfs.derive_recipe(REPO, directory / (name + "-template"),
                                             recipe, materializer, stage, binding)
            syntax = ast.parse((recipe / "boot_system_vm.py").read_text())
            descriptor = next(node for node in syntax.body if isinstance(node, ast.FunctionDef)
                              and node.name == "descriptor_route_matches")
            scope = {"re": re, "MANAGEMENT_CONTEXT": "system_u:system_r:sysadm_t:s0"}
            exec(compile(ast.Module(body=[descriptor], type_ignores=[]),
                         str(recipe / "boot_system_vm.py"), "exec"), scope)
            protocol = ast.parse((recipe / "transient_protocol.py").read_text())
            runtime_args = [node.value for node in ast.walk(protocol) if isinstance(node, ast.Constant)
                            and isinstance(node.value, str)
                            and node.value.startswith("--property=RuntimeMaxSec=")]
            cls.variants[name] = {"recipe": recipe, "derivation": derivation,
                                  "gate": scope["descriptor_route_matches"], "runtime_args": runtime_args}

    def proof(self, mode, restriction, runtime, worker_sha):
        context, profile_sha = "system_u:system_r:sysadm_t:s0", "b" * 64
        units = {"noop": "tb371fc-r4f-bus-proof.service", "pids": "tb371fc-r4f-pids-proof.service",
                 "proc-read": "tb371fc-r4f-fs-proof.service"}
        forwarded, descriptors = {}, {}
        for fd in ("0", "1", "2"):
            direction, inode = (0 if fd == "0" else 1), 100 + int(fd)
            common = {"inode_selinux_context": context, "mode": 0o010600,
                      "access_mode": direction, "flags": direction, "device": 1, "inode": inode}
            forwarded[fd] = {**common, "creator_context": context}
            descriptors[fd] = {**common, "target": "pipe:[" + str(inode) + "]"}
        return {"creator": {"selinux_context": context}, "forwarded": forwarded,
                "actual_client": {"pid": 77, "starttime_ticks": 21, "selinux_context": context,
                                  "observed_while_worker_waiting_for_go": True},
                "actual_worker": {"pid": 501, "starttime_ticks": 22, "selinux_context": context,
                    "observed_while_waiting_for_go": True, "cgroup": "0::/system.slice/" + units[mode],
                    "argv": ["/usr/bin/python3", "/usr/libexec/tb371fc-r4f-worker.py", mode,
                             "--nonce", "a" * 32, "--profile-sha256", profile_sha],
                    "descriptors": descriptors},
                "worker_premise_verified_by_actual_readback": True, "installed_worker_sha256": worker_sha,
                "unit_properties": {"MainPID": "501", "ControlGroup": "/system.slice/" + units[mode],
                    "SELinuxContext": context, "RuntimeMaxUSec": runtime,
                    "RestrictFileSystems": restriction, "TasksMax": "3" if mode == "pids" else "128"}}

    def test_protocol_runtime_is_enforced_by_both_generated_host_gates(self):
        for variant, data in self.variants.items():
            self.assertEqual(data["runtime_args"], ["--property=RuntimeMaxSec=15s"])
            runtime = data["runtime_args"][0].split("=", 2)[2]
            worker_sha = data["derivation"]["derived"]["guest_transient_worker.py"]["sha256"]
            for mode, restriction in (("noop", ""), ("pids", ""), ("proc-read", ""), ("proc-read", "~proc")):
                with self.subTest(variant=variant, mode=mode, restriction=restriction):
                    proof = self.proof(mode, restriction, runtime, worker_sha)
                    gate = lambda value: data["gate"](value, mode, restriction,
                                                     {"transient_worker_sha256": worker_sha}, "b" * 64)
                    self.assertTrue(gate(proof))
                    for invalid in ("8s", "14s", "16s", "infinity", "15000000", 15, None):
                        bad = copy.deepcopy(proof)
                        bad["unit_properties"]["RuntimeMaxUSec"] = invalid
                        self.assertFalse(gate(bad), (variant, mode, invalid))
                    for field, invalid in (("MainPID", "502"), ("ControlGroup", "/different"),
                                           ("SELinuxContext", "system_u:system_r:init_t:s0"),
                                           ("RestrictFileSystems", "wrong")):
                        bad = copy.deepcopy(proof); bad["unit_properties"][field] = invalid
                        self.assertFalse(gate(bad), field)
                    if mode == "pids":
                        bad = copy.deepcopy(proof); bad["unit_properties"]["TasksMax"] = "128"
                        self.assertFalse(gate(bad))
                    for field in ("RuntimeMaxUSec", "MainPID", "ControlGroup", "SELinuxContext",
                                  "RestrictFileSystems"):
                        bad = copy.deepcopy(proof); del bad["unit_properties"][field]
                        self.assertFalse(gate(bad), field)
                    bad = copy.deepcopy(proof); bad["actual_worker"]["descriptors"]["1"]["inode"] += 1
                    self.assertFalse(gate(bad))
                    bad = copy.deepcopy(proof); bad["worker_premise_verified_by_actual_readback"] = False
                    self.assertFalse(gate(bad))

    def test_driver_checkpoints_and_consumer_pins_bind_both_variants(self):
        def constants(path):
            return {node.targets[0].id: ast.literal_eval(node.value)
                    for node in ast.parse(path.read_text()).body
                    if isinstance(node, ast.Assign) and len(node.targets) == 1
                    and isinstance(node.targets[0], ast.Name) and isinstance(node.value, ast.Constant)}

        wrapper_path = HERE / "run_rpmh_generic_vm.py"
        wrapper, native = constants(wrapper_path), constants(HERE.parents[1] / "second_stage_r7_inputs.py")
        constructor_sha = rootfs.identity(HERE / "build_rpmh_rootfs.py")["sha256"]
        self.assertEqual(wrapper["CONSTRUCTOR_SHA"], constructor_sha)
        self.assertEqual(native["CURRENT_CONSTRUCTOR_SHA"], constructor_sha)
        self.assertEqual(native["CURRENT_GENERIC_VM_WRAPPER_SHA"], rootfs.identity(wrapper_path)["sha256"])
        self.assertEqual(native["CONSTRUCTOR_SHA"], "f0fa557a216ae8d08ee4edfb1d2580bbdf13243eeda59b7fa0e2562c84799ce1")
        self.assertEqual(native["GENERIC_VM_WRAPPER_SHA"], "7ef6d7e12f904b79f87d9365f7a6230428c1552c03d548043f78387762e8172a")
        legacy_id = rootfs.identity(self.variants["legacy"]["recipe"] / "boot_system_vm.py")
        for name, wrapper_pin, native_pin in (("legacy", "DRIVER_SHA", "GENERIC_VM_DRIVER_SHA"),
                                              ("portable", "PORTABLE_DRIVER_SHA", "PORTABLE_VM_DRIVER_SHA")):
            with self.subTest(variant=name):
                data = self.variants[name]
                actual = rootfs.identity(data["recipe"] / "boot_system_vm.py")
                self.assertEqual(actual["sha256"], wrapper[wrapper_pin])
                self.assertEqual(actual["sha256"], native[native_pin])
                self.assertEqual(actual, {key: data["derivation"]["derived"]["boot_system_vm.py"][key]
                                          for key in ("bytes", "sha256")})
                policy = data["derivation"]["transient_runtime_derivation"]
                shutdown = data["derivation"]["failure_shutdown_derivation"]
                self.assertEqual(policy["unit_runtime_max"], "15s")
                self.assertEqual(policy["base"]["boot_system_vm.py"], shutdown["derived"]["boot_system_vm.py"])
                self.assertEqual(policy["base"]["boot_system_vm.py"]["sha256"],
                                 "1843945b757fafd2c3d50753886faa21b13a0aced0f3a4bd894645be4bf038da")
                self.assertEqual(policy["derived"]["boot_system_vm.py"], legacy_id)


class NativeConsoleTests(unittest.TestCase):
    @staticmethod
    def receipts():
        b, s, a = evidence_fixture()
        builtin = set(rootfs.NATIVE_CONSOLE_BUILTINS)
        b['modules'] = {name: value for name, value in b['modules'].items()
                        if name.split('/' + rootfs.RELEASE + '/', 1)[1] not in builtin}
        s['modules'] = [row for row in s['modules'] if row['path'].split('/' + rootfs.RELEASE + '/', 1)[1] not in builtin]
        a['modules'] = [row for row in a['modules'] if row['path'] not in builtin]
        for value in (b, s, a):
            value['module_count'] = 80
        b['recipe']['sha256'] = rootfs.CURRENT_BUILD_RECIPE_SHA
        b['artifacts']['kernel.config']['sha256'] = rootfs.NATIVE_CONSOLE_CONFIG_SHA
        b.update(construction_profile=rootfs.NATIVE_CONSOLE_PROFILE,
                 native_console_providers_builtin=True, native_debug_uart_dtb_enabled=False,
                 newly_builtin_modules=list(rootfs.NATIVE_CONSOLE_BUILTINS),
                 native_display_suppliers_builtin=False, newly_enabled_builtin_modules=[],
                 inputs={'native_console_fragment': dict(rootfs.NATIVE_CONSOLE_FRAGMENT)})
        return b, s, a

    def test_exact_80_module_profile_and_separate_legacy_path(self):
        b, s, a = self.receipts()
        prefix, names = rootfs.validate_evidence(b, s, a, native_console=True)
        self.assertEqual(len(names), 80)
        self.assertFalse(set(names) & set(rootfs.NATIVE_CONSOLE_BUILTINS))
        with self.assertRaises(ValueError):
            rootfs.validate_evidence(b, s, a)
        with self.assertRaises(ValueError):
            rootfs.validate_evidence(*evidence_fixture(), native_console=True)
        for value in (1, 'true', None):
            with self.subTest(value=value), self.assertRaises(ValueError):
                rootfs.validate_evidence(b, s, a, native_console=value)

    def test_native_receipt_cannot_drop_a_module_or_reuse_old_builder(self):
        for kind in ('old-recipe', 'missing-builtin', 'config', 'signature', 'module-count', 'path-swap'):
            b, s, a = self.receipts()
            if kind == 'old-recipe': b['recipe']['sha256'] = rootfs.BUILD_RECIPE_SHA
            elif kind == 'missing-builtin': b['newly_builtin_modules'].pop()
            elif kind == 'config': b['artifacts']['kernel.config']['sha256'] = rootfs.CONFIG_SHA
            elif kind == 'signature': s['passed'] = False
            elif kind == 'module-count': a['module_count'] = 84
            else:
                old = next(iter(b['modules'])); value = b['modules'].pop(old)
                b['modules'][old + '.foreign'] = value
            with self.subTest(kind=kind), self.assertRaises(ValueError):
                rootfs.validate_evidence(b, s, a, native_console=True)

    def test_native_initramfs_requires_only_remaining_loadable_suppliers(self):
        regulator = 'kernel/drivers/regulator/qcom-rpmh-regulator.ko'
        self.assertEqual(rootfs.dependency_closure({regulator: []}, native_console=True), [regulator])
        with self.assertRaises(ValueError):
            rootfs.dependency_closure({}, native_console=True)
        stage = rootfs.load_module(REPO / 'scripts/research/rootfs/stage_r5_fedora.py', 'stage_r5_fedora')
        materializer = rootfs.load_module(REPO / 'scripts/research/rootfs/materialize_r5_fedora_recipe.py', 'native_materializer')
        with tempfile.TemporaryDirectory() as name:
            work = Path(name)
            rootfs.derive_recipe(REPO, work / 'template', work / 'recipe', materializer, stage, native_console=True)
            early = (work / 'recipe/early_initramfs.py').read_text()
            self.assertIn("'--add-drivers', 'qcom-rpmh-regulator'", early)
            self.assertEqual(rootfs.identity(work / 'recipe/boot_system_vm.py')['sha256'],
                             'bdef52c3de59c4cb134560001b949db7cd82f92dd365cfb5da7f48db1ce950e8')

    def test_probe_is_pinned_and_installed_before_vm_with_opt_in(self):
        stage = rootfs.load_module(REPO / 'scripts/research/rootfs/stage_r5_fedora.py', 'stage_r5_fedora')
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            record = rootfs.install_native_probe(REPO, root, stage)
            self.assertEqual(record['commandline_opt_in'], 'tb371fc.native-verify=1')
            self.assertFalse(record['automatic_generic_execution'])
            self.assertTrue(record['installed_before_generic_vm'])
            unit = (root / rootfs.NATIVE_PROBE_UNIT.lstrip('/')).read_text()
            self.assertEqual(unit.count('ConditionKernelCommandLine=tb371fc.native-verify=1\n'), 1)
            self.assertEqual(os.readlink(root / rootfs.NATIVE_PROBE_LINK), rootfs.NATIVE_PROBE_UNIT)
            with self.assertRaisesRegex(ValueError, 'already exists'):
                rootfs.install_native_probe(REPO, root, stage)

    def test_probe_source_modes_do_not_change_required_installation_mode(self):
        stage = rootfs.load_module(REPO / 'scripts/research/rootfs/stage_r5_fedora.py', 'stage_r5_fedora')
        for source_mode in (0o664, 0o600):
            with self.subTest(source_mode=oct(source_mode)), tempfile.TemporaryDirectory() as name:
                fixture, root = Path(name) / 'repo', Path(name) / 'root'
                root.mkdir()
                for basename, spec in rootfs.NATIVE_PROBE_FILES.items():
                    source = fixture / rootfs.NATIVE_PROBE_SOURCE_DIR / basename
                    source.parent.mkdir(parents=True, exist_ok=True)
                    source.write_bytes((REPO / rootfs.NATIVE_PROBE_SOURCE_DIR / basename).read_bytes())
                    source.chmod(source_mode)
                result = rootfs.install_native_probe(fixture, root, stage)
                for basename, spec in rootfs.NATIVE_PROBE_FILES.items():
                    source = fixture / rootfs.NATIVE_PROBE_SOURCE_DIR / basename
                    target = root / spec['target']
                    expected = {key: spec[key] for key in ('bytes', 'sha256')}
                    self.assertEqual(rootfs.identity(source), expected)
                    self.assertEqual(stat.S_IMODE(source.stat().st_mode), source_mode)
                    self.assertEqual(stage.identity(target), {**expected, 'mode': 0o644})
                    self.assertEqual(result['files'][spec['target']], {**expected, 'mode': 0o644})

    def test_probe_source_mode_handling_still_rejects_changed_payload(self):
        stage = rootfs.load_module(REPO / 'scripts/research/rootfs/stage_r5_fedora.py', 'stage_r5_fedora')
        for when in ('before-pin', 'after-pin'):
            with self.subTest(when=when), tempfile.TemporaryDirectory() as name:
                fixture, root = Path(name) / 'repo', Path(name) / 'root'
                root.mkdir()
                basename, spec = next(iter(rootfs.NATIVE_PROBE_FILES.items()))
                source = fixture / rootfs.NATIVE_PROBE_SOURCE_DIR / basename
                source.parent.mkdir(parents=True)
                raw = (REPO / rootfs.NATIVE_PROBE_SOURCE_DIR / basename).read_bytes()
                source.write_bytes(raw + b'\n# changed\n' if when == 'before-pin' else raw)
                source.chmod(0o664)
                def changed_identity(path):
                    path.write_bytes(raw + b'\n# changed after pin\n')
                    return stage.identity(path)
                reader = stage if when == 'before-pin' else SimpleNamespace(
                    under=stage.under, identity=changed_identity, copy_exact=stage.copy_exact)
                with self.assertRaises(ValueError):
                    rootfs.install_native_probe(fixture, root, reader)
                self.assertFalse((root / spec['target']).exists())

    def test_probe_requires_all_eight_online_cpus_without_duplicates(self):
        probe = rootfs.load_module(HERE / 'native_userspace_probe.py', 'native_console_probe')
        self.assertEqual(probe.online_cpus('0-7'), list(range(8)))
        self.assertEqual(probe.online_cpus('0-3,4-7'), list(range(8)))
        for value in ('0-6', '0-8', '0-7,7', '0-3,5-7', '0-4,4-7', '7-0', ''):
            with self.subTest(value=value), self.assertRaises(RuntimeError):
                probe.online_cpus(value)



class NativeDisplayTests(unittest.TestCase):
    @staticmethod
    def receipts(console=False):
        b, s, a = NativeConsoleTests.receipts() if console else evidence_fixture()
        b['recipe']['sha256'] = rootfs.CURRENT_BUILD_RECIPE_SHA
        b['artifacts']['kernel.config']['sha256'] = rootfs.NATIVE_DISPLAY_CONFIG_SHA[console]
        b.update(construction_profile=rootfs.NATIVE_DISPLAY_PROFILES[console],
                 native_console_providers_builtin=console, native_display_suppliers_builtin=True,
                 native_debug_uart_dtb_enabled=False,
                 newly_builtin_modules=list(rootfs.NATIVE_CONSOLE_BUILTINS) if console else [],
                 newly_enabled_builtin_modules=list(rootfs.NATIVE_DISPLAY_BUILTINS))
        b.setdefault('inputs', {})['native_display_fragment'] = dict(rootfs.NATIVE_DISPLAY_FRAGMENT)
        return b, s, a

    def test_both_display_profiles_keep_exact_module_contract(self):
        for console in (False, True):
            with self.subTest(native_console=console):
                b, s, a = self.receipts(console)
                _, names = rootfs.validate_evidence(b, s, a, native_console=console, native_display=True)
                self.assertEqual(len(names), 80 if console else 84)
                self.assertFalse(set(names) & set(rootfs.NATIVE_DISPLAY_BUILTINS))
                with self.assertRaises(ValueError):
                    rootfs.validate_evidence(b, s, a, native_console=console)
                with self.assertRaises(ValueError):
                    rootfs.validate_evidence(b, s, a, native_console=not console, native_display=True)

    def test_display_cannot_lose_provider_or_reuse_historical_recipe(self):
        for console in (False, True):
            for kind in ('old-builder', 'flag', 'builtin', 'fragment', 'config', 'profile'):
                b, s, a = self.receipts(console)
                if kind == 'old-builder': b['recipe']['sha256'] = rootfs.PRE_DISPLAY_BUILD_RECIPE_SHA
                elif kind == 'flag': b['native_display_suppliers_builtin'] = False
                elif kind == 'builtin': b['newly_enabled_builtin_modules'].pop()
                elif kind == 'fragment': b['inputs']['native_display_fragment']['sha256'] = '0' * 64
                elif kind == 'config': b['artifacts']['kernel.config']['sha256'] = rootfs.CONFIG_SHA
                else: b['construction_profile'] = 'r7-unknown-v1'
                with self.subTest(console=console, kind=kind), self.assertRaises(ValueError):
                    rootfs.validate_evidence(b, s, a, native_console=console, native_display=True)

    def test_previous_console_builder_remains_bound_to_previous_profile(self):
        b, s, a = NativeConsoleTests.receipts()
        b['recipe']['sha256'] = rootfs.PRE_DISPLAY_BUILD_RECIPE_SHA
        del b['native_display_suppliers_builtin'], b['newly_enabled_builtin_modules']
        rootfs.validate_evidence(b, s, a, native_console=True)
        for value in (None, 1, 'true'):
            with self.subTest(value=value), self.assertRaises(ValueError):
                rootfs.construction_settings(native_display=value)


if __name__ == "__main__":
    unittest.main()
