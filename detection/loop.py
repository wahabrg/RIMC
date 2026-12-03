from collections import Counter, defaultdict
from core.fragment import FragmentRef
from core.fragment import fragmentRegistry
from core.model import Node

def find_minimal_repeat(seq, start, max_window=6):
    n = len(seq)

    for size in range(1, max_window + 1):
        if start + 4*size > n:
            continue

        pattern = seq[start:start+size]

        count = 1
        j = start + size

        while j + size <= n and seq[j:j+size] == pattern:
            count += 1
            j += size

        if count >= 4:
            return pattern, count, j  # end index

    return None

# A pattern whose repetition count differs by at most this much across the
# traces of a segment group is a fixed repetition, not a loop: its messages
# are left as-is so permanent/alt/opt detection keeps the exact count
# (e.g. a call made 6 or 7 times becomes 6 calls followed by opt(call)).
MAX_COUNT_SPREAD = 1


def runs_of(ids, pattern):
    """(start, repetition count) of each maximal consecutive run of pattern."""
    size = len(pattern)
    runs = []
    i = 0
    while i <= len(ids) - size:
        if ids[i:i+size] == pattern:
            start, count = i, 0
            while ids[i:i+size] == pattern:
                count += 1
                i += size
            runs.append((start, count))
        else:
            i += 1
    return runs


def run_lengths(ids, pattern):
    """Repetition counts of each maximal consecutive run of pattern."""
    return [count for _, count in runs_of(ids, pattern)]


# Share of the traces that must show the minimum repetition count before
# mark_loop_with_minimum treats it as mandatory.
MIN_SUPPORT = 0.25


def mark_loop_with_minimum(segment_group, pattern, current_level):
    """
    If every trace has exactly one run of pattern and the shortest run has
    m >= 2 repetitions, the first m - 1 repetitions are mandatory: leave
    them as plain messages and mark only the rest as the loop, so x x x*
    becomes x loop(x) rather than loop(x). Returns False if not applicable.
    """
    runs = [
        runs_of([msg.identifier for msg in seg], pattern)
        for seg in segment_group
    ]
    if any(len(r) != 1 for r in runs):
        return False
    counts = [count for (_, count), in runs]
    keep = min(counts) - 1
    if keep < 1:
        return False
    if counts.count(min(counts)) < MIN_SUPPORT * len(counts):
        return False     # a minimum reached by few traces is chance
    size = len(pattern)
    for seg, ((start, count),) in zip(segment_group, runs):
        mark_loop(seg, {
            "pattern": pattern,
            "start": start + keep * size,
            "end": start + count * size,
        }, current_level)
    return True


def is_bounded_repetition(segment_group, pattern):
    """
    True if every trace of the group contains exactly one run of pattern
    and the run counts differ by at most MAX_COUNT_SPREAD.
    """
    pattern = list(pattern)
    counts = []
    for seg in segment_group:
        runs = run_lengths([msg.identifier for msg in seg], pattern)
        if len(runs) != 1:
            return False
        counts.append(runs[0])
    return max(counts) - min(counts) <= MAX_COUNT_SPREAD


def mark_loop(trace, loop, current_level):
    loopRef = make_loop_ref(loop["pattern"], current_level)
    for k in range(loop["start"], loop["end"]):
        trace[k].combinedFragment = loopRef
        trace[k].operand = trace[k].identifier


def detect_simple_loops(trace, current_level, mark=True):
    ids = [msg.identifier for msg in trace]

    i = 0
    loops = []

    while i < len(ids):
        result = find_minimal_repeat(ids, i)

        if result:
            pattern, count, end = result

            loops.append({
                "pattern": pattern,
                "start": i,
                "end": end,
                "count": count
            })
            
            if mark:
                mark_loop(trace, loops[-1], current_level)

            i = end  # skip detected loop

        else:
            i += 1

    return loops


def make_loop_node(pattern, current_level):

    return Node(
        "loop",
        operands=[
            Node(
                "strict",
                operands=[
                    Node("message", value=m)
                    for m in pattern
                ]
            )
        ]
    )


def make_loop_ref(pattern, current_level):

    node = make_loop_node(pattern, current_level)

    return FragmentRef(
        "LOOP",
        fragmentRegistry.get_id(node)
    )

