from tests.support import Case
from trackproof.wire import InputError
from trackproof.workshop import readings


class TestClaimTests(Case):
    def setUp(self):
        super().setUp()
        self.program()
        self.panels()
        self.open()

    def test_joint_slip_contains_exact_midpoint_and_evidence_identity(self):
        self.queue()
        claim = self.claim(positions={"starboard": 3, "port": -4})
        self.assertEqual(claim["coordinate"], "-1/2")
        self.assertEqual(claim["route"], "auto_cut")
        report = self.call("diagnose", {"program": "webbing"})
        self.assertEqual(claim["evidence_id"], report["evidence_id"])
        self.assertEqual(claim["seal"], report["seal"])

    def test_review_slip_is_a_distinct_deliverable_with_one_input(self):
        self.queue(station="port")
        result = self.claim(positions={"port": 0})
        self.assertEqual(result["route"], "manual_review")
        self.assertEqual(result["coordinate"], "0")
        self.assertEqual(result["delivery"], "floor-desk")
        self.assertEqual(result["station"], "port")

    def test_request_retry_stays_linked_to_original_file(self):
        self.queue()
        original = self.claim()
        self.panels(readings(offset=10), 2)
        self.call("refresh", {"id": "evening", "revision": 2, "expected_generation": 1})
        self.assertEqual(self.claim(), original)
        download = self.call("request-receipt", {"shift_id": "evening", "request_id": "lease-gate"})
        self.assertEqual(download, original)
        self.assertEqual(download["generation"], 1)

    def test_reused_request_rejects_changed_position_or_job(self):
        self.queue()
        self.queue("second")
        self.claim()
        with self.assertRaisesRegex(InputError, "different operation"):
            self.claim(positions={"port": 4, "starboard": 2})
        with self.assertRaisesRegex(InputError, "different operation"):
            self.claim("second")
        states = {job["id"]: job["state"] for job in self.call("jobs", {"shift_id": "evening"})["jobs"]}
        self.assertEqual(states, {"first-strip": "issued", "second": "queued"})

    def test_invalid_coordinates_leave_job_unclaimed(self):
        self.queue()
        for data in ({"port": 1}, {"port": 1, "starboard": False},
                     {"port": 1, "starboard": 2, "auxiliary": 4}):
            with self.subTest(data=data), self.assertRaises(InputError):
                self.claim(positions=data)
        self.assertEqual(self.call("inventory")["receipts"], 0)
        slip = self.claim()
        self.assertEqual(slip["job"], "first-strip")

    def test_different_request_id_cannot_take_the_same_physical_job(self):
        self.queue()
        slip = self.claim()
        with self.assertRaisesRegex(InputError, "already been claimed"):
            self.claim(request="different")
        self.assertEqual(self.call("inventory")["receipts"], 1)
        self.assertEqual(self.call("receipt", {"shift_id": "evening", "job_id": "first-strip"}), slip)

    def test_same_job_id_does_not_conflate_two_distinct_shifts(self):
        self.queue()
        slip = self.claim()
        self.open("third-shift")
        self.call("queue", {"shift": "third-shift", "id": "first-strip",
                            "station": "center", "delivery": "floor-desk"})
        other_slip = self.call("claim", {"shift": "third-shift", "job": "first-strip",
                                         "request": "lease-gate", "positions": slip["positions"]})
        self.assertNotEqual(other_slip["receipt"], slip["receipt"])
        self.assertEqual(other_slip["shift"], "third-shift")
