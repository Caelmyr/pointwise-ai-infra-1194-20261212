from pathlib import Path

from tests.support import Case, database_file
from trackproof.commands import run
from trackproof.claims.contracts import Job
from trackproof.claims.cutting import issue_for, position_for
from trackproof.catalog.service import find as find_program
from trackproof.ledger.service import open_ledger
from trackproof.shifts.publish import fetch
from trackproof.wire import InputError, decode
from trackproof.workshop import import_panel, job, program, readings

SAMPLES = Path(__file__).resolve().parents[1] / "samples"


def aligned(count=4, offset=0):
    return readings("aligned", count=count, offset=offset)


def opposed(count=4, offset=0):
    return readings("opposed", count=count, offset=offset)


def sample(name):
    return decode((SAMPLES / name).read_bytes())


class TestShiftHandoverTests(Case):
    def setUp(self):
        super().setUp()
        self.program()
        self.panels(opposed())
        self.open()
        self.queue("first-strip")
        self.queue("second-strip")
        self.queue("edge-check", "port")
        self.first = self.claim("first-strip", "lease-1",
                                {"port": 103, "starboard": 106})
        self.before_refresh = fetch(self.store, "evening")
        self.corrected = import_panel(self.store, aligned(), 2)
        self.plan = self.call("refresh", {"id": "evening", "revision": 2,
                                          "expected_generation": 1})

    def test_refresh_turns_the_remaining_shift_into_single_station_review(self):
        self.assertEqual(self.plan["mode"], "single_review")
        self.assertEqual(self.plan["generation"], 2)
        self.assertEqual(self.plan["stations"], ["port", "starboard"])
        self.assertNotIn("center", self.plan["stations"])
        self.assertEqual(self.call("inventory")["shifts"], 1)
        report = self.call("diagnose", {"program": "webbing"})
        self.assertEqual(report["stations"]["center"]["power"], "5/2")
        self.assertEqual(report["verdicts"]["center"], "over_budget")
        self.assertFalse(report["joint_ready"])

    def test_unclaimed_combined_task_is_handed_to_manual_with_its_identity(self):
        with self.assertRaises(InputError) as caught:
            self.claim("second-strip", "lease-2", {"port": 103, "starboard": 106})
        self.assertEqual(caught.exception.code, "manual_review_hold")
        jobs = {row["id"]: row for row in self.call("jobs", {"shift_id": "evening"})["jobs"]}
        self.assertEqual(jobs["second-strip"]["state"], "handed_to_manual_review")
        self.assertEqual(jobs["second-strip"]["holder"], "manual-review")
        self.assertEqual(jobs["second-strip"]["station"], "center")
        self.assertEqual(self.call("inventory")["receipts"], 1)

    def test_qualified_single_station_can_be_claimed_on_the_same_plan(self):
        slip = self.claim("edge-check", "lease-3", {"port": 105})
        self.assertEqual(slip["route"], "manual_review")
        self.assertEqual(slip["station"], "port")
        self.assertEqual(slip["mode"], "single_review")
        self.assertEqual(slip["generation"], 2)
        jobs = {row["id"]: row for row in self.call("jobs", {"shift_id": "evening"})["jobs"]}
        self.assertEqual(jobs["edge-check"]["state"], "issued")

    def test_issued_original_slip_and_request_are_never_rewritten(self):
        self.assertEqual(self.call("receipt", {"shift_id": "evening", "job_id": "first-strip"}),
                         self.first)
        self.assertEqual(self.call("request-receipt", {"shift_id": "evening",
                                                       "request_id": "lease-1"}), self.first)
        self.assertEqual(self.first["coordinate"], "209/2")
        self.assertEqual(self.first["generation"], 1)
        self.assertEqual(self.first["mode"], "joint")
        self.assertEqual(self.first["route"], "auto_cut")

    def test_joint_recovery_cannot_resume_the_delivered_shift(self):
        self.panels(opposed(offset=417), 3)
        report = self.call("diagnose", {"program": "webbing"})
        self.assertTrue(report["stations"]["center"]["eligible"])
        with self.assertRaises(InputError) as caught:
            self.call("refresh", {"id": "evening", "revision": 3, "expected_generation": 2})
        self.assertEqual(caught.exception.code, "joint_recovery_requires_new_shift")
        preserved = self.call("shift", {"shift_id": "evening"})
        self.assertEqual((preserved["revision"], preserved["generation"], preserved["mode"]),
                         (2, 2, "single_review"))
        jobs = {row["id"]: row["state"] for row in self.call("jobs", {"shift_id": "evening"})["jobs"]}
        self.assertEqual(jobs["second-strip"], "handed_to_manual_review")
        later = self.call("open-shift", {"id": "next-shift", "program": "webbing",
                                         "layout": "joint"})
        self.assertEqual((later["revision"], later["mode"]), (3, "joint"))
        self.assertEqual(later["stations"], ["port", "starboard", "center"])
        self.assertEqual(self.call("inventory")["shifts"], 2)

    def test_one_shift_never_carries_two_conflicting_plans(self):
        reports = self.call("journal", {"shift_id": "evening"})["events"]
        kinds = [event["kind"] for event in reports]
        self.assertEqual(kinds, ["published", "queued", "queued", "queued", "issued",
                                 "review_only"])
        self.assertEqual(reports[-1]["body"]["generation"], 2)
        self.assertEqual(reports[-1]["body"]["mode"], "single_review")
        with open_ledger(":memory:") as other:
            run(other, "program", program())
            import_panel(other, opposed())
            run(other, "open-shift", {"id": "evening", "program": "webbing", "layout": "joint"})
            with self.assertRaises(InputError):
                run(other, "open-shift", {"id": "evening", "program": "webbing",
                                          "layout": "port"})

    def test_naive_consumer_that_ignores_mode_and_stale_revision_is_observably_wrong(self):
        # A consumer holding the generation-1 plan and checking only station
        # membership would still print an automatic slip. That slip is a
        # conflict with the delivered plan, which is why the real consumer
        # re-reads the shift and refuses the task.
        job_row = Job.parse(job("evening", "second-strip", "center"))
        program_row = find_program(self.store, "webbing")
        coordinates, position = position_for(job_row, program_row,
                                             {"port": 103, "starboard": 106})
        naive = issue_for(job_row, self.before_refresh, "lease-2", coordinates, position)
        current = self.call("shift", {"shift_id": "evening"})
        self.assertEqual(naive["generation"], 1)
        self.assertNotEqual(naive["generation"], current["generation"])
        self.assertNotEqual(naive["evidence_id"], current["evidence"]["evidence_id"])
        self.assertEqual(naive["route"], "auto_cut")
        # The real consumer refuses the same task under the current plan.
        with self.assertRaises(InputError) as caught:
            self.claim("second-strip", "lease-2", coordinates)
        self.assertEqual(caught.exception.code, "manual_review_hold")
        # And the original, valid slip still reads back verbatim.
        self.assertEqual(self.call("receipt", {"shift_id": "evening", "job_id": "first-strip"}),
                         self.first)


