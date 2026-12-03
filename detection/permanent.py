from difflib import SequenceMatcher
from collections import Counter

from core.combinedMessage import CombinedMessage
from core.fragment import FragmentRef, fragmentRegistry
from core.model import Node
from detection.alternatives import refine_alt_structure
from detection.loop import  process_loops
from reconstruction.abstract import assign_structure, lift_to_combined_traces
from reconstruction.merge import merge_final_traces

globaltraceslevels =[]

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
    order_map = {}

    # Build occurrence-level sequence index (not per trace)
    for idx, msg_id in enumerate(ordered_ids):
        order_map.setdefault(msg_id, []).append(start_order + idx)
    # print('ordermap/; ', order_map)
    # Now assign per trace using occurrence matching
    for trace in normal_traces:
        local_count = {}
        # print('ordermap: ', order_map, ' len: ', len(trace))
        for msg in trace:
            # print ('local ount: ', local_count, ' order: ', msg.order, ' id: ', msg.identifier)
            if msg.identifier in order_map:
                # print ('yes: ', msg.identifier)
                count = local_count.get(msg.identifier, 0)

                if count < len(order_map[msg.identifier]):
                    msg.permanentOrder = order_map[msg.identifier][count]
                    msg.combinedFragment = 'GSD'
                    local_count[msg.identifier] = count + 1
                else:
                    msg.permanentOrder = None
                    # print ('no: ', msg.identifier)
            else:                
                msg.permanentOrder = None

    return start_order + len(ordered_ids)

def assign_permanent_CF(normal_traces, current_level):
    trace0 = normal_traces [0]
    lgth = len(trace0)
    
    gsdPermIdSeq = []
    gsdPermSeqStart = 0
    gsdPermSeqEnd = 0
    firstmesg = True
    startseq = False
    indx = 0
    while indx < len(trace0):
        msg = trace0[indx]
        # for indx,msg in enumerate(trace0):
        # print ('indx - msg: ',indx, msg.identifier)        
        if msg.permanentOrder is not None:
            if not firstmesg:
                gsdPermIdSeq.append (msg.identifier) # next seq perm msg
                # print ('seq',msg)
            else:
                gsdPermIdSeq = [msg.identifier] # first seq perm message 
                gsdPermSeqStart = msg.permanentOrder
                firstmesg = False
                startseq = True
                # print ('first',msg)
            gsdPermSeqEnd = msg.permanentOrder
        else:
            if startseq: # end of perm seq
                print ('perm sequence: ',gsdPermIdSeq)
                # print (gsdPermSeqStart)
                gsdPermSeqEndprev = gsdPermSeqEnd
                print ('indx:', indx,'gsdPermSeqEnd:',gsdPermSeqEnd)
                gsdPermIdSeq, gsdPermSeqEnd = compareCFgroup (normal_traces, gsdPermSeqStart, gsdPermSeqEnd, gsdPermIdSeq)              
                indx = indx -(gsdPermSeqEndprev - gsdPermSeqEnd)-1
                print ('gsdPermIdSeq, gsdPermSeqEnd: ',gsdPermIdSeq, ' , ', gsdPermSeqEnd, ' indx:',indx)
                adaptPermCF (normal_traces, gsdPermSeqStart, gsdPermIdSeq, gsdPermSeqEnd, current_level)
                
                gsdPermSeqStart = 0
                gsdPermSeqEnd = 0
                gsdPermIdSeq = []
                firstmesg = True
                startseq = False
        if indx == len(trace0)-1:
            if startseq:
                print ('last perm sequence: ',gsdPermIdSeq)
                # print (gsdPermSeqStart)
                
                # The block may have to be shortened to fit the other traces;
                # the permanents after it then start a new block (as for a
                # block followed by a non-permanent message above).
                gsdPermSeqEndprev = gsdPermSeqEnd
                gsdPermIdSeq, gsdPermSeqEnd = compareCFgroup (normal_traces, gsdPermSeqStart, gsdPermSeqEnd, gsdPermIdSeq)              
                indx = indx -(gsdPermSeqEndprev - gsdPermSeqEnd)
                adaptPermCF (normal_traces, gsdPermSeqStart, gsdPermIdSeq, gsdPermSeqEnd, current_level)
                
                gsdPermSeqStart = 0
                gsdPermSeqEnd = 0
                gsdPermIdSeq = []
                firstmesg = True
                startseq = False
        indx += 1
                