def is_compatible_with_loop(segment, pattern):
    ids = [msg.identifier for msg in segment]
    pattern = list(pattern)
    size = len(pattern)

    i = 0
    while i < len(ids):
        # print(ids[i:i+size],'     vs    ', pattern)
        if i + size <= len(ids) and ids[i:i+size] == pattern:
            i += size
            
        else:
            # allow prefix (partial execution)
            if ids[i:] == pattern[:len(ids) - i]:
                return True
            return False

    return True

def validate_loops(segment_group, loop_candidates):
    valid = []

    for pattern in loop_candidates:
        print (list(pattern))
        if any(is_compatible_with_loop(seg, pattern) for seg in segment_group):
            valid.append(list(pattern))

    return valid

# def build_loop_node(pattern, Node):
#     return Node('loop', children=[
#         Node('strict', [
#             Node('message', value=x) for x in pattern
#         ])
#     ])
    
def inject_loops(segment, pattern, current_level):
    ids = [msg.identifier for msg in segment]
    size = len(pattern)
    injected =False
    i = 0
    while i <= len(ids) - size:
        if ids[i:i+size] == pattern:
            
            loopRef = make_loop_ref(pattern, current_level)
            
            for j in range(i, i+size):
                if segment[j].combinedFragment != loopRef:
                    # segment[j].combinedFragment = 'loop'+ str(pattern)
                    
                    segment[j].combinedFragment = loopRef
                    # segment[j].combinedFragment = {
                    # "type": "loop",
                    # "pattern": pattern
                    # }
                    # print('............... injeted:','loop'+ str(pattern))
                    injected =True
            i += size
        else:
            i += 1
    return injected        

def neighbours(ids, start, end):
    """Identifiers just before and after ids[start:end] (None at an edge)."""
    left = ids[start - 1] if start > 0 else None
    right = ids[end] if end < len(ids) else None
    return left, right


def mark_runs_in_context(segment_group, detected, pattern, current_level):
    """
    Mark the runs of an accepted loop pattern, however short, that sit in
    the same context as a detected run (>= 4 repetitions): same message just
    before or just after it. Short runs elsewhere are the same call reused
    in another place, not iterations of this loop.
    """
    lefts, rights = set(), set()
    for seg, loops in zip(segment_group, detected):
        ids = [msg.identifier for msg in seg]
        for loop in loops:
            if loop["pattern"] == pattern:
                left, right = neighbours(ids, loop["start"], loop["end"])
                lefts.add(left)
                rights.add(right)

    size = len(pattern)
    for seg in segment_group:
        ids = [msg.identifier for msg in seg]
        for start, count in runs_of(ids, pattern):
            end = start + count * size
            left, right = neighbours(ids, start, end)
            if left in lefts or right in rights:
                mark_loop(seg, {"pattern": pattern, "start": start,
                                "end": end}, current_level)


# ---------------------------------------------------------------
# Loops over a choice: loop(alt(a, b, ...))
# ---------------------------------------------------------------

# Share of the |S| x |S| consecutive pairs (self pairs included) that must
# be observed before S is taken as a loop over alt(S); same threshold as the
# alt/opt product split.
MIN_ALT_LOOP_DENSITY = 0.8


def strongly_connected_sets(edges):
    """Strongly connected components (as sets) of a directed graph."""
    nodes = {a for a, _ in edges} | {b for _, b in edges}
    succ = defaultdict(set)
    for a, b in edges:
        succ[a].add(b)
    index, low, stack, on_stack, out = {}, {}, [], set(), []

    def visit(v):
        index[v] = low[v] = len(index)
        stack.append(v)
        on_stack.add(v)
        for w in succ[v]:
            if w not in index:
                visit(w)
                low[v] = min(low[v], low[w])
            elif w in on_stack:
                low[v] = min(low[v], index[w])
        if low[v] == index[v]:
            comp = set()
            while True:
                w = stack.pop()
                on_stack.discard(w)
                comp.add(w)
                if w == v:
                    break
            out.append(comp)

    for v in sorted(nodes, key=repr):
        if v not in index:
            visit(v)
    return out


