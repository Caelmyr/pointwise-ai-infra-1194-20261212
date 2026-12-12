"""Calibration boundaries and workcell compatibility."""

from .contracts import CHANNELS, STATION_SPECS, Program
from ..wire import InputError, fingerprint, integer


def program_version(program: Program):
    return fingerprint(program.public())


def check_context(program: Program, material, datum):
    if material != program.material:
        raise InputError(f"{material} is not approved for {program.id}")
    if datum != program.datum:
        raise InputError(f"{datum} is not the register datum of {program.id}")


def coordinate(program: Program, value, label):
    return integer(value, label, -program.coordinate_limit, program.coordinate_limit)


def budget_for(program: Program, station):
    return {
        "port": program.port_limit,
        "starboard": program.starboard_limit,
        "center": program.center_limit,
    }[station]


def stations_for(layout):
    if layout == "joint":
        return (*CHANNELS, "center")
    if layout in CHANNELS:
        return (layout,)
    raise InputError(f"unknown workcell format: {layout}")


def review_limit(program: Program):
    return {name: str(budget_for(program, name)) for name in (*CHANNELS, "center")}


def station_spec(station):
    try:
        return STATION_SPECS[station]
    except KeyError as exc:
        raise InputError(f"unknown station: {station}") from exc


def describe(program):
    details = []
    limits = review_limit(program)
    for name in (*CHANNELS, "center"):
        details.append({
            **station_spec(name).public(program),
            "minimum_verified_pieces": program.minimum,
            "error_budget": limits[name],
        })
    return {
        "context": {"material": program.material, "datum": program.datum},
        "station_definitions": details,
        "formats": {layout: list(stations_for(layout)) for layout in ("joint", *CHANNELS)},
    }
