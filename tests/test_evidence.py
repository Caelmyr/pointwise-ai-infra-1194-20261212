from tests.support import Case
from trackproof.wire import InputError
from trackproof.workshop import import_panel, reading, readings


class TestEvidenceTests(Case):
    def setUp(self):
        super().setUp()
        self.program()

    def test_diagnosis_binds_program_seal_and_revision(self):
        seal = self.panels()
        one = self.call("diagnose", {"program": "webbing"})
        self.assertEqual(one["seal"], seal["seal"])
        self.assertEqual(one["revision"], 1)
        self.assertEqual(len(one["evidence_id"]), 64)
        self.assertEqual(len(one["program_version"]), 64)
        self.assertEqual({row["station"] for row in one["review"]}, {"port", "starboard", "center"})

    def test_identical_results_under_second_seal_keep_distinct_evidence(self):
        self.panels()
        self.panels(readings(offset=20), 2)
        diff = self.call("compare", {"program": "webbing", "earlier": 1, "later": 2})
        self.assertEqual(diff["status"], "same_results")
        self.assertNotEqual(diff["earlier"]["evidence_id"], diff["later"]["evidence_id"])
        self.assertEqual(diff["changes"], {})

    def test_marginal_change_is_scoped_to_actual_station_results(self):
        rows = readings()
        self.panels(rows)
        modified = [row if row["channel"] == "starboard" else {**row, "measured": row["measured"] + 6}
                    for row in rows]
        self.panels(modified, 2)
        diff = self.call("compare", {"program": "webbing", "earlier": 1, "later": 2})
        self.assertTrue(diff["changes"]["port"]["became_unavailable"])
        self.assertNotIn("starboard", diff["changes"])
        self.assertEqual(diff["changes"]["port"]["later"]["power"], "77/2")

    def test_verify_historical_evidence_remains_dereferenceable(self):
        self.panels()
        prior = self.call("diagnose", {"program": "webbing"})
        self.panels(readings(offset=15), 2)
        query = {"program": "webbing", "revision": 1, "evidence_id": prior["evidence_id"], "station": "port"}
        result = self.call("verify", query)
        self.assertFalse(result["current"])
        self.assertEqual(result["current_revision"], 2)
        self.assertEqual(result["station"]["operation"], "manual_review")
        with self.assertRaisesRegex(InputError, "does not name the report"):
            self.call("verify", {**query, "revision": 2})

    def test_underpowered_panel_cannot_certify_joint_plan(self):
        self.panels(readings(count=3))
        with self.assertRaises(InputError) as caught:
            self.open()
        self.assertEqual(caught.exception.code, "not_qualified")
        self.assertEqual(self.call("inventory")["shifts"], 0)

    def test_selected_single_station_passes_without_other_station(self):
        self.panels([reading(f"s{i}", "port", 1) for i in range(4)])
        plan = self.open(layout="port")
        self.assertEqual(plan["stations"], ["port"])
        self.assertEqual(plan["evidence"]["revision"], 1)

    def test_canonical_report_survives_a_different_shard_boundary(self):
        rows = readings(count=9)
        seals = []
        from trackproof.commands import run
        from trackproof.ledger.service import open_ledger
        for ordered, size in ((rows, 5), (list(reversed(rows)) + rows[-2:], 7)):
            with open_ledger(":memory:") as independent:
                from trackproof.workshop import program
                run(independent, "program", program())
                import_panel(independent, ordered, batch_size=size)
                seals.append(run(independent, "diagnose", {"program": "webbing"}))
        self.assertEqual(*seals)
