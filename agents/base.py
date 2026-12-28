from abc import ABC, abstractmethod
from typing import Any, Dict, List
from messages import ACLMessage
from bus import MessageBus


class Agent(ABC):
    def __init__(self, agent_id: str, bus: MessageBus):
        self.id = agent_id
        self.bus = bus
        self.state: str = "Idle"
        self.knowledge: Dict[str, Any] = {}
        self.inbox: List[ACLMessage] = []
        bus.register(agent_id, self.on_message)

    def send(self, performative: str, receiver: str, content: Dict[str, Any],
             conversation_id: str | None = None):
        msg = ACLMessage(performative=performative, sender=self.id,
                         receiver=receiver, content=content)
        if conversation_id:
            msg.conversation_id = conversation_id
        self.bus.send(msg)

    def on_message(self, msg: ACLMessage):
        self.inbox.append(msg)
        self.handle(msg)

    @abstractmethod
    def handle(self, msg: ACLMessage):
        ...