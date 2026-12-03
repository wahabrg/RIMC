class CFragment:
    def __init__(self, frag_type, operands, start, end, children=None):
        self.operator = frag_type      # 'loop'
        self.operands = operands     # [10,11]
        self.start = start
        self.end = end
        self.operands = children or []

    def __repr__(self):
        return f"{self.operator}{self.operands}"