def chain_units(sequences):
    """
    Messages that always occur together, as units: x and y are chained when
    every x is directly followed by y and every y directly preceded by x.
    Returns {first message: unit tuple} for units longer than one message.
    """
    succ, pred = defaultdict(set), defaultdict(set)
    for ids in sequences:
        for k, x in enumerate(ids):
            succ[x].add(ids[k + 1] if k + 1 < len(ids) else None)
            pred[x].add(ids[k - 1] if k > 0 else None)

    def link(x):
        (y,) = succ[x] if len(succ[x]) == 1 else (None,)
        if y is not None and y != x and pred[y] == {x}:
            return y
        return None

    linked_to = {link(x) for x in succ} - {None}
    units = {}
    for x in succ:
        if x in linked_to:
            continue                  # inside a chain, not its start
        unit, seen, y = [x], {x}, link(x)
        while y is not None and y not in seen:
            unit.append(y)
            seen.add(y)
            y = link(y)
        if len(unit) > 1:
            units[x] = tuple(unit)
    return units


def tokenize(ids, units):
    """ids as (unit, start, end) tokens, units from chain_units."""
    tokens, i = [], 0
    while i < len(ids):
        unit = units.get(ids[i], (ids[i],))
        if tuple(ids[i:i + len(unit)]) != unit:
            unit = (ids[i],)
        tokens.append((unit, i, i + len(unit)))
        i += len(unit)
    return tokens


def runs_within(tokens, symbols):
    """Maximal runs of tokens whose unit is in symbols, as token lists."""
    runs, current = [], []
    for token in tokens:
        if token[0] in symbols:
            current.append(token)
        elif current:
            runs.append(current)
            current = []
    if current:
        runs.append(current)
    return runs


# A set that fails find_alt_loops' tests may lose its least connected
# member, repeatedly. After one drop the usual tests apply; a set left after
# two or more drops must have at least PEELED_SIZE units and every pair
# observed (PEELED_DENSITY). Looser settings find false loops in loop-free
# alternatives (category i precision 96.6% -> 91.6% with the usual tests,
# 95.0% with size 3).
PEELED_SIZE = 5
PEELED_DENSITY = 1.0


def loop_cores(edges, accept):
    """
    Strongly connected sets (size >= 2) that accept(set, dropped)
    approves. A rejected set has its least connected member dropped
    (typically a reused call that links a loop to its surroundings) and
    what remains is searched again; accept is told how many members were
    dropped on the way, so it can ask more of a heavily peeled set.
    """
    out = []
    pending = [(c, 0) for c in strongly_connected_sets(edges) if len(c) >= 2]
    while pending:
        comp, dropped = pending.pop()
        if accept(comp, dropped):
            out.append(comp)
            continue
        inner = {(a, b) for a, b in edges if a in comp and b in comp}
        degree = Counter()
        for a, b in inner:
            degree[a] += 1
            degree[b] += 1
        weakest = min(comp, key=lambda x: (degree[x], repr(x)))
        rest = {(a, b) for a, b in inner if weakest not in (a, b)}
        pending.extend((c, dropped + 1) for c in strongly_connected_sets(rest)
                       if len(c) >= 2)
    return out


def explained_ends(comp, runs, seen):
    """
    True when every unit of comp missing from seen (the units that open,
    or close, some run) is too rare for its absence to mean anything: it
    would be expected at fewer than one of the run ends, and its share of
    the run tokens is under half the average share of a unit of comp.
    """
    counts = Counter(token[0] for run in runs for token in run)
    total = sum(counts.values())
    for unit in comp - seen:
        share = counts[unit] / total
        if share * len(runs) >= 1 or share >= 0.5 / len(comp):
            return False
    return True


