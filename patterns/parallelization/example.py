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


class Reads:
    """The three independent reads. Each takes the order id and sleeps to simulate latency."""

    def __init__(self, sleep=time.sleep, latency=LATENCY):
        self.sleep = sleep
        self.latency = latency

    def order(self, order_id):
        self.sleep(self.latency)
        return f"order {order_id}: paid, shipped from warehouse 3, no delivery scan"

    def timeline(self, order_id):
        self.sleep(self.latency)
        return f"timeline {order_id}: label created day 1, picked up day 2, last scan day 2 at hub B"

    def carrier_candidates(self, order_id):
        self.sleep(self.latency)
        return f"carrier candidates {order_id}: misrouted parcel at hub C matches weight and postcode"


def fan_out(reads, order_id, workers=3):
    """Run every read at once; return {name: text}. A failed read raises ReadError naming it."""
    names = ("order", "timeline", "carrier_candidates")
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {name: pool.submit(getattr(reads, name), order_id) for name in names}
        evidence = {}
        for name, future in futures.items():
            try:
                evidence[name] = future.result()
            except Exception as err:
                raise ReadError(f"read '{name}' failed: {err}") from err
    return evidence


def run(complete, reads, order_id, clock=time.monotonic):
    """Return {"diagnosis", "evidence", "seconds"}; raises ReadError before any model call if a read fails."""
    started = clock()
    evidence = fan_out(reads, order_id)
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
    reads = Reads()
    result = run(_model_complete(), reads, sys.argv[1] if len(sys.argv) > 1 else "1042")
    serial = reads.latency * len(result["evidence"])
    print(f"{len(result['evidence'])} reads in {result['seconds']:.2f} s; one after another would take {serial:.2f} s")
    print(f"diagnosis: {result['diagnosis']}")
    assert result["seconds"] < serial, "the reads did not overlap"
