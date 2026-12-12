"""Queue and claim operations used by the floor station.

A consumer that only blocks new automatic requests is not enough. Every
read model and every issuance path re-derives the delivery state from the
current shift plan, so an unclaimed automatic job never leaves the floor from
a stale panel, while an already issued receipt is always read back verbatim.
"""

from .contracts import Claim, Job
from .cutting import delivery_state, issue_for, position_for
from ..catalog.service import stations_for
from ..catalog.service import find as find_program
from ..ledger.service import event
from ..shifts.service import read, superseding_joint_failure
from ..wire import InputError, conflict, decode, key, missing, render


def find(store, shift_id, job_id):
    row = store.one("SELECT * FROM jobs WHERE shift_id=? AND id=?",
                    (key(shift_id, "shift"), key(job_id, "job")))
    if row is None:
        raise missing("job")
    return Job.row(row)


def _issued(store, shift_id, job_id):
    return store.one("SELECT 1 FROM receipts WHERE shift_id=? AND job_id=?", (shift_id, job_id))


def enqueue(store, body):
    job = Job.parse(body)
    shift = read(store, job.shift)
    row = store.one("SELECT * FROM jobs WHERE shift_id=? AND id=?", (job.shift, job.id))
    if row:
        if Job.row(row) != job:
            raise conflict("job identifier is linked to another dispatch request")
        return job.public()
    if job.station not in stations_for(shift.layout):
        raise conflict("job cannot be expressed by this workcell format")
    store.write("INSERT INTO jobs VALUES (?,?,?,?)", (job.shift, job.id, job.station, job.delivery))
    event(store, job.shift, "queued", job.public())
    return job.public()


def _prior(store, claim, positions):
    row = store.one("SELECT body FROM receipts WHERE shift_id=? AND request_id=?",
                    (claim.shift, claim.request))
    if row is None:
        return None
    proof = decode(row["body"])
    if proof["job"] != claim.job or proof["positions"] != positions:
        raise conflict("claim request identifier already names a different operation")
    return proof


def issue(store, body):
    claim = Claim.parse(body)
    shift = read(store, claim.shift)
    job = find(store, claim.shift, claim.job)
    program = find_program(store, shift.program)
    coordinates, position = position_for(job, program, claim.positions)
    prior = _prior(store, claim, coordinates)
    if prior:
        return prior
    if _issued(store, shift.id, job.id):
        raise conflict("job has already been claimed")
    _require_claimable(job, shift, superseding_joint_failure(store, shift))
    proof = issue_for(job, shift, claim.request, coordinates, position)
    store.write("INSERT INTO receipts VALUES (?,?,?,?,?)",
                (shift.id, job.id, claim.request, shift.generation, render(proof)))
    event(store, shift.id, "issued", {"job": job.id, "receipt": proof["receipt"],
                                      "generation": shift.generation, "route": proof["route"]})
    return proof


def _require_claimable(job, shift, superseded=None):
    state = delivery_state(job, shift, issued=False, superseded=superseded is not None)
    if state["claimable"]:
        return
    if superseded is not None:
        raise InputError(
            f"sealed panel revision {superseded['revision']} no longer proves the joint basis; "
            "refresh the shift before claiming combined work",
            "review_pending",
            409,
        )
    if state["state"] == "handed_to_manual_review":
        raise InputError(
            "the joint evidence is no longer valid; this cutting job is handed to manual review",
            "manual_review_hold",
            409,
        )
    raise InputError("the station is outside the current publication", "station_suspended", 409)


def receipt(store, shift_id, job_id):
    job = find(store, shift_id, job_id)
    row = store.one("SELECT body FROM receipts WHERE shift_id=? AND job_id=?", (job.shift, job.id))
    if row is None:
        raise missing("receipt")
    return decode(row["body"])


def queue(store, shift_id):
    shift = read(store, shift_id)
    rows = store.all(
        "SELECT jobs.*, receipts.request_id, receipts.generation FROM jobs LEFT JOIN receipts "
        "ON (jobs.shift_id=receipts.shift_id AND jobs.id=receipts.job_id) "
        "WHERE jobs.shift_id=? ORDER BY jobs.id",
        (shift.id,),
    )
    jobs = []
    superseded = superseding_joint_failure(store, shift)
    for row in rows:
        job = Job.row(row)
        issued = row["request_id"] is not None
        state = delivery_state(job, shift, issued, superseded=superseded is not None)
        jobs.append({**job.public(), **state, "request": row["request_id"],
                     "generation": row["generation"] if issued else None})
    return {"shift": shift.id, "mode": shift.mode, "layout": shift.layout,
            "revision": shift.revision, "generation": shift.generation,
            "superseding_panel": superseded, "jobs": jobs}


def request_receipt(store, shift_id, request_id):
    shift = read(store, shift_id)
    checked = key(request_id, "request")
    row = store.one("SELECT body FROM receipts WHERE shift_id=? AND request_id=?",
                    (shift.id, checked))
    if row is None:
        raise missing("claim request")
    return decode(row["body"])
