class Trace:
    def __init__(self, messages):
        self.messages = messages  # list[str]

    def __len__(self):
        return len(self.messages)


    def __repr__(self):
        return "\n".join(str(m) for m in self.messages)