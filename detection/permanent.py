from difflib import SequenceMatcher
from collections import Counter
from itertools import count as _count

from core.combinedMessage import CombinedMessage
from core.fragment import FragmentRef, fragmentRegistry
from core.model import Node
from detection.alternatives import normalize_node, refine_alt_structure
from detection.loop import  process_loops
from reconstruction.abstract import assign_structure, lift_to_combined_traces

globaltraceslevels =[]

# unique id per GSD block, so equal blocks that happen to be adjacent in
# one trace are not merged into one (calls reused by 'existing' blocks)
_block_ids = _count()

def count_identifiers(trace):
    return Counter(msg.identifier for msg in trace)

def find_candidate_permanents(normal_traces):
    counts_per_trace = [count_identifiers(tr) for tr in normal_traces]
    # print ('countspertrace : ', counts_per_trace)
    # i = 0
    # for tr in normal_traces:
    #     i +=1
    #     for ms in tr:
    #         if ms.identifier == 9:
    #             print('yes trace :', i)
                
    #             break
    candidates = set(counts_per_trace[0].keys())

    for c in counts_per_trace[1:]:
        candidates &= set(c.keys())

    # Keep only those with same count in all traces
    permanents = set()

    for msg_id in candidates:
        counts = [c[msg_id] for c in counts_per_trace]
        if len(set(counts)) == 1:  # same count everywhere
            permanents.add(msg_id)

    return permanents

def extract_sequence(trace, candidate_ids):
    return [msg.identifier for msg in trace if msg.identifier in candidate_ids]

def longest_common_subsequence(seq1, seq2):
    matcher = SequenceMatcher(None, seq1, seq2)
    return [seq1[i] for i, j, n in matcher.get_matching_blocks() for i in range(i, i+n)]

def find_ordered_permanents(normal_traces, candidate_ids):
    sequences = [extract_sequence(tr, candidate_ids) for tr in normal_traces]

    common_seq = sequences[0]

    for seq in sequences[1:]:
        common_seq = longest_common_subsequence(common_seq, seq)

    return common_seq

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
    print ('candidates: ', candidates)
    ordered = find_ordered_permanents(normal_traces, candidates)
    # assign_permanent_order(normal_traces, ordered)

    return ordered

def is_permanent_block(segment_group):
    # print (segment_group[0])
    if not segment_group:
        return False
    for segment in segment_group:
        if segment == []:
            return False

    length = len(segment_group[0])

    for seg in segment_group:
        if len(seg) != length:
            return False

    for seg in segment_group:
        for msg in seg:
            if msg.permanentOrder is None:
                return False

    ref = [msg.permanentOrder for msg in segment_group[0]]

    for seg in segment_group[1:]:
        if [msg.permanentOrder for msg in seg] != ref:
            return False

    return True
    
def printPermanent(normaltraces):
    i =1
    for elem in normaltraces:
        print ('------------ trace',i)
        for line in elem:
            tet = str (line)
            if tet.find('GSD')>0:
                print (line)
        i +=1
        if i ==2:
            break

def extract_backbone(ordered_ids, start_order):
    """
    Convert ordered_ids into list of permanent blocks
    Each block is a list of consecutive permanentOrder values
    """
    backbone = []

    current = [start_order]
    for i in range(1, len(ordered_ids)):
        if ordered_ids[i] == ordered_ids[i-1]:
            current.append(start_order + i)
        else:
            backbone.append(current)
            current = [start_order + i]

    backbone.append(current)
    return backbone

def split_with_labels(trace):
    segments = []
    i = 0
    n = len(trace)

    while i < n:
        msg = trace[i]
        
        if msg.permanentOrder is not None:
            block = [msg]
            j = i + 1
            # print ('ms order perm:', msg.permanentOrder)
            while (
                j < n and
                trace[j].permanentOrder is not None and
                # trace[j].permanentOrder == trace[j - 1].permanentOrder + 1 and 
                # trace[j].combinedFragment == trace[j - 1].combinedFragment
                trace[j].order == trace[j - 1].order + 1 and 
                trace[j].combinedFragment == trace[j - 1].combinedFragment and
                getattr(trace[j], 'permanentBlock', None)
                == getattr(trace[j - 1], 'permanentBlock', None)
            ):
                block.append(trace[j])
                j += 1
            cf = trace[j-1].combinedFragment
            # print ('cf:',cf,' block: ',block, ' i, j:',i,' , ',j)
            segments.append(
                (
                    f"P{cf.operator}_{cf.id}",
                    block
                )
            )
            # segments.append(('P'+str(trace[j-1].combinedFragment["pattern"]), block))
            i = j

        else:
            block = [msg]
            j = i + 1

            while j < n and trace[j].permanentOrder is None:
                block.append(trace[j])
                j += 1

            segments.append(('F', block))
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

    groups = []
    for i in range(num_slots):
        group = [tr[i] for tr in aligned_traces]
        groups.append(group)
    # for gr in groups [4]:
    #     print ('---------',gr)
        

    return groups

