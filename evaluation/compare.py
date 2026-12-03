"""
Compare a reconstructed FSM (diagram.dot) with a reference sequence diagram
in the generator's blocs format (dataset/**/blocs_sd_model*.txt).

    python -m evaluation.compare <reference.txt> [diagram.dot]

The reference is parsed into a core.model.Node tree, turned into an FSM with
export.fsm.build_fsm, and the two FSMs are checked for language equality.
On a difference, a shortest message sequence accepted by only one side is
printed.

Blocs format (indentation is ignored; nesting comes from the keywords):

    C0[O1]                         lifeline declarations (skipped)
    BlocList id=N ... End BlocList sequence
    Call id=N [ref=M] call=X       message X, followed by its nested calls,
      ...                          up to the matching "Closing Call"
    Closing Call id=N
    Alt id=N                       alternatives; each "Cond k p=...:" or
    Cond 1 p=...:                  "Else p=...:" starts a new operand
    Else p=...:
    End Alt
    Opt id=N p=... ... End Opt     optional
    Loop id=N ... End Loop         loop, zero or more iterations: read as
                                   opt(loop(...)) since RIMC's loop means
                                   one or more (CARE's Biased, Unbiased and
                                   StateVector traces skip loops)
"""

import re
import sys
from collections import deque

from core.model import Node
from export.fsm import build_fsm


# ---------------------------------------------------------------
# Parser
# ---------------------------------------------------------------

_CALL = re.compile(r"^Call id=\d+(?: ref=\d+)? call=(\S+)$")


def parse_blocs(text):
    """Parse blocs-format text into a Node tree (labels as message values)."""

    lines = [ln.strip() for ln in text.splitlines()]
    lines = [ln for ln in lines if ln]
    pos = 0

    def peek():
        return lines[pos] if pos < len(lines) else None

    def take(prefix):
        nonlocal pos
        line = peek()
        if line is None or not line.startswith(prefix):
            raise ValueError(
                f"line {pos + 1}: expected '{prefix}', got {line!r}"
            )
        pos += 1
        return line

    def sequence(stop):
        """Parse items until a line starting with one of `stop`."""
        items = []
        while True:
            line = peek()
            if line is None:
                raise ValueError(f"unexpected end, expected one of {stop}")
            if line.startswith(stop):
                return Node("strict", items)
            items.append(item())

    def item():
        nonlocal pos
        line = peek()

        if line.startswith("BlocList"):
            take("BlocList")
            body = sequence(("End BlocList",))
            take("End BlocList")
            return body

        if line.startswith("Call"):
            m = _CALL.match(line)
            if not m:
                raise ValueError(f"line {pos + 1}: bad call {line!r}")
            pos += 1
            nested = sequence(("Closing Call",))
            take("Closing Call")
            return Node(
                "strict",
                [Node("message", value=m.group(1))] + nested.operands,
            )

        if line.startswith("Opt"):
            take("Opt")
            body = sequence(("End Opt",))
            take("End Opt")
            return Node("opt", [body])

        if line.startswith("Loop"):
            take("Loop")
            body = sequence(("End Loop",))
            take("End Loop")
            return Node("opt", [Node("loop", [body])])

        if line.startswith("Alt"):
            take("Alt")
            operands = []
            while peek().startswith(("Cond", "Else")):
                pos += 1
                operands.append(sequence(("Cond", "Else", "End Alt")))
            take("End Alt")
            if not operands:
                raise ValueError(f"line {pos}: Alt without operands")
            return Node("alt", operands)

        raise ValueError(f"line {pos + 1}: unexpected {line!r}")

    # skip lifeline declarations
    while peek() is not None and not peek().startswith("BlocList"):
        pos += 1

    root = item()

    if peek() is not None:
        raise ValueError(f"line {pos + 1}: trailing content {peek()!r}")

    return root


def load_blocs(path):
    with open(path, encoding="utf-8") as f:
        return parse_blocs(f.read())


# ---------------------------------------------------------------
# FSM loading (Dot written by export.fsm.to_dot)
# ---------------------------------------------------------------

_EDGE = re.compile(r'^\s*(\w+) -> (\w+)(?: \[label="((?:[^"\\]|\\.)*)"\])?;')
_FINAL = re.compile(r"^\s*(\w+) \[shape=doublecircle\];")


