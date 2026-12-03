from core.combinedMessage import CombinedMessage
from core.fragment import FragmentRef
from core.fragment import fragmentRegistry

# cfRegistry = FragmentRegistry()

# def extract_pattern(cf_string):
#     import re
#     nums = re.findall(r'\d+', cf_string)
#     return [int(x) for x in nums]

# def extract_fragment(msg):
#     # Already a CombinedMessage
#     if hasattr(msg, "fragment"):
#         return msg.fragment
    
#     if msg.combinedFragment is None:
#         return {
#             "type": "message",
#             "pattern": [msg.identifier]
#         }
    
#     # Combined fragment -> recover from registry
#     return fragmentRegistry.get_structure(msg.combinedFragment.id)

#     # cf = msg.combinedFragment

#     # if cf['type'] == "loop":
#     #     return {
#     #         "type": "loop",
#     #         "pattern": cf['pattern']
#     #     }

#     # elif cf['type'] == "strict":
#     #     return {
#     #         "type": "strict",
#     #         "pattern": cf['pattern']
#     #     }
        
#     # elif cf['type'] == "alt":
#     #     return {
#     #         "type":"alt",
#     #         "pattern": cf['pattern']
#     #     }

#     # else:
#     #     return {
#     #         "type": "opt",
#     #         "pattern": cf['pattern']
#     #     }

from core.model import Node
from reconstruction.matcher import match_node, split_strict

def extract_fragment(msg):

    # Combined message not abstracted at this level: refer to it by its
    # identifier in the level below. Reusing msg.node would put a lower-level
    # value in this level's node, and the Resolver would look that value up
    # as an identifier of the level below, where it can name another fragment.
    if isinstance(msg, CombinedMessage) and msg.combinedFragment is None:
        return Node("message", value=msg.identifier)

    # already abstracted
    if isinstance(msg, CombinedMessage):
        return msg.node

    # ordinary message
    if msg.combinedFragment is None:
        return Node(
            "message",
            value=msg.identifier
        )
    
    return fragmentRegistry.get_structure(
        msg.combinedFragment.id
    )

def lift_to_combined_traces(normal_traces, current_level):
    # registry = FragmentRegistry()

    return [
        to_combined_trace(tr, current_level, fragmentRegistry)
        for tr in normal_traces
    ]

def get_node(msg):

    # Already collapsed
    if isinstance(msg, CombinedMessage):
        return msg.node

    # Plain message
    if msg.combinedFragment is None:
        return Node(
            "message",
            value=msg.identifier
        )

    # Fragment
    return fragmentRegistry.get_structure(
        msg.combinedFragment.id
    )

def _new_gsd_block(prev, msg):
    """Two equal GSD blocks (same reused calls) that are adjacent in this
    trace are still separate permanent blocks."""
    return (
        getattr(msg.combinedFragment, "operator", None) == "GSD"
        and getattr(prev, "permanentBlock", None)
        != getattr(msg, "permanentBlock", None)
    )

def to_combined_trace(trace,current_level, registry):

    combined = []

    i = 0
    order = 0

    while i < len(trace):

        msg = trace[i]
        cf = msg.combinedFragment

        # single message
        if cf is None:

            node = extract_fragment(msg)

            combined.append(
                CombinedMessage(
                    order,
                    node,
                    current_level
                )
            )

            order += 1
            i += 1
            continue

        # fragment
        block = [msg]
        j = i + 1

        while (
            j < len(trace)
            and trace[j].combinedFragment == cf
            and not _new_gsd_block(trace[j - 1], trace[j])
        ):
            block.append(trace[j])
            j += 1
        
        # print(
        #     "msg =", msg.identifier,
        #     "cf =", msg.combinedFragment,
        #     "registry =", fragmentRegistry.get_structure(msg.combinedFragment.id)
        # )

        node = fragmentRegistry.get_structure(cf.id)
        # print('node sda39 >>>>>>>>>>>>>>>>>>>>>>>',cf,' bloc:',block[0].combinedFragment,' node: ',node)

        combined.append(
            CombinedMessage(
                order,
                node,
                current_level
            )
        )

        order += 1
        i = j

    return combined

def find_occurrence(ids, pattern):

    n = len(pattern)

    for i in range(len(ids) - n + 1):

        if ids[i:i+n] == pattern:
            return i

    return -1

def find_node(trace, node, start=0):

    for i in range(start, len(trace)):

        r = match_node(trace, node, i)

        if r.ok:
            return i, r.end

    return None

# def find_node(trace, node):

#     for start in range(len(trace)):

#         r = match_node(trace, node, start)

#         if r.ok:

#             return start, r.end

#     return None

