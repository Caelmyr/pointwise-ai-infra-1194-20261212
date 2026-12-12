"""Bind plan generations to qualification and publication sequence."""

from .contracts import Shift
from ..ledger.service import event
from ..wire import conflict, key, missing, render


def peek(store, shift_id):
    row = store.one("SELECT * FROM shifts WHERE id=?", (key(shift_id, "shift"),))
    return Shift.row(row) if row else None


def fetch(store, shift_id):
    shift = peek(store, shift_id)
    if shift is None:
        raise missing("shift")
    return shift


def create(store, opening, qualified):
    revision = qualified.evidence.revision
    store.write(
        "INSERT INTO shifts VALUES (?,?,?,?,1,?,?)",
        (opening.id, opening.program, revision, opening.layout,
         render(qualified.public()), render(qualified.allowed_stations)),
    )
    event(store, opening.id, "published",
          {"generation": 1, "revision": revision, "layout": opening.layout,
           "evidence_id": qualified.evidence.id, "stations": list(qualified.allowed_stations)})
    return fetch(store, opening.id)


def refresh(store, shift, request, qualified):
    generation = shift.generation + 1
    changed = store.write(
        "UPDATE shifts SET revision=?, generation=?, evidence=?, stations=? WHERE id=? AND generation=?",
        (request.revision, generation, render(qualified.public()), render(qualified.allowed_stations),
         shift.id, shift.generation),
    )
    if changed != 1:
        raise conflict("shift application must observe the active generation")
    event(store, shift.id, "refreshed",
          {"generation": generation, "revision": request.revision,
           "old_revision": shift.revision, "evidence_id": qualified.evidence.id,
           "stations": list(qualified.allowed_stations)})
    return fetch(store, shift.id)
