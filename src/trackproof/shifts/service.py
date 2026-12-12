"""Open, refresh and inspect a workcell plan."""

from .contracts import MODE_JOINT, MODE_SINGLE_REVIEW, Opening, Refresh
from .publish import create, fetch, peek, refresh as publish_refresh, transition
from ..evidence.assessment import joint_ready
from ..evidence.service import load, qualify, qualify_review
from ..ledger.service import events
from ..panels.service import latest
from ..wire import InputError, conflict


def read(store, shift_id):
    return fetch(store, shift_id)


def review_pending(store, shift):
    """True when a newer sealed panel exists than the one the plan pinned."""
    newest = latest(store, shift.program, sealed_only=True)
    return newest["revision"] != shift.revision


def superseding_joint_failure(store, shift):
    """Describe a newer sealed panel that invalidates this plan's joint basis.

    A plan keeps its pinned evidence until ``refresh`` is applied. If a newer
    panel has already been sealed and no longer qualifies the joint station,
    unclaimed automatic work must not be issued from the pinned plan while the
    archive waits for the refresh.
    """
    if not shift.joint or shift.single_review:
        return None
    newest = latest(store, shift.program, sealed_only=True)
    if newest["revision"] == shift.revision:
        return None
    evidence = load(store, shift.program, newest["revision"])
    if joint_ready(evidence):
        return None
    return {"revision": newest["revision"], "seal": newest["seal"],
            "evidence_id": evidence.id, "verdict": evidence.verdicts["center"]}


def open_shift(store, body):
    opening = Opening.parse(body)
    prior = peek(store, opening.id)
    if prior:
        if (prior.program, prior.layout) != (opening.program, opening.layout):
            raise conflict("shift identifier is linked to another workcell plan")
        if opening.revision is not None and opening.revision != prior.revision:
            raise conflict("the requested revision is not active on this shift")
        return prior.public()
    qualified = qualify(store, opening.program, opening.layout, opening.revision)
    return create(store, opening, qualified).public()


def refresh(store, body):
    request = Refresh.parse(body)
    shift = fetch(store, request.id)
    if request.revision == shift.revision and request.expected_generation in {shift.generation - 1, shift.generation}:
        return shift.public()
    if request.expected_generation != shift.generation:
        raise conflict("the expected generation is stale")
    if request.revision <= shift.revision:
        raise conflict("a refresh must advance the panel revision")
    newest = latest(store, shift.program, sealed_only=True)
    if newest["revision"] != request.revision:
        raise conflict("the requested panel is not the newest sealed revision")
    if not shift.joint:
        qualified = qualify(store, shift.program, shift.layout, request.revision)
        mode = shift.mode
    elif shift.single_review and joint_ready(load(store, shift.program, request.revision)):
        # Strategy one writes a hard boundary: once the shift has delivered
        # single-station review it never takes joint delivery again, so a
        # qualifying joint panel must be applied to a new shift.
        raise InputError(
            "this shift already delivers single-station review; a qualifying joint panel "
            "must open the next shift",
            "joint_recovery_requires_new_shift",
            409,
        )
    elif shift.single_review:
        mode = MODE_SINGLE_REVIEW
        qualified = qualify_review(store, shift.program, shift.layout, request.revision)
    else:
        mode = transition(shift, joint_ready(load(store, shift.program, request.revision)))
        qualified = (qualify if mode == MODE_JOINT else qualify_review)(
            store, shift.program, shift.layout, request.revision)
    return publish_refresh(store, shift, request, qualified, mode).public()


def inspect(store, shift_id):
    shift = fetch(store, shift_id)
    newest = latest(store, shift.program, sealed_only=True)
    return {**shift.public(), "newest_seal": newest,
            "review_pending": review_pending(store, shift),
            "work": _counts(store, shift)}


def _counts(store, shift):
    from ..claims.contracts import Job
    from ..claims.cutting import delivery_state

    result = {"queued": 0, "issued": 0, "handed": 0, "suspended": 0,
              "claimable": 0, "states": {}, "station_totals": {}}
    rows = store.all(
        "SELECT jobs.*, receipts.request_id FROM jobs LEFT JOIN receipts "
        "ON (jobs.shift_id=receipts.shift_id AND jobs.id=receipts.job_id) "
        "WHERE jobs.shift_id=? ORDER BY jobs.id",
        (shift.id,),
    )
    superseded = superseding_joint_failure(store, shift)
    for row in rows:
        job = Job.row(row)
        issued = row["request_id"] is not None
        state = delivery_state(job, shift, issued, superseded=superseded is not None)
        bucket = {"issued": "issued", "queued": "queued",
                  "handed_to_manual_review": "handed", "suspended": "suspended"}[state["state"]]
        result[bucket] += 1
        result["states"][state["state"]] = result["states"].get(state["state"], 0) + 1
        result["claimable"] += state["claimable"]
        station = result["station_totals"].setdefault(job.station, {"issued": 0, "queued": 0})
        station["issued"] += issued
        station["queued"] += not issued
    return result


def journal(store, shift_id, after=0, limit=100):
    shift = fetch(store, shift_id)
    return {"id": shift.id, "events": events(store, shift.id, after, limit)}
