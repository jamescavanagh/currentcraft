"""Acceptance tests for docs/architecture/WORKSPACE_PLAN.md on the synthetic fixture. Synthetic only."""
import ast
import json
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from uuid import UUID

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from pydantic import ValidationError  # noqa: E402

from app.application.common.safeguards import IdempotencyLedger  # noqa: E402
from app.application.workspace_plan import (CONTRACTS, AccessPolicy, CommandReceipt, ErpSnapshot,  # noqa: E402
                                            ExecutionAuthority, OrgChart, Refused, SizingPolicy,
                                            WorkspaceInventory, discover_homes, execute_plan, make_command,
                                            match_users, plan_migration, prepare, propose_access,
                                            primary_accounts, render_sizing_doc, size_project)
from app.application.workspace_plan.contracts import ResourceHours  # noqa: E402
from app.infrastructure.workspace_plan import InMemoryDestination, JsonRegistryStore, load_bundle  # noqa: E402

FIXTURE = ROOT / "tests" / "fixtures" / "workspace_plan" / "synthetic.json"
NORTH = "region.north"
AT = datetime(2026, 12, 21, 18, 0, tzinfo=timezone.utc)


def pid(n):
    return UUID(int=100 + n)


def raw():
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


class Base(unittest.TestCase):
    def setUp(self):
        self.bundle = load_bundle(FIXTURE)
        self.snapshot, self.chart, self.inventory = self.bundle.snapshot, self.bundle.org_chart, self.bundle.inventory
        self.report = prepare(self.bundle, self.bundle, self.bundle, self.bundle.access_policy,
                              self.bundle.sizing_policy, self.bundle.layout, NORTH)
        self.plan = self.report.plan

    def reading(self, n):
        return next(r for r in self.report.readings if r.project_id == pid(n))

    def discovery(self, n):
        return next(d for d in self.report.discoveries if d.project_id == pid(n))

    def commands(self, n, kind=None):
        return [c for c in self.plan.commands if c.project_id == pid(n) and (kind is None or c.kind == kind)]

    def authority(self, plan=None, region=NORTH):
        plan = plan or self.plan
        return ExecutionAuthority(decision_id=UUID(int=9), approver="p.lead", plan_digest=plan.digest(), region=region,
                                  evidence_ids=(UUID(int=10),), decided_at=AT)


class ContractTests(Base):
    def test_every_field_is_described(self):
        for model in CONTRACTS:
            for name, field in model.model_fields.items():
                self.assertTrue(field.description, f"{model.__name__}.{name}")

    def test_snapshot_refuses_dangling_references_floats_and_long_days(self):
        cases = []
        data = raw()["snapshot"]
        data["lines"][0]["project_id"] = str(UUID(int=999))
        cases.append(data)
        data = raw()["snapshot"]
        data["time_cards"][0]["user_ref"] = "u.nobody"
        cases.append(data)
        data = raw()["snapshot"]
        data["lines"][0]["amount"] = 12.5
        cases.append(data)
        data = raw()["snapshot"]
        data["time_cards"][0]["hours"] = "25"
        cases.append(data)
        data = raw()["snapshot"]
        data["projects"][0]["stakeholders"][0]["user_ref"] = "u.nobody"
        cases.append(data)
        data = raw()["snapshot"]
        data["captured_at"] = "2026-12-20T17:00:00"
        cases.append(data)
        for i, case in enumerate(cases):
            with self.subTest(case=i), self.assertRaises(ValidationError):
                ErpSnapshot.model_validate(case)

    def test_org_chart_refuses_self_and_unknown_managers(self):
        for manager in ("p.lead", "p.nobody"):
            data = raw()["org_chart"]
            data["entries"][0]["manager"] = manager
            with self.subTest(manager=manager), self.assertRaises(ValidationError):
                OrgChart.model_validate(data)

    def test_bundle_parts_are_exact_and_unknown_projects_are_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "bundle.json"
            data = raw()
            del data["layout"]
            path.write_text(json.dumps(data), encoding="utf-8")
            with self.assertRaises(ValueError):
                load_bundle(path)
        with self.assertRaises(KeyError):
            size_project(self.snapshot, UUID(int=999), self.bundle.sizing_policy)

    def test_inventory_refuses_container_outside_observed_spaces(self):
        data = raw()["inventory"]
        data["containers"][0]["space"] = "space.unknown"
        with self.assertRaises(ValidationError):
            WorkspaceInventory.model_validate(data)