def compareCFgroup (normal_traces, gsdPermSeqStart, gsdPermSeqEnd, gsdPermIdSeq):
    for trace in normal_traces [1:]:
                    start =False
                    gsdPermIdSeq2 = []
                    gsdPermSeqStart2 = 0
                    gsdPermSeqEnd2 = 0
                    firstmesg2 = True
                    
                    for msg2 in trace:
                        if msg2.permanentOrder == gsdPermSeqStart:
                            start =True
                            gsdPermSeqStart2 = msg2.permanentOrder
                        if start:
                            if msg2.permanentOrder is not None:    
                                if not firstmesg2:
                                    gsdPermIdSeq2.append (msg2.identifier) # next seq perm msg
                                else:
                                    gsdPermIdSeq2 = [msg2.identifier] # first seq perm message 
                                    gsdPermSeqStart2 = msg2.permanentOrder
                                    firstmesg2 = False
                                gsdPermSeqEnd2 = msg2.permanentOrder
                                if gsdPermSeqEnd2 == gsdPermSeqEnd:
                                    # print ('equal:',gsdPermIdSeq2)
                                    break
                            else:
                                if gsdPermSeqEnd2 < gsdPermSeqEnd:
                                    gsdPermSeqEnd = gsdPermSeqEnd2
                                    gsdPermIdSeq = gsdPermIdSeq2
                                    print ('less:',gsdPermIdSeq2)
                                    break
                                else:
                                    break
    return gsdPermIdSeq, gsdPermSeqEnd

def adaptPermCF (normal_traces, gsdPermSeqStart, gsdPermIdSeq, gsdPermSeqEnd, current_level):
    for tr in normal_traces:
                    starting = False
                    for msgperm in tr:
                        
                        if msgperm.permanentOrder == gsdPermSeqStart:
                            starting = True
                            # # msgperm.combinedFragment = 'GSD'+str (gsdPermIdSeq)
                            # fragment = {
                            #     "type": "strict",
                            #     "pattern": gsdPermIdSeq
                            # }
                            
                            fragment = Node(
                                "strict",
                                operands=[
                                    Node("message", value=x)
                                    for x in gsdPermIdSeq
                                ]
                               
                            )

                            cfid = fragmentRegistry.get_id(fragment)

                            msgperm.combinedFragment = FragmentRef(
                                "GSD",
                                cfid
                            )
                            # msgperm.combinedFragment = {
                            #     "type": "strict",
                            #     "pattern": gsdPermIdSeq
                            # }
                            msgperm.operand = msgperm.identifier
                        else:
                            if starting:
                                if msgperm.permanentOrder is not None:
                                    if msgperm.permanentOrder <= gsdPermSeqEnd:
                                        # msgperm.combinedFragment = 'GSD'+str (gsdPermIdSeq)
                                        # fragment = {
                                        #     "type": "strict",
                                        #     "pattern": gsdPermIdSeq
                                        # }
                                        fragment = Node(
                                            "strict",
                                            operands=[
                                                Node("message", value=x)
                                                for x in gsdPermIdSeq
                                            ]
                                        )

                                        cfid = fragmentRegistry.get_id(fragment)

                                        msgperm.combinedFragment = FragmentRef(
                                            "GSD",
                                            cfid
                                        )
                                        # msgperm.combinedFragment = {
                                        #     "type": "strict",
                                        #     "pattern": gsdPermIdSeq
                                        # }
                                        msgperm.operand = msgperm.identifier
                                    else:
                                        break
                                else:
                                    break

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
                trace[j].combinedFragment == trace[j - 1].combinedFragment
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
    segments = split_with_labels(trace)

    aligned = []
    seg_idx = 0
    isprevPerm = False
    isprevFrag = False
    # for seg in segments:
    #     print (seg[0])        

    for _ in range(backbone_len+2):
        
        # fragment before permanent
        if seg_idx < len(segments) and segments[seg_idx][0] == 'F':
            aligned.append(segments[seg_idx][1])
            seg_idx += 1
            isprevPerm =False
            isprevFrag = True
        else:
            if not isprevFrag:
                aligned.append([])
                isprevFrag = True

        # permanent block
        if seg_idx < len(segments) and str(segments[seg_idx][0]).startswith ('P'):
            # print(',,,,,,,,,,, perm    :',str(segments[seg_idx][0]))
            aligned.append(segments[seg_idx][1])
            isprevPerm = True
            isprevFrag = False
            seg_idx += 1
        else:
            if isprevPerm:
                aligned.append([])
                isprevPerm =False

    # tail fragment
    if seg_idx < len(segments) and segments[seg_idx][0] == 'F':
        aligned.append(segments[seg_idx][1])
    else:
        aligned.append([])

    return aligned

def build_groups(traces, backbone_len):
    aligned_traces = [align_trace(tr, backbone_len) for tr in traces]
    
    num_slots = len(aligned_traces[0])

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
        return ordered_ids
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
    
    merged = merge_final_traces(combined_traces)

    root = Node(
        "strict",
        operands=[cm.node for cm in merged]
        
    )
    for cm in merged:
        print("--------------------------------")
        print("identifier :", cm.identifier)
        print("node       :", cm.node)
        print("node       :", cm.combinedFragment)
        print("operator   :", cm.node.operator)

        if cm.node.is_strict:
            print("operands :", cm.node.operands)
    # root = Node(
    #     "strict",
    #     operands=[
    #         cm.node
    #         for cm in combined_traces[0]
    #     ]
    # )

    fragmentRegistry.set_root(root)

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

