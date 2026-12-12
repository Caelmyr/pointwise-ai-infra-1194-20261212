"""Independent acceptance checks for joint diagnosis and shift delivery.

The two checks are deliberately separate. A passing diagnosis does not make
delivery correct, and a permissive delivery consumer must be observably wrong
even when the diagnosis is right.
"""

from fractions import Fraction

from .ledger.service import open_ledger
from .wire import InputError
from .workshop import import_panel, job, program, reading, readings


def run(store, name, body):
    """Dispatch through the real command facade without a module cycle."""
    from .commands import run as command
    return command(store, name, body)


def independent_estimate(port, starboard):
    """The rejected estimator, kept only to show what the wrong pairing does.

    It treats the two marginal feeds as if they described the same reference
    and averages their location and spread regardless of logical piece. Two
    independent feeds then look like a usable joint basis even though no pair
    was ever observed.
    """
    if not port["seen"] or not starboard["seen"]:
        return None
    port_power, starboard_power = Fraction(port["power"]), Fraction(starboard["power"])
    port_mean, starboard_mean = Fraction(port["mean"]), Fraction(starboard["mean"])
    location = (port_mean + starboard_mean) / 2
    spread = (Fraction(port["spread"]) + Fraction(starboard["spread"])) / 4
    return spread + location ** 2


def _diagnosis():
    with open_ledger(":memory:") as store:
        run(store, "program", program())
        import_panel(store, readings(mode="opposed"))
        before = run(store, "diagnose", {"program": "webbing"})
        import_panel(store, readings(mode="aligned"), 2)
        after = run(store, "diagnose", {"program": "webbing"})
        spliced_rows = []
        for index, residual in enumerate((-2, -1, 1, 2)):
            spliced_rows.append(reading(f"port-{index}", "port", residual))
            spliced_rows.append(reading(f"starboard-{index}", "starboard", residual))
        import_panel(store, spliced_rows, 3)
        spliced = run(store, "diagnose", {"program": "webbing"})
    wrong = independent_estimate(spliced["stations"]["port"], spliced["stations"]["starboard"])
    return {
        "first_panel": {"joint_power": before["stations"]["center"]["power"],
                        "verdict": before["verdicts"]["center"]},
        "corrected_panel": {"joint_power": after["stations"]["center"]["power"],
                            "verdict": after["verdicts"]["center"],
                            "port": after["verdicts"]["port"],
                            "starboard": after["verdicts"]["starboard"],
                            "joint_ready": after["joint_ready"]},
        "spliced_independent_feeds": {
            "joint_support": spliced["stations"]["center"]["support"],
            "joint_power": spliced["stations"]["center"]["power"],
            "verdict": spliced["verdicts"]["center"],
            "port": spliced["verdicts"]["port"],
            "starboard": spliced["verdicts"]["starboard"],
            "rejected_estimator_power": str(wrong) if wrong is not None else None,
            "rejected_estimator_budget": spliced["stations"]["center"]["budget"],
            "rejected_estimator_would_release": (
                wrong is not None and wrong <= Fraction(spliced["stations"]["center"]["budget"])
            ),
        },
    }


def _delivery():
    received = {}
    with open_ledger(":memory:") as store:
        run(store, "program", program())
        import_panel(store, readings(mode="opposed"))
        run(store, "open-shift", {"id": "evening", "program": "webbing", "layout": "joint"})
        run(store, "queue", job("evening", "first-strip", "center"))
        run(store, "queue", job("evening", "second-strip", "center"))
        run(store, "queue", job("evening", "edge-check", "port"))
        original = run(store, "claim", {"shift": "evening", "job": "first-strip",
                                        "request": "electronic-1",
                                        "positions": {"port": 103, "starboard": 106}})
        stale = run(store, "shift", {"shift_id": "evening"})
        import_panel(store, readings(mode="aligned"), 2)
        run(store, "refresh", {"id": "evening", "revision": 2, "expected_generation": 1})
        try:
            run(store, "claim", {"shift": "evening", "job": "second-strip",
                                 "request": "electronic-2",
                                 "positions": {"port": 103, "starboard": 106}})
            refused = None
        except InputError as error:
            refused = error.code
        review = run(store, "claim", {"shift": "evening", "job": "edge-check",
                                      "request": "electronic-3", "positions": {"port": 105}})
        received["stale_generation"] = stale["generation"]
        received["current"] = run(store, "shift", {"shift_id": "evening"})
        received["original"] = run(store, "receipt", {"shift_id": "evening",
                                                     "job_id": "first-strip"})
        received["by_request"] = run(store, "request-receipt", {"shift_id": "evening",
                                                               "request_id": "electronic-1"})
        received["refused"] = refused
        received["review"] = review
        received["queue"] = run(store, "jobs", {"shift_id": "evening"})
        received["original_matches"] = (
            received["original"] == original
            and received["by_request"] == original
            and received["original"]["generation"] == 1
        )
    return received


def verify(store=None):
    """Run both independent acceptance checks on fresh, isolated archives."""
    return {"diagnosis": _diagnosis(), "delivery": _delivery()}

