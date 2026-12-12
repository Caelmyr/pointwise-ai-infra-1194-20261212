"""Single command facade shared by the operator console and HTTP routes."""

from dataclasses import dataclass

from .catalog import service as catalog
from .claims import service as claims
from .evidence import service as evidence
from .ledger import service as ledger
from .panels import service as panels
from .shifts import service as shifts
from .wire import missing, record


@dataclass(frozen=True)
class Command:
    path: str
    mutates: bool
    action: object
    positional: tuple[str, ...] = ()
    options: tuple[str, ...] = ()
    description: str = ""

    def call(self, store, body):
        with store.transaction(self.mutates):
            if self.positional or self.options:
                body = record(body, self.positional, self.options)
                return self.action(store, *(body[k] for k in self.positional),
                                   **{k: body[k] for k in self.options if k in body})
            if self.mutates:
                return self.action(store, body)
            record(body)
            return self.action(store)


def _acceptance(store):
    from .acceptance import verify
    return verify()


COMMANDS = {
    "program": Command("/programs/put", True, catalog.put, description="Register immutable calibration rules"),
    "programs": Command("/programs/list", False, catalog.list_programs, options=("material", "datum"), description="List registered programs"),
    "program-show": Command("/programs/show", False, catalog.inspect, ("program_id",), description="Show one program"),
    "stage": Command("/panels/stage", True, panels.stage, description="Record a field shard"),
    "seal": Command("/panels/seal", True, panels.seal, ("program_id", "revision"), description="Seal a panel"),
    "diagnose": Command("/panels/diagnose", False, evidence.report, ("program",), ("revision",),
                        "Analyze a sealed panel"),
    "compare": Command("/panels/compare", False, evidence.compare, ("program", "earlier", "later"),
                       description="Compare panel diagnostics"),
    "verify": Command("/panels/verify", False, evidence.verify, ("program", "revision", "evidence_id"), ("station",),
                      description="Verify the retained panel report"),
    "open-shift": Command("/shifts/open", True, shifts.open_shift, description="Open a qualified workcell shift"),
    "refresh": Command("/shifts/refresh", True, shifts.refresh, description="Use a new sealed panel for a shift"),
    "shift": Command("/shifts/show", False, shifts.inspect, ("shift_id",), description="Read the workcell plan"),
    "journal": Command("/shifts/journal", False, shifts.journal, ("shift_id",), ("after", "limit"),
                       "Read paged shift history"),
    "queue": Command("/jobs/queue", True, claims.enqueue, description="Queue a cutting or review job"),
    "jobs": Command("/jobs/list", False, claims.queue, ("shift_id",), description="List jobs and receipts"),
    "claim": Command("/jobs/claim", True, claims.issue, description="Issue or retry one physical slip"),
    "receipt": Command("/jobs/receipt", False, claims.receipt, ("shift_id", "job_id"), description="Read an issued slip"),
    "request-receipt": Command("/jobs/request-receipt", False, claims.request_receipt, ("shift_id", "request_id"),
                               description="Read an issued slip using the claim request"),
    "storage-check": Command("/storage/check", False, ledger.check, description="Check the SQLite archive"),
    "inventory": Command("/inventory", False, ledger.inventory, description="Read storage counts"),
    "acceptance": Command("/acceptance/verify", False, _acceptance,
                          description="Replay both acceptance checks"),
}
PATHS = {command.path: command for command in COMMANDS.values()}


def run(store, name, body):
    command = COMMANDS.get(name)
    if command is None:
        raise missing("command")
    return command.call(store, body)


def routes():
    return [{"command": name, "method": "POST", "path": command.path, "description": command.description}
            for name, command in COMMANDS.items()]
