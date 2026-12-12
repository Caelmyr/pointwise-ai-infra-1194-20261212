"""Bind plan generations to qualification, mode and publication sequence."""

from .contracts import MODE_JOINT, MODE_SINGLE_REVIEW, Shift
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
    mode = MODE_JOINT if opening.layout == "joint" else MODE_SINGLE_REVIEW
    store.write(
        "INSERT INTO shifts VALUES (?,?,?,?,?,1,?,?)",
        (opening.id, opening.program, revision, opening.layout, mode,
         render(qualified.public()), render(qualified.allowed_stations)),
    )
    event(store, opening.id, "published",
          {"generation": 1, "revision": revision, "layout": opening.layout, "mode": mode,
           "evidence_id": qualified.evidence.id, "stations": list(qualified.allowed_stations)})
    return fetch(store, opening.id)


def transition(shift, available):
    """The mode a joint plan takes when this generation's evidence is applied.

    A shift that has already fallen back to single-station review stays there;
    it cannot resume joint cutting, so a later joint panel only serves a new
    shift.
    """
    if not shift.joint:
        return shift.mode
    if shift.mode == MODE_SINGLE_REVIEW:
        return MODE_SINGLE_REVIEW
    return MODE_JOINT if available else MODE_SINGLE_REVIEW


def refresh(store, shift, request, qualified, mode):
    generation = shift.generation + 1
    changed = store.write(
        "UPDATE shifts SET revision=?,generation=?,mode=?,evidence=?,stations=? "
        "WHERE id=? AND generation=?",
        (request.revision, generation, mode, render(qualified.public()),
         render(qualified.allowed_stations), shift.id, shift.generation),
    )
    if changed != 1:
        raise conflict("shift application must observe the active generation")
    kind = "refreshed" if mode == shift.mode else "review_only"
    event(store, shift.id, kind,
          {"generation": generation, "revision": request.revision,
           "old_revision": shift.revision, "mode": mode,
           "evidence_id": qualified.evidence.id,
           "stations": list(qualified.allowed_stations)})
    return fetch(store, shift.id)
