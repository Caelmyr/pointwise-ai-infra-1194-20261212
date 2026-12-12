from tests.support import Case
from trackproof.wire import InputError
from trackproof.workshop import import_panel, program, reading, readings
from trackproof.commands import run
from trackproof.ledger.service import open_ledger


def aligned(count=4, offset=0):
    """Both cameras carry the same residual, so the joint power is 5/2."""
    return readings("aligned", count=count, offset=offset)


def opposed(count=4, offset=0):
    """Cameras mirror each other, so each marginal sees 5/2 but joint sees 0."""
    return readings("opposed", count=count, offset=offset)


class TestJointEvidenceTests(Case):
    def setUp(self):
        super().setUp()
        self.program()

    def report(self):
        return self.call("diagnose", {"program": "webbing"})

    def center(self):
        return self.report()["stations"]["center"]

    def test_joint_uses_only_same_piece_pairs_and_reads_zero_when_opposed(self):
        self.panels(opposed())
        center = self.center()
        self.assertEqual(center["source"], "same_standard_pairs")
        self.assertEqual(center["support"], 4)
        self.assertEqual(center["power"], "0")
        self.assertEqual(self.report()["verdicts"]["center"], "within_budget")

    def test_marginals_within_budget_do_not_imply_a_joint_basis(self):
        # Each camera sees the same residual pattern, but on disjoint logical
        # pieces: both marginals are eligible, yet no pair supports the joint.
        rows = []
        for index, residual in enumerate((-2, -1, 1, 2)):
            rows.append(reading(f"port-piece-{index}", "port", residual))
            rows.append(reading(f"starboard-piece-{index}", "starboard", residual))
        self.panels(rows)
        report = self.report()
        self.assertEqual(report["stations"]["port"]["power"], "5/2")
        self.assertEqual(report["stations"]["starboard"]["power"], "5/2")
        self.assertEqual(report["verdicts"]["port"], "within_budget")
        self.assertEqual(report["verdicts"]["starboard"], "within_budget")
        center = report["stations"]["center"]
        self.assertEqual(center["support"], 0)
        self.assertEqual(center["loose"], 8)
        self.assertIsNone(center["power"])
        self.assertEqual(report["verdicts"]["center"], "support_missing")

    def test_splicing_two_independent_one_sided_feeds_pairs_nothing(self):
        # Each logical piece is observed by only one camera: no same-standard pair.
        rows = [reading(f"strip-{index}", "port" if index % 2 else "starboard", 0)
                for index in range(8)]
        self.panels(rows)
        report = self.report()
        self.assertEqual(report["verdicts"]["port"], "within_budget")
        self.assertEqual(report["verdicts"]["starboard"], "within_budget")
        center = report["stations"]["center"]
        self.assertEqual((center["support"], center["pairs"]), (0, 0))
        self.assertNotEqual(report["verdicts"]["center"], "within_budget")

    def test_same_piece_with_different_reference_edges_is_incompatible(self):
        rows = []
        for index in range(4):
            rows.append(reading(f"strip-{index}", "port", 0, reference=100))
            rows.append(reading(f"strip-{index}", "starboard", 0, reference=200))
        self.panels(rows)
        report = self.report()
        self.assertEqual(report["stations"]["center"]["incompatible"], 4)
        self.assertEqual(report["verdicts"]["center"], "evidence_incompatible")
        self.assertFalse(report["stations"]["center"]["eligible"])
        self.assertFalse(report["stations"]["center"]["usable"])
        with self.assertRaises(InputError) as caught:
            self.open()
        self.assertEqual(caught.exception.code, "not_qualified")

    def test_common_reference_translation_cannot_move_the_joint_power(self):
        low = []
        with open_ledger(":memory:") as independent:
            run(independent, "program", program())
            import_panel(independent, aligned(offset=0))
            low = run(independent, "diagnose", {"program": "webbing"})
        self.panels(aligned(offset=999_999_990))
        high = self.report()
        for station in ("port", "starboard", "center"):
            self.assertEqual(low["stations"][station]["power"], high["stations"][station]["power"])
        self.assertEqual(high["stations"]["center"]["power"], "5/2")
        self.assertEqual(high["stations"]["center"]["mean"], "0")

    def test_order_shard_and_duplicate_delivery_do_not_change_the_report(self):
        rows = aligned(count=9)
        expected = None
        for ordered, size in ((rows, 4), (list(reversed(rows)) + rows[-2:], 7)):
            with open_ledger(":memory:") as independent:
                run(independent, "program", program())
                import_panel(independent, rows=ordered, batch_size=size)
                report = run(independent, "diagnose", {"program": "webbing"})
            if expected is None:
                expected = report
            self.assertEqual(report, expected)

    def test_tail_and_invalid_rows_cannot_support_the_joint_estimate(self):
        rows = opposed(count=3)
        rows.append(reading("tail", "port", 0))  # a loose port-only tail
        self.panels(rows)
        report = self.report()
        center = report["stations"]["center"]
        self.assertEqual(center["loose"], 1)
        self.assertEqual(center["shortfall"], 1)
        self.assertEqual(report["verdicts"]["center"], "support_missing")

    def test_future_draft_panel_is_not_part_of_current_joint_evidence(self):
        self.panels(opposed())
        seal = self.report()["seal"]
        self.call("stage", {"program": "webbing", "revision": 2, "label": "field-2",
                            "material": "coated-strip", "datum": "bench-datum",
                            "readings": aligned()})
        report = self.report()
        self.assertEqual(report["seal"], seal)
        self.assertEqual(report["stations"]["center"]["power"], "0")

    def test_corrected_panel_raises_joint_power_above_the_budget(self):
        self.panels(opposed())
        self.assertEqual(self.center()["power"], "0")
        self.panels(aligned(), 2)
        report = self.report()
        self.assertEqual(report["stations"]["port"]["power"], "5/2")
        self.assertEqual(report["stations"]["starboard"]["power"], "5/2")
        self.assertEqual(report["verdicts"]["port"], "within_budget")
        self.assertEqual(report["verdicts"]["starboard"], "within_budget")
        self.assertEqual(report["stations"]["center"]["power"], "5/2")
        self.assertEqual(report["verdicts"]["center"], "over_budget")
        self.assertFalse(report["joint_ready"])

    def test_evidence_is_bound_to_program_revision_and_seal(self):
        seal = self.panels(opposed())
        report = self.report()
        self.assertEqual(report["revision"], 1)
        self.assertEqual(report["seal"], seal["seal"])
        self.assertEqual(len(report["evidence_id"]), 64)
        self.assertEqual(len(report["program_version"]), 64)
        kept = report["evidence_id"]
        self.panels(aligned(), 2)
        history = self.call("verify", {"program": "webbing", "revision": 1, "evidence_id": kept})
        self.assertFalse(history["current"])
        self.assertEqual(history["verdicts"]["center"], "within_budget")
