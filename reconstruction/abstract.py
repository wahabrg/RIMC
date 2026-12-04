from core.combinedMessage import CombinedMessage
from core.fragment import FragmentRef, fragmentRegistry
from core.model import Node
from reconstruction.matcher import match_node, split_strict


def extract_fragment(msg):
    # Combined message not abstracted at this level: refer to it by its
    # identifier in the level below. Reusing msg.node would put a lower-level
    # value in this level's node, and the Resolver would look that value up
    # as an identifier of the level below, where it can name another fragment.
    if isinstance(msg, CombinedMessage) and msg.combinedFragment is None:
        return Node("message", value=msg.identifier)

    if isinstance(msg, CombinedMessage):
        return msg.node

    if msg.combinedFragment is None:
        return Node("message", value=msg.identifier)

    return fragmentRegistry.get_structure(msg.combinedFragment.id)


def lift_to_combined_traces(normal_traces, current_level):
    return [to_combined_trace(tr, current_level) for tr in normal_traces]


def _new_gsd_block(prev, msg):
    """Two equal GSD blocks (same reused calls) that are adjacent in this
    trace are still separate permanent blocks."""
    return (
        getattr(msg.combinedFragment, "operator", None) == "GSD"
        and getattr(prev, "permanentBlock", None)
        != getattr(msg, "permanentBlock", None)
    )


def to_combined_trace(trace, current_level):
    """The trace with each run of messages marked with one fragment
    collapsed into a single CombinedMessage."""
    combined = []
    i = 0
    while i < len(trace):
        msg = trace[i]
        cf = msg.combinedFragment

        if cf is None:
            combined.append(CombinedMessage(len(combined),
                                            extract_fragment(msg),
                                            current_level))
            i += 1
            continue

        j = i + 1
        while (
            j < len(trace)
            and trace[j].combinedFragment == cf
            and not _new_gsd_block(trace[j - 1], trace[j])
        ):
            j += 1

        combined.append(CombinedMessage(len(combined),
                                        fragmentRegistry.get_structure(cf.id),
                                        current_level))
        i = j

    return combined


def find_node(trace, node, start=0):
    for i in range(start, len(trace)):
        r = match_node(trace, node, i)
        if r.ok:
            return i, r.end
    return None


def mark_node(trace, node, cf, operand=None):
    match = find_node(trace, node)
    if match is None:
        return False

    start, end = match
    for i in range(start, end):
        if trace[i].permanentOrder is None:
            trace[i].combinedFragment = cf
            trace[i].operand = operand
    return True


def assign_opt(segment_group, node, cfid):
    cf = FragmentRef("SDO", cfid)
    for trace in segment_group:
        mark_node(trace, node.operand, cf, 1)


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


def assign_alt(segment_group, node, cfid):
    cf = FragmentRef("SDA", cfid)
    for operand_no, operand in enumerate(node.operands, start=1):
        for trace in segment_group:
            mark_node(trace, operand, cf, operand_no)


def assign_loop(segment_group, node, cfid):
    cf = FragmentRef("LOOP", cfid)
    for trace in segment_group:
        mark_node(trace, node, cf)


def assign_node(segment_group, node):
    if node is None or node.is_message:
        return

    cfid = fragmentRegistry.get_id(node)

    if node.is_loop:
        assign_loop(segment_group, node, cfid)
    elif node.is_opt:
        print('is opt :', node)
        assign_opt(segment_group, node, cfid)
    elif node.is_alt:
        print('is alt :', node)
        assign_alt(segment_group, node, cfid)
    elif node.is_strict:
        print('is strict :', node)
        assign_strict(segment_group, node, cfid)


def assign_structure(segment_group, structure):
    if structure is None:
        return

    cfid = fragmentRegistry.get_id(structure)
    print("Assigned fragment:", cfid)
    print(fragmentRegistry.get_structure(cfid))

    assign_node(segment_group, structure)
