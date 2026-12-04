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


def nested_calls(segment_group):
    """
    nested(x, y): y is sent by the receiver of x (a call made while
    handling x), for messages that carry objects (level 0); else False.
    """
    ends = {}
    for seg in segment_group:
        for msg in seg:
            if hasattr(msg, "senderObject"):
                ends[msg.identifier] = (msg.senderObject, msg.receiverObject)
    return lambda x, y: (x in ends and y in ends
                         and ends[x][1] == ends[y][0] != ends[x][0])


def chain_units(sequences, nested=None):
    """
    Messages that always occur together, as units: x and y are chained when
    every x is directly followed by y and every y directly preceded by x.
    With nested (see nested_calls), every y directly preceded by x is
    enough when y is nested in x: a call made by x's receiver, while x
    also occurs without it (tokenize then keeps x alone). Returns
    {first message: unit tuple} for units longer than one message.
    """
    succ, pred = defaultdict(set), defaultdict(set)
    for ids in sequences:
        for k, x in enumerate(ids):
            succ[x].add(ids[k + 1] if k + 1 < len(ids) else None)
            pred[x].add(ids[k - 1] if k > 0 else None)

    def link(x):
        followers = [y for y in succ[x] if y is not None and y != x
                     and pred[y] == {x}]
        if len(followers) != 1:
            return None
        y = followers[0]
        if len(succ[x]) == 1 or (nested is not None and nested(x, y)):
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
    """ids as (unit, start, end) tokens, units from chain_units; where a
    unit is cut short, its longest prefix present is the token."""
    tokens, i = [], 0
    while i < len(ids):
        unit = units.get(ids[i], (ids[i],))
        while tuple(ids[i:i + len(unit)]) != unit:
            unit = unit[:-1]          # x without its nested y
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


MIN_TRIM_RUNS = 10


def reused_after(runs):
    """
    The unit that closes more than half of the runs (at least
    MIN_TRIM_RUNS of them), else None: a choice of the loop that is also
    the call right after it is absorbed into nearly every run, which hides
    the loop's own ends. Only the closing side: a unit opening nearly every
    run is the caller in loop(a loop(b)), not a reused call.
    """
    counts = Counter(run[-1][0] for run in runs if len(run) >= 2)
    if sum(counts.values()) >= MIN_TRIM_RUNS:
        unit, n = counts.most_common(1)[0]
        if n > sum(counts.values()) / 2:
            return unit
    return None


def trim_reused(runs, basis=None):
    """runs without the call reused after the loop (see reused_after,
    found over basis, default runs) at their end."""
    trail = reused_after(runs if basis is None else basis)
    return [run[:-1] if len(run) >= 2 and run[-1][0] == trail else run
            for run in runs]


def ends_explained(comp, runs):
    """Every unit of comp opens and closes some run (explained_ends), the
    runs read without a call reused right after the loop (trim_reused),
    provided that call also occurs inside the runs."""
    if all(explained_ends(comp, runs, {run[k][0] for run in runs})
           for k in (0, -1)):
        return True
    trail = reused_after(runs)
    if trail is None:
        return False
    trimmed = trim_reused(runs)
    if trail not in {token[0] for run in trimmed for token in run[1:-1]}:
        return False          # a call after the loop, not inside it
    if not any(len(run) >= 4 for run in trimmed):
        return False          # the long run was the loop plus that call
    return all(explained_ends(comp, trimmed, {run[k][0] for run in trimmed})
               for k in (0, -1))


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
    units = chain_units(sequences, nested_calls(segment_group))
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
        return ends_explained(comp, runs)

    return loop_cores(edges, accept)