def mark_node(trace, node, cf, operand=None):

    match = find_node(trace, node)

    if match is None:
        return False

    start, end = match
    # print('........................... alt node:', cf, start,' to ', end)
    for i in range(start, end):
        if trace[i].permanentOrder is None:
            trace[i].combinedFragment = cf
            trace[i].operand = operand

    return True

def assign_opt(segment_group, node, cfid):

    cf = FragmentRef("SDO", cfid)

    for trace in segment_group:

        mark_node(
            trace,
            node.operand,
            cf,
            1
        )
  
def assign_strict(segment_group, node, cfid):

    cf = FragmentRef("GSD", cfid)

    for trace in segment_group:

        # Cut the trace into operand spans jointly: matching operands one at
        # a time lets an early operand take messages a later one needs
        # (strict(opt(alt(1, 2)), alt(strict(2, 3), 6)) on [2, 3]).
        ids = [m.identifier for m in trace]
        spans = None
        for begin in range(len(ids)):
            spans = split_strict(ids, node, begin)
            if spans is not None and spans[-1][1] > begin:
                break
            spans = None

        if spans is None:
            continue

        for operand_no, (start, end) in enumerate(spans, start=1):

            for i in range(start, end):

                if trace[i].permanentOrder is None:
                    trace[i].combinedFragment = cf
                    trace[i].operand = operand_no
        
# def assign_strict(segment_group, node, cfid):

#     cf = FragmentRef("GSD", cfid)
#     for operand_no, operand in enumerate(node.operands, start=1):
#         for trace in segment_group:

#             mark_node(
#                 trace,
#                 operand,
#                 cf,
#                 operand_no
#             )

# def assign_opt(segment_group, node, cfid):

#     operand = node.operand

#     pattern = operand.messages()

#     for trace in segment_group:

#         ids = [m.identifier for m in trace]

#         start = find_occurrence(ids, pattern)

#         if start == -1:
#             continue

#         end = start + len(pattern)

#         for m in trace[start:end]:

#             m.combinedFragment = FragmentRef(
#                 "SDO",
#                 cfid
#             )

#             m.operand = 1

def contains(ids, pattern):

    n = len(pattern)

    for i in range(len(ids)-n+1):

        if ids[i:i+n] == pattern:
            return True

    return False

def assign_alt(segment_group, node, cfid):

    cf = FragmentRef("SDA", cfid)

    for operand_no, operand in enumerate(node.operands, start=1):

        for trace in segment_group:

            mark_node(
                trace,
                operand,
                cf,
                operand_no
            )

# def assign_alt(segment_group, node, cfid):

#     for trace in segment_group:

#         ids = [m.identifier for m in trace]

#         for operand_no, operand in enumerate(node.operands, start=1):

#             pattern = operand.messages()

#             start = find_occurrence(ids, pattern)

#             if start == -1:
#                 continue

#             end = start + len(pattern)

#             for m in trace[start:end]:

#                 m.combinedFragment = FragmentRef(
#                     "SDA",
#                     cfid
#                 )

#                 m.operand = operand_no

#             # one operand matched this trace
#             break

def assign_loop(segment_group, node, cfid):

    cf = FragmentRef("LOOP", cfid)

    for trace in segment_group:

        mark_node(
            trace,
            node,
            cf
        )

def assign_node(segment_group, node):

    if node is None or node.is_message:
        return

    cfid = fragmentRegistry.get_id(node)
    

    if node.is_loop:
        assign_loop(segment_group, node, cfid)

    elif node.is_opt:
        print ('is opt :', node)
        assign_opt(segment_group, node, cfid)

    elif node.is_alt:
        print ('is alt :',node)
        assign_alt(segment_group, node, cfid)
        
    elif node.is_strict:
        print ('is strict :', node)
        assign_strict(segment_group, node, cfid)

    # for child in node.operands:
    #     assign_node(segment_group, child)

# def assign_node(segment_group, node, cfid):

#     if node is None:
#         return

#     t = node.operator

#     if t == "alt":

#         assign_alt(segment_group, node, cfid)

#     elif t == "opt":

#         assign_opt(segment_group, node, cfid)

#     elif t == "strict":

#         for child in node.operands:

#             assign_node(
#                 segment_group,
#                 child,
#                 cfid
#             )

def assign_structure(segment_group, structure):

    if structure is None:
        return
    
    cfid = fragmentRegistry.get_id(structure)

    print("Assigned fragment:", cfid)
    print(fragmentRegistry.get_structure(cfid))

    assign_node(segment_group, structure)
    
    # print('//////////////////////////////////////////////////',cfid)
    # print(fragmentRegistry.get_structure(cfid))



