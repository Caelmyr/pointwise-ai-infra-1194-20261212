"""Qualification snapshots crossing the publication boundary."""

from dataclasses import dataclass

from ..wire import fingerprint


@dataclass(frozen=True, slots=True)
class Evidence:
    program: str
    program_version: str
    revision: int
    seal: str
    stations: dict
    verdicts: dict

    def content(self):
        return {
            "program": self.program,
            "program_version": self.program_version,
            "revision": self.revision,
            "seal": self.seal,
            "stations": self.stations,
            "verdicts": self.verdicts,
        }

    @property
    def id(self):
        return fingerprint(self.content())

    def public(self):
        return {"evidence_id": self.id, **self.content()}


@dataclass(frozen=True, slots=True)
class Qualification:
    evidence: Evidence
    layout: str
    allowed_stations: tuple[str, ...]

    def public(self):
        return {
            "evidence_id": self.evidence.id,
            "seal": self.evidence.seal,
            "revision": self.evidence.revision,
            "layout": self.layout,
            "stations": list(self.allowed_stations),
        }