class MatchingAndDiscoveryTests(Base):
    def test_user_outcomes(self):
        got = {m.user_ref: (m.outcome, m.person) for m in self.report.matches}
        self.assertEqual(got["u.pm"], ("matched", "p.pm"))
        self.assertEqual(got["u.twin"], ("ambiguous", None))
        self.assertEqual(got["u.ghost"], ("unmatched", None))
        self.assertEqual(got["u.nokey"], ("no_key", None))

    def test_secondary_account_resolves_to_its_primary(self):
        match = next(m for m in self.report.matches if m.user_ref == "u.pm.native")
        self.assertEqual((match.outcome, match.person, match.primary_user), ("matched", "p.pm", "u.pm"))
        self.assertEqual(self.reading(2).resource_hours, (ResourceHours(user_ref="u.pm", hours=Decimal("18.0")),))
        pm = [a for a in self.report.access if a.project_id == pid(10) and a.person == "p.pm"]
        self.assertEqual([(a.level, a.rule_ids) for a in pm], [("edit", ("rule.pm", "rule.region"))])
        self.assertEqual(self.report.dashboard.users_unresolved, 3)

    def test_account_roles_that_cannot_resolve_are_ambiguous(self):
        data = raw()
        users = data["snapshot"]["users"]
        native = next(u for u in users if u["user_ref"] == "u.pm.native")
        for roles, expected in ((("primary", "primary"), {"u.pm": None, "u.pm.native": None}),
                                (("secondary", "secondary"), {"u.pm": None, "u.pm.native": None})):
            with self.subTest(roles=roles):
                next(u for u in users if u["user_ref"] == "u.pm")["account_role"] = roles[0]
                native["account_role"] = roles[1]
                snapshot = ErpSnapshot.model_validate(data["snapshot"])
                got = {k: v for k, v in primary_accounts(snapshot).items() if k in expected}
                self.assertEqual(got, expected)
                outcomes = {m.user_ref: m.outcome for m in match_users(snapshot, self.chart)}
                self.assertEqual((outcomes["u.pm"], outcomes["u.pm.native"]), ("ambiguous", "ambiguous"))
        lone = ErpSnapshot.model_validate({**raw()["snapshot"], "users": [
            {**native, "user_ref": "u.solo", "account_role": "secondary"}], "time_cards": [], "projects": [],
            "lines": []})
        self.assertEqual(primary_accounts(lone), {"u.solo": "u.solo"})

    def test_home_found_only_by_exact_key(self):
        self.assertEqual((self.discovery(2).outcome, self.discovery(2).home_kind), ("found", "task"))
        self.assertEqual((self.discovery(3).outcome, self.discovery(3).home), ("found", "c.p3.folder"))
        self.assertEqual(self.discovery(1).outcome, "not_found")
        # a shared (not dedicated) list carrying the key is not a home
        self.assertEqual(self.discovery(10).outcome, "not_found")

    def test_same_title_different_key_is_not_found(self):
        data = raw()
        data["inventory"]["containers"][0]["external_key"]["key"] = "EX-0002-copy"
        inventory = WorkspaceInventory.model_validate(data["inventory"])
        found = {d.project_id: d for d in discover_homes(self.snapshot, inventory)}
        self.assertEqual(found[pid(2)].outcome, "not_found")

    def test_list_and_folder_with_one_key_is_a_conflict_without_commands(self):
        d = self.discovery(5)
        self.assertEqual((d.outcome, d.candidates), ("conflict", ("c.p5.folder", "c.p5.list")))
        self.assertEqual(self.commands(5), [])
        self.assertIn(("home_conflict", pid(5)), [(f.code, f.project_id) for f in self.plan.findings])


class AccessTests(Base):
    def test_highest_level_wins_and_keeps_every_rule(self):
        proposal = next(a for a in self.report.access if a.project_id == pid(2) and a.person == "p.pm")
        self.assertEqual((proposal.level, proposal.rule_ids), ("edit", ("rule.pm", "rule.region")))
        sponsor = next(a for a in self.report.access if a.project_id == pid(2) and a.person == "p.lead")
        self.assertEqual(sponsor.level, "full")

    def test_default_deny_for_unmatched_contractors_and_other_regions(self):
        people = {a.person for a in self.report.access if a.project_id == pid(3)}
        self.assertNotIn("p.twin_a", {a.person for a in self.report.access if "rule.pm" in a.rule_ids
                                      and a.project_id == pid(3)})
        self.assertNotIn("p.sub", people)
        self.assertNotIn("p.south", people)
        self.assertFalse([a for a in self.report.access if a.project_id == pid(7) and a.person == "p.pm"])

    def test_none_level_is_never_emitted(self):
        policy = AccessPolicy.model_validate({**raw()["access_policy"], "region_rules": [
            {"rule_id": "rule.region", "memberships": ["full_member"], "level": "none"}]})
        proposals = propose_access(self.snapshot, self.chart, match_users(self.snapshot, self.chart), policy)
        self.assertTrue(proposals)
        self.assertTrue(all(p.level != "none" for p in proposals))
        self.assertFalse([p for p in proposals if p.project_id == pid(5)])


