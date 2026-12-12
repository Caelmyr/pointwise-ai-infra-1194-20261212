"""Calibration analysis shared by diagnostics and shift qualification."""

from .contracts import Budget
from .residuals import collect, pair_center
from ..catalog.contracts import CHANNELS
from ..catalog.service import budget_for


def summarize(program, rows):
    rows = list(rows)
    marginal, rejected, fixtures = collect(rows)
    center = pair_center(rows, program.minimum)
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
    center_result = {
        **center.public(),
        **Budget(center_budget, center.support, program.minimum, center.power).public(),
        "incompatible_evidence": center.incompatible > 0,
    }
    center_result["eligible"] = center_result["eligible"] and center.usable
    stations["center"] = center_result
    return stations


def verdict(metrics):
    if metrics.get("incompatible_evidence", False):
        return "evidence_incompatible"
    if not metrics["enough"]:
        return "support_missing"
    if not metrics["eligible"]:
        return "over_budget"
    return "within_budget"


def diagnostics(stations):
    return {name: verdict(result) for name, result in stations.items()}
