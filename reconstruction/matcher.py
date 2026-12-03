# reconstruction/matcher.py

from core.model import Node


class MatchResult:

    def __init__(self, ok, end):
        self.ok = ok
        self.end = end


def match_node(trace, node, start=0):

    if node is None:
        return MatchResult(True, start)

    if start > len(trace):
        return MatchResult(False, start)

    # ----------------------------
    # MESSAGE
    # ----------------------------

    if node.is_message:

        if start >= len(trace):
            return MatchResult(False, start)

        if trace[start].identifier != node.value:
            return MatchResult(False, start)

        return MatchResult(True, start + 1)

    # ----------------------------
    # STRICT
    # ----------------------------

    if node.is_strict:

        pos = start

        for child in node.operands:

            r = match_node(trace, child, pos)

            if not r.ok:
                return MatchResult(False, start)

            pos = r.end

        return MatchResult(True, pos)

    # ----------------------------
    # ALT
    # ----------------------------

    if node.is_alt:

        for operand in node.operands:

            r = match_node(trace, operand, start)

            if r.ok:
                return r

        return MatchResult(False, start)

    # ----------------------------
    # OPT
    # ----------------------------

    if node.is_opt:

        r = match_node(trace, node.operand, start)

        if r.ok:
            return r

        return MatchResult(True, start)

    # ----------------------------
    # LOOP
    # ----------------------------

    if node.is_loop:

        pos = start

        while True:

            r = match_node(trace, node.operand, pos)

            if not r.ok:
                break

            if r.end == pos:
                break

            pos = r.end

        return MatchResult(True, pos)

    raise ValueError(node.operator)