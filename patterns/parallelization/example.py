"""Parallelization: fan out independent reads, join, then one model call.

    1. fan out  code starts the three independent reads at the same time
    2. join     code waits for all three; one failed read raises, and the model is never called
    3. diagnose one model call writes the diagnosis from the joined evidence

A sequential agent waits for each read before it starts the next; here the wait is the slowest read.
`run` takes any `complete(system, prompt) -> str`, so it works with any model.
"""
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor

SYSTEM = (
    "You diagnose a stuck order from the evidence given. In two sentences, name the most likely cause and "
    "the next action. Use only the evidence."
)
LATENCY = 0.3


class ReadError(RuntimeError):
    """A read failed; the message names which one."""


def read_order(order_id, sleep=time.sleep):
    sleep(LATENCY)
    return f"order {order_id}: paid, shipped from warehouse 3, no delivery scan"


def read_timeline(order_id, sleep=time.sleep):
    sleep(LATENCY)
    return f"timeline {order_id}: label created day 1, picked up day 2, last scan day 2 at hub B"


def read_carrier_candidates(order_id, sleep=time.sleep):
    sleep(LATENCY)
    return f"carrier candidates {order_id}: misrouted parcel at hub C matches weight and postcode"


READS = (read_order, read_timeline, read_carrier_candidates)


def _named(reads):
    """{name: read}: a mapping as given, or a sequence named by each function (`read_order` is "order")."""
    if hasattr(reads, "items"):
        return dict(reads)
    return {read.__name__.removeprefix("read_"): read for read in reads}


def fan_out(order_id, reads=READS, workers=3):
    """Run every read at once; return {name: text}. A failed read raises ReadError naming it."""
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {name: pool.submit(read, order_id) for name, read in _named(reads).items()}
        evidence = {}
        for name, future in futures.items():
            try:
                evidence[name] = future.result()
            except Exception as err:
                raise ReadError(f"read '{name}' failed: {err}") from err
    return evidence


def run(complete, order_id, reads=READS, clock=time.monotonic):
    """Return {"diagnosis", "evidence", "seconds"}; raises ReadError before any model call if a read fails."""
    started = clock()
    evidence = fan_out(order_id, reads)
    seconds = clock() - started
    prompt = "\n".join(evidence.values())
    return {"diagnosis": complete(SYSTEM, prompt).strip(), "evidence": evidence, "seconds": seconds}


def _model_complete():
    """Adapt the repo's model layer (harness/model.py, or model.py beside this file) to complete()."""
    here = os.path.dirname(os.path.abspath(__file__))
    for candidate in (here, os.path.join(here, "harness"), os.path.join(here, "..", "..", "harness")):
        if os.path.isfile(os.path.join(candidate, "model.py")):
            sys.path.insert(0, candidate)
            break
    from model import Request, model_from_env

    model = model_from_env()
    return lambda system, prompt: model.complete(Request(system=system, prompt=prompt)).text


if __name__ == "__main__":
    result = run(_model_complete(), sys.argv[1] if len(sys.argv) > 1 else "1042")
    serial = LATENCY * len(result["evidence"])
    print(f"{len(result['evidence'])} reads in {result['seconds']:.2f} s; one after another would take {serial:.2f} s")
    print(f"diagnosis: {result['diagnosis']}")
    assert result["seconds"] < serial, "the reads did not overlap"
