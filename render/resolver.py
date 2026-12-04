from core.model import Node


class Resolver:
    """Expands a node of the top abstraction level, level by level, back
    into a tree of level-0 messages (paper Algorithm 5)."""

    def __init__(self, levels):
        self.levels = levels

    def find_in_level(self, level, identifier):
        if level < 0:
            return None
        for trace in self.levels[level]:
            for cm in trace:
                if cm.identifier == identifier:
                    return cm
        return None

    def expand(self, node, current_level):
        if node is None:
            return None
        if node.is_message:
            return self.expand_message(node, current_level)
        if node.is_strict or node.is_alt:
            return Node(node.operator, operands=[
                self.expand(c, current_level) for c in node.operands
            ])
        if node.is_loop or node.is_opt:
            return Node(node.operator, operands=[
                self.expand(node.operand, current_level)
            ])
        return node

    def expand_message(self, node, current_level):
        if current_level == 0:
            return node
        # identifiers are level-relative: look in the level below only
        cm = self.find_in_level(current_level - 1, node.value)
        if cm is None:
            return node
        return self.expand(cm.node, current_level - 1)
