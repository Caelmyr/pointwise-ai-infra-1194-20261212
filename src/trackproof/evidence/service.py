"""Run assessments or qualify the current sealed source."""

from .assessment import (assess, joint_ready, origin, qualification, rank_reports, review_qualification,
                         station_changes)
from ..catalog.service import find, station_spec
from ..panels.contracts import revision as revision_number
from ..panels.service import latest, observations, sealed
from ..wire import InputError, conflict


def load(store, program_id, revision=None):
    program = find(store, program_id)
    panel = sealed(store, program.id, revision)
    return assess(program, panel, observations(store, panel))


def report(store, program, revision=None):
    evidence = load(store, program, revision)
    return {**evidence.public(), "review": rank_reports(evidence),
            "joint_ready": joint_ready(evidence)}


def qualify(store, program, layout, revision=None):
    evidence = load(store, program, revision)
    return qualification(evidence, layout)


def qualify_review(store, program, layout, revision=None):
    evidence = load(store, program, revision)
    return review_qualification(evidence, layout)


def compare(store, program, earlier, later):
    if revision_number(earlier) >= revision_number(later):
        raise conflict("the later revision must follow the earlier revision")
    first = load(store, program, earlier)
    second = load(store, program, later)
    changes = station_changes(first, second)
    return {
        "earlier": origin(first),
        "later": origin(second),
        "changes": changes,
        "status": "changed" if changes else "same_results",
    }


def verify(store, program, revision, evidence_id, station=None):
    if not isinstance(evidence_id, str) or len(evidence_id) != 64:
        raise InputError("evidence_id must contain 64 hexadecimal characters")
    try:
        int(evidence_id, 16)
    except ValueError as exc:
        raise InputError("evidence_id must contain 64 hexadecimal characters") from exc
    evidence = load(store, program, revision)
    if evidence.id != evidence_id:
        raise conflict("evidence_id does not name the report for this panel")
    current = latest(store, evidence.program, sealed_only=True)
    response = {
        **origin(evidence),
        "program": evidence.program,
        "current": current["revision"] == evidence.revision,
        "current_revision": current["revision"],
        "verdicts": evidence.verdicts,
    }
    if station is not None:
        if not isinstance(station, str):
            raise InputError("station must identify a workcell station")
        spec = station_spec(station)
        response["station"] = {
            "id": spec.id,
            "evidence_verdict": evidence.verdicts[spec.id],
            "within_qualification_scope": evidence.stations[spec.id]["eligible"],
            "operation": spec.operation,
        }
    return response
