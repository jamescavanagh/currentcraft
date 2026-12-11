"""Receipt/score invariants and NumPy solver failure paths not covered by the main suite."""
from decimal import Decimal as D
import unittest
from unittest.mock import patch

import numpy as np
from pydantic import ValidationError

from app.application.simulation.agentic_evaluator import AgenticUtilityEvaluator
from app.application.simulation.utility_contracts import AgenticUtilityScore, SimulationBudget, UtilityReceipt
from app.domain.contract.markov_path import MarkovValidationError
from app.domain.contract.requirements import opaque
from app.infrastructure.simulation import numpy_markov_solver as solver_module
from app.infrastructure.simulation.numpy_markov_solver import NumpyMarkovSolver
from tests.test_agentic_utility_evaluator import kernel, policy, scenario


class ScoreAndReceiptInvariants(unittest.TestCase):
    def setUp(self):
        self.budget = SimulationBudget(max_horizon_epochs=2, max_wall_clock_ms=5000)
        self.evaluator = AgenticUtilityEvaluator(NumpyMarkovSolver())

    def passing(self):
        return self.evaluator.evaluate((scenario(),), (policy(),), self.budget)

    def test_nonpassing_score_needs_a_reason(self):
        with self.assertRaisesRegex(ValidationError, "requires a reason"):
            AgenticUtilityScore(policy_id="p-a", clause_id="clause-0", guardrail_passed=False)

    def test_projection_must_belong_to_the_scored_clause(self):
        score = self.passing().scores[0].model_dump()
        with self.assertRaisesRegex(ValidationError, "clause mismatch"):
            AgenticUtilityScore.model_validate({**score, "clause_id": "clause-1"})

    def test_rejected_score_cannot_carry_ranked_utility(self):
        score = self.passing().scores[0].model_dump()
        with self.assertRaisesRegex(ValidationError, "ranked utility"):
            AgenticUtilityScore.model_validate({**score, "guardrail_passed": False, "rejection_reason": "below_target"})

    def test_receipt_rejects_duplicate_policy_results(self):
        receipt = self.passing().model_dump()
        receipt["scores"] = receipt["scores"] * 2
        with self.assertRaisesRegex(ValidationError, "duplicate result"):
            UtilityReceipt.model_validate(receipt)

    def test_assessment_digest_ignores_input_order(self):
        scenarios = (scenario(), scenario(clause=scenario().clause.__class__(
            "clause-1", "contract-0", "deliverable-1", .5, D(100), D(10))))
        policies = (policy(policy_id="p-a"), policy(policy_id="p-b", clause_id="clause-1"))
        forward = self.evaluator.evaluate(scenarios, policies, self.budget)
        reverse = self.evaluator.evaluate(scenarios[::-1], policies[::-1], self.budget)
        self.assertEqual(forward.assessment_digest, reverse.assessment_digest)
        self.assertEqual(forward.scores, reverse.scores)

    def test_ranking_orders_by_utility_then_identity(self):
        policies = (policy(policy_id="p-c", estimated_cost_delta=D(1)), policy(policy_id="p-b"),
                    policy(policy_id="p-a"))
        receipt = self.evaluator.evaluate((scenario(),), policies, self.budget)
        self.assertEqual(receipt.ranked_policy_ids, ("p-c", "p-a", "p-b"))


class NumpySolverFailurePaths(unittest.TestCase):
    def setUp(self):
        self.solver = NumpyMarkovSolver()

    def test_near_nonabsorbing_chain_is_rejected(self):
        with self.assertRaisesRegex(MarkovValidationError, "nonabsorbing or ill-conditioned"):
            self.solver.solve(kernel(loop=1 - 1e-13), "clause-0")

    def test_linear_algebra_failures_become_typed_errors(self):
        for name, message in (("eigvals", "diagnostic failed"), ("solve", "singular")):
            with self.subTest(name=name), patch.object(solver_module.np.linalg, name,
                                                       side_effect=np.linalg.LinAlgError("synthetic")):
                with self.assertRaisesRegex(MarkovValidationError, message):
                    self.solver.solve(kernel(), "clause-0")

    def test_non_finite_solve_result_is_rejected(self):
        with patch.object(solver_module.np.linalg, "solve", side_effect=lambda a, b: np.full(b.shape, np.nan)):
            with self.assertRaisesRegex(MarkovValidationError, "invalid solve result"):
                self.solver.solve(kernel(), "clause-0")

    def test_invalid_horizon_is_rejected(self):
        for horizon in (0, 121, 2.0, True):
            with self.subTest(horizon=horizon), self.assertRaisesRegex(MarkovValidationError, "horizon"):
                self.solver.solve(kernel(), "clause-0", horizon)


class OpaqueIdentityTests(unittest.TestCase):
    def test_opaque_identity_syntax(self):
        self.assertEqual(opaque("clause-0"), "clause-0")
        for bad in ("Clause-0", "0clause", "", "a" * 97, 7):
            with self.subTest(bad=bad), self.assertRaisesRegex(ValueError, "opaque"):
                opaque(bad)


class SnapshotIdentityTests(unittest.TestCase):
    def test_empty_or_non_text_identity_is_rejected(self):
        import hashlib, json
        from app.infrastructure.simulation.snapshot_store import (PinnedSnapshotProvider, SnapshotArtifactError,
                                                                  SnapshotAsset)
        payload = json.dumps({"id": ""}).encode()
        asset = SnapshotAsset(payload, hashlib.sha256(payload).hexdigest())
        for identity in (lambda s: s["id"], lambda s: 7):
            with self.subTest(identity=identity), self.assertRaisesRegex(SnapshotArtifactError, "invalid snapshot identity"):
                PinnedSnapshotProvider((asset,), decode=json.loads, identity=identity)


if __name__ == "__main__":
    unittest.main()
