import math
from collections import Counter
from difflib import SequenceMatcher
from itertools import count as _count

from core.fragment import FragmentRef, fragmentRegistry
from core.model import Node
from detection.alternatives import normalize_node, refine_alt_structure
from detection.blocks import find_recurring_block
from detection.loop import nested_calls, process_loops
from reconstruction.abstract import assign_structure, lift_to_combined_traces

# the combined traces of every abstraction level, read by the Resolver
globaltraceslevels = []

# unique id per GSD block, so equal blocks that happen to be adjacent in
# one trace are not merged into one (calls reused by 'existing' blocks)
_block_ids = _count()


def count_identifiers(trace):
    return Counter(msg.identifier for msg in trace)



def find_candidate_permanents(normal_traces):
    """Messages present in every trace with the same count."""
    counts_per_trace = [count_identifiers(tr) for tr in normal_traces]
    candidates = set(counts_per_trace[0])
    for c in counts_per_trace[1:]:
        candidates &= set(c)
    return {
        msg_id for msg_id in candidates
        if len({c[msg_id] for c in counts_per_trace}) == 1
    }


def extract_sequence(trace, candidate_ids):
    return [msg.identifier for msg in trace if msg.identifier in candidate_ids]


def longest_common_subsequence(seq1, seq2):
    matcher = SequenceMatcher(None, seq1, seq2)
    return [seq1[k] for i, _, n in matcher.get_matching_blocks()
            for k in range(i, i + n)]


def find_ordered_permanents(normal_traces, candidate_ids):
    sequences = [extract_sequence(tr, candidate_ids) for tr in normal_traces]
    common_seq = sequences[0]
    for seq in sequences[1:]:
        common_seq = longest_common_subsequence(common_seq, seq)
    return common_seq


def lcs(a, b):
    """A longest common subsequence of a and b (dynamic programming)."""
    n, m = len(a), len(b)
    table = [[0] * (m + 1) for _ in range(n + 1)]
    for i in range(n - 1, -1, -1):
        row, below = table[i], table[i + 1]
        for j in range(m - 1, -1, -1):
            row[j] = (below[j + 1] + 1 if a[i] == b[j]
                      else max(below[j], row[j + 1]))
    out, i, j = [], 0, 0
    while i < n and j < m:
        if a[i] == b[j]:
            out.append(a[i])
            i += 1
            j += 1
        elif table[i + 1][j] >= table[i][j + 1]:
            i += 1
        else:
            j += 1
    return out


def embedding(common, seq, rightmost=False):
    """Positions of common in seq, matched leftmost (or rightmost)."""
    if rightmost:
        last = len(seq) - 1
        return [last - p for p in embedding(common[::-1], seq[::-1])][::-1]
    positions, k = [], 0
    for i, x in enumerate(seq):
        if k < len(common) and x == common[k]:
            positions.append(i)
            k += 1
    return positions


def forced_occurrences(normal_traces):
    """
    Fallback when no message has the same count in every trace (calls
    reused by optional parts): the elements of a common subsequence of all
    traces whose occurrence is forced in every trace (its leftmost and
    rightmost matches agree), as (ids, positions per trace). A reused
    call, which could match more than one occurrence, is left out.
    """
    sequences = [[msg.identifier for msg in tr] for tr in normal_traces]
    common = sequences[0]
    for seq in sequences[1:]:
        common = lcs(common, seq)
        if not common:
            return [], []
    lefts = [embedding(common, seq) for seq in sequences]
    rights = [embedding(common, seq, rightmost=True) for seq in sequences]
    keep = [k for k in range(len(common))
            if all(left[k] == right[k] for left, right in zip(lefts, rights))]
    return ([common[k] for k in keep],
            [[left[k] for k in keep] for left in lefts])


def assign_permanent_positions(normal_traces, positions, start_order):
    """assign_permanent_order, with the permanents given by position."""
    for trace, pos in zip(normal_traces, positions):
        order = {p: start_order + k for k, p in enumerate(pos)}
        for i, msg in enumerate(trace):
            if i in order:
                msg.permanentOrder = order[i]
                msg.combinedFragment = 'GSD'
            else:
                msg.permanentOrder = None
                msg.permanentBlock = None
    return start_order + len(positions[0])


