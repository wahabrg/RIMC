# reconstruction/matcher.py

from core.model import Node


class MatchResult:

    def __init__(self, ok, end):
        self.ok = ok
        self.end = end


def match_ends(ids, node, start=0):
    """
    All positions at which a match of node, starting at start in the
    identifier list ids, can end. Every alternative is explored (no greedy
    choice), so alt(28, strict(28, 30, 31)) on [28, 30, 31] yields {1, 3}.
    A loop needs at least one iteration.
    """

    if node is None:
        return {start}

    if node.is_message:
        if start < len(ids) and ids[start] == node.value:
            return {start + 1}
        return set()

    if node.is_strict:
        ends = {start}
        for child in node.operands:
            ends = {e for p in ends for e in match_ends(ids, child, p)}
            if not ends:
                break
        return ends

    if node.is_alt:
        ends = set()
        for operand in node.operands:
            ends |= match_ends(ids, operand, start)
        return ends

    if node.is_opt:
        return {start} | match_ends(ids, node.operand, start)

    if node.is_loop:
        seen = set()
        frontier = {start}
        while frontier:
            nxt = {
                e for p in frontier
                for e in match_ends(ids, node.operand, p)
            } - seen
            seen |= nxt
            frontier = nxt
        return seen

    raise ValueError(node.operator)


def split_strict(ids, node, start=0):
    """
    Spans [(s, e), ...] of node's operands for the longest match of the
    strict node at start, chosen jointly so that every operand matches
    (an optional operand may get an empty span). None if no match.
    """

    reach = [{start}]
    for child in node.operands:
        reach.append({
            e for p in reach[-1] for e in match_ends(ids, child, p)
        })
        if not reach[-1]:
            return None

    end = max(reach[-1])
    spans = []
    for k in range(len(node.operands) - 1, -1, -1):
        child = node.operands[k]
        begin = max(
            p for p in reach[k]
            if end in match_ends(ids, child, p)
        )
        spans.append((begin, end))
        end = begin

    spans.reverse()
    return spans


def accepts(node, ids):
    """True if node matches the whole identifier sequence ids."""
    return len(ids) in match_ends(list(ids), node, 0)


def match_node(trace, node, start=0):
    """Longest match of node in trace (messages with .identifier) at start."""

    ids = [m.identifier for m in trace]
    ends = match_ends(ids, node, start)

    if not ends:
        return MatchResult(False, start)

    return MatchResult(True, max(ends))
