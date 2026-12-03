"""
SD -> FSM transformation and Dot export (paper Section 3.10, Table 11).

Each message becomes a labelled transition. Combined fragments are subgraphs
with a start and an end state:

    strict(a, b)  a then b
    loop(x)       x one or more times (back transition to the loop start)
    opt(x)        x, or a direct skip to whatever follows
    alt(x, y)     exactly one of the operands

The FSM is first built with epsilon transitions (one fresh start/end pair per
fragment, so nested fragments cannot leak into each other). Epsilons are then
removed, which yields the direct "skip" and "repeat" transitions of Table 11,
unreachable states are dropped, and states with identical futures are merged.
States are renumbered S1, S2, ... in breadth-first order from the initial
state.
"""

import re

from core.messageRepository import messageRepository


EPS = None

_OBJ = re.compile(r"^(C\d+)(O\d+)$")


def _lifeline(name):
    # "C0O1" -> "C0[O1]", matching the trace input format
    m = _OBJ.match(name)
    return f"{m.group(1)}[{m.group(2)}]" if m else name


def message_label(identifier):

    # Already a label (e.g. a parsed reference model)
    if isinstance(identifier, str):
        return identifier

    msg = messageRepository.get(identifier)

    if msg is None:
        return f"M{identifier}"

    return (
        f"{_lifeline(msg.senderObject)}:"
        f"{_lifeline(msg.receiverObject)}."
        f"{msg.method}()"
    )


class FSM:

    def __init__(self, states, initial, finals, transitions):

        self.states = states            # ordered list of names
        self.initial = initial
        self.finals = finals            # set of names
        self.transitions = transitions  # ordered list of (src, label, dst)

    def __repr__(self):
        return (
            f"FSM({len(self.states)} states, "
            f"{len(self.transitions)} transitions)"
        )


# ---------------------------------------------------------------
# Step 1: epsilon-NFA by structural construction
# ---------------------------------------------------------------

class _Builder:

    def __init__(self):
        self.count = 0
        self.edges = []     # (src, label or EPS, dst)

    def state(self):
        s = self.count
        self.count += 1
        return s

    def build(self, node):
        """Return (start, end) of the subgraph for node."""

        s = self.state()
        e = self.state()

        if node is None:
            self.edges.append((s, EPS, e))

        elif node.is_message:
            self.edges.append((s, message_label(node.value), e))

        elif node.is_strict:
            cur = s
            for child in node.operands:
                cs, ce = self.build(child)
                self.edges.append((cur, EPS, cs))
                cur = ce
            self.edges.append((cur, EPS, e))

        elif node.is_loop:
            cs, ce = self.build(node.operand)
            self.edges.append((s, EPS, cs))
            self.edges.append((ce, EPS, cs))    # repetition
            self.edges.append((ce, EPS, e))

        elif node.is_opt:
            cs, ce = self.build(node.operand)
            self.edges.append((s, EPS, cs))
            self.edges.append((ce, EPS, e))
            self.edges.append((s, EPS, e))      # optional skip

        elif node.is_alt:
            for operand in node.operands:
                cs, ce = self.build(operand)
                self.edges.append((s, EPS, cs))
                self.edges.append((ce, EPS, e))

        else:
            raise ValueError(f"Unknown operator: {node.operator}")

        return s, e


# ---------------------------------------------------------------
# Step 2: epsilon removal, pruning, merging, renumbering
# ---------------------------------------------------------------

def _closures(n, edges):

    eps = [[] for _ in range(n)]
    for src, label, dst in edges:
        if label is EPS:
            eps[src].append(dst)

    closures = []
    for s in range(n):
        seen = {s}
        stack = [s]
        while stack:
            for t in eps[stack.pop()]:
                if t not in seen:
                    seen.add(t)
                    stack.append(t)
        closures.append(seen)

    return closures


def _merge_equivalent(initial, finals, trans):
    """
    Repeatedly merge states that are both final or both non-final and have
    exactly the same outgoing (label, target) set. Such states accept the
    same continuations, so the language is unchanged.
    """

    while True:

        signature = {}
        rename = {}

        for s in sorted(trans):
            key = (s in finals, frozenset(trans[s]))
            if key in signature:
                rename[s] = signature[key]
            else:
                signature[key] = s

        if not rename:
            return initial, finals, trans

        def r(x):
            return rename.get(x, x)

        trans = {
            s: {(lab, r(d)) for lab, d in out}
            for s, out in trans.items()
            if s not in rename
        }
        finals = {r(f) for f in finals}
        initial = r(initial)


def build_fsm(root):

    b = _Builder()
    start, end = b.build(root)

    closures = _closures(b.count, b.edges)

    labelled = {}
    for src, label, dst in b.edges:
        if label is not EPS:
            labelled.setdefault(src, []).append((label, dst))

    # Eps-free transitions: p -a-> r  iff  q in closure(p), q -a-> r
    trans = {}
    finals = set()

    reachable = {start}
    stack = [start]
    while stack:
        p = stack.pop()
        out = set()
        for q in closures[p]:
            out.update(labelled.get(q, ()))
        trans[p] = out
        if end in closures[p]:
            finals.add(p)
        for _, r in out:
            if r not in reachable:
                reachable.add(r)
                stack.append(r)

    start, finals, trans = _merge_equivalent(start, finals, trans)

    # Breadth-first renumbering for stable, readable output
    names = {start: "S1"}
    order = [start]
    i = 0
    while i < len(order):
        p = order[i]
        i += 1
        for label, r in sorted(trans[p], key=lambda t: t[0]):
            if r not in names:
                names[r] = f"S{len(names) + 1}"
                order.append(r)

    transitions = [
        (names[p], label, names[r])
        for p in order
        for label, r in sorted(trans[p], key=lambda t: (t[0], names[t[1]]))
    ]

    return FSM(
        states=[names[p] for p in order],
        initial=names[start],
        finals={names[f] for f in finals},
        transitions=transitions,
    )


# ---------------------------------------------------------------
# Dot output
# ---------------------------------------------------------------

def _quote(text):
    return '"' + text.replace("\\", "\\\\").replace('"', '\\"') + '"'


def to_dot(fsm, name="FSM"):

    lines = [
        f"digraph {name} {{",
        "    rankdir=TB;",
        "    node [shape=circle];",
        "    __start [shape=point, label=\"\"];",
    ]

    for s in fsm.states:
        if s in fsm.finals:
            lines.append(f"    {s} [shape=doublecircle];")
        else:
            lines.append(f"    {s};")

    lines.append(f"    __start -> {fsm.initial};")

    for src, label, dst in fsm.transitions:
        lines.append(f"    {src} -> {dst} [label={_quote(label)}];")

    lines.append("}")

    return "\n".join(lines) + "\n"


def export_dot(root, path):

    fsm = build_fsm(root)

    with open(path, "w", encoding="utf-8") as f:
        f.write(to_dot(fsm))

    return fsm