def assign_permanent_order(normal_traces, ordered_ids, start_order):
    """
    Give the permanent messages of every trace the orders start_order,
    start_order + 1, ... by matching ordered_ids (a common subsequence of all
    traces) as the leftmost subsequence of each trace. Every trace then has
    the same permanents in the same order, which the segment alignment
    (build_groups) relies on. All other messages get permanentOrder None.
    """
    for trace in normal_traces:
        k = 0
        for msg in trace:
            if k < len(ordered_ids) and msg.identifier == ordered_ids[k]:
                msg.permanentOrder = start_order + k
                msg.combinedFragment = 'GSD'
                k += 1
            else:
                msg.permanentOrder = None
                msg.permanentBlock = None

        if k != len(ordered_ids):
            raise ValueError(
                "permanent sequence is not a subsequence of every trace"
            )

    return start_order + len(ordered_ids)


def assign_permanent_CF(normal_traces, current_level):
    """
    Group the permanent messages into GSD blocks: two consecutive
    permanents are in the same block when they are adjacent in every trace.
    Each block becomes the fragment strict(its messages), assigned to its
    messages in all traces.
    """
    positions = [
        [i for i, msg in enumerate(trace) if msg.permanentOrder is not None]
        for trace in normal_traces
    ]
    count = len(positions[0])
    if count == 0:
        return

    blocks = [[0]]
    for k in range(1, count):
        adjacent = all(pos[k] == pos[k - 1] + 1 for pos in positions)
        if adjacent:
            blocks[-1].append(k)
        else:
            blocks.append([k])

    trace0 = normal_traces[0]
    for block in blocks:
        fragment = Node(
            "strict",
            operands=[
                Node("message", value=trace0[positions[0][k]].identifier)
                for k in block
            ]
        )
        cf = FragmentRef("GSD", fragmentRegistry.get_id(fragment))
        block_id = next(_block_ids)

        for trace, pos in zip(normal_traces, positions):
            for k in block:
                msg = trace[pos[k]]
                msg.combinedFragment = cf
                msg.permanentBlock = block_id
                msg.operand = msg.identifier


def detect_permanents(normal_traces):
    candidates = find_candidate_permanents(normal_traces)
    print('candidates: ', candidates)
    return find_ordered_permanents(normal_traces, candidates)


def is_permanent_block(segment_group):
    """Every segment is the same non-empty run of permanents."""
    if not segment_group or any(seg == [] for seg in segment_group):
        return False
    if any(msg.permanentOrder is None for seg in segment_group for msg in seg):
        return False
    ref = [msg.permanentOrder for msg in segment_group[0]]
    return all([msg.permanentOrder for msg in seg] == ref
               for seg in segment_group)

def split_with_labels(trace):
    """
    The trace as (label, messages) runs: one run per permanent block
    (label P<kind>_<fragment id>) and one per stretch of other messages
    (label F).
    """
    segments = []
    i = 0
    n = len(trace)
    while i < n:
        msg = trace[i]
        j = i + 1
        if msg.permanentOrder is not None:
            while (
                j < n
                and trace[j].permanentOrder is not None
                and trace[j].order == trace[j - 1].order + 1
                and trace[j].combinedFragment == trace[j - 1].combinedFragment
                and getattr(trace[j], 'permanentBlock', None)
                == getattr(trace[j - 1], 'permanentBlock', None)
            ):
                j += 1
            cf = trace[j - 1].combinedFragment
            segments.append((f"P{cf.operator}_{cf.id}", trace[i:j]))
        else:
            while j < n and trace[j].permanentOrder is None:
                j += 1
            segments.append(('F', trace[i:j]))
        i = j
    return segments

def align_trace(trace, backbone_len):
    """
    Slots F0, P1, F1, P2, ..., Pm, Fm: each permanent block Pi, with the
    (possibly empty) run of non-permanent messages Fi between blocks.
    Traces with the same permanent blocks get the same number of slots.
    backbone_len is unused (kept for the callers' signature).
    """
    aligned = [[]]
    for label, block in split_with_labels(trace):
        if label == 'F':
            aligned[-1] = block
        else:
            aligned.append(block)
            aligned.append([])
    return aligned


def build_groups(traces, backbone_len):
    aligned_traces = [align_trace(tr, backbone_len) for tr in traces]

    num_slots = len(aligned_traces[0])
    if any(len(a) != num_slots for a in aligned_traces):
        raise ValueError(
            "traces have different permanent blocks: "
            f"{sorted({len(a) for a in aligned_traces})} slots"
        )

    return [[tr[i] for tr in aligned_traces] for i in range(num_slots)]


def build_sd(traces, current_level, global_order=0, depth=0, groupOrder=0):
    """
    One abstraction level: mark the permanents (detectPerm), then loops or
    alt/opt fragments between them, collapse the fragments and recurse on
    the shorter combined traces; at the last level, assemble the root.
    """
    print("LEVEL START — first trace size:", len(traces[0]),
          '  depth:', depth, ' groupord:', groupOrder)
    globalordids = []
    detectPerm(traces, globalordids, current_level)
    print('globalordids        ', globalordids)
    lenth = sum(len(ordid) for ordid in globalordids)
    return handle_non_permanent_level(traces, current_level, global_order,
                                      lenth, depth, 0)


