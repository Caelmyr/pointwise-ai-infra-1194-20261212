"""Turn input positions into an immutable warehouse slip and delivery states."""

from fractions import Fraction

from ..catalog.service import coordinate, station_spec
from ..wire import InputError, fingerprint, record

ISSUED = "issued"
QUEUED = "queued"
HANDED = "handed_to_manual_review"
SUSPENDED = "suspended"


def position_for(job, program, positions):
    stations = station_spec(job.station).inputs
    raw = record(positions, stations)
    values = {channel: coordinate(program, raw[channel], channel) for channel in stations}
    position = Fraction(sum(values.values()), len(values))
    return values, str(position)


def delivery_state(job, shift, issued, superseded=False):
    """Derive the work state of one job from the current shift plan.

    Issued receipts are immutable and stay ``issued``. A combined cutting job
    on a review-only plan is handed to manual work with its original queue
    identity; every other job can be claimed only while its station belongs to
    the published plan. ``superseded`` marks a newer sealed panel that already
    invalidates the pinned joint evidence before the plan is refreshed: the
    unclaimed automatic work is held rather than issued from the stale panel.
    The state is recomputed from the archive for every read, never from a value
    cached when the job was queued.
    """
    if issued:
        return {"state": ISSUED, "claimable": False, "holder": "floor-desk"}
    if shift.single_review and job.station == "center":
        return {"state": HANDED, "claimable": False, "holder": "manual-review"}
    if superseded and job.station == "center":
        return {"state": SUSPENDED, "claimable": False, "holder": "review-pending"}
    if job.station not in shift.stations:
        return {"state": SUSPENDED, "claimable": False, "holder": "review-pending"}
    return {"state": QUEUED, "claimable": True, "holder": "floor-desk"}


def issue_for(job, shift, request, coordinates, position):
    if job.station not in shift.stations:
        raise InputError("the station is outside the current publication", "station_suspended", 409)
    station = station_spec(job.station)
    content = {
        "shift": shift.id,
        "job": job.id,
        "request": request,
        "route": station.operation,
        "delivery": job.delivery,
        "coordinate": position,
        "positions": coordinates,
        "station": job.station,
        "program": shift.program,
        "layout": shift.layout,
        "mode": shift.mode,
        "generation": shift.generation,
        "revision": shift.revision,
        "evidence_id": shift.evidence["evidence_id"],
        "seal": shift.evidence["seal"],
    }
    return {"receipt": fingerprint(content), **content}
