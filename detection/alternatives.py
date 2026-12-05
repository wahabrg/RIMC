"""
Alternative and optional fragment detection (paper Algorithm 3).

refine_alt_structure turns the operands of a segment group (one identifier
list per trace, possibly empty) into a strict/alt/opt structure:

  1. duplicate elimination; an empty operand makes the result optional
  2. stems: a prefix or suffix shared by all operands -> strict
  3. product split S ~ A . B ("a choice, then a choice"), which may admit
     unobserved combinations, but only if the observed operands fill at
     least MIN_PRODUCT_DENSITY of A x B (e.g. 15 of 16 do, 3 of 4 do not),
     and without placing a nested call after a call it cannot run in
  4. otherwise alt, grouping operands that share their first message

The result accepts every operand; it accepts more only through step 3.
"""

from core.model import Node
from reconstruction.matcher import accepts


def refine_alt_structure(operands, current_level, nested=None):

    structure = factor_operands(operands, nested)

    # Safety net: never drop an observed operand.
    if all(accepts(structure, op) for op in operands):
        return structure

    print('alt factoring dropped operands, using exact alt:', structure)
    return exact_alt_structure(operands, current_level)


def exact_alt_structure(operands, current_level):

    distinct = remove_recurring_operands(
        [list(op) for op in operands if op]
    )

    if not distinct:
        return None

    if len(distinct) == 1:
        result = operand_to_strict(distinct[0], current_level)
    else:
        result = Node(
            "alt",
            operands=[
                operand_to_strict(op, current_level)
                for op in distinct
            ]
        )

    if any(not op for op in operands):
        result = Node("opt", operands=[result])

    return normalize_node(result)


def remove_recurring_operands(operands):

    unique = []

    for op in operands:
        if op not in unique:
            unique.append(op)
    return unique


def operand_to_strict(op, current_level):
    return Node(
        "strict",
        operands=[
            Node("message", value=m)
            for m in op
        ]
    )


def normalize_node(node):

    if node is None:
        return None

    if node.operator == "alt":
        operands = []
        for op in node.operands:
            op = normalize_node(op)
            if op is not None and op not in operands:
                operands.append(op)
        if not operands:
            return None
        if len(operands) == 1:
            return operands[0]
        node.operands = operands
        return node

    if node.operator == "strict":
        children = []
        for child in node.operands:
            child = normalize_node(child)
            if child is None:
                continue
            if child.operator == "strict":
                children.extend(child.operands)
            else:
                children.append(child)
        if not children:
            return None
        if len(children) == 1:
            return children[0]
        node.operands = children
        return node

    if node.operator == "opt":
        if not node.operands:
            return None
        operand = normalize_node(node.operands[0])
        if operand is None:
            return None
        if operand.operator == "opt":
            return operand
        node.operands = [operand]
        return node

    return node


# ---------------------------------------------------------------
# Factoring
# ---------------------------------------------------------------

MIN_PRODUCT_DENSITY = 0.8


def _seq(items):
    return [Node("message", value=x) for x in items]


def _strict(parts):
    ops = []
    for p in parts:
        if p is None:
            continue
        if p.operator == "strict":
            ops.extend(p.operands)
        else:
            ops.append(p)
    if not ops:
        return None
    if len(ops) == 1:
        return ops[0]
    return Node("strict", ops)


def _alt(nodes):
    ops = []
    for n in nodes:
        if n.operator == "alt":
            ops.extend(o for o in n.operands if o not in ops)
        elif n not in ops:
            ops.append(n)
    return ops[0] if len(ops) == 1 else Node("alt", ops)


def _common_prefix(seqs):
    first = seqs[0]
    k = 0
    while all(len(s) > k and s[k] == first[k] for s in seqs):
        k += 1
    return first[:k]


def _common_suffix(seqs):
    first = seqs[0]
    k = 0
    while all(len(s) > k and s[-1 - k] == first[-1 - k] for s in seqs):
        k += 1
    return first[len(first) - k:]


def _size(seqs):
    return sum(len(s) for s in seqs)


def _never(x, y):
    return False


