from io import StringIO
from unittest.mock import patch

from tests.support import Case
from trackproof.acceptance import verify
from trackproof.__main__ import main
from trackproof.wire import decode


class TestAcceptanceReplayTests(Case):
    def test_a_joint_basis_is_judged_from_same_standard_pairs_only(self):
        result = verify()["diagnosis"]
        self.assertEqual(result["first_panel"]["joint_power"], "0")
        self.assertEqual(result["first_panel"]["verdict"], "within_budget")
        self.assertEqual(result["corrected_panel"]["joint_power"], "5/2")
        self.assertEqual(result["corrected_panel"]["verdict"], "over_budget")
        self.assertFalse(result["corrected_panel"]["joint_ready"])
        self.assertEqual(result["corrected_panel"]["port"], "within_budget")
        self.assertEqual(result["corrected_panel"]["starboard"], "within_budget")
        spliced = result["spliced_independent_feeds"]
        self.assertEqual(spliced["joint_support"], 0)
        self.assertIsNone(spliced["joint_power"])
        self.assertNotEqual(spliced["verdict"], "within_budget")
        self.assertEqual(spliced["port"], "within_budget")
        self.assertEqual(spliced["starboard"], "within_budget")
        # The rejected estimator splices the two independent feeds into 5/4,
        # which would sit inside the 3/2 budget and release automatic cutting.
        self.assertEqual(spliced["rejected_estimator_power"], "5/4")
        self.assertTrue(spliced["rejected_estimator_would_release"])

    def test_b_delivery_rederives_every_claim_from_the_current_plan(self):
        result = verify()["delivery"]
        self.assertEqual(result["stale_generation"], 1)
        self.assertEqual(result["current"]["mode"], "single_review")
        self.assertEqual(result["current"]["generation"], 2)
        self.assertEqual(result["refused"], "manual_review_hold")
        self.assertTrue(result["original_matches"])
        self.assertEqual(result["original"]["generation"], 1)
        self.assertEqual(result["original"]["coordinate"], "209/2")
        self.assertEqual(result["original"]["route"], "auto_cut")
        self.assertEqual(result["review"]["generation"], 2)
        self.assertEqual(result["review"]["route"], "manual_review")
        states = {row["id"]: row["state"] for row in result["queue"]["jobs"]}
        self.assertEqual(states, {"first-strip": "issued",
                                  "second-strip": "handed_to_manual_review",
                                  "edge-check": "issued"})
        plans = {result["original"]["generation"], result["review"]["generation"]}
        self.assertEqual(plans, {1, 2})
        self.assertEqual(result["current"]["generation"], 2)

    def test_cli_handover_rehearsal_is_repeatable(self):
        output = StringIO()
        with patch("sys.stdout", output):
            self.assertEqual(main(["handover"]), 0)
        result = decode(output.getvalue())
        self.assertEqual(result["after"]["verdicts"]["center"], "over_budget")
        self.assertEqual(result["corrected_plan"]["mode"], "single_review")
        self.assertEqual(result["blocked_combined"]["error"], "manual_review_hold")
        self.assertTrue(result["original_receipt_unchanged"])
        self.assertEqual(result["review_slip"]["route"], "manual_review")
