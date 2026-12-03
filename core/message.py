class Message:
    def __init__(self, caller, caller_obj, callee, callee_obj, method):
        self.caller = caller
        self.caller_obj = caller_obj
        self.callee = callee
        self.callee_obj = callee_obj
        self.method = method

    def __repr__(self):
        return f"{self.caller}[{self.caller_obj}] -> {self.callee}[{self.callee_obj}].{self.method}()"
