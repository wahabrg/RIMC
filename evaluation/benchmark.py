"""
Benchmark RIMC on a CARE-generated evaluation category.

    python -m evaluation.benchmark <category folder> [options]

A category folder (e.g. AISDRE_care/evalaa) holds programs _1 .. _N, each
with a reference model blocs_sd_model.txt and one folder of traces per
generation strategy (Uniform_traces, Biased_traces, StateVector_...).
Every (program, strategy) pair is reconstructed in its own process (the
pipeline keeps module-level state) and compared with the reference:

  own       the recovered FSM accepts all of its input traces
  refown    the reference FSM accepts all of the input traces (sanity check
            of the reference parser and of the loop semantics)
  equal     same language as the reference
  precision share of sequences sampled from the recovered FSM that the
            reference accepts
  recall    share of sequences sampled from the reference that the
            recovered FSM accepts
  states    recovered / reference FSM states

Sampling is a random walk: at each state, pick uniformly among outgoing
transitions plus "stop" when the state is final (seeded, reproducible).

Options:
  --strategies a,b   strategy folders to use (default: all found)
  --programs N       only the first N programs (by number)
  --sample N         only N programs drawn at random (seeded, the same
                     ones on every run; --seed S to draw another set)
  --jobs N           parallel processes (default: CPU count)
  --samples N        sampled sequences per direction (default 500)
  --timeout S        seconds per run (default 300)
  --out FILE         write per-run results as JSON lines
"""

import argparse
import io
import json
import os
import random
import re
import runpy
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


# ---------------------------------------------------------------
# Worker: one (trace folder, reference) pair, in its own process
# ---------------------------------------------------------------

def sample(auto, rng, n, max_len=400):
    """n accepted sequences by random walk; None marks a walk too long."""
    out = []
    for _ in range(n):
        state, word = auto.initial, []
        while True:
            options = list(auto.out.get(state, ()))
            if state in auto.finals:
                options.append(None)
            if not options:          # dead end (should not happen)
                word = None
                break
            pick = rng.choice(options)
            if pick is None:
                break
            label, state = pick
            word.append(label)
            if len(word) > max_len:
                word = None
                break
        out.append(word)
    return [w for w in out if w is not None]


def worker(folder, reference, samples):
    sys.path.insert(0, ROOT)
    from export.fsm import build_fsm
    from evaluation.compare import (
        accepts_sequence, difference, from_fsm, load_blocs,
    )

    t0 = time.time()
    sys.argv = ["main.py", folder]
    real = sys.stdout
    sys.stdout = io.StringIO()
    try:
        ns = runpy.run_path(os.path.join(ROOT, "main.py"), run_name="__main__")
    finally:
        sys.stdout = real
    seconds = time.time() - t0

    rec_fsm = build_fsm(ns["sd"])
    ref_fsm = build_fsm(load_blocs(reference))
    rec, ref = from_fsm(rec_fsm), from_fsm(ref_fsm)

    traces = []
    for name in os.listdir(folder):
        if name.endswith(".txt"):
            with open(os.path.join(folder, name), encoding="utf-8") as f:
                traces.append([ln.strip() for ln in f if ln.strip()])

    rng = random.Random(0)
    from_rec = sample(rec, rng, samples)
    from_ref = sample(ref, rng, samples)

    def share(words, auto):
        if not words:
            return None
        return sum(accepts_sequence(auto, w) for w in words) / len(words)

    return {
        "seconds": round(seconds, 2),
        "traces": len(traces),
        "own": sum(accepts_sequence(rec, t) for t in traces),
        "refown": sum(accepts_sequence(ref, t) for t in traces),
        "equal": difference(ref, rec) is None,
        "precision": share(from_rec, ref),
        "recall": share(from_ref, rec),
        "states": len(rec_fsm.states),
        "ref_states": len(ref_fsm.states),
    }


# ---------------------------------------------------------------
# Driver
# ---------------------------------------------------------------

def program_dirs(category):
    found = []
    for name in os.listdir(category):
        m = re.fullmatch(r"_(\d+)", name)
        path = os.path.join(category, name)
        if m and os.path.isfile(os.path.join(path, "blocs_sd_model.txt")):
            found.append((int(m.group(1)), path))
    return [p for _, p in sorted(found)]


def strategy_dirs(program):
    return sorted(
        d for d in os.listdir(program)
        if d.endswith("traces") or d.startswith("StateVector_traces")
    )


