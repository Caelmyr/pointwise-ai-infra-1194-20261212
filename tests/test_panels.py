from tests.support import Case
from trackproof.wire import InputError
from trackproof.workshop import reading, readings, shard


class TestPanelTests(Case):
    def setUp(self):
        super().setUp()
        self.program()

    def test_row_identity_preserves_valid_zero_and_absorbs_repeats(self):
        row = reading("s-1", "port", 0)
        report = self.call("stage", shard([row, row]))
        self.assertEqual((report["inserted"], report["repeated"]), (1, 1))
        self.assertEqual(self.call("stage", shard([row]))["repeated"], 1)
        self.assertEqual(self.call("inventory")["readings"], 1)

    def test_conflicting_late_row_rolls_back_new_rows(self):
        row = reading("s-1", "port", 1)
        self.call("stage", shard([row]))
        first = reading("s-2", "port", 8)
        duplicate = reading("s-1", "port", 7)
        with self.assertRaisesRegex(InputError, "conflicting content"):
            self.call("stage", shard([first, duplicate]))
        self.assertEqual(self.call("inventory")["readings"], 1)
        result = self.call("stage", shard([first]))
        self.assertEqual(result["inserted"], 1)

    def test_masked_dirty_coordinates_do_not_change_the_sealed_identity(self):
        unreadable = reading("s-1", "port", None, status="unreadable")
        self.call("stage", shard([unreadable]))
        unreadable["measured"] = "blocked signal"
        unreadable["reference"] = 10**12
        self.assertEqual(self.call("stage", shard([unreadable]))["repeated"], 1)
        self.call("seal", {"program_id": "webbing", "revision": 1})
        diagnostic = self.call("diagnose", {"program": "webbing"})
        self.assertEqual(diagnostic["stations"]["port"]["excluded"], 1)
        self.assertEqual(diagnostic["stations"]["port"]["seen"], 0)

    def test_seal_is_idempotent_but_rejects_new_evidence(self):
        rows = readings()
        panel = self.panels(rows)
        self.assertEqual(panel, self.call("seal", {"program_id": "webbing", "revision": 1}))
        self.assertEqual(self.call("stage", shard(rows))["repeated"], len(rows))
        with self.assertRaisesRegex(InputError, "sealed panel"):
            self.call("stage", shard([reading("extra", "port", 0)]))

    def test_program_context_changes_reject_panel_before_write(self):
        with self.assertRaisesRegex(InputError, "register datum"):
            self.call("stage", {**shard(readings()), "datum": "different-bench"})
        self.assertEqual(self.call("inventory")["panels"], 0)

    def test_later_draft_does_not_replace_current_seal(self):
        original = self.panels()
        self.call("stage", shard(readings("aligned"), 2))
        report = self.call("diagnose", {"program": "webbing"})
        self.assertEqual(report["seal"], original["seal"])
        with self.assertRaisesRegex(InputError, "draft"):
            self.call("diagnose", {"program": "webbing", "revision": 2})
        with self.assertRaisesRegex(InputError, "previous draft"):
            self.call("stage", shard([], 3))

    def test_revision_cannot_skip_a_panel_number(self):
        with self.assertRaisesRegex(InputError, "immediately follow"):
            self.call("stage", shard([], 2))
        first = self.panels()
        self.assertEqual(first["revision"], 1)
        self.assertEqual(self.call("inventory")["panels"], 1)
