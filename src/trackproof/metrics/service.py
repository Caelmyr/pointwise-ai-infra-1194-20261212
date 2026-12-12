"""Calibration analysis shared by diagnostics and shift qualification."""

from .contracts import Budget
from .residuals import collect, independent_center
from ..catalog.contracts import CHANNELS
from ..catalog.service import budget_for


def summarize(program, rows):
    marginal, rejected, fixtures = collect(rows)
    center = independent_center(marginal, program.minimum)
    stations = {}
    for channel in CHANNELS:
        metrics = marginal[channel]
        budget = budget_for(program, channel)
        capacity = Budget(budget, metrics.count, program.minimum, metrics.power)
        stations[channel] = {
            **metrics.public(),
            "excluded": rejected[channel],
            "fixtures": fixtures[channel],
            **capacity.public(),
        }
    center_budget = budget_for(program, "center")
    stations["center"] = {
        **center.public(),
        **Budget(center_budget, center.support, program.minimum, center.power).public(),
    }
    return stations


def verdict(metrics):
    if not metrics["enough"]:
        return "support_missing"
    if not metrics["eligible"]:
        return "over_budget"
    return "within_budget"


def diagnostics(stations):
    return {name: verdict(result) for name, result in stations.items()}
