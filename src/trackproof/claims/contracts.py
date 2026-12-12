"""Queue entries and physical claim requests."""

from dataclasses import dataclass

from ..catalog.contracts import STATIONS
from ..wire import key, record, selected


@dataclass(frozen=True, slots=True)
class Job:
    shift: str
    id: str
    station: str
    delivery: str

    @classmethod
    def parse(cls, body):
        body = record(body, ("shift", "id", "station", "delivery"))
        return cls(key(body["shift"], "shift"), key(body["id"], "job"),
                   selected(body["station"], STATIONS, "station"),
                   key(body["delivery"], "delivery"))

    @classmethod
    def row(cls, row):
        return cls(row["shift_id"], row["id"], row["station"], row["delivery"])

    def public(self):
        return {"shift": self.shift, "id": self.id, "station": self.station, "delivery": self.delivery}


@dataclass(frozen=True, slots=True)
class Claim:
    shift: str
    job: str
    request: str
    positions: dict

    @classmethod
    def parse(cls, body):
        body = record(body, ("shift", "job", "request", "positions"))
        return cls(key(body["shift"], "shift"), key(body["job"], "job"),
                   key(body["request"], "request"), record(body["positions"], (), ("port", "starboard")))
