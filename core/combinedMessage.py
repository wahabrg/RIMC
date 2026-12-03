from core.model import Node
from core.fragment import fragmentRegistry

class CombinedMessage:

    def __init__(self, order, node, level):

        self.order = order
        self.node = node
        self.level = level

        self.identifier = fragmentRegistry.get_id(node)

        self.operand = None
        self.combinedFragment = None
        self.permanentOrder = None

        
    @property
    def operator(self):
        return self.node.operator

    @property
    def is_message(self):
        return self.node.is_message

    def __repr__(self):

        return (
            f"{self.order}"
            f" | id={self.identifier}"
            f" | node={self.node.operator}"
            f" | PerOrd={self.permanentOrder}"
            f" | OP={self.operand}"
            f" | CF={self.combinedFragment}"
        )