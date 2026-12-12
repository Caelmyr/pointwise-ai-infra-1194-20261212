"""Marginal feeds and same-standard joint pairing."""

from dataclasses import dataclass
from fractions import Fraction

from .contracts import CenterEstimate, PairSummary, SampleSummary
from ..catalog.contracts import CHANNELS


@dataclass(slots=True)
class Moments:
    count: int = 0
    total: int = 0
    square_total: int = 0
    minimum: int | None = None
    maximum: int | None = None

    def push(self, value):
        self.count += 1
        self.total += value
        self.square_total += value * value
        self.minimum = value if self.minimum is None else min(value, self.minimum)
        self.maximum = value if self.maximum is None else max(value, self.maximum)

    def finish(self):
        return SampleSummary(self.count, self.total, self.square_total, self.minimum, self.maximum)


def collect(rows):
    feeds = {channel: Moments() for channel in CHANNELS}
    rejected = dict.fromkeys(CHANNELS, 0)
    fixtures = {channel: set() for channel in CHANNELS}
    for row in rows:
        channel = row["channel"]
        if row["status"] == "verified":
            feeds[channel].push(row["measured"] - row["reference"])
            fixtures[channel].add(row["fixture"])
        else:
            rejected[channel] += 1
    return (
        {channel: moments.finish() for channel, moments in feeds.items()},
        rejected,
        {channel: sorted(stations) for channel, stations in fixtures.items()},
    )


def _pair_moments(residuals, incompatible, loose):
    if not residuals:
        return None
    return PairSummary(
        count=len(residuals),
        total=sum(residuals, Fraction(0)),
        square_total=sum((value * value for value in residuals), Fraction(0)),
        minimum=min(residuals),
        maximum=max(residuals),
        incompatible=incompatible,
        loose=loose,
    )


def _order(row):
    return (row["fixture"], row["reference"], row["measured"])


def pair_center(rows, minimum):
    """Average the two verified feeds only where they share piece and reference.

    A logical piece observed by one channel is loose evidence and cannot support
    the joint estimate. Two channels that name different reference edges for the
    same piece are internally incompatible rather than pairable. Order, shard
    boundaries, repeated delivery and a common reference translation do not
    change the paired residuals.
    """

    pieces = {}
    rejected = 0
    for row in rows:
        if row["status"] != "verified":
            rejected += 1
            continue
        channel = row["channel"]
        entry = pieces.setdefault(row["piece"], {})
        # The archive holds one row per piece and channel, but a caller may
        # feed already-decoded rows: keep the decision independent of order by
        # selecting the smallest canonical row, not the last one seen.
        current = entry.get(channel)
        if current is None or _order(row) < _order(current):
            entry[channel] = row

    residuals = []
    fixtures = set()
    incompatible = 0
    loose = 0
    for channels in pieces.values():
        port = channels.get("port")
        starboard = channels.get("starboard")
        if port is None or starboard is None:
            loose += 1
            continue
        if port["reference"] != starboard["reference"]:
            incompatible += 1
            continue
        residuals.append(Fraction(
            (port["measured"] - port["reference"]) + (starboard["measured"] - starboard["reference"]),
            2,
        ))
        fixtures.add(port["fixture"])
        fixtures.add(starboard["fixture"])
    summary = _pair_moments(residuals, incompatible, loose)
    return CenterEstimate(
        summary=summary,
        support=len(residuals),
        minimum=minimum,
        source="same_standard_pairs",
        incompatible=incompatible,
        loose=loose,
        rejected=rejected,
        fixtures=tuple(sorted(fixtures)),
    )
