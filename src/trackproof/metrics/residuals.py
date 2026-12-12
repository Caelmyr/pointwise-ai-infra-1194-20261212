"""Integer accumulation for either marginal feed."""

from dataclasses import dataclass
from fractions import Fraction

from .contracts import CenterEstimate, SampleSummary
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


def independent_center(marginal, minimum):
    port, starboard = (marginal[channel] for channel in CHANNELS)
    support = min(port.count, starboard.count)
    if support == 0:
        return CenterEstimate(None, "independent_feeds", 0, False)
    center_spread = (port.spread + starboard.spread) / 4
    center_location = (port.average + starboard.average) / 2
    return CenterEstimate(Fraction(center_spread + center_location ** 2),
                          "independent_feeds", support, support >= minimum)
