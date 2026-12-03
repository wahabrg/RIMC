from core.messageRepository import messageRepository


class PlantUMLRenderer:

    def __init__(self):

        self.lines = []

    def render(self, root):

        self.lines = [
            "@startuml",
            "",
            ""
        ]

        self.visit(root)

        self.lines.append("")
        self.lines.append("@enduml")

        return "\n".join(self.lines)
    
    def visit(self, node):

        if node is None:
            return

        if node.is_message:
            self.message(node)

        elif node.is_strict:
            self.strict(node)

        elif node.is_loop:
            self.loop(node)

        elif node.is_opt:
            self.opt(node)

        elif node.is_alt:
            self.alt(node)
            
    def message(self, node):

        msg = messageRepository.get(node.value)

        if msg is None:

            self.lines.append(
                f"User -> System : M{node.value}"
            )

            return

        self.lines.append(
            f"{msg.senderObject}"
            f" -> "
            f"{msg.receiverObject}"
            f" : "
            f"{msg.method}"
        )
        
    def strict(self, node):

        for child in node.operands:
            self.visit(child)
            
    def loop(self, node):

        self.lines.append("loop")

        self.visit(node.operand)

        self.lines.append("end")
        
    
    def opt(self, node):

        self.lines.append("opt")

        self.visit(node.operand)

        self.lines.append("end")
        
    
    def alt(self, node):

        first = True

        for operand in node.operands:

            if first:
                self.lines.append("alt")
                first = False
            else:
                self.lines.append("else")

            self.visit(operand)

        self.lines.append("end")
        