class _Auto:
    def __init__(self, initial, finals, transitions):
        self.initial = initial
        self.finals = set(finals)
        self.out = {}
        for src, label, dst in transitions:
            self.out.setdefault(src, []).append((label, dst))


def load_dot(path):
    initial, finals, transitions = None, set(), []
    with open(path, encoding="utf-8") as f:
        for line in f:
            m = _EDGE.match(line)
            if m:
                src, dst, label = m.groups()
                if src == "__start":
                    initial = dst
                else:
                    label = re.sub(r"\\(.)", r"\1", label or "")
                    transitions.append((src, label, dst))
                continue
            m = _FINAL.match(line)
            if m:
                finals.add(m.group(1))
    if initial is None:
        raise ValueError(f"{path}: no initial state (__start -> ...)")
    return _Auto(initial, finals, transitions)


def from_fsm(fsm):
    return _Auto(fsm.initial, fsm.finals, fsm.transitions)


# ---------------------------------------------------------------
# Language comparison
# ---------------------------------------------------------------

def _step(auto, states, label):
    return frozenset(
        dst
        for s in states
        for lab, dst in auto.out.get(s, ())
        if lab == label
    )


def _labels(auto, states):
    return {lab for s in states for lab, _ in auto.out.get(s, ())}


def accepts_sequence(auto, labels):
    """True if the FSM accepts the message sequence (list of labels)."""
    states = frozenset([auto.initial])
    for label in labels:
        states = _step(auto, states, label)
        if not states:
            return False
    return bool(states & auto.finals)


def difference(a, b):
    """
    Shortest sequence accepted by exactly one of a, b, as
    (sequence, accepted_by_a), or None if the languages are equal.
    Breadth-first search over the product of the subset constructions.
    """

    start = (frozenset([a.initial]), frozenset([b.initial]))
    seen = {start}
    queue = deque([(start, ())])

    while queue:
        (sa, sb), word = queue.popleft()

        fa = bool(sa & a.finals)
        fb = bool(sb & b.finals)
        if fa != fb:
            return list(word), fa

        for label in sorted(_labels(a, sa) | _labels(b, sb)):
            nxt = (_step(a, sa, label), _step(b, sb, label))
            if nxt not in seen:
                seen.add(nxt)
                queue.append((nxt, word + (label,)))

    return None


def count_sequences(auto):
    """Number of accepted sequences, or None if the language is infinite."""

    memo = {}
    on_path = set()

    def count(s):
        if s in memo:
            return memo[s]
        if s in on_path:
            raise OverflowError
        on_path.add(s)
        n = 1 if s in auto.finals else 0
        for _, dst in auto.out.get(s, ()):
            n += count(dst)
        on_path.discard(s)
        memo[s] = n
        return n

    try:
        n = count(auto.initial)
    except (OverflowError, RecursionError):
        return None
    return n


# ---------------------------------------------------------------
# CLI
# ---------------------------------------------------------------

def _fmt(n):
    return "infinite" if n is None else n


def main(argv):

    if len(argv) not in (2, 3):
        print(__doc__.strip().splitlines()[3])
        return 2

    reference_path = argv[1]
    dot_path = argv[2] if len(argv) == 3 else "diagram.dot"

    ref_fsm = build_fsm(load_blocs(reference_path))
    ref = from_fsm(ref_fsm)
    rec = load_dot(dot_path)

    rec_states = len({rec.initial, *rec.out, *rec.finals,
                      *(d for outs in rec.out.values() for _, d in outs)})
    rec_trans = sum(len(v) for v in rec.out.values())

    print(f"reference : {reference_path}")
    print(f"  FSM {len(ref_fsm.states)} states, "
          f"{len(ref_fsm.transitions)} transitions, "
          f"sequences: {_fmt(count_sequences(ref))}")
    print(f"recovered : {dot_path}")
    print(f"  FSM {rec_states} states, {rec_trans} transitions, "
          f"sequences: {_fmt(count_sequences(rec))}")

    diff = difference(ref, rec)

    if diff is None:
        print("EQUAL: both accept exactly the same message sequences")
        return 0

    word, in_ref = diff
    side = "reference only" if in_ref else "recovered only"
    print(f"DIFFERENT: shortest sequence accepted by {side} "
          f"({len(word)} messages):")
    for label in word:
        print(f"  {label}")
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
