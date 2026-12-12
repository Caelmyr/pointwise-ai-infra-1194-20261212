"""Local console for field calibration, qualification and issuance."""

import argparse
import math
from pathlib import Path
import random
import statistics
import sys
import time
import tracemalloc

from .api import serve
from .commands import COMMANDS, routes, run
from .ledger.service import open_ledger
from .wire import InputError, conflict, decode, integer, render
from .workshop import demo, handover, import_panel, program, readings, shard


def bench(count, batch):
    integer(count, "pieces", 4, 100_000)
    integer(batch, "batch", 1, 4000)
    latencies = []
    tracemalloc.start()
    start = time.perf_counter()
    try:
        with open_ledger(":memory:") as store:
            run(store, "program", program())
            rows = readings(count=count)
            for index in range(0, len(rows), batch):
                before = time.perf_counter()
                run(store, "stage", shard(rows[index:index + batch]))
                latencies.append(time.perf_counter() - before)
            run(store, "seal", {"program_id": "webbing", "revision": 1})
            report = run(store, "diagnose", {"program": "webbing"})
        elapsed = time.perf_counter() - start
        peak = tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()
    ordered = sorted(latencies)
    return {
        "pieces": count,
        "readings": 2 * count,
        "batch": batch,
        "seconds": elapsed,
        "readings_per_second": 2 * count / elapsed,
        "peak_bytes": peak,
        "p95_batch_ms": ordered[math.ceil(0.95 * len(ordered)) - 1] * 1000,
        "median_batch_ms": statistics.median(ordered) * 1000,
        "verdicts": report["verdicts"],
    }


def _snapshot(rows, batch):
    with open_ledger(":memory:") as store:
        run(store, "program", program())
        import_panel(store, rows, batch_size=batch)
        return run(store, "diagnose", {"program": "webbing"})


def fault_replay(rounds, seed):
    integer(rounds, "rounds", 1, 500)
    integer(seed, "seed", 0, 2**32 - 1)
    rng = random.Random(seed)
    source = readings(count=23, offset=50_000)
    expected = _snapshot(list(source), len(source))
    for _ in range(rounds):
        rows = list(source) + rng.choices(source, k=rng.randrange(1, 7))
        rng.shuffle(rows)
        if _snapshot(rows, rng.randrange(1, 19)) != expected:
            raise conflict("reordered evidence changed panel qualification")
    return {
        "rounds": rounds,
        "seed": seed,
        "seal": expected["seal"],
        "readings": len(source),
        "verdicts": expected["verdicts"],
    }


def parser():
    cli = argparse.ArgumentParser(prog="trackproof")
    cli.add_argument("--db", default="trackproof.sqlite3", help="Durable SQLite database file")
    choices = cli.add_subparsers(dest="command", required=True)
    for name, operation in COMMANDS.items():
        sub = choices.add_parser(name, help=operation.description)
        sub.add_argument("body", nargs="?", default="{}", help="JSON request, '-' for stdin, '@file' for a file")
    choices.add_parser("demo", help="Run the calibration console walk-through")
    choices.add_parser("handover", help="Rehearse the corrected-panel shift handover")
    choices.add_parser("routes", help="Show supported HTTP routes")
    size = choices.add_parser("bench", help="Measure importer and diagnostics at a particular size")
    size.add_argument("--pieces", type=int, default=400)
    size.add_argument("--batch", type=int, default=128)
    replay = choices.add_parser("fault-replay", help="Compare repeated and reordered observations")
    replay.add_argument("--rounds", type=int, default=12)
    replay.add_argument("--seed", type=int, default=17)
    http = choices.add_parser("serve", help="Serve the workcell HTTP API")
    http.add_argument("--host", default="127.0.0.1")
    http.add_argument("--port", type=int, default=24333)
    return cli


def body(text):
    try:
        if text == "-":
            return decode(sys.stdin.read())
        if text.startswith("@"):
            return decode(Path(text[1:]).read_bytes())
    except OSError as exc:
        raise InputError("could not read request body") from exc
    return decode(text)


def main(arguments=None):
    args = parser().parse_args(arguments)
    try:
        if args.command == "serve":
            serve(args.host, args.port, args.db)
            return 0
        if args.command == "routes":
            result = {"routes": routes()}
        elif args.command == "bench":
            result = bench(args.pieces, args.batch)
        elif args.command == "fault-replay":
            result = fault_replay(args.rounds, args.seed)
        elif args.command == "demo":
            with open_ledger(":memory:") as store:
                result = demo(store)
        elif args.command == "handover":
            with open_ledger(":memory:") as store:
                result = handover(store)
        else:
            request = body(args.body)
            with open_ledger(args.db) as store:
                result = run(store, args.command, request)
        print(render(result))
    except InputError as error:
        print(render({"error": error.code, "message": str(error)}), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