class TestPendingRefreshTests(Case):
    def setUp(self):
        super().setUp()
        self.program()
        self.panels(opposed())
        self.open()
        self.queue("first-strip")
        self.queue("edge-check", "port")

    def test_unrefreshed_corrected_panel_already_holds_combined_work(self):
        import_panel(self.store, aligned(), 2)
        jobs = {row["id"]: row for row in self.call("jobs", {"shift_id": "evening"})["jobs"]}
        self.assertEqual(jobs["first-strip"]["state"], "suspended")
        self.assertFalse(jobs["first-strip"]["claimable"])
        self.assertEqual(jobs["edge-check"]["state"], "queued")
        with self.assertRaises(InputError) as caught:
            self.claim("first-strip", "lease-1", {"port": 103, "starboard": 106})
        self.assertEqual(caught.exception.code, "review_pending")
        self.assertEqual(self.call("inventory")["receipts"], 0)
        # A non-current draft is not evidence, so it cannot suspend the plan.
        self.assertEqual(self.call("shift", {"shift_id": "evening"})["generation"], 1)

    def test_qualified_single_station_survives_a_pending_joint_failure(self):
        import_panel(self.store, aligned(), 2)
        slip = self.claim("edge-check", "lease-2", {"port": 105})
        self.assertEqual(slip["route"], "manual_review")
        self.assertEqual(slip["generation"], 1)


