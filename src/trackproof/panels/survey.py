"""Physical-row identity, ordered evidence and seal calculation."""

from hashlib import sha256

from .contracts import Reading
from ..catalog.service import program_version
from ..wire import conflict, decode, render


def canonical_shard(raw, program):
    seen = {}
    repeats = 0
    for value in raw:
        row = Reading.parse(value, program)
        identity = (row.piece, row.channel)
        if identity in seen:
            if row != seen[identity]:
                raise conflict(f"conflicting reading for {row.piece}/{row.channel}")
            repeats += 1
        else:
            seen[identity] = row
    return seen.values(), repeats


def panel_rows(store, program, revision):
    for row in store.iterate(
        "SELECT body FROM readings WHERE program=? AND revision=? ORDER BY piece,channel",
        (program, revision),
    ):
        yield decode(row["body"])


def calculate_seal(program, panel, store):
    header = {
        "program_version": program_version(program),
        "revision": panel["revision"],
        "label": panel["label"],
    }
    digest = sha256(render(header).encode("utf-8"))
    digest.update(b"\n")
    count = 0
    for row in panel_rows(store, program.id, panel["revision"]):
        digest.update(render(row).encode("utf-8"))
        digest.update(b"\n")
        count += 1
    return digest.hexdigest(), count


def save_rows(store, program, panel, rows):
    accepted = 0
    repeated = 0
    for reading in rows:
        identity = (program.id, panel["revision"], reading.piece, reading.channel)
        data = render(reading.public())
        prior = store.one(
            "SELECT body FROM readings WHERE program=? AND revision=? AND piece=? AND channel=?",
            identity,
        )
        if prior:
            if prior["body"] != data:
                raise conflict(f"reading {reading.piece}/{reading.channel} has conflicting content")
            repeated += 1
        else:
            if panel["stage"] == "sealed":
                raise conflict("a sealed panel cannot receive new readings")
            store.write("INSERT INTO readings VALUES (?,?,?,?,?)", (*identity, data))
            accepted += 1
    return accepted, repeated