def detectPerm(traces, globalordids, current_level, global_order=0,
               depth=0, groupOrder=0):
    """
    Algorithm 1: mark the permanent messages of traces (GSD blocks) and
    recurse into the segment groups between them. globalordids collects
    the permanent sequence of every call.
    """
    groupord = 0
    print(depth, '  depth ', global_order, ' global_order,'
          ' permamanent globalorderids:', globalordids)

    ordered_ids = detect_permanents(traces)
    positions = None
    if not ordered_ids:
        ordered_ids, positions = forced_occurrences(traces)
    print('ordered_ids :', ordered_ids)
    if not ordered_ids:
        return ordered_ids, globalordids
    globalordids.append(ordered_ids)

    if positions is None:
        global_order = assign_permanent_order(traces, ordered_ids,
                                              global_order)
    else:
        global_order = assign_permanent_positions(traces, positions,
                                                  global_order)
    print('global_order: ', global_order)
    print('--------------------------')
    assign_permanent_CF(traces, current_level)

    groups = build_groups(traces, len(ordered_ids))
    depth += 1
    print('groups number =', len(groups))
    for group in groups:
        # a permanent block, or a slot empty in some trace: nothing nested
        if is_permanent_block(group) or any(not g for g in group):
            continue
        print('new group')
        global_order = round_up_to_power_of_10(global_order)
        detectPerm(group, globalordids, current_level, global_order, depth,
                   groupord)
        groupord += 1

    return ordered_ids, globalordids


def handle_non_permanent_level(traces, current_level, global_order, lenth,
                               depth, group):
    """
    The fragments between the permanents: loops (Algorithm 2) first, and
    only if none is found, alt/opt (Algorithm 3). Then collapse them and
    go on with the next level while the traces get shorter.
    """
    print('++++++++++++++++++++++++++++++ loop')
    groups = build_groups(traces, lenth)

    detected = False
    for segment in groups:
        if is_permanent_block(segment):
            print('no loop ........... permanent segment')
            continue
        if process_loops(segment, current_level):
            detected = True

    if not detected:
        for seg in groups:
            if is_permanent_block(seg):
                continue
            if find_recurring_block(seg, _block_ids):
                detected = True

    if not detected:
        for seg in groups:
            if is_permanent_block(seg) or not any(seg):
                continue
            print('?????????????????????????? alt')
            operands = [[ms.identifier for ms in se] for se in seg]
            print('op len:', len(operands), ' len sub op:', len(operands[0]),
                  'first candidate op: ', operands[0])
            structure = refine_alt_structure(operands, current_level,
                                             nested_calls(seg))
            print('alt:    ', structure)
            assign_structure(seg, structure)

    print('*******************************before collapse')
    combined_traces = lift_to_combined_traces(traces, current_level)
    globaltraceslevels.append(combined_traces)

    traceslen = sum(len(tr) for tr in traces)
    combtraceslen = sum(len(tr) for tr in combined_traces)
    print('trace len:', traceslen, ' combined len:', combtraceslen)
    if traceslen > combtraceslen:
        return build_sd(combined_traces, current_level + 1, global_order,
                        depth, group)

    root = assemble_final_structure(traces, current_level)
    fragmentRegistry.set_root(root)
    return root

def assemble_final_structure(traces, current_level):
    """
    Final SD of the last abstraction level, slot by slot: the traces are
    aligned into slots F0, P1, F1, ..., Pm, Fm around the permanent blocks
    (present in every trace, same order); each permanent block contributes
    its messages and each variable slot the alt/opt structure of its
    segments. Values are identifiers of `traces`, as the Resolver expects.

    This replaces the position-by-position merge (merge_final_traces),
    which mis-ordered and duplicated fragments when several optional
    fragments were absent from a trace.
    """
    parts = []
    for group in build_groups(traces, 0):
        operands = [[m.identifier for m in seg] for seg in group]
        if is_permanent_block(group):
            parts.extend(Node("message", value=i) for i in operands[0])
        elif any(operands):
            parts.append(refine_alt_structure(operands, current_level,
                                              nested_calls(group)))

    root = normalize_node(Node("strict", operands=parts))
    if root is None or root.operator != "strict":
        root = Node("strict", operands=[] if root is None else [root])
    return root


def round_up_to_power_of_10(x):
    if x <= 0:
        raise ValueError("Input must be positive")
    if x <= 10:
        return 10
    return 10 ** math.ceil(math.log10(x))

