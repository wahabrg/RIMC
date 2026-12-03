from render.visitor import NodeVisitor


class ASTPrinter(NodeVisitor):

    def __init__(self):
        self.level = 0

    def pad(self):
        return "    " * self.level

    def visit_message(self, node):
        print(self.pad(), node.value)

    def visit_strict(self, node):

        print(self.pad(), "STRICT")

        self.level += 1

        for c in node.operands:
            self.visit(c)

        self.level -= 1

    def visit_loop(self, node):

        print(self.pad(), "LOOP")

        self.level += 1
        self.visit(node.operands[0])
        self.level -= 1

    def visit_opt(self, node):

        print(self.pad(), "OPT")

        self.level += 1
        self.visit(node.operands[0])
        self.level -= 1

    def visit_alt(self, node):

        print(self.pad(), "ALT")

        self.level += 1

        for i, op in enumerate(node.operands, 1):

            print(self.pad(), f"Operand {i}")

            self.level += 1
            self.visit(op)
            self.level -= 1

        self.level -= 1