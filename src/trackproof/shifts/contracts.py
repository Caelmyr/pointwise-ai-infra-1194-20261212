"""Workcell plan requests and read models."""

from dataclasses import dataclass

from ..catalog.contracts import FORMATS
from ..panels.contracts import revision as check_revision
from ..wire import decode, integer, key, record, selected


@dataclass(frozen=True, slots=True)
class Opening:
    id: str
    program: str
    layout: str
    revision: int | None

    @classmethod
    def parse(cls, body):
        body = record(body, ("id", "program", "layout"), ("revision",))
        return cls(key(body["id"], "id"), key(body["program"], "program"),
                   selected(body["layout"], FORMATS, "layout"),
                   check_revision(body["revision"]) if "revision" in body else None)


@dataclass(frozen=True, slots=True)
class Refresh:
    id: str
    revision: int
    expected_generation: int

    @classmethod
    def parse(cls, body):
        body = record(body, ("id", "revision", "expected_generation"))
        return cls(key(body["id"], "id"), check_revision(body["revision"]),
                   integer(body["expected_generation"], "expected_generation", 1, 10**6))


@dataclass(frozen=True, slots=True)
class Shift:
    id: str
    program: str
    revision: int
    layout: str
    generation: int
    evidence: dict
    stations: tuple[str, ...]

    @classmethod
    def row(cls, row):
        return cls(row["id"], row["program"], row["revision"], row["layout"], row["generation"],
                   decode(row["evidence"]), tuple(decode(row["stations"])))

    def public(self):
        return {
            "id": self.id,
            "program": self.program,
            "revision": self.revision,
            "layout": self.layout,
            "generation": self.generation,
            "stations": list(self.stations),
            "evidence": self.evidence,
        }
