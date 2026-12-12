"""Create and inspect immutable programs."""

from .contracts import Program
from .policies import budget_for, check_context, coordinate, describe, program_version, station_spec, stations_for
from ..wire import conflict, decode, key, missing, render


def put(store, body):
    program = Program.parse(body)
    existing = store.one("SELECT version, body FROM programs WHERE id=?", (program.id,))
    version = program_version(program)
    if existing is not None:
        if existing["version"] != version:
            raise conflict("program already exists with a different agreement")
    else:
        store.write("INSERT INTO programs VALUES (?,?,?)", (program.id, version, render(program.public())))
    return {"program": program.public(), "version": version, "created": existing is None}


def find(store, program_id):
    checked_id = key(program_id, "program")
    row = store.one("SELECT body FROM programs WHERE id=?", (checked_id,))
    if row is None:
        raise missing("program")
    return Program.parse(decode(row["body"]))


def inspect(store, program_id):
    program = find(store, program_id)
    return {"program": program.public(), "version": program_version(program), "workcell": describe(program)}


def list_programs(store, material=None, datum=None):
    if material is not None:
        material = key(material, "material")
    if datum is not None:
        datum = key(datum, "datum")
    programs = []
    for row in store.iterate("SELECT body, version FROM programs ORDER BY id"):
        body = decode(row["body"])
        if material is not None and body["material"] != material:
            continue
        if datum is not None and body["datum"] != datum:
            continue
        programs.append({"program": body, "version": row["version"]})
    return programs