class SizingTests(Base):
    def test_tiers(self):
        self.assertEqual(self.reading(1).tier, "opportunity")
        self.assertEqual(self.reading(2).tier, "project")  # exactly at project_amount: inclusive
        self.assertEqual(self.reading(2).total_amount, Decimal("25000.00"))
        self.assertEqual(self.reading(3).tier, "major_project")
        self.assertEqual(self.reading(3).third_party_share, Decimal("0.5"))
        self.assertEqual(self.reading(10).tier, "project")  # large total, low third-party share

    def test_hours_alone_can_make_a_project(self):
        policy = SizingPolicy.model_validate({**raw()["sizing_policy"], "project_amount": "1000000",
                                              "project_hours": "16"})
        self.assertEqual(size_project(self.snapshot, pid(2), policy).tier, "project")
        self.assertEqual(size_project(self.snapshot, pid(1), policy).tier, "opportunity")

    def test_other_basis_is_not_comparable_and_empty_has_no_evidence(self):
        self.assertEqual((self.reading(6).tier, self.reading(6).reason, self.reading(6).excluded_lines),
                         (None, "not_comparable", 1))
        self.assertEqual((self.reading(9).tier, self.reading(9).reason), (None, "no_evidence"))
        self.assertEqual(self.commands(6) + self.commands(9), [])

    def test_policy_refuses_floats(self):
        with self.assertRaises(ValidationError):
            SizingPolicy.model_validate({**raw()["sizing_policy"], "major_third_party_share": 0.4})

    def test_document_has_totals_and_no_external_key(self):
        doc = render_sizing_doc(self.reading(3))
        self.assertIn("major_project", doc.markdown)
        self.assertIn("| outsourced_labor | 1 | 80000.00 |", doc.markdown)
        self.assertIn("| u.tech | 8.0 |", doc.markdown)
        self.assertNotIn("EX-0003", doc.markdown)
        self.assertIn(doc.digest, [c.param("doc_digest") for c in self.commands(3, "attach_sizing_doc")])


