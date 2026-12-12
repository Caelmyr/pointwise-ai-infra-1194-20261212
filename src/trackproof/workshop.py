"""Reproducible calibration panels and operator format."""

from .commands import run
from .wire import InputError


def program(identifier="webbing"):
    return {
        "id": identifier,
        "material": "coated-strip",
        "datum": "bench-datum",
        "minimum": 4,
        "limits": {"port": 3, "starboard": 3, "center": "3/2"},
        "coordinate_limit": 1_000_000_000,
    }


def reading(piece, channel, measured, reference=0, fixture="jig-A", status="verified"):
    return {"piece": piece, "channel": channel, "fixture": fixture, "status": status,
            "reference": reference, "measured": measured}


def readings(mode="opposed", count=4, offset=0):
    pattern = (-2, -1, 1, 2)
    rows = []
    for index in range(count):
        piece = f"strip-{index:06d}"
        residual = pattern[index % len(pattern)]
        other = residual if mode == "aligned" else -residual
        rows.append(reading(piece, "port", offset + residual, offset))
        rows.append(reading(piece, "starboard", offset + other, offset))
    return rows


def shard(rows, revision=1, identifier="webbing"):
    return {
        "program": identifier, "revision": revision, "label": f"field-{revision}",
        "material": "coated-strip", "datum": "bench-datum", "readings": rows,
    }


def import_panel(store, rows, revision=1, identifier="webbing", batch_size=1200):
    if not rows:
        run(store, "stage", shard([], revision, identifier))
    for index in range(0, len(rows), batch_size):
        run(store, "stage", shard(rows[index:index + batch_size], revision, identifier))
    return run(store, "seal", {"program_id": identifier, "revision": revision})


def job(shift, identifier, station):
    return {"shift": shift, "id": identifier, "station": station, "delivery": "floor-desk"}


def handover(store):
    """Rehearse strategy one: a corrected panel moves the shift to review.

    Every step goes through the same operator entry points as the console and
    HTTP API. The rehearsal leaves the archive with one issued original slip,
    one unclaimed combined task handed to manual work, and one deliverable
    single-station review, all under ``evening``.
    """
    run(store, "program", program())
    first = import_panel(store, readings())
    before = run(store, "diagnose", {"program": "webbing"})
    plan = run(store, "open-shift", {"id": "evening", "program": "webbing", "layout": "joint"})
    run(store, "queue", job("evening", "first-strip", "center"))
    run(store, "queue", job("evening", "second-strip", "center"))
    run(store, "queue", job("evening", "edge-check", "port"))
    original = run(store, "claim", {"shift": "evening", "job": "first-strip",
                                    "request": "electronic-1",
                                    "positions": {"port": 103, "starboard": 106}})

    second = import_panel(store, readings(mode="aligned"), 2)
    after = run(store, "diagnose", {"program": "webbing"})
    corrected = run(store, "refresh", {"id": "evening", "revision": 2, "expected_generation": 1})
    blocked = None
    try:
        run(store, "claim", {"shift": "evening", "job": "second-strip", "request": "electronic-2",
                             "positions": {"port": 103, "starboard": 106}})
    except InputError as error:
        blocked = {"error": error.code, "message": str(error)}
    review = run(store, "claim", {"shift": "evening", "job": "edge-check",
                                  "request": "electronic-3", "positions": {"port": 105}})
    held = run(store, "jobs", {"shift_id": "evening"})
    return {
        "first_panel": first,
        "corrected_panel": second,
        "before": {"verdicts": before["verdicts"], "center": before["stations"]["center"]},
        "after": {"verdicts": after["verdicts"], "center": after["stations"]["center"]},
        "plan": plan,
        "corrected_plan": corrected,
        "original_slip": original,
        "blocked_combined": blocked,
        "review_slip": review,
        "queue": held,
        "original_receipt_unchanged": (
            run(store, "receipt", {"shift_id": "evening", "job_id": "first-strip"}) == original
            and run(store, "request-receipt", {"shift_id": "evening", "request_id": "electronic-1"})
            == original
        ),
    }


def demo(store):
    run(store, "program", program())
    seal = import_panel(store, readings())
    report = run(store, "diagnose", {"program": "webbing"})
    shift = run(store, "open-shift", {"id": "evening", "program": "webbing", "layout": "joint"})
    run(store, "queue", job("evening", "first-strip", "center"))
    claim = {"shift": "evening", "job": "first-strip", "request": "electronic-1",
             "positions": {"port": 103, "starboard": 106}}
    receipt = run(store, "claim", claim)
    return {"panel": seal, "report": report["review"], "plan": shift, "slip": receipt,
            "verified_receipt": run(store, "receipt", {"shift_id": "evening", "job_id": "first-strip"}) == receipt}