class TestColdHandoverTests(Case):
    def test_corrected_panel_plan_and_original_slip_survive_cold_reopen(self):
        with database_file() as path:
            with open_ledger(path) as store:
                run(store, "program", program())
                import_panel(store, sample("evening-first-panel.json")["readings"], 1)
                run(store, "open-shift", {"id": "evening", "program": "webbing", "layout": "joint"})
                run(store, "queue", job("evening", "first-strip", "center"))
                run(store, "queue", job("evening", "second-strip", "center"))
                run(store, "queue", job("evening", "edge-check", "port"))
                original = run(store, "claim", {"shift": "evening", "job": "first-strip",
                                                "request": "lease-1",
                                                "positions": {"port": 103, "starboard": 106}})
                import_panel(store, sample("evening-corrected-panel.json")["readings"], 2)
                plan = run(store, "refresh", {"id": "evening", "revision": 2,
                                              "expected_generation": 1})
                self.assertEqual(plan["mode"], "single_review")
                review = run(store, "claim", {"shift": "evening", "job": "edge-check",
                                              "request": "lease-3", "positions": {"port": 105}})
            with open_ledger(path) as store:
                self.assertEqual(run(store, "receipt", {"shift_id": "evening",
                                                        "job_id": "first-strip"}), original)
                self.assertEqual(run(store, "request-receipt", {"shift_id": "evening",
                                                                "request_id": "lease-1"}),
                                 original)
                cold_plan = run(store, "shift", {"shift_id": "evening"})
                self.assertEqual((cold_plan["mode"], cold_plan["generation"], cold_plan["revision"]),
                                 ("single_review", 2, 2))
                jobs = {row["id"]: row for row in run(store, "jobs", {"shift_id": "evening"})["jobs"]}
                self.assertEqual(jobs["first-strip"]["state"], "issued")
                self.assertEqual(jobs["second-strip"]["state"], "handed_to_manual_review")
                self.assertEqual(jobs["edge-check"]["state"], "issued")
                self.assertEqual(run(store, "receipt", {"shift_id": "evening",
                                                        "job_id": "edge-check"}), review)
                self.assertEqual(run(store, "inventory", {})["shifts"], 1)
                history = run(store, "journal", {"shift_id": "evening"})["events"]
                modes = [event["body"].get("mode") for event in history
                         if event["kind"] in {"review_only", "refreshed"}]
                self.assertEqual(modes, ["single_review"])
                self.assertEqual([event["kind"] for event in history].count("review_only"), 1)

    def test_requalified_sample_opens_the_next_shift_only(self):
        with database_file() as path:
            with open_ledger(path) as store:
                run(store, "program", program())
                import_panel(store, sample("evening-first-panel.json")["readings"], 1)
                run(store, "open-shift", {"id": "evening", "program": "webbing",
                                          "layout": "joint"})
                run(store, "queue", job("evening", "second-strip", "center"))
                import_panel(store, sample("evening-corrected-panel.json")["readings"], 2)
                run(store, "refresh", {"id": "evening", "revision": 2,
                                       "expected_generation": 1})
                import_panel(store, sample("evening-requalified-panel.json")["readings"], 3)
                report = run(store, "diagnose", {"program": "webbing"})
                self.assertTrue(report["joint_ready"])
                self.assertEqual(report["stations"]["center"]["power"], "0")
                with self.assertRaises(InputError) as caught:
                    run(store, "refresh", {"id": "evening", "revision": 3,
                                           "expected_generation": 2})
                self.assertEqual(caught.exception.code, "joint_recovery_requires_new_shift")
            with open_ledger(path) as store:
                self.assertEqual(run(store, "shift", {"shift_id": "evening"})["mode"],
                                 "single_review")
                jobs = {row["id"]: row["state"]
                        for row in run(store, "jobs", {"shift_id": "evening"})["jobs"]}
                self.assertEqual(jobs["second-strip"], "handed_to_manual_review")
                later = run(store, "open-shift", {"id": "morning", "program": "webbing",
                                                  "layout": "joint"})
                self.assertEqual((later["revision"], later["mode"]), (3, "joint"))
                self.assertEqual(run(store, "inventory", {})["shifts"], 2)