def find_alt_loops(segment_group):
    """
    Sets S (|S| >= 2) of units (messages, or messages that always occur
    together, see chain_units) that follow each other in any order:
    strongly connected in the graph of consecutive pairs, with at least
    MIN_ALT_LOOP_DENSITY of the S x S pairs observed, a run of at least
    4 units from S in some trace, and every unit of S seen both starting
    and ending a run (or too rare for that to show, see explained_ends).
    Such runs are loop(alt(S)), which no fixed repeated body describes.
    See loop_cores for sets that only nearly qualify.
    """
    sequences = [[msg.identifier for msg in seg] for seg in segment_group]
    units = chain_units(sequences)
    token_lists = [tokenize(ids, units) for ids in sequences]
    edges = {
        (a[0], b[0]) for tokens in token_lists
        for a, b in zip(tokens, tokens[1:])
    }

    def accept(comp, dropped=0):
        density = MIN_ALT_LOOP_DENSITY
        if dropped > 1:
            if len(comp) < PEELED_SIZE:
                return False
            density = PEELED_DENSITY
        pairs = sum((a, b) in edges for a in comp for b in comp)
        if pairs < density * len(comp) ** 2:
            return False
        runs = [run for tokens in token_lists
                for run in runs_within(tokens, comp)]
        if not any(len(run) >= 4 for run in runs):
            return False
        # any unit of S can open and close a run (loop(a loop(b)) has all
        # pairs too, but its runs always start with a)
        return (explained_ends(comp, runs, {run[0][0] for run in runs})
                and explained_ends(comp, runs, {run[-1][0] for run in runs}))

    return loop_cores(edges, accept)


def mark_alt_loop(segment_group, symbols, current_level):
    """Mark the runs over the units in symbols that sit in the context of
    a long run (same message just before or after)."""
    def unit_node(unit):
        if len(unit) == 1:
            return Node("message", value=unit[0])
        return Node("strict", operands=[Node("message", value=x)
                                        for x in unit])

    node = Node("loop", operands=[Node("alt", operands=[
        unit_node(u) for u in sorted(symbols, key=repr)
    ])])
    ref = FragmentRef("LOOP", fragmentRegistry.get_id(node))

    sequences = [[msg.identifier for msg in seg] for seg in segment_group]
    units = chain_units(sequences)
    runs = [
        [(run[0][1], run[-1][2], len(run))
         for run in runs_within(tokenize(ids, units), symbols)]
        for ids in sequences
    ]
    lefts, rights = set(), set()
    for ids, spans in zip(sequences, runs):
        for start, end, length in spans:
            if length >= 4:
                left, right = neighbours(ids, start, end)
                lefts.add(left)
                rights.add(right)

    for seg, ids, spans in zip(segment_group, sequences, runs):
        for start, end, _ in spans:
            left, right = neighbours(ids, start, end)
            if left in lefts or right in rights:
                for k in range(start, end):
                    seg[k].combinedFragment = ref
                    seg[k].operand = seg[k].identifier


def process_loops(segment_group, current_level ):
    """
    Loop detection over one segment group (paper Algorithm 2).

    First, loops over a choice (find_alt_loops: messages following each
    other in any order) are marked as loop(alt(S)); the paper's algorithm
    only finds fixed repeated bodies. Their messages are then left out of
    the fixed-body candidates below.

    Candidates are patterns repeated at least 4 times in a row in some
    trace, minus fixed repetitions (is_bounded_repetition). They are taken
    shortest first, and a candidate sharing a message with an accepted one
    is dropped: in loop(a loop(b)) the inner loop(b) is found here and the
    outer one, over (a, loop(b)), at the next level. Runs of an accepted
    pattern, however short, are then marked in every trace where they sit
    in the context of a detected run (mark_runs_in_context), so all
    iterations of a loop collapse alike; repetitions every trace has stay
    outside the loop (mark_loop_with_minimum).
    """
    alt_loops = find_alt_loops(segment_group)
    for symbols in alt_loops:
        mark_alt_loop(segment_group, symbols, current_level)
    in_alt_loop = {x for units in alt_loops for unit in units for x in unit}

    detected = [
        detect_simple_loops(seg, current_level, mark=False)
        for seg in segment_group
    ]

    frequency = Counter(
        tuple(loop["pattern"]) for loops in detected for loop in loops
    )
    candidates = [
        p for p in frequency
        if not is_bounded_repetition(segment_group, p)
    ]
    candidates.sort(key=lambda p: (len(p), -frequency[p]))

    accepted, used = [], set(in_alt_loop)
    for pattern in candidates:
        if used.isdisjoint(pattern):
            accepted.append(list(pattern))
            used.update(pattern)

    for pattern in accepted:
        if mark_loop_with_minimum(segment_group, pattern, current_level):
            continue
        mark_runs_in_context(segment_group, detected, pattern, current_level)

    return bool(accepted) or bool(alt_loops)