def mark_alt_loop(segment_group, symbols, current_level, nested=True):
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
    units = chain_units(sequences,
                        nested_calls(segment_group) if nested else None)
    token_runs = [runs_within(tokenize(ids, units), symbols)
                  for ids in sequences]
    every = [run for r in token_runs for run in r]
    if not all(explained_ends(symbols, every, {run[k][0] for run in every})
               for k in (0, -1)):
        # the runs absorb the call reused right after the loop: leave it
        # out, and alone it is that call after a skipped loop
        trail = reused_after(every)
        token_runs = [trim_reused([run for run in r
                                   if [t[0] for t in run] != [trail]], every)
                      for r in token_runs]
    runs = [[(run[0][1], run[-1][2], len(run)) for run in r]
            for r in token_runs]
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


# ---------------------------------------------------------------
# Loops inferred from repeated patterns
# ---------------------------------------------------------------
#
# A loop whose body is a choice rarely repeats one body 4 times, but its
# runs contain short exact repeats (a a, b c b c, ...), and different
# traces repeat different patterns over the same messages. Patterns
# repeated at least twice are collected, grouped when they share units,
# and each group is read as one of three shapes:
#   loop(alt(units))                  the units follow each other freely
#   loop(strict(alt(column), ...))    one length, one set per position
#   loop(strict(anchor, alt(tails)))  one anchor, tails of other lengths
# A call reused next to a loop does not repeat, so it never enters a
# pattern (find_alt_loops has to peel such calls off).

# A body must repeat this many times in a row to be collected.
MIN_PATTERN_REPEAT = 2
# A group needs this many distinct patterns (one is a fixed loop).
MIN_PATTERNS = 2
# Same tau as find_minimal_repeat: some run of 4 units (alt) or 4
# iterations (columns, tails).
MIN_ITERATIONS = 4


def repeated_patterns(units):
    """Minimal bodies (tuples of units, at most 6, no unit twice) repeated
    at least MIN_PATTERN_REPEAT times in a row, scanning left to right."""
    found, i = set(), 0
    while i < len(units):
        hit = None
        for size in range(1, min(6, len(units) - i) + 1):
            body = units[i:i + size]
            if len(set(body)) < size:
                continue
            count, j = 1, i + size
            while units[j:j + size] == body:
                count += 1
                j += size
            if count >= MIN_PATTERN_REPEAT:
                hit = (tuple(body), j)
                break
        if hit:
            found.add(hit[0])
            i = hit[1]
        else:
            i += 1
    return found


def smallest_rotation(pattern):
    """Smallest rotation: b a seen in another phase is the pattern a b."""
    return min(pattern[k:] + pattern[:k] for k in range(len(pattern)))


def group_patterns(patterns):
    """Patterns grouped by shared units (connected components)."""
    parent = {}

    def find(x):
        while parent.setdefault(x, x) != x:
            x = parent[x]
        return x

    for p in patterns:
        for u in p[1:]:
            parent[find(u)] = find(p[0])
    groups = defaultdict(set)
    for p in patterns:
        groups[find(p[0])].add(p)
    return list(groups.values())


def align_columns(patterns):
    """
    Same-length patterns, each rotated so that no unit sits at two
    positions: the set of units at each position, starting at an anchor
    (a position with one unit). None if impossible, if no position is an
    anchor, or if every position is (a fixed body).
    """
    patterns = sorted(patterns, key=repr)
    size = len(patterns[0])
    if size < 2 or any(len(p) != size for p in patterns):
        return None

    def place(k, columns, owner):
        if k == len(patterns):
            return columns
        p = patterns[k]
        for r in range(size):
            rot = p[r:] + p[:r]
            if all(owner.get(u, j) == j for j, u in enumerate(rot)):
                own = dict(owner)
                own.update((u, j) for j, u in enumerate(rot))
                done = place(k + 1, [c | {u} for c, u in zip(columns, rot)],
                             own)
                if done:
                    return done
        return None

    columns = place(0, [set() for _ in range(size)], {})
    if columns is None or all(len(c) == 1 for c in columns):
        return None
    anchors = [j for j, c in enumerate(columns) if len(c) == 1]
    if not anchors:
        return None
    return columns[anchors[0]:] + columns[:anchors[0]]