def build_sd (traces,current_level, global_order=0, depth=0,groupOrder =0):
    print("LEVEL START — first trace size:", len(traces[0]),'  depth:',depth,' groupord:',groupOrder)
    groupord = 0
    # root = None
    globalordids = []
    ordered_ids, orderg = detectPerm(traces, globalordids, current_level, global_order=0, depth=0,groupOrder =0)
    print('globalordids        ',globalordids)
    lenth = 0 #number of permanents
    for ordid in globalordids:
        lenth += len(ordid)
    
    
    # print ('------------------------------------------------end')    
    root = handle_non_permanent_level(traces,current_level, global_order,lenth,depth,groupord)
    # prrint()
    return root

def prrint():
    
    for i in range(len (globaltraceslevels)):
        print ('........................................ normalized')
        for tr in globaltraceslevels[i]:
            for ms in tr:
                print(ms)
            break

def detectPerm(traces, globalordids,current_level, global_order=0, depth=0,groupOrder =0):
    groupord = 0
    print (depth,'  depth ',global_order,' global_order,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,, permamanent globalorderids:',globalordids)
    # STEP 1 — Permanent detection
    # -----------------------------------
    ordered_ids = detect_permanents(traces)
    print ('ordered_ids :', ordered_ids)
    # root = None
    # -----------------------------------
    # CASE A — No permanents
    # -----------------------------------
    if not ordered_ids:
        return ordered_ids, globalordids
    else:
        globalordids.append(ordered_ids)

    # -----------------------------------
    # STEP 2 — Assign permanent order
    # -----------------------------------
    global_order = assign_permanent_order(traces, ordered_ids, global_order)
    print ('global_order: ',global_order)
    for tr in traces[1:]:
        for m in tr:
            print(
                m.order,
                m.identifier,
                m.permanentOrder,
                m.combinedFragment,
                m.operand
            )
        break
    print('--------------------------')
    # Assign GSD labels
    assign_permanent_CF(traces, current_level)
    for tr in traces:
        print ('........ new trace ...........')
        for m in tr:
            print(
                m.order,
                m.identifier,
                m.permanentOrder,
                m.combinedFragment,
                m.operand
            )
        break
    # -----------------------------------
    # STEP 3 — Build backbone structure
    # -----------------------------------
    backbone_len = len(ordered_ids)
    # root =None

    # -----------------------------------
    # STEP 4 — Align traces into groups
    # -----------------------------------
    groups = build_groups(traces, backbone_len)
    # if len(groups)>=1:
    # root = Node('strict', operands=[])
    # -----------------------------------
    # STEP 5 — Process each group
    # -----------------------------------
    depth +=1
    print ('\\\\\\\ groups number =',len(groups))
    for group in groups:
        
        # -----------------------------------
        # Case 1 — Permanent block
        # -----------------------------------
        if is_permanent_block(group):
            block = group[0]
            continue

        # -----------------------------------
        # Case 2 — Variable fragment
        # -----------------------------------
        
        non_empty = [g for g in group if g]

        if not non_empty:
            continue
        
        if any(not g for g in group):
            continue
        
        print ('new group')
        # l=0
        # for grop in group:
        #     print('...............................grop:',l)
        #     for g in grop:
        #         print('message:',g)
        #     l += 1

        # 🔥 IMPORTANT: recursion with NEXT LEVEL
        global_order= round_up_to_power_of_10(global_order)
        
        child = detectPerm(non_empty, globalordids,current_level, global_order, depth,groupord)
        groupord +=1
        # if child:
        #     root.operands.append(child)
    
    
    return ordered_ids, globalordids

