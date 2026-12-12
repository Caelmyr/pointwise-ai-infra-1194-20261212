"""Console fixtures that use the same transaction boundary as operators."""

from contextlib import contextmanager
from tempfile import TemporaryDirectory
from pathlib import Path
import unittest

from trackproof.commands import run
from trackproof.ledger.service import open_ledger
from trackproof.workshop import import_panel, job, program, readings


class Case(unittest.TestCase):
    def setUp(self):
        self.store = open_ledger(":memory:")
        self.addCleanup(self.store.close)

    def call(self, action, body=None):
        return run(self.store, action, {} if body is None else body)

    def program(self, data=None):
        return self.call("program", program() if data is None else data)

    def panels(self, rows=None, revision=1):
        return import_panel(self.store, readings() if rows is None else rows, revision)

    def open(self, identifier="evening", layout="joint", **options):
        return self.call("open-shift", {"id": identifier, "program": "webbing", "layout": layout, **options})

    def queue(self, identifier="first-strip", station="center"):
        return self.call("queue", job("evening", identifier, station))

    def claim(self, identifier="first-strip", request="lease-gate", positions=None):
        return self.call("claim", {"shift": "evening", "job": identifier, "request": request,
                                   "positions": {"port": 1, "starboard": 2} if positions is None else positions})


@contextmanager
def database_file():
    with TemporaryDirectory() as directory:
        yield Path(directory, "evening.sqlite3")
