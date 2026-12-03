class Node:
    """
    Generic UML interaction node.

    Operators
    ---------
        message
        strict
        loop
        opt
        alt
    """

    def __init__(self, operator, operands=None, value=None, message=None):

        self.operator = operator
        self.value = value
        self.operands = operands or []
        self.message = message
        # self.level = level

    # -------------------------------------------------
    # Helpers
    # -------------------------------------------------

    @property
    def is_message(self):
        return self.operator == "message"

    @property
    def is_strict(self):
        return self.operator == "strict"

    @property
    def is_loop(self):
        return self.operator == "loop"

    @property
    def is_opt(self):
        return self.operator == "opt"

    @property
    def is_alt(self):
        return self.operator == "alt"
    
    @property
    def operand(self):
        if len(self.operands) != 1:
            raise ValueError(
                f"{self.operator} does not have a single operand."
            )
        return self.operands[0]

    # -------------------------------------------------
    # Container behaviour
    # -------------------------------------------------

    def __iter__(self):
        return iter(self.operands)

    def __len__(self):
        return len(self.operands)

    def __getitem__(self, index):
        return self.operands[index]

    # -------------------------------------------------
    # Equality
    # -------------------------------------------------

    def __eq__(self, other):

        if not isinstance(other, Node):
            return False

        return (
            self.operator == other.operator
            and self.value == other.value
            and self.operands == other.operands
        )
    
    def messages(self):

        if self.is_message:
            return [self.value]

        if self.is_strict:
            ids = []

            for child in self.operands:
                ids.extend(child.messages())

            return ids

        if self.is_loop:
            return self.operand.messages()

        if self.is_opt:
            return self.operand.messages()

        if self.is_alt:
            raise ValueError(
                "messages() cannot be called on ALT."
            )

        raise ValueError(self.operator)
    
    # -------------------------------------------------
    # Display
    # -------------------------------------------------

    def __repr__(self):

        if self.is_message:
            return str(self.value)

        if self.is_loop or self.is_opt:
            return f"{self.operator}({self.operands[0]})"

        if self.is_alt:
            return "alt(" + ", ".join(map(str, self.operands)) + ")"

        if self.is_strict:
            return "strict(" + ", ".join(map(str, self.operands)) + ")"

        return f"{self.operator}({self.operands})"

