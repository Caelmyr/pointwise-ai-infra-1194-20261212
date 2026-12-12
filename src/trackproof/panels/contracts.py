"""Panel reading and import contracts."""

from dataclasses import dataclass

from ..catalog.contracts import CHANNELS
from ..catalog.service import coordinate
from ..wire import array, integer, key, record, selected

STATUSES = ("verified", "obscured", "unreadable")
MAX_SHARD = 4000


def revision(value):
    return integer(value, "revision", 1, 1_000_000)


@dataclass(frozen=True, slots=True)
class Reading:
    piece: str
    channel: str
    fixture: str
    status: str
    reference: int | None
    measured: int | None

    @classmethod
    def parse(cls, item, program):
        value = record(item, ("piece", "channel", "fixture", "status"), ("reference", "measured"))
        status = selected(value["status"], STATUSES, "status")
        live = status == "verified"
        return cls(
            key(value["piece"], "piece"),
            selected(value["channel"], CHANNELS, "channel"),
            key(value["fixture"], "fixture"),
            status,
            coordinate(program, value.get("reference"), "reference") if live else None,
            coordinate(program, value.get("measured"), "measured") if live else None,
        )

    def public(self):
        return {
            "piece": self.piece,
            "channel": self.channel,
            "fixture": self.fixture,
            "status": self.status,
            "reference": self.reference,
            "measured": self.measured,
        }

    @property
    def usable(self):
        return self.status == "verified"


def shard_inputs(body):
    payload = record(body, ("program", "revision", "label", "material", "datum", "readings"))
    return (
        key(payload["program"], "program"),
        revision(payload["revision"]),
        key(payload["label"], "label"),
        key(payload["material"], "material"),
        key(payload["datum"], "datum"),
        array(payload["readings"], "readings", MAX_SHARD),
    )
