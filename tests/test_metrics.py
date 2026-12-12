from tests.support import Case
from trackproof.workshop import program, reading, readings


class TestMetricsTests(Case):
    def setUp(self):
        super().setUp()
        self.program()

    def report(self):
        return self.call("diagnose", {"program": "webbing"})

    def test_zero_spread_and_exact_biased_power(self):
        rows = [reading(f"piece-{part}", channel, 7, 4)
                for part in range(4) for channel in ("port", "starboard")]
        self.panels(rows)
        metrics = self.report()["stations"]["port"]
        self.assertEqual(metrics["power"], "9")
        self.assertEqual(metrics["spread"], "0")
        self.assertEqual(metrics["mean"], "3")
        self.assertFalse(metrics["eligible"])

    def test_large_reference_translation_preserves_exact_moments(self):
        high = readings(offset=999_999_990)
        self.panels(high)
        original = self.report()["stations"]["port"]
        self.assertEqual((original["mean"], original["power"], original["spread"]), ("0", "5/2", "5/2"))
        self.assertEqual((original["minimum"], original["maximum"], original["range"]), (-2, 2, 4))

    def test_empty_evidence_does_not_create_a_power_estimate(self):
        self.panels([])
        report = self.report()
        self.assertEqual(report["verdicts"]["center"], "support_missing")
        self.assertIsNone(report["stations"]["center"]["power"])
        self.assertEqual(report["stations"]["port"]["shortfall"], 4)

    def test_tail_reading_counts_only_for_its_feed(self):
        rows = readings(count=4)
        rows.append(reading("strip-loose", "port", 2, fixture="jig-B"))
        self.panels(rows)
        result = self.report()["stations"]
        self.assertEqual(result["port"]["seen"], 5)
        self.assertEqual(result["starboard"]["seen"], 4)
        self.assertEqual(result["port"]["power"], "14/5")
        self.assertEqual(result["port"]["fixtures"], ["jig-A", "jig-B"])

    def test_cutoff_is_closed_on_the_exact_budget(self):
        other = {**program("spaced"), "minimum": 2,
                 "limits": {"port": "5/2", "starboard": 3, "center": "3/2"}}
        self.program(other)
        from trackproof.workshop import import_panel
        import_panel(self.store, readings(), identifier="spaced")
        port = self.call("diagnose", {"program": "spaced"})["stations"]["port"]
        self.assertEqual(port["headroom"], "0")
        self.assertTrue(port["eligible"])

    def test_excluded_rows_inflate_neither_marginal_nor_moments(self):
        rows = readings(count=3)
        rows.append(reading("extra", "port", 9999, status="obscured"))
        self.panels(rows)
        stats = self.report()["stations"]["port"]
        self.assertEqual((stats["seen"], stats["excluded"], stats["power"]), (3, 1, "2"))
        self.assertEqual(self.report()["verdicts"]["port"], "support_missing")

    def test_strict_single_feed_overrun_leaves_valid_other_station(self):
        rows = [reading(f"s{i}", channel, 4 if channel == "port" else 0)
                for i in range(4) for channel in ("port", "starboard")]
        self.panels(rows)
        verdicts = self.report()["verdicts"]
        self.assertEqual(verdicts["port"], "over_budget")
        self.assertEqual(verdicts["starboard"], "within_budget")
