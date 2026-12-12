from tests.support import Case
from trackproof.wire import InputError
from trackproof.workshop import reading, readings


class TestShiftTests(Case):
    def setUp(self):
        super().setUp()
        self.program()
        self.panels()

    def test_new_plan_is_pinned_to_the_qualifying_seal(self):
        plan = self.open()
        tools = self.call("shift", {"shift_id": "evening"})
        self.assertEqual(plan["generation"], 1)
        self.assertEqual(plan["program"], "webbing")
        self.assertEqual(tools["newest_seal"]["seal"], plan["evidence"]["seal"])
        self.assertFalse(tools["review_pending"])
        self.assertEqual(self.open(), plan)

    def test_duplicate_identifier_cannot_replace_the_selected_format(self):
        self.open(layout="port")
        with self.assertRaisesRegex(InputError, "another workcell plan"):
            self.open(layout="starboard")
        detail = self.call("shift", {"shift_id": "evening"})
        self.assertEqual(detail["layout"], "port")
        self.assertEqual(detail["stations"], ["port"])

    def test_refresh_advances_generation_once_and_retries_cleanly(self):
        first = self.open()
        self.panels(readings(offset=4), 2)
        query = {"id": "evening", "revision": 2, "expected_generation": 1}
        refresh = self.call("refresh", query)
        self.assertEqual(self.call("refresh", query), refresh)
        self.assertNotEqual(refresh["evidence"]["evidence_id"], first["evidence"]["evidence_id"])
        self.assertEqual(refresh["generation"], 2)
        journal = self.call("journal", {"shift_id": first["id"]})["events"]
        self.assertEqual([record["kind"] for record in journal], ["published", "refreshed"])

    def test_failed_refresh_preserves_publication_and_flags_pending(self):
        plan = self.open(layout="port")
        self.panels([reading(f"piece-{i}", "port", 9) for i in range(4)], 2)
        with self.assertRaisesRegex(InputError, "cannot be released"):
            self.call("refresh", {"id": "evening", "revision": 2, "expected_generation": 1})
        details = self.call("shift", {"shift_id": "evening"})
        self.assertTrue(details["review_pending"])
        self.assertEqual(details["newest_seal"]["revision"], 2)
        self.assertEqual(details["evidence"], plan["evidence"])
        self.assertEqual(details["generation"], 1)

    def test_refresh_disallows_noncurrent_or_stale_publications(self):
        self.open()
        self.panels(readings(offset=1), 2)
        self.panels(readings(offset=2), 3)
        with self.assertRaisesRegex(InputError, "not the newest"):
            self.call("refresh", {"id": "evening", "revision": 2, "expected_generation": 1})
        self.call("refresh", {"id": "evening", "revision": 3, "expected_generation": 1})
        self.panels(readings(offset=3), 4)
        with self.assertRaisesRegex(InputError, "stale"):
            self.call("refresh", {"id": "evening", "revision": 4, "expected_generation": 1})
        self.assertEqual(self.call("shift", {"shift_id": "evening"})["revision"], 3)

    def test_inspection_counts_original_issues_and_pending_work_by_station(self):
        self.open()
        self.queue("first-strip")
        self.queue("queued-review", "port")
        self.claim()
        counts = self.call("shift", {"shift_id": "evening"})["work"]
        self.assertEqual((counts["issued"], counts["queued"]), (1, 1))
        self.assertEqual(counts["station_totals"]["center"], {"queued": 0, "issued": 1})
        self.assertEqual(counts["station_totals"]["port"], {"queued": 1, "issued": 0})

    def test_shift_history_is_paged_without_repeating_events(self):
        self.open()
        self.queue()
        self.claim()
        page = self.call("journal", {"shift_id": "evening", "limit": 2})["events"]
        after = page[-1]["serial"]
        next_page = self.call("journal", {"shift_id": "evening", "after": after})["events"]
        self.assertEqual([row["kind"] for row in page], ["published", "queued"])
        self.assertEqual([row["kind"] for row in next_page], ["issued"])
