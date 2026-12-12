"""Turn input positions into an immutable warehouse slip."""

from fractions import Fraction

from ..catalog.service import coordinate, station_spec
from ..wire import InputError, fingerprint, record


def position_for(job, program, positions):
    stations = station_spec(job.station).inputs
    raw = record(positions, stations)
    values = {channel: coordinate(program, raw[channel], channel) for channel in stations}
    position = Fraction(sum(values.values()), len(values))
    return values, str(position)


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
        "generation": shift.generation,
        "revision": shift.revision,
        "evidence_id": shift.evidence["evidence_id"],
        "seal": shift.evidence["seal"],
    }
    return {"receipt": fingerprint(content), **content}