class PlanTests(Base):
    def test_structure_commands_follow_the_table(self):
        create1 = self.commands(1, "create_container")[0]
        self.assertEqual((create1.target, create1.param("kind")), ("list.calendar", "task"))
        promote = self.commands(2, "promote_container")[0]
        self.assertEqual((promote.target, promote.param("kind"), promote.param("parent")),
                         ("c.p2.task", "list", "space.north"))
        relocate = self.commands(3, "relocate_container")[0]
        self.assertEqual((relocate.target, relocate.param("kind")), ("c.p3.folder", "folder"))
        self.assertEqual([c.kind for c in self.commands(4)][0], "attach_sizing_doc")
        self.assertEqual(self.commands(4)[0].target, "c.p4.list")
        self.assertEqual(self.commands(10, "create_container")[0].param("kind"), "list")
        self.assertEqual(self.commands(7), [])

    def test_dependents_reference_the_planned_container(self):
        promote = self.commands(2, "promote_container")[0]
        for command in self.commands(2):
            if command is not promote:
                self.assertEqual(command.depends_on, (promote.command_id,))
                self.assertEqual(command.target, f"plan:{promote.command_id.hex}")

    def test_personal_spaces_for_full_members_with_a_manager(self):
        spaces = {c.target: c.param("viewer") for c in self.plan.commands if c.kind == "create_personal_space"}
        self.assertEqual(spaces, {"p.pm": "p.lead", "p.tech": "p.lead", "p.twin_a": "p.lead", "p.twin_b": "p.lead"})
        self.assertIn(("no_manager", "p.orphan"), [(f.code, f.subject) for f in self.plan.findings])
        self.assertIn("admins_retain_visibility", [f.code for f in self.plan.findings])

    def test_same_inputs_give_identical_ids_and_digest(self):
        again = prepare(self.bundle, self.bundle, self.bundle, self.bundle.access_policy, self.bundle.sizing_policy,
                        self.bundle.layout, NORTH).plan
        self.assertEqual([c.command_id for c in again.commands], [c.command_id for c in self.plan.commands])
        self.assertEqual(again.digest(), self.plan.digest())

    def test_persisted_command_id_is_pinned(self):
        command = make_command("create_container", "space.north", {"kind": "list", "project": str(UUID(int=1))},
                               project_id=UUID(int=1))
        self.assertEqual(str(command.command_id), "bb4e9d1d-951e-5afb-9b9b-f2a8586ff4f5")

    def test_partial_snapshot_plans_nothing(self):
        snapshot = ErpSnapshot.model_validate({**raw()["snapshot"], "completeness": "partial"})
        readings = [size_project(snapshot, p.project_id, self.bundle.sizing_policy) for p in snapshot.projects]
        self.assertTrue(all(r.provisional for r in readings))
        matches = match_users(snapshot, self.chart)
        plan = plan_migration(snapshot, self.chart, self.inventory, matches, discover_homes(snapshot, self.inventory),
                              readings, (), self.bundle.access_policy, self.bundle.sizing_policy, self.bundle.layout,
                              NORTH)
        self.assertEqual((plan.commands, [f.code for f in plan.findings]), ((), ["partial_snapshot"]))

    def test_unmapped_region_plans_nothing(self):
        plan = prepare(self.bundle, self.bundle, self.bundle, self.bundle.access_policy, self.bundle.sizing_policy,
                       self.bundle.layout, "region.west").plan
        self.assertEqual((plan.commands, [f.code for f in plan.findings]), ((), ["no_region_space"]))

    def test_registry_and_dashboard(self):
        registry = self.report.registry
        self.assertEqual(len(registry.entries), len(self.snapshot.projects))
        entry = next(e for e in registry.entries if e.project_id == pid(2))
        self.assertEqual((entry.home_kind, entry.target_kind, entry.tags), ("task", "list",
                                                                            ("region:region.north", "tier:project")))
        cells = {tuple(c.key): c.count for c in self.report.dashboard.by_region_tier}
        self.assertEqual(cells[(NORTH, "project")], 4)
        self.assertEqual(self.report.dashboard.users_unresolved, 3)
        with tempfile.TemporaryDirectory() as tmp:
            store = JsonRegistryStore(Path(tmp) / "registry.json")
            self.assertIsNone(store.load())
            self.assertEqual(store.save(registry), registry.digest())
            self.assertEqual(store.load(), registry)

    def test_public_outputs_carry_no_external_keys_or_addresses(self):
        text = self.report.model_dump_json() + json.dumps(raw()["org_chart"])
        report_only = self.report.model_dump_json()
        self.assertNotIn("EX-00", report_only)
        self.assertNotIn("@", text)


