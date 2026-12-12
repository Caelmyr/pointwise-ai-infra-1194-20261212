from tests.support import Case
from trackproof.wire import InputError
from trackproof.workshop import program


class TestProgramTests(Case):
    def test_program_version_has_canonical_rational_inputs(self):
        body = program()
        first = self.program(body)
        body["limits"]["center"] = "6/4"
        next_send = self.program(body)
        self.assertEqual(first["version"], next_send["version"])
        self.assertTrue(first["created"])
        self.assertFalse(next_send["created"])
        self.assertEqual(next_send["program"]["limits"]["center"], "3/2")

    def test_changed_program_agreement_cannot_replace_existing_program(self):
        body = program()
        self.program(body)
        body["datum"] = "other-origin"
        with self.assertRaisesRegex(InputError, "different agreement"):
            self.program(body)
        lookup = self.call("program-show", {"program_id": "webbing"})
        self.assertEqual(lookup["program"]["datum"], "bench-datum")

    def test_boolean_minimum_rejected_before_registration(self):
        body = program()
        body["minimum"] = True
        with self.assertRaisesRegex(InputError, "minimum must be an integer"):
            self.program(body)
        self.assertEqual(self.call("programs"), [])

    def test_invalid_rational_cannot_create_program(self):
        for value in (-1, "1/0", 1.5, "000/2"):
            with self.subTest(value=value):
                data = program()
                data["limits"]["center"] = value
                with self.assertRaisesRegex(InputError, "nonnegative rational"):
                    self.program(data)
        self.assertEqual(self.call("inventory")["programs"], 0)

    def test_program_filter_is_qualified_by_context(self):
        self.program(program("original"))
        self.program({**program("bench-B"), "datum": "datum-B"})
        self.program({**program("foil"), "material": "foil"})
        match = self.call("programs", {"material": "coated-strip", "datum": "bench-datum"})
        self.assertEqual([row["program"]["id"] for row in match], ["original"])
        self.assertEqual(len(self.call("programs", {"material": "coated-strip"})), 2)

    def test_workcell_service_describes_station_inputs_and_real_actions(self):
        self.program({**program(), "coordinate_limit": 40})
        result = self.call("program-show", {"program_id": "webbing"})["workcell"]
        stations = {spec["station"]: spec for spec in result["station_definitions"]}
        self.assertEqual(stations["port"]["required_inputs"], ["port"])
        self.assertFalse(stations["starboard"]["automatic"])
        self.assertEqual(stations["center"]["action"], "auto_cut")
        self.assertEqual(stations["center"]["coordinate_bounds"], [-40, 40])
        self.assertEqual(result["formats"]["joint"], ["port", "starboard", "center"])

    def test_unknown_program_lookup_is_a_not_found(self):
        with self.assertRaises(InputError) as result:
            self.call("program-show", {"program_id": "webbing"})
        self.assertEqual(result.exception.status, 404)
