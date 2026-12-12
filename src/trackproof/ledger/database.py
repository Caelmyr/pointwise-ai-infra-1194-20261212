"""Small connection owner with explicit command-level transaction scope."""

from contextlib import contextmanager
from pathlib import Path
import sqlite3

from .contracts import SCHEMA, VERSION
from ..wire import InputError


def _upgrade_plan_mode(connection):
    """Add the shift mode column to archives written before it existed.

    The structural check keeps the archive version stable: an early version 1
    file simply predates the plan mode column and is upgraded in place without
    touching its program, panel, job or receipt rows.
    """
    columns = {row[1] for row in connection.execute("PRAGMA table_info(shifts)")}
    if "mode" in columns:
        return
    connection.executescript(
        "BEGIN IMMEDIATE;"
        "ALTER TABLE shifts ADD COLUMN mode TEXT NOT NULL DEFAULT 'joint' "
        "CHECK(mode IN ('joint', 'single_review'));"
        "UPDATE shifts SET mode=CASE WHEN layout='joint' THEN 'joint' ELSE 'single_review' END;"
        "COMMIT;"
    )


class Database:
    def __init__(self, path):
        self.path = str(path)
        if self.path != ":memory:" and not Path(self.path).parent.is_dir():
            raise InputError("database directory does not exist")
        try:
            self.connection = sqlite3.connect(self.path, timeout=8, isolation_level=None)
        except sqlite3.OperationalError as exc:
            raise InputError("could not open the database") from exc
        self.connection.row_factory = sqlite3.Row
        try:
            self.connection.execute("PRAGMA foreign_keys=ON")
            self.connection.execute("PRAGMA busy_timeout=8000")
            self.connection.execute("PRAGMA journal_mode=WAL")
            version = self.one("PRAGMA user_version")[0]
            if version == 0:
                self._initialize()
            elif version != VERSION:
                raise InputError(f"unsupported database schema {version}")
            else:
                _upgrade_plan_mode(self.connection)
        except BaseException:
            self.connection.close()
            raise

    def _initialize(self):
        self.connection.executescript(f"BEGIN IMMEDIATE;\n{SCHEMA}\nPRAGMA user_version={VERSION};\nCOMMIT;")

    def close(self):
        self.connection.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    @contextmanager
    def transaction(self, write=False):
        try:
            self.connection.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            try:
                yield self
                self.connection.commit()
            except BaseException:
                self.connection.rollback()
                raise
        except sqlite3.OperationalError as exc:
            if exc.sqlite_errorcode & 0xFF in (sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED):
                raise InputError("workcell database is busy, retry request", "storage_busy", 503) from exc
            raise

    def write(self, sql, parameters=()):
        return self.connection.execute(sql, parameters).rowcount

    def one(self, sql, parameters=()):
        return self.connection.execute(sql, parameters).fetchone()

    def all(self, sql, parameters=()):
        return self.connection.execute(sql, parameters).fetchall()

    def iterate(self, sql, parameters=()):
        return iter(self.connection.execute(sql, parameters))


    def schema_state(self):
        state = self.one("PRAGMA quick_check")
        foreign_keys = self.one("PRAGMA foreign_keys")
        return {
            "check": state[0],
            "foreign_keys": bool(foreign_keys[0]),
            "schema": self.one("PRAGMA user_version")[0],
        }
