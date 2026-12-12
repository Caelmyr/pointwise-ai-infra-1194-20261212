"""Journal over durable workcell state."""

from .database import Database
from ..wire import decode, integer, render


def open_ledger(path):
    return Database(path)


def event(store, shift, kind, body):
    store.write("INSERT INTO journal(shift_id,kind,body) VALUES (?,?,?)", (shift, kind, render(body)))


def events(store, shift, after=0, limit=100):
    integer(after, "after", 0, 2**63 - 1)
    integer(limit, "limit", 1, 250)
    rows = store.all(
        "SELECT serial,kind,body FROM journal WHERE shift_id=? AND serial>? ORDER BY serial LIMIT ?",
        (shift, after, limit),
    )
    return [{"serial": row["serial"], "kind": row["kind"], "body": decode(row["body"])} for row in rows]


def inventory(store):
    return {table: store.one(f"SELECT count(*) FROM {table}")[0]
            for table in ("programs", "panels", "readings", "shifts", "jobs", "receipts")}


def check(store):
    return store.schema_state()