def anchor_tails(patterns):
    """
    Patterns that, rotated, all start with one anchor unit occurring once
    in each: (anchor, set of tails) with 2 or more non-empty tails, or None.
    """
    shared = set.intersection(*(set(p) for p in patterns))
    for anchor in sorted(shared, key=repr):
        if any(p.count(anchor) != 1 for p in patterns):
            continue
        tails = {(p[p.index(anchor):] + p[:p.index(anchor)])[1:]
                 for p in patterns}
        if len(tails) >= 2 and () not in tails:
            return anchor, tails
    return None


def unit_node(unit):
    if len(unit) == 1:
        return Node("message", value=unit[0])
    return Node("strict", operands=[Node("message", value=x) for x in unit])


def column_body(columns):
    """(step, loop node) of loop(strict(alt(column), ...))."""
    size = len(columns)

    def step(units, i):
        ok = i + size <= len(units) and all(
            units[i + j] in columns[j] for j in range(size))
        return size if ok else 0

    node = Node("loop", operands=[Node("strict", operands=[
        unit_node(next(iter(c))) if len(c) == 1 else
        Node("alt", operands=[unit_node(u) for u in sorted(c, key=repr)])
        for c in columns])])
    return step, node


def tail_body(anchor, tails):
    """(step, loop node) of loop(strict(anchor, alt(tails)))."""
    ordered = sorted(tails, key=lambda t: (-len(t), repr(t)))

    def step(units, i):
        if units[i] == anchor:
            for t in ordered:
                if tuple(units[i + 1:i + 1 + len(t)]) == t:
                    return 1 + len(t)
        return 0

    node = Node("loop", operands=[Node("strict", operands=[
        unit_node(anchor),
        Node("alt", operands=[
            unit_node(t[0]) if len(t) == 1 else
            Node("strict", operands=[unit_node(u) for u in t])
            for t in sorted(tails, key=repr)])])])
    return step, node


def body_runs(unit_lists, step):
    """Per trace, (start, end, iterations) of each maximal run of a body
    (step(units, i) = length of one iteration at i, 0 if none)."""
    out = []
    for units in unit_lists:
        runs, i = [], 0
        while i < len(units):
            j, n = i, 0
            while j < len(units) and step(units, j):
                j += step(units, j)
                n += 1
            if n:
                runs.append((i, j, n))
                i = j
            else:
                i += 1
        out.append(runs)
    return out


def fixed_count(counts_per_trace):
    """Exactly one run per trace, counts within MAX_COUNT_SPREAD: a block
    reused a set number of times, not a loop (as is_bounded_repetition)."""
    if any(len(c) != 1 for c in counts_per_trace):
        return False
    counts = [c[0] for c in counts_per_trace]
    return max(counts) - min(counts) <= MAX_COUNT_SPREAD


def body_is_loop(runs):
    """Some run of MIN_ITERATIONS iterations, and not a fixed count."""
    counts = [[n for _, _, n in r] for r in runs]
    return (max((n for c in counts for n in c), default=0) >= MIN_ITERATIONS
            and not fixed_count(counts))


def shared_fixed_run(token_lists, symbols):
    """Every trace has a run of MIN_ITERATIONS units over symbols, and the
    long runs of all traces start (or end) with the same MIN_ITERATIONS
    units: a fixed sequence the traces share, not a loop."""
    longs = []
    for tokens in token_lists:
        runs = [[t[0] for t in r] for r in runs_within(tokens, symbols)
                if len(r) >= MIN_ITERATIONS]
        if not runs:
            return False
        longs.append(runs)
    for cut in (slice(0, MIN_ITERATIONS), slice(-MIN_ITERATIONS, None)):
        if set.intersection(*({tuple(r[cut]) for r in runs}
                              for runs in longs)):
            return True
    return False


