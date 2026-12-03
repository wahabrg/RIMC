from core.fragment import fragmentRegistry
from core.messageRepository import messageRepository
from core.model import Node


class Resolver:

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

            return self.expand_message(
                node,
                current_level
            )

        if node.is_strict:

            return Node(
                "strict",
                operands=[
                    self.expand(c, current_level)
                    for c in node.operands
                ]
            )

        if node.is_loop:

            return Node(
                "loop",
                operands=[
                    self.expand(
                        node.operand,
                        current_level
                    )
                ]
            )

        if node.is_opt:

            return Node(
                "opt",
                operands=[
                    self.expand(
                        node.operand,
                        current_level
                    )
                ]
            )

        if node.is_alt:

            return Node(
                "alt",
                operands=[
                    self.expand(c, current_level)
                    for c in node.operands
                ]
            )

        return node

    def expand_message(self, node, current_level):

        #
        # already level0
        #

        if current_level == 0:
            return node

        #
        # search ONLY previous level
        #

        cm = self.find_in_level(
            current_level-1,
            node.value
        )

        #
        # primitive message
        #

        if cm is None:
            return node

        #
        # recurse
        #

        return self.expand(
            cm.node,
            current_level-1
        )

    

    # def resolve(self, identifier):

    #     if not fragmentRegistry.contains(identifier):

    #         return [messageRepository.get(identifier)]

    #     node = fragmentRegistry.get_structure(identifier)

    #     return self.resolve_node(node)


    # def resolve_node(self,node):

    #     if node.is_message:

    #         return self.resolve(node.value)

    #     if node.is_strict:

    #         result=[]

    #         for child in node.operands:
    #             result.extend(
    #                 self.resolve_node(child)
    #             )

    #         return result

    #     if node.is_loop:

    #         return self.resolve_node(
    #             node.operand
    #         )

    #     if node.is_opt:

    #         return self.resolve_node(
    #             node.operand
    #         )

    #     if node.is_alt:

    #         result=[]

    #         for op in node.operands:
    #             result.extend(
    #                 self.resolve_node(op)
    #             )

    #         return result