class ExecutionTests(Base):
    def test_refuses_another_plan_or_region_before_any_call(self):
        destination = InMemoryDestination()
        other = self.authority().model_copy(update={"plan_digest": "0" * 64})
        for authority, code in ((other, "authority_plan_mismatch"),
                                (self.authority(region="region.south"), "authority_region_mismatch"),
                                (self.authority().model_copy(update={"decided_at": datetime(2027, 1, 1,
                                                                                            tzinfo=timezone.utc)}),
                                 "authority_after_execution")):
            with self.subTest(code=code), self.assertRaises(Refused) as caught:
                execute_plan(self.plan, authority, destination, IdempotencyLedger(window=1000), at=AT)
            self.assertEqual(caught.exception.code, code)
        self.assertEqual(destination.calls, [])

    def test_naive_execution_time_is_refused(self):
        with self.assertRaises(Refused) as caught:
            execute_plan(self.plan, self.authority(), InMemoryDestination(), IdempotencyLedger(window=1000),
                         at=datetime(2026, 12, 21, 18, 0))
        self.assertEqual(caught.exception.code, "naive_time")

    def test_full_run_then_rerun_creates_nothing_twice(self):
        destination = InMemoryDestination()
        report, ledger = execute_plan(self.plan, self.authority(), destination, IdempotencyLedger(window=1000), at=AT)
        self.assertIsNone(report.stopped_at)
        self.assertEqual(destination.writes(), len(self.plan.commands))
        again, _ = execute_plan(self.plan, self.authority(), destination, ledger, at=AT)
        self.assertEqual((len(again.replayed), destination.writes()), (len(self.plan.commands),
                                                                       len(self.plan.commands)))

    def test_lost_ledger_reconciles_instead_of_duplicating(self):
        destination = InMemoryDestination()
        execute_plan(self.plan, self.authority(), destination, IdempotencyLedger(window=1000), at=AT)
        report, _ = execute_plan(self.plan, self.authority(), destination, IdempotencyLedger(window=1000), at=AT)
        self.assertTrue(all(r.outcome == "already_applied" for r in report.receipts))
        self.assertEqual(destination.writes(), len(self.plan.commands))

    def test_unknown_status_stops_before_writing(self):
        target = self.plan.commands[3]
        destination = InMemoryDestination(unknown_status=[target.command_id])
        report, ledger = execute_plan(self.plan, self.authority(), destination, IdempotencyLedger(window=1000), at=AT)
        self.assertEqual((report.stopped_at, report.stop_reason), (target.command_id, "reconcile_unavailable"))
        self.assertNotIn(("apply", target.command_id), destination.calls)
        self.assertEqual(destination.writes(), 3)
        self.assertEqual(len(ledger.entries), 3)

    def test_rejection_and_transport_failure_stop_with_safe_codes(self):
        first = self.plan.commands[0]
        for kwargs, reason in (({"reject": [first.command_id]}, "destination_refused"),
                               ({"fail_apply": [first.command_id]}, "destination_error")):
            with self.subTest(reason=reason):
                report, ledger = execute_plan(self.plan, self.authority(), InMemoryDestination(**kwargs),
                                              IdempotencyLedger(window=1000), at=AT)
                self.assertEqual((report.stopped_at, report.stop_reason, ledger.entries),
                                 (first.command_id, reason, ()))
                self.assertNotIn("synthetic transport failure", report.model_dump_json())

    def test_dependency_not_applied_stops(self):
        promote = self.commands(2, "promote_container")[0]
        position = self.plan.commands.index(promote)
        ledger = IdempotencyLedger(window=1000)
        for command in self.plan.commands[:position]:
            ledger = ledger.record(str(command.command_id), command.fingerprint,
                                   CommandReceipt(command_id=command.command_id, outcome="applied"))
        ledger = ledger.record(str(promote.command_id), promote.fingerprint,
                               CommandReceipt(command_id=promote.command_id, outcome="rejected", reason="held"))
        destination = InMemoryDestination()
        report, _ = execute_plan(self.plan, self.authority(), destination, ledger, at=AT)
        self.assertEqual((report.stopped_at, report.stop_reason),
                         (self.plan.commands[position + 1].command_id, "dependency_not_applied"))
        self.assertEqual(destination.calls, [])

    def test_key_reuse_stops(self):
        first = self.plan.commands[0]
        ledger = IdempotencyLedger(window=1000).record(str(first.command_id), "f" * 64,
                                                       CommandReceipt(command_id=first.command_id, outcome="applied"))
        report, _ = execute_plan(self.plan, self.authority(), InMemoryDestination(), ledger, at=AT)
        self.assertEqual(report.stop_reason, "command_key_reuse")


class LayeringAndScriptTests(unittest.TestCase):
    def imports(self, path):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        names = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                names.update(a.name for a in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
                names.add(node.module)
        return names

    def test_application_slice_is_pure(self):
        files = sorted((ROOT / "src/app/application/workspace_plan").glob("*.py"))
        self.assertTrue(files)
        for f in files:
            mods = self.imports(f)
            self.assertFalse({m for m in mods if m.startswith(("app.infrastructure", "app.interfaces"))}, f.name)
            self.assertFalse({m for m in mods if m.split(".")[0] in {"numpy", "torch", "fastapi", "json", "pathlib",
                                                                       "os", "requests", "httpx"}}, f.name)

    def test_infrastructure_never_imports_interfaces_or_http(self):
        for f in sorted((ROOT / "src/app/infrastructure/workspace_plan").glob("*.py")):
            mods = self.imports(f)
            self.assertFalse({m for m in mods if m.startswith("app.interfaces") or m.split(".")[0] in
                              {"fastapi", "starlette", "uvicorn"}}, f.name)

    def test_dry_run_script_prints_a_proposal(self):
        out = subprocess.run([sys.executable, str(ROOT / "scripts/workspace_plan_dry_run.py"), str(FIXTURE),
                              "--region", NORTH], capture_output=True, text=True, check=True).stdout
        data = json.loads(out)
        self.assertEqual(data["region"], NORTH)
        self.assertIn("Nothing was changed", data["meaning"])
        self.assertNotIn("EX-00", out)


if __name__ == "__main__":
    unittest.main()
