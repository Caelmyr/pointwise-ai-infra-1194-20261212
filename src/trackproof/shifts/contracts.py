"""Workcell plan requests and read models.

A shift plan carries one delivery mode. ``joint`` continues same-standard
automated cutting. ``single_review`` is strategy one: after a corrected panel
no longer proves a shared reference, the remaining shift delivers only
single-station review, while combined cutting tasks are handed to manual work
under their original queue identity. A shift that has entered
``single_review`` never returns to joint delivery; a later qualifying joint
panel opens the next shift instead.
"""

from dataclasses import dataclass

from ..catalog.contracts import FORMATS
from ..panels.contracts import revision as check_revision
from ..wire import decode, integer, key, record, selected

MODE_JOINT = "joint"
MODE_SINGLE_REVIEW = "single_review"
MODES = (MODE_JOINT, MODE_SINGLE_REVIEW)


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
    mode: str
    generation: int
    evidence: dict
    stations: tuple[str, ...]

    @classmethod
    def row(cls, row):
        return cls(row["id"], row["program"], row["revision"], row["layout"], row["mode"],
                   row["generation"], decode(row["evidence"]), tuple(decode(row["stations"])))

    @property
    def joint(self):
        return self.layout == "joint"

    @property
    def single_review(self):
        return self.mode == MODE_SINGLE_REVIEW

    def public(self):
        return {
            "id": self.id,
            "program": self.program,
            "revision": self.revision,
            "layout": self.layout,
            "mode": self.mode,
            "generation": self.generation,
            "stations": list(self.stations),
            "evidence": self.evidence,
        }
