from pathlib import Path
from unittest.mock import patch
from io import StringIO
import unittest

from tests.support import database_file
from trackproof.__main__ import body, main
from trackproof.api import PATHS
from trackproof.commands import routes
from trackproof.ledger.service import open_ledger
from trackproof.wire import InputError, decode, render
from trackproof.workshop import program


class TestInterfaceTests(unittest.TestCase):
    def test_operator_route_description_matches_real_dispatch(self):
        mapping = {item["command"]: item["path"] for item in routes()}
        with open_ledger(":memory:") as store:
            registered = PATHS[mapping["program"]].call(store, program())
            self.assertTrue(registered["created"])
            archive = PATHS[mapping["inventory"]].call(store, {})
            self.assertEqual(archive["programs"], 1)
        self.assertEqual(mapping["claim"], "/jobs/claim")
        self.assertEqual(mapping["diagnose"], "/panels/diagnose")

    def test_cli_persists_program_and_declares_sqlite_inventory(self):
        with database_file() as path:
            output = StringIO()
            with patch("sys.stdout", output):
                self.assertEqual(main(["--db", str(path), "program", render(program())]), 0)
                self.assertEqual(main(["--db", str(path), "inventory"]), 0)
            one, two = map(decode, output.getvalue().splitlines())
        self.assertEqual(one["program"]["id"], "webbing")
        self.assertEqual(two["programs"], 1)

    def test_invalid_cli_input_returns_a_structured_operator_error(self):
        stderr = StringIO()
        with patch("sys.stderr", stderr):
            status = main(["--db", ":memory:", "seal", '{"revision":1}'])
        error = decode(stderr.getvalue())
        self.assertEqual(status, 1)
        self.assertEqual(error["error"], "invalid")
        self.assertIn("program_id", error["message"])

    def test_input_file_and_standard_input_share_canonical_parser(self):
        fixture = Path(__file__).resolve().parents[1] / "samples" / "webbing-program.json"
        self.assertEqual(body(f"@{fixture}"), program())
        with patch("sys.stdin", StringIO(render(program()))):
            self.assertEqual(body("-"), program())
        with self.assertRaisesRegex(InputError, "duplicate JSON field"):
            decode('{"id":1,"id":2}')
        with self.assertRaisesRegex(InputError, "nonfinite"):
            decode('{"measurement":NaN}')

    def test_demo_reports_cold_readable_slip_identity(self):
        output = StringIO()
        with patch("sys.stdout", output):
            self.assertEqual(main(["demo"]), 0)
        result = decode(output.getvalue())
        self.assertTrue(result["verified_receipt"])
        self.assertEqual(result["report"][-1]["station"], "center")
        self.assertEqual(result["plan"]["evidence"]["evidence_id"], result["slip"]["evidence_id"])
