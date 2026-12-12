"""Exact marginal summaries and same-standard pair summaries."""

from dataclasses import dataclass
from fractions import Fraction


@dataclass(frozen=True, slots=True)
class SampleSummary:
    count: int
    total: int
    square_total: int
    minimum: int | None
    maximum: int | None

    @property
    def average(self):
        return Fraction(self.total, self.count) if self.count else None

    @property
    def power(self):
        return Fraction(self.square_total, self.count) if self.count else None

    @property
    def spread(self):
        if not self.count:
            return None
        return self.power - self.average ** 2

    @property
    def extent(self):
        return self.maximum - self.minimum if self.count else None

    def public(self):
        return {
            "range": self.extent,
            "seen": self.count,
            "mean": as_ratio(self.average),
            "power": as_ratio(self.power),
            "spread": as_ratio(self.spread),
            "minimum": self.minimum,
            "maximum": self.maximum,
        }


@dataclass(frozen=True, slots=True)
class PairSummary:
    """Moments of the joint residual of same-piece, same-reference pairs."""

    count: int
    total: Fraction
    square_total: Fraction
    minimum: Fraction | None
    maximum: Fraction | None
    incompatible: int = 0
    loose: int = 0

    @property
    def average(self):
        return self.total / self.count if self.count else None

    @property
    def power(self):
        return self.square_total / self.count if self.count else None

    @property
    def spread(self):
        if not self.count:
            return None
        return self.power - self.average ** 2

    @property
    def extent(self):
        return self.maximum - self.minimum if self.count else None

    def public(self):
        return {
            "range": as_ratio(self.extent),
            "pairs": self.count,
            "mean": as_ratio(self.average),
            "power": as_ratio(self.power),
            "spread": as_ratio(self.spread),
            "minimum": as_ratio(self.minimum),
            "maximum": as_ratio(self.maximum),
            "incompatible": self.incompatible,
            "loose": self.loose,
        }


def as_ratio(value):
    return str(value) if value is not None else None


@dataclass(frozen=True, slots=True)
class CenterEstimate:
    summary: PairSummary | None
    support: int
    minimum: int
    source: str
    incompatible: int
    loose: int
    rejected: int
    fixtures: tuple[str, ...]

    @property
    def power(self):
        return self.summary.power if self.summary is not None else None

    @property
    def usable(self):
        return self.support >= self.minimum and self.incompatible == 0 and self.summary is not None

    def public(self):
        content = {
            "source": self.source,
            "support": self.support,
            "usable": self.usable,
            "incompatible": self.incompatible,
            "loose": self.loose,
            "excluded": self.rejected,
            "fixtures": list(self.fixtures),
        }
        if self.summary is None:
            content.update({
                "range": None,
                "pairs": 0,
                "mean": None,
                "power": None,
                "spread": None,
                "minimum": None,
                "maximum": None,
            })
        else:
            content.update(self.summary.public())
        return content


@dataclass(frozen=True, slots=True)
class Budget:
    budget: Fraction
    support: int
    minimum: int
    power: Fraction | None

    def public(self):
        enough = self.support >= self.minimum
        headroom = self.budget - self.power if self.power is not None else None
        return {
            "budget": as_ratio(self.budget),
            "headroom": as_ratio(headroom),
            "shortfall": max(0, self.minimum - self.support),
            "eligible": enough and headroom is not None and headroom >= 0,
            "enough": enough,
        }