def is_alt_loop(token_lists, edges, symbols):
    """The tests of find_alt_loops (density, a long run, order freedom)
    plus: not a fixed count, not a run every trace shares."""
    pairs = sum((a, b) in edges for a in symbols for b in symbols)
    if pairs < MIN_ALT_LOOP_DENSITY * len(symbols) ** 2:
        return False
    per_trace = [runs_within(tokens, symbols) for tokens in token_lists]
    runs = [run for r in per_trace for run in r]
    return (any(len(run) >= MIN_ITERATIONS for run in runs)
            and not fixed_count([[len(run) for run in r] for r in per_trace])
            and not shared_fixed_run(token_lists, symbols)
            and ends_explained(symbols, runs))


def mark_body_loop(segment_group, token_lists, node, runs):
    """Mark the runs of a body that have 2 or more iterations or sit in
    the context of such a run (same unit just before or after)."""
    ref = FragmentRef("LOOP", fragmentRegistry.get_id(node))
    unit_lists = [[t[0] for t in tokens] for tokens in token_lists]
    lefts, rights = set(), set()
    for units, spans in zip(unit_lists, runs):
        for a, b, n in spans:
            if n >= 2:
                left, right = neighbours(units, a, b)
                lefts.add(left)
                rights.add(right)
    for seg, tokens, units, spans in zip(segment_group, token_lists,
                                         unit_lists, runs):
        for a, b, n in spans:
            left, right = neighbours(units, a, b)
            if n >= 2 or left in lefts or right in rights:
                for k in range(tokens[a][1], tokens[b - 1][2]):
                    seg[k].combinedFragment = ref
                    seg[k].operand = seg[k].identifier


def find_pattern_loops(segment_group, current_level, used=()):
    """
    Detect and mark the loops of repeated-pattern groups (see above) that
    avoid the messages in used. Returns the messages now inside a loop.
    """
    sequences = [[msg.identifier for msg in seg] for seg in segment_group]
    units = chain_units(sequences)
    token_lists = [tokenize(ids, units) for ids in sequences]
    unit_lists = [[t[0] for t in tokens] for tokens in token_lists]
    edges = {(a, b) for us in unit_lists for a, b in zip(us, us[1:])}

    patterns = {smallest_rotation(p) for us in unit_lists
                for p in repeated_patterns(us)}
    patterns = [p for p in patterns
                if not any(x in used for u in p for x in u)]

    taken = set()
    for group in sorted(group_patterns(patterns),
                        key=lambda g: (-len(g), sorted(g, key=repr))):
        if len(group) < MIN_PATTERNS:
            continue
        symbols = {u for p in group for u in p}
        if is_alt_loop(token_lists, edges, symbols):
            mark_alt_loop(segment_group, symbols, current_level, nested=False)
            taken |= {x for u in symbols for x in u}
            continue
        shapes = []
        columns = align_columns(group)
        if columns:
            shapes.append(column_body(columns))
        tails = anchor_tails(group)
        if tails:
            shapes.append(tail_body(*tails))
        for step, node in shapes:
            runs = body_runs(unit_lists, step)
            if body_is_loop(runs):
                mark_body_loop(segment_group, token_lists, node, runs)
                taken |= {x for u in symbols for x in u}
                break
    return taken


def process_loops(segment_group, current_level ):
    """
    Loop detection over one segment group (paper Algorithm 2).

    First, loops over a choice (find_alt_loops: messages following each
    other in any order) are marked as loop(alt(S)); the paper's algorithm
    only finds fixed repeated bodies. Then groups of repeated patterns over
    the other messages are read as loops over a choice or over a body of
    choices (find_pattern_loops). The messages of both are left out of the
    fixed-body candidates below.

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
    in_alt_loop |= find_pattern_loops(segment_group, current_level,
                                      in_alt_loop)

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

    return bool(accepted) or bool(in_alt_loop)
