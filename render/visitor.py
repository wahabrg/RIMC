from abc import ABC, abstractmethod


class NodeVisitor:

    def visit(self, node):

        if node is None:
            return

        method = getattr(
            self,
            f"visit_{node.operator}",
            self.generic_visit
        )

        return method(node)

    def generic_visit(self, node):
        raise NotImplementedError(node.operator)

    @abstractmethod
    def visit_message(self, node):
        ...

    @abstractmethod
    def visit_strict(self, node):
        ...

    @abstractmethod
    def visit_loop(self, node):
        ...

    @abstractmethod
    def visit_opt(self, node):
        ...

    @abstractmethod
    def visit_alt(self, node):
        ...