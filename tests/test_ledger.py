from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
import sqlite3

from tests.support import Case, database_file
from trackproof.commands import run
from trackproof.ledger.service import open_ledger
from trackproof.wire import InputError
from trackproof.workshop import demo, job


class TestLedgerTests(Case):
    def test_archive_enforces_foreign_keys_and_reports_integrity(self):
        report = self.call("storage-check")
        self.assertEqual(report, {"check": "ok", "foreign_keys": True, "schema": 1})
        with self.assertRaises(sqlite3.IntegrityError):
            with self.store.transaction(write=True):
                self.store.write("INSERT INTO jobs VALUES ('not-open','claim','center','floor')")
        self.assertEqual(self.call("inventory")["jobs"], 0)

    def test_failed_write_rolls_back_the_entire_transaction(self):
        with self.assertRaisesRegex(RuntimeError, "power loss"):
            with self.store.transaction(write=True):
                self.store.write("INSERT INTO programs VALUES ('webbing','x','{}')")
                self.store.write("INSERT INTO panels VALUES ('webbing',1,'draft','field',NULL)")
                raise RuntimeError("power loss")
        self.assertEqual(self.call("inventory")["programs"], 0)
        self.assertEqual(self.call("inventory")["panels"], 0)

    def test_archive_preserves_payload_on_cold_open(self):
        with database_file() as path:
            with open_ledger(path) as writer:
                first = demo(writer)["slip"]
                self.assertEqual(run(writer, "inventory", {})["receipts"], 1)
            with open_ledger(path) as reader:
                query = {"shift_id": "evening", "job_id": "first-strip"}
                self.assertEqual(run(reader, "receipt", query), first)
                journal = run(reader, "journal", {"shift_id": "evening"})["events"]
                self.assertEqual(journal[-1]["body"]["receipt"], first["receipt"])

    def test_receipt_and_issuance_event_are_atomic_across_connections(self):
        with database_file() as path:
            with open_ledger(path) as writer:
                demo(writer)
            with open_ledger(path) as reader:
                history = run(reader, "journal", {"shift_id": "evening"})["events"]
                receipt = run(reader, "receipt", {"shift_id": "evening", "job_id": "first-strip"})
            self.assertEqual([event["kind"] for event in history], ["published", "queued", "issued"])
            self.assertEqual(history[-1]["body"]["generation"], receipt["generation"])
            self.assertEqual(history[-1]["body"]["receipt"], receipt["receipt"])

    def test_competing_writers_can_only_claim_one_slip(self):
        with database_file() as path:
            with open_ledger(path) as writer:
                demo(writer)
                run(writer, "queue", job("evening", "competed", "center"))
            barrier = Barrier(2, timeout=2)

            def claim(request):
                with open_ledger(path) as store:
                    barrier.wait()
                    try:
                        return run(store, "claim", {"shift": "evening", "job": "competed", "request": request,
                                                     "positions": {"port": 7, "starboard": 8}})
                    except InputError as error:
                        return error.code

            with ThreadPoolExecutor(max_workers=2) as pool:
                result = list(pool.map(claim, ("device-A", "device-B")))
            self.assertEqual(result.count("conflict"), 1)
            with open_ledger(path) as final:
                self.assertEqual(run(final, "inventory", {})["receipts"], 2)

    def test_unknown_schema_refuses_to_modify_the_existing_file(self):
        with database_file() as path:
            with sqlite3.connect(path) as db:
                db.execute("PRAGMA user_version=19")
            with self.assertRaisesRegex(InputError, "unsupported database schema 19"):
                open_ledger(path)
            with sqlite3.connect(path) as db:
                self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 19)
