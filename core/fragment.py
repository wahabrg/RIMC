from core.model import Node

class FragmentRegistry:

    def __init__(self):
        self.root = None
        self.key_to_id = {}
        self.id_to_structure = {}
        self.counter = 1

    def get_id(self, node):

        key = self.make_key(node)

        if key not in self.key_to_id:

            fid = self.counter
            self.counter += 1

            self.key_to_id[key] = fid
            self.id_to_structure[fid] = node

        return self.key_to_id[key]

    def get_structure(self, fid):
        return self.id_to_structure[fid]
    
    def contains(self, fid):

        return fid in self.id_to_structure 

    def set_root(self, node):

        fid = self.get_id(node)
        self.root = fid

    def get_root(self):
        return self.id_to_structure[self.root]

    def make_key(self, node):

        if node is None:
            return None

        if not isinstance(node, Node):
            raise TypeError(
                f"Expected Node, got {type(node).__name__}"
            )

        # -------------------------
        # MESSAGE
        # -------------------------
        if node.operator == "message":
            return (
                "message",
                node.value
            )

        # -------------------------
        # STRICT
        # -------------------------
        elif node.operator == "strict":

            return (
                "strict",
                tuple(
                    self.make_key(op)
                    for op in node.operands
                )
            )

        # -------------------------
        # LOOP
        # -------------------------
        elif node.operator == "loop":

            return (
                "loop",
                self.make_key(node.operands[0])
            )

        # -------------------------
        # OPT
        # -------------------------
        elif node.operator == "opt":

            return (
                "opt",
                self.make_key(node.operands[0])
            )

        # -------------------------
        # ALT
        # -------------------------
        elif node.operator == "alt":

            return (
                "alt",
                tuple(
                    self.make_key(op)
                    for op in node.operands
                )
            )
        

        raise ValueError(
            f"Unknown operator: {node.operator}"
        )


fragmentRegistry = FragmentRegistry()


class FragmentRef:

    def __init__(self, operator, fragment_id):
        self.operator = operator
        self.id = fragment_id

    def __repr__(self):
        return f"{self.operator}{self.id}"

    def __eq__(self, other):
        return (
            isinstance(other, FragmentRef)
            and self.operator == other.operator
            and self.id == other.id
        )

    def __hash__(self):
        return hash((self.operator, self.id))