def handle_non_permanent_level(traces, current_level, global_order, lenth, depth, group):
    # print ('++++++++++++++++++++++++++++++ before loop')
    # for ms in traces[2]:
    #     print(ms)
    print ('++++++++++++++++++++++++++++++ loop')
    # segment traces
    
    groups = build_groups(traces, lenth)
    # ---- Step 1: detect loops for each segment ----
    detected =False
    for segement in groups:
        if is_permanent_block(segement):
            print ('no loop ........... permanent segment')
            continue
        loops_detected = process_loops(segement, current_level)
        # for seg in segement:
        #     print (',,,,,,,,,,,,,,,,,,,,,,,, new seg')
        #     for ms in seg:
        #         print(ms)
        # inn = input()
        if loops_detected:
            detected =True
    # print ('.................... afterloop .................')            
    # for tra in traces:
    #     for ms in tra:
    #         print(ms)
    #     break
    # ---- Step 2: detect alt/opt (future) ----
     # --------------------------
    # STEP 2 : ALT DETECTION
    # --------------------------

    alt_detected = False
    if not detected:
        

        for seg in groups:
            operands = []
            if is_permanent_block(seg):
                continue
            notempty =False
            for se in seg:
                if se !=[]:
                    notempty = True
                    break
                
            if not notempty:
                continue
            print ('?????????????????????????? alt')
            
            for se in seg:
                op =[]
                for ms in se:
                    # if ms !=[]:
                    # print('ms',ms)
                    op.append(ms.identifier)
                
                operands.append(
                    op
                )   
            print('...............................................op len:', len  (operands), ' len sub op:', len( operands[0]), 'first candidate op: ', operands[0])
            structure = refine_alt_structure(operands, current_level)
            print ('...................................alt:    ',structure) 
            assign_structure(seg, structure)   
            if structure:
                alt_detected = True    

    # ---- STOP CONDITION 🔥
    # if not detected and not alt_detected: 
        # print ('################ buid sd from combined traces')
        # combined_traces = lift_to_combined_traces(traces, current_level)
        # globaltraceslevels.append(traces)
        # for tr in combined_traces [2]:
            # print (tr)
            
        # return build_sd_from_combined_trace(combined_traces[0])
        # return extract_linear_sd(traces)
 
    print ('*******************************1before collapse')
    # ---- Otherwise → continue abstraction
    # for m in traces[2]:
    #     print(
    #         m.identifier,
    #         m.permanentOrder,
    #         m.combinedFragment,
    #         m.operand
    #     )
    # print ('*******************************before collapse')
    combined_traces = lift_to_combined_traces(traces, current_level)
    globaltraceslevels.append(combined_traces)
    # for ct in combined_traces:
    #     for ms in ct:
    #         print(ms)
    #     break
    # print ('******************************* after collapse')
    # for m in combined_traces:
    #     print(
    #         m
    #     )
    # for ct in combined_traces:
    #     for ms in ct:
    #         print(ms)
    #     break
    traceslen = 0
    combtraceslen = 0
    for tr in traces:
        traceslen += len(tr)
    for tr in combined_traces:
        combtraceslen += len(tr)
    print('trace len:',traceslen, ' combined len:', combtraceslen)
    if traceslen > combtraceslen:
        current_level +=1
        return build_sd(combined_traces,current_level, global_order,depth,group)
    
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
            parts.append(refine_alt_structure(operands, current_level))

    root = normalize_node(Node("strict", operands=parts))
    if root is None or root.operator != "strict":
        root = Node("strict", operands=[] if root is None else [root])
    return root


def build_sd_from_combined_trace(trace, current_level):
    root = Node('strict')

    for cm in trace:
        # root.operands.append(combined_to_node(cm, Node))
        root.operands.append(combined_to_node(cm, current_level)
    )

    return root

def round_up_to_power_of_10(x):
    import math
    
    if x <= 0:
        raise ValueError("Input must be positive")
    
    if x <= 10:
        return 10
    
    return 10 ** math.ceil(math.log10(x))

def combined_to_node(cm, current_level):
    if hasattr(cm, "node"):
        return cm.node

    return Node("message", value=cm.identifier)

