# core/messageRepository.py

class MessageRepository:

    def __init__(self):
        self.messages = {}

    def register(self, trace):

        for m in trace:

            self.messages[m.identifier] = m

    def get(self, identifier):

        return self.messages.get(identifier)

messageRepository = MessageRepository()