def _product_split(seqs, nested=_never):
    """
    Best split of seqs into A . B (both with >= 2 members): every s in seqs
    is a + b with a in A, b in B, and the observed seqs fill at least
    MIN_PRODUCT_DENSITY of A x B, without an unseen combination that
    puts a nested call after the wrong caller (_keeps_nesting). Searched
    from both ends. Returns (A, B) as ordered lists, or None.
    """
    S = set(seqs)
    best = _product_split_left(
        seqs, lambda A, B: _keeps_nesting(A, B, S, nested))
    rev = _product_split_left(
        [s[::-1] for s in seqs],
        lambda A, B: _keeps_nesting([b[::-1] for b in B],
                                    [a[::-1] for a in A], S, nested))
    if rev is not None:
        A, B = rev
        cand = ([b[::-1] for b in B], [a[::-1] for a in A])
        if best is None or _size(cand[0]) + _size(cand[1]) < _size(best[0]) + _size(best[1]):
            best = cand
    return best


def _keeps_nesting(A, B, S, nested):
    """
    False when an unseen combination a + b starts b with a call y nested
    in the last call of some other a (y runs inside it, sent by its
    receiver) but not in the last call of a: y could not run there
    (d/_85: alt(0 opt(2) | 3), 2 nested in 0, is not alt(0, 3) . opt(2)).
    """
    for b in B:
        if not b:
            continue
        callers = {a[-1] for a in A if a and nested(a[-1], b[0])}
        if callers and any(a and a[-1] not in callers and a + b not in S
                           for a in A):
            return False
    return True


def _product_split_left(seqs, ok):
    """Candidates for A: the prefix sets {a : a + t in S} of suffixes t;
    a split is kept only if ok(A, B)."""
    S = set(seqs)

    prefixes = {}
    for s in seqs:
        for i in range(len(s) + 1):
            prefixes.setdefault(s[i:], {})[s[:i]] = None

    best = None
    tried = set()

    for P0 in prefixes.values():
        A0 = list(P0)
        key = frozenset(A0)
        if len(A0) < 2 or key in tried or key == frozenset(S):
            continue
        tried.add(key)
        Aset = set(A0)

        for min_support in (len(A0), 1):
            B0 = [t for t, P in prefixes.items()
                  if sum(a in P for a in A0) >= min_support]
            Bset = set(B0)

            usedA, usedB = {}, {}
            covered = True
            for s in seqs:
                cuts = [i for i in range(len(s) + 1)
                        if s[:i] in Aset and s[i:] in Bset]
                if not cuts:
                    covered = False
                    break
                for i in cuts:
                    usedA[s[:i]] = None
                    usedB[s[i:]] = None
            if not covered:
                continue

            A, B = list(usedA), list(usedB)
            if len(A) < 2 or len(B) < 2:
                continue
            if len(S) < MIN_PRODUCT_DENSITY * len(A) * len(B):
                continue
            if not ok(A, B):
                continue
            cost = _size(A) + _size(B)
            if cost >= _size(S):
                continue
            if best is None or cost < best[0]:
                best = (cost, A, B)

    return None if best is None else (best[1], best[2])


def factor_operands(operands, nested=None):
    """Structured node accepting every operand (None if all are empty).
    nested(x, y): y is a call made inside x (see _product_split)."""
    seqs = list(dict.fromkeys(tuple(o) for o in operands))
    return _factor(seqs, nested or _never)


def _factor(seqs, nested):
    nonempty = [s for s in seqs if s]
    if not nonempty:
        return None
    if len(nonempty) == len(seqs):
        return _factor_nonempty(seqs, nested)

    # An empty operand can be one of the combinations of a product:
    # {(), a, b, ab} = opt(a) . opt(b)
    split = _product_split(seqs, nested)
    if split:
        A, B = split
        return _strict([_factor(A, nested), _factor(B, nested)])

    node = _factor_nonempty(nonempty, nested)
    if not accepts(node, []):
        node = Node("opt", [node])
    return node


def _factor_nonempty(seqs, nested):
    if len(seqs) == 1:
        return _strict(_seq(seqs[0]))

    prefix = _common_prefix(seqs)
    if prefix:
        rest = list(dict.fromkeys(s[len(prefix):] for s in seqs))
        return _strict(_seq(prefix) + [_factor(rest, nested)])

    suffix = _common_suffix(seqs)
    if suffix:
        rest = list(dict.fromkeys(s[:len(s) - len(suffix)] for s in seqs))
        return _strict([_factor(rest, nested)] + _seq(suffix))

    split = _product_split(seqs, nested)
    if split:
        A, B = split
        return _strict([_factor(A, nested), _factor(B, nested)])

    groups = {}
    for s in seqs:
        groups.setdefault(s[0], []).append(s)
    return _alt([_factor(g, nested) for g in groups.values()])
