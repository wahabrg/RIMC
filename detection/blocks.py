"""
Recurring blocks (not in the paper). A block of calls reused in several
places, often under alternatives, has no fixed count, so permanent
detection cannot anchor it, and its copies vary inside (choices).

All occurrences of an exact repeated K-gram are lined up and extended
column by column, both ways: a column holding one message is fixed, one
holding several is a choice. The block ends on fixed columns at both
sides. Every occurrence is then marked as one GSD block
strict(column, ...), with alt for the choice columns.
"""
from collections import Counter

from core.fragment import FragmentRef, fragmentRegistry
from core.model import Node

K = 3                 # seed length
MIN_OCC = 4           # occurrences of the seed, over all traces
MAX_VAR_RUN = 2       # consecutive choice columns allowed
MIN_DENSITY = 0.8     # observed share of the choice columns' combinations


def occurrences(seqs, gram):
    """(trace, position) of each non-overlapping occurrence of gram."""
    out = []
    for t, s in enumerate(seqs):
        i = 0
        while i + len(gram) <= len(s):
            if tuple(s[i:i + len(gram)]) == gram:
                out.append((t, i))
                i += len(gram)
            else:
                i += 1
    return out


def extend(seqs, occ, step, start_off):
    """The columns from start_off going step (+1 or -1) while every
    occurrence has a message there, stopping after MAX_VAR_RUN choice
    columns in a row, trimmed to end on a fixed column. A shift (some
    occurrences have one message more there) is not a choice: the block
    stops before it (see shifted)."""
    cols, off, var_run = [], start_off, 0
    previous = {seqs[occ[0][0]][occ[0][1] + start_off - step]}
    while True:
        col = Counter()
        for t, i in occ:
            j = i + off
            if not 0 <= j < len(seqs[t]):
                return trim(cols)
            col[seqs[t][j]] += 1
        col = set(col)
        if len(col) == 1:
            if (cols and len(cols[-1]) > 1 and col <= cols[-1]
                    and shifted(seqs, occ, off, step, next(iter(col)))):
                return trim(cols)
            var_run = 0
        else:
            var_run += 1
            if var_run > MAX_VAR_RUN or (len(previous) == 1
                                         and previous <= col):
                return trim(cols)
        cols.append(col)
        previous = col
        off += step


def shifted(seqs, occ, off, step, v):
    """
    The choice column before the fixed column v at off holds v too: a
    shift when every occurrence with another message there reads v twice
    after it, as the others do (c/_69: 7 7 8 and 7 7 17 8, read from the
    8). Without that (5 6 6 and 4 6 6 x), it is a real choice next to v.
    """
    for t, i in occ:
        if seqs[t][i + off - step] != v:
            j = i + off + step
            if not (0 <= j < len(seqs[t]) and seqs[t][j] == v):
                return False
    return True


def trim(cols):
    while cols and len(cols[-1]) > 1:
        cols.pop()
    return cols


def candidate(seqs, gram):
    """(columns, spans) of the block grown around gram, or None."""
    occ = occurrences(seqs, gram)
    if len(occ) < MIN_OCC:
        return None
    right = extend(seqs, occ, 1, len(gram))
    left = extend(seqs, occ, -1, -1)
    cols = left[::-1] + [{x} for x in gram] + right
    if all(len(c) == 1 for c in cols):
        return None
    start = -len(left)
    spans = [(t, i + start, i + start + len(cols)) for t, i in occ]

    last = {}
    for t, a, b in sorted(spans):
        if a < last.get(t, 0):
            return None          # occurrences overlap
        last[t] = b

    # the choice columns must combine freely
    var = [k for k, c in enumerate(cols) if len(c) > 1]
    combos = {tuple(seqs[t][a + k] for k in var) for t, a, _ in spans}
    total = 1
    for k in var:
        total *= len(cols[k])
    if len(combos) < MIN_DENSITY * total:
        return None
    return cols, spans


def find_recurring_block(segment_group, block_ids):
    """Mark the recurring block covering the most messages, if any, giving
    each occurrence its own permanentBlock id from block_ids."""
    seqs = [[m.identifier for m in seg] for seg in segment_group]
    grams = Counter(tuple(s[i:i + K]) for s in seqs
                    for i in range(len(s) - K + 1))
    best = None
    for gram, n in grams.items():
        if n < MIN_OCC:
            continue
        found = candidate(seqs, gram)
        if found:
            cols, spans = found
            covered = len(cols) * len(spans)
            if best is None or covered > best[0]:
                best = (covered, cols, spans)
    if best is None:
        return False

    _, cols, spans = best
    node = Node("strict", operands=[
        Node("message", value=next(iter(c))) if len(c) == 1 else
        Node("alt", operands=[Node("message", value=x) for x in sorted(c)])
        for c in cols])
    ref = FragmentRef("GSD", fragmentRegistry.get_id(node))
    for t, a, b in spans:
        block = next(block_ids)
        for k in range(a, b):
            msg = segment_group[t][k]
            msg.combinedFragment = ref
            msg.permanentBlock = block
            msg.operand = msg.identifier
    return True
