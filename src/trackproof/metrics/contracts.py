"""Exact marginal summaries, with explicit empty evidence."""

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


def as_ratio(value):
    return str(value) if value is not None else None


@dataclass(frozen=True, slots=True)
class CenterEstimate:
    power: Fraction | None
    source: str
    support: int
    usable: bool

    def public(self):
        return {
            "power": as_ratio(self.power),
            "source": self.source,
            "support": self.support,
            "usable": self.usable,
        }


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
