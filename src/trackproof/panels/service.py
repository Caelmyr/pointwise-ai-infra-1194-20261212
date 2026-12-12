"""Panel lifecycle exposed to console, diagnostics and certification."""

from .contracts import revision as checked_revision, shard_inputs
from .survey import calculate_seal, canonical_shard, panel_rows, save_rows
from ..catalog.service import check_context
from ..catalog.service import find as find_program
from ..wire import conflict, missing


def find(store, program_id, revision):
    row = store.one(
        "SELECT program,revision,stage,label,seal FROM panels WHERE program=? AND revision=?",
        (program_id, checked_revision(revision)),
    )
    if row is None:
        raise missing("panel")
    return dict(row)


def latest(store, program_id, sealed_only=False):
    sql = "SELECT program,revision,stage,label,seal FROM panels WHERE program=?"
    if sealed_only:
        sql += " AND stage='sealed'"
    row = store.one(sql + " ORDER BY revision DESC LIMIT 1", (program_id,))
    return dict(row) if row else None


def stage(store, body):
    program_id, revision, label, material, datum, raw = shard_inputs(body)
    program = find_program(store, program_id)
    check_context(program, material, datum)
    rows, repeats = canonical_shard(raw, program)
    newest = latest(store, program_id)
    if newest is None or revision > newest["revision"]:
        if revision != (newest["revision"] + 1 if newest else 1):
            raise conflict("panel revision must immediately follow the previous panel")
        if newest and newest["stage"] != "sealed":
            raise conflict("seal the previous draft before staging a new panel")
        store.write("INSERT INTO panels VALUES (?,?,'draft',?,NULL)", (program_id, revision, label))
    panel = find(store, program_id, revision)
    if label != panel["label"]:
        raise conflict("a panel revision cannot change its label")
    accepted, prior = save_rows(store, program, panel, rows)
    return {**panel, "inserted": accepted, "repeated": repeats + prior}


def seal(store, program_id, revision):
    program = find_program(store, program_id)
    panel = find(store, program.id, revision)
    signature, count = calculate_seal(program, panel, store)
    if panel["stage"] == "draft":
        store.write(
            "UPDATE panels SET stage='sealed',seal=? WHERE program=? AND revision=?",
            (signature, program.id, revision),
        )
    elif signature != panel["seal"]:
        raise conflict("sealed panel fingerprint disagrees with the archive")
    return {**find(store, program.id, revision), "readings": count}


def sealed(store, program_id, revision=None):
    panel = latest(store, program_id, sealed_only=True) if revision is None else find(store, program_id, revision)
    if panel is None:
        raise missing("sealed panel")
    if panel["stage"] != "sealed":
        raise conflict("draft readings are unavailable for qualification")
    return panel


def observations(store, panel):
    return panel_rows(store, panel["program"], panel["revision"])
