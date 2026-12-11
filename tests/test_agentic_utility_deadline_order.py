"""Deterministic scheduling regression for the evaluator's shared deadline."""
import unittest
from unittest.mock import patch

from app.application.simulation.agentic_evaluator import AgenticUtilityEvaluator
from app.application.simulation.markov_evaluator import ReferenceMarkovSolver
from app.application.simulation.utility_contracts import SimulationBudget
from tests.test_agentic_utility_evaluator import policy, scenario


class DeadlineOrderTests(unittest.TestCase):
    def test_policy_order_does_not_change_budget_allocation(self):
        low, high = policy(policy_id='p-a'), policy(policy_id='p-z')
        budget = SimulationBudget(max_horizon_epochs=2, max_wall_clock_ms=10)

        def run(policies):
            now = 0.0

            class FixedCostSolver:
                def solve(self, chain, clause_id, horizon, deadline):
                    nonlocal now
                    now += .006
                    return ReferenceMarkovSolver().solve(chain, clause_id, horizon)

            with patch('app.application.simulation.agentic_evaluator.monotonic', lambda: now):
                return AgenticUtilityEvaluator(FixedCostSolver()).evaluate((scenario(),), policies, budget)

        forward, reverse = run((low, high)), run((high, low))
        self.assertEqual(forward.assessment_digest, reverse.assessment_digest)
        self.assertEqual(forward.scores, reverse.scores)
        self.assertEqual(reverse.ranked_policy_ids, ('p-a',))
        self.assertEqual(reverse.scores[1].rejection_reason, 'compute_budget_exhausted')
        self.assertEqual((reverse.attempted, reverse.completed), (2, 1))
        self.assertTrue(reverse.incomplete)
        self.assertTrue(reverse.hold_recommended)
