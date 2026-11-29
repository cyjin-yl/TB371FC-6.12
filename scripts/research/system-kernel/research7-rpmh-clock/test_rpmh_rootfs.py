#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Receipt/derivation regressions; these fixtures do not claim an R7 build."""
import ast
import copy
import importlib.util
import json
import os
from pathlib import Path
import subprocess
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
            self.assertEqual(functions(original_boot, ("main",)), functions(repaired_boot, ("main",)))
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

    def exercise(self, *, observation=0.2, query=0.0, deadline=22.0,
                 after_query=0.0, return_late=False, changed_property=None):
        self.now, self.queries, self.writes = 10.0, [], []
        name, pid = self.protocol.UNITS['proc-read'], 501
        fields = {'MainPID': str(pid), 'ControlGroup': '/system.slice/' + name,
                  'SELinuxContext': self.protocol.CONTEXT, 'RestrictFileSystems': '~proc',
                  'TasksMax': '128', 'RuntimeMaxUSec': '8s'}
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
        self.assertAlmostEqual(self.queries[0], 2.3)
        self.assertEqual(self.writes, [('GO ' + 'a' * 32 + '\n').encode()])
        self.assertTrue(self.scope['go_sent'])

    def test_worker_observation_consumes_budget_without_refreshing_it(self):
        self.exercise(observation=2.0, query=0.3)
        self.assertAlmostEqual(self.queries[0], 0.5)
        self.assertAlmostEqual(self.scope['qualification_deadline'], 12.5)
        self.assertTrue(self.scope['go_sent'])

    def test_whole_operation_deadline_limits_query_and_go(self):
        self.exercise(deadline=10.9, query=0.3)
        self.assertAlmostEqual(self.queries[0], 0.7)
        self.assertAlmostEqual(self.scope['qualification_deadline'], 10.9)
        with self.assertRaisesRegex(RuntimeError, 'worker GO budget'):
            self.exercise(deadline=10.9, query=0.8, return_late=True)
        self.assertFalse(self.writes)

    def test_expired_qualification_never_queries_or_sends_go(self):
        for observation, deadline in ((2.5, 22.0), (2.6, 22.0), (0.4, 10.3)):
            with self.subTest(observation=observation, deadline=deadline):
                with self.assertRaisesRegex(RuntimeError, 'worker GO budget'):
                    self.exercise(observation=observation, deadline=deadline)
                self.assertEqual(self.queries, [])
                self.assertEqual(self.writes, [])

    def test_late_query_or_final_identity_read_cannot_authorize_go(self):
        for query, after_query in ((2.3, 0.0), (2.4, 0.0), (1.6, 0.8)):
            with self.subTest(query=query, after_query=after_query):
                with self.assertRaisesRegex(RuntimeError, 'worker GO budget'):
                    self.exercise(query=query, after_query=after_query, return_late=True)
                self.assertEqual(len(self.queries), 1)
                self.assertEqual(self.writes, [])
                self.assertFalse(self.scope['go_sent'])

    def test_real_query_timeout_is_propagated_without_retry_or_go(self):
        with self.assertRaises(subprocess.TimeoutExpired) as caught:
            self.exercise(query=3.0)
        self.assertIs(caught.exception, self.query_timeout)
        self.assertAlmostEqual(caught.exception.timeout, 2.3)
        self.assertEqual(len(self.queries), 1)
        self.assertEqual(self.writes, [])

    def test_actual_property_mismatch_still_rejects_before_go(self):
        for changed in ({'RuntimeMaxUSec': '12s'}, {'MainPID': '502'}, {'RestrictFileSystems': '~'}):
            with self.subTest(changed=changed):
                with self.assertRaisesRegex(RuntimeError, 'actual unit properties'):
                    self.exercise(query=1.6, changed_property=changed)
                self.assertEqual(len(self.queries), 1)
                self.assertEqual(self.writes, [])


if __name__ == "__main__":
    unittest.main()
