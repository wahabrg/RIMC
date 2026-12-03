from collections import defaultdict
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


def run_lengths(ids, pattern):
    """Repetition counts of each maximal consecutive run of pattern."""
    size = len(pattern)
    runs = []
    i = 0
    while i <= len(ids) - size:
        if ids[i:i+size] == pattern:
            count = 0
            while ids[i:i+size] == pattern:
                count += 1
                i += size
            runs.append(count)
        else:
            i += 1
    return runs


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

def process_loops(segment_group, current_level ):
    # Step 1: detect loops per segment
    detected = [
        detect_simple_loops(seg, current_level, mark=False)
        for seg in segment_group
    ]
    found = False

    # Step 2: collect unique candidates, dropping fixed repetitions
    candidates = set()
    for loops in detected:
        for loop in loops:
            candidates.add(tuple(loop["pattern"]))

    bounded = {
        pattern for pattern in candidates
        if is_bounded_repetition(segment_group, pattern)
    }
    if bounded:
        print('fixed repetitions, not loops:', [list(p) for p in bounded])
    candidates -= bounded

    for seg, loops in zip(segment_group, detected):
        for loop in loops:
            if tuple(loop["pattern"]) in candidates:
                mark_loop(seg, loop, current_level)
    # print ('>>>>>>>>>>>:',candidates)

    # Step 3: validate structurally
    valid_patterns =[]
    if candidates:
            found = True
            valid_patterns = validate_loops(segment_group, candidates)
    # print ('<<<<<<<<<<<<<<:',valid_patterns)
    # Step 4: inject everywhere
    for pattern in valid_patterns:
        tracenub= 1
        for seg in segment_group:
            # print('trace ::::::::::::',tracenub)
            inject_loops(seg, pattern, current_level)
            tracenub +=1
            
    return found        
