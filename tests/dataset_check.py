"""
Run the full pipeline on one trace folder and print a JSON report.

    python tests/dataset_check.py <trace folder> [reference blocs model]

Runs in its own process because the pipeline keeps state in module-level
globals (fragmentRegistry, messageRepository, globaltraceslevels). Run it
from a scratch directory: main.py writes diagram.puml / diagram.dot to the
current directory.

Report fields:
  traces            number of input traces
  rejected          traces the exported FSM does not accept
  broken_levels     (level, trace) pairs whose combined trace, expanded
                    back to messages, no longer matches the original trace
  states, transitions, sequences (None = infinite)
  reference_equal   only with a reference: language equality
"""

import io
import json
import os
import runpy
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from core.model import Node                                  # noqa: E402
from reconstruction.matcher import accepts                   # noqa: E402
from export.fsm import build_fsm                             # noqa: E402
from evaluation.compare import (                             # noqa: E402
    accepts_sequence, count_sequences, difference, from_fsm, load_blocs,
)


def read_trace_labels(path):
    with open(path, encoding="utf-8") as f:
        return [line.strip() for line in f if line.strip()]


def main(folder, reference=None):

    folder = os.path.abspath(folder)

    # run main.py quietly
    sys.argv = ["main.py", folder]
    real_stdout = sys.stdout
    sys.stdout = io.StringIO()
    try:
        ns = runpy.run_path(os.path.join(ROOT, "main.py"), run_name="__main__")
    finally:
        sys.stdout = real_stdout

    import detection.permanent as permanent

    sd = ns["sd"]
    resolver = ns["resolver"]
    normal = ns["normaltraces"]
    levels = permanent.globaltraceslevels

    fsm = build_fsm(sd)
    auto = from_fsm(fsm)

    # main.load_all_traces reads the folder in os.listdir order
    names = [f for f in os.listdir(folder) if f.endswith(".txt")]
    rejected = [
        name for name in names
        if not accepts_sequence(
            auto, read_trace_labels(os.path.join(folder, name)))
    ]

    original = [[m.identifier for m in tr] for tr in normal]
    broken = [
        [L, i]
        for L, traces in enumerate(levels)
        for i, tr in enumerate(traces)
        if not accepts(
            Node("strict", [resolver.expand(cm.node, L) for cm in tr]),
            original[i],
        )
    ]

    report = {
        "traces": len(names),
        "rejected": rejected,
        "broken_levels": broken,
        "states": len(fsm.states),
        "transitions": len(fsm.transitions),
        "sequences": count_sequences(auto),
    }

    if reference:
        ref = from_fsm(build_fsm(load_blocs(reference)))
        diff = difference(ref, auto)
        report["reference_equal"] = diff is None
        if diff is not None:
            word, in_ref = diff
            report["reference_counterexample"] = {
                "sequence": word,
                "accepted_by": "reference" if in_ref else "recovered",
            }

    print(json.dumps(report))


if __name__ == "__main__":
    if len(sys.argv) not in (2, 3):
        print(__doc__.strip().splitlines()[2])
        sys.exit(2)
    main(*sys.argv[1:])
