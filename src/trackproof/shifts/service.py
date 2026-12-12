"""Open, refresh and inspect a workcell plan."""

from .contracts import Opening, Refresh
from .publish import create, fetch, peek, refresh as publish_refresh
from ..evidence.service import qualify
from ..ledger.service import events
from ..panels.service import latest
from ..wire import conflict


def read(store, shift_id):
    return fetch(store, shift_id)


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
    qualified = qualify(store, shift.program, shift.layout, request.revision)
    return publish_refresh(store, shift, request, qualified).public()


def inspect(store, shift_id):
    shift = fetch(store, shift_id)
    newest = latest(store, shift.program, sealed_only=True)
    return {**shift.public(), "newest_seal": newest,
            "review_pending": newest["revision"] != shift.revision,
            "work": _counts(store, shift)}


def _counts(store, shift):
    result = {"queued": 0, "issued": 0, "station_totals": {}}
    states = store.all(
        "SELECT jobs.station, count(*) AS jobs, count(receipts.request_id) AS issued "
        "FROM jobs LEFT JOIN receipts ON jobs.shift_id=receipts.shift_id AND jobs.id=receipts.job_id "
        "WHERE jobs.shift_id=? GROUP BY jobs.station ORDER BY jobs.station",
        (shift.id,),
    )
    for row in states:
        issued = row["issued"]
        queued = row["jobs"] - issued
        result["issued"] += issued
        result["queued"] += queued
        result["station_totals"][row["station"]] = {"issued": issued, "queued": queued}
    return result


def journal(store, shift_id, after=0, limit=100):
    shift = fetch(store, shift_id)
    return {"id": shift.id, "events": events(store, shift.id, after, limit)}