def run_one(job, timeout, samples, scratch):
    program, strategy = job
    folder = os.path.join(program, strategy)
    reference = os.path.join(program, "blocs_sd_model.txt")
    result = {
        "program": os.path.basename(program),
        "strategy": strategy,
    }
    try:
        proc = subprocess.run(
            [sys.executable, "-m", "evaluation.benchmark", "--worker",
             folder, reference, str(samples)],
            cwd=tempfile.mkdtemp(dir=scratch),
            capture_output=True, text=True, timeout=timeout,
            env=dict(os.environ, PYTHONPATH=ROOT),
        )
        lines = proc.stdout.strip().splitlines()
        if proc.returncode == 0 and lines:
            result.update(json.loads(lines[-1]))
            result["status"] = "ok"
        else:
            err = (proc.stderr.strip().splitlines() or ["no output"])[-1]
            result.update(status="crash", error=err[:300])
    except subprocess.TimeoutExpired:
        result["status"] = "timeout"
    return result


def mean(values):
    values = [v for v in values if v is not None]
    return sum(values) / len(values) if values else None


def fmt(x, pct=True):
    if x is None:
        return "   -  "
    return f"{100 * x:5.1f}%" if pct else f"{x:6.1f}"


def summarize(results, out=sys.stdout):
    header = (f"{'strategy':42} {'runs':>4} {'crash':>5} {'tmout':>5} "
              f"{'own':>6} {'refown':>6} {'equal':>6} {'prec':>6} "
              f"{'recall':>6} {'F1':>6} {'states':>6} {'ref':>6} {'sec':>5}")
    print(header, file=out)
    groups = {}
    for r in results:
        groups.setdefault(r["strategy"], []).append(r)
    groups["ALL"] = results

    for name, rs in groups.items():
        ok = [r for r in rs if r["status"] == "ok"]
        p = mean([r["precision"] for r in ok])
        rc = mean([r["recall"] for r in ok])
        f1 = None if p is None or rc is None or p + rc == 0 else 2 * p * rc / (p + rc)
        print(
            f"{name[:42]:42} {len(rs):4} "
            f"{sum(r['status'] == 'crash' for r in rs):5} "
            f"{sum(r['status'] == 'timeout' for r in rs):5} "
            f"{fmt(mean([r['own'] == r['traces'] for r in ok]))} "
            f"{fmt(mean([r['refown'] == r['traces'] for r in ok]))} "
            f"{fmt(mean([r['equal'] for r in ok]))} "
            f"{fmt(p)} {fmt(rc)} {fmt(f1)} "
            f"{fmt(mean([r['states'] for r in ok]), False)} "
            f"{fmt(mean([r['ref_states'] for r in ok]), False)} "
            f"{fmt(mean([r['seconds'] for r in ok]), False)[1:]}",
            file=out,
        )


def main(argv):
    if len(argv) >= 2 and argv[1] == "--worker":
        print(json.dumps(worker(argv[2], argv[3], int(argv[4]))))
        return 0

    ap = argparse.ArgumentParser()
    ap.add_argument("category")
    ap.add_argument("--strategies")
    ap.add_argument("--programs", type=int)
    ap.add_argument("--sample", type=int)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--jobs", type=int, default=os.cpu_count() or 4)
    ap.add_argument("--samples", type=int, default=500)
    ap.add_argument("--timeout", type=int, default=300)
    ap.add_argument("--out")
    args = ap.parse_args(argv[1:])

    programs = program_dirs(args.category)
    if args.programs:
        programs = programs[:args.programs]
    if args.sample and args.sample < len(programs):
        programs = sorted(random.Random(args.seed).sample(programs,
                                                          args.sample))
    wanted = set(args.strategies.split(",")) if args.strategies else None

    jobs = [
        (p, s) for p in programs for s in strategy_dirs(p)
        if wanted is None or s in wanted
    ]

    with tempfile.TemporaryDirectory() as scratch:
        t0 = time.time()
        with ThreadPoolExecutor(args.jobs) as pool:
            results = list(pool.map(
                lambda j: run_one(j, args.timeout, args.samples, scratch),
                jobs,
            ))

    if args.out:
        with open(args.out, "w", encoding="utf-8") as f:
            for r in results:
                f.write(json.dumps(r) + "\n")

    print(f"{args.category}: {len(programs)} programs, {len(jobs)} runs, "
          f"{time.time() - t0:.0f}s")
    summarize(results)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
