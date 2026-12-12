"""Evaluate and scope a bound panel report."""

from .contracts import Evidence, Qualification
from ..catalog.service import program_version, stations_for
from ..metrics.service import diagnostics, summarize
from ..wire import InputError


def assess(program, panel, rows):
    summary = summarize(program, rows)
    return Evidence(program.id, program_version(program), panel["revision"], panel["seal"],
                    summary, diagnostics(summary))


def qualification(evidence, layout):
    stations = stations_for(layout)
    required = "center" if layout == "joint" else layout
    if not evidence.stations[required]["eligible"]:
        raise InputError(
            f"{required} cannot be released: {evidence.verdicts[required]}",
            "not_qualified",
            409,
        )
    return Qualification(evidence, layout, tuple(name for name in stations if evidence.stations[name]["eligible"]))


def rank_reports(evidence):
    result = []
    for station, heading in evidence.stations.items():
        result.append({
            "station": station,
            "verdict": evidence.verdicts[station],
            "budget": heading["budget"],
            "power": heading["power"],
            "support": heading.get("support", heading.get("seen")),
        })
    return result


def origin(evidence):
    return {
        "evidence_id": evidence.id,
        "program_version": evidence.program_version,
        "revision": evidence.revision,
        "seal": evidence.seal,
    }


def station_changes(before, after):
    changes = {}
    for name, latest in after.stations.items():
        earlier = before.stations[name]
        if earlier == latest:
            continue
        changes[name] = {
            "earlier": earlier,
            "later": latest,
            "verdicts": [before.verdicts[name], after.verdicts[name]],
            "became_available": not earlier["eligible"] and latest["eligible"],
            "became_unavailable": earlier["eligible"] and not latest["eligible"],
        }
    return changes
