"""Wire and durable representation of a calibration agreement."""

from dataclasses import dataclass
from fractions import Fraction

from ..wire import integer, key, ratio, record

CHANNELS = ("port", "starboard")
STATIONS = ("center", *CHANNELS)
FORMATS = ("joint", *CHANNELS)


@dataclass(frozen=True, slots=True)
class Program:
    id: str
    material: str
    datum: str
    minimum: int
    port_limit: Fraction
    starboard_limit: Fraction
    center_limit: Fraction
    coordinate_limit: int

    @classmethod
    def parse(cls, value):
        fields = ("id", "material", "datum", "minimum", "limits", "coordinate_limit")
        item = record(value, fields)
        limits = record(item["limits"], STATIONS)
        return cls(
            key(item["id"], "id"),
            key(item["material"], "material"),
            key(item["datum"], "datum"),
            integer(item["minimum"], "minimum", 2, 10_000),
            ratio(limits["port"], "port limit"),
            ratio(limits["starboard"], "starboard limit"),
            ratio(limits["center"], "center limit"),
            integer(item["coordinate_limit"], "coordinate_limit", 1, 10**9),
        )

    def public(self):
        return {
            "id": self.id,
            "material": self.material,
            "datum": self.datum,
            "minimum": self.minimum,
            "limits": {
                "port": str(self.port_limit),
                "starboard": str(self.starboard_limit),
                "center": str(self.center_limit),
            },
            "coordinate_limit": self.coordinate_limit,
        }


@dataclass(frozen=True, slots=True)
class Station:
    id: str
    inputs: tuple[str, ...]
    operation: str
    automatic: bool

    def public(self, program):
        return {
            "station": self.id,
            "required_inputs": list(self.inputs),
            "action": self.operation,
            "automatic": self.automatic,
            "coordinate_bounds": [-program.coordinate_limit, program.coordinate_limit],
        }


STATION_SPECS = {
    "port": Station("port", ("port",), "manual_review", False),
    "starboard": Station("starboard", ("starboard",), "manual_review", False),
    "center": Station("center", CHANNELS, "auto_cut", True),
}
