class NormalMessage:
    def __init__(self, order, sender_obj, method, receiver_obj):
        self.order = order
        self.senderObject = sender_obj
        self.method = method
        self.receiverObject = receiver_obj

        # Will be assigned later
        self.identifier = None
        self.operand = None
        self.combinedFragment = None
        self.permanentOrder = None

    def core_signature(self):
        # Used to detect equivalent messages across traces
        return (self.senderObject, self.method, self.receiverObject) 

    def __repr__(self):
        return f"{self.order}-- {self.senderObject} -> {self.receiverObject}.{self.method}() | id={self.identifier}| PerOrd={self.permanentOrder} | Op ={self.operand}| CF ={self.combinedFragment}"