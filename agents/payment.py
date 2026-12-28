# agents/payment.py
from typing import Dict
from agents.base import Agent
from messages import ACLMessage


class PaymentAgent(Agent):
    def __init__(self, agent_id, bus, decline_over: float = 1e9):
        super().__init__(agent_id, bus)
        self.decline_over = decline_over
        self.transactions: Dict[str, str] = {}

    def handle(self, msg: ACLMessage):
        if msg.performative != "request":
            return
        if msg.content.get("action") != "authorize":
            return
        oid = msg.content["order_id"]
        amount = msg.content["amount"]
        self.state = "Processing"
        if amount > self.decline_over:
            self.transactions[oid] = "declined"
            self.state = "Failed"
            self.send("failure", msg.sender,
                      {"reason": "payment_declined", "order_id": oid},
                      conversation_id=msg.conversation_id)
            return
        self.transactions[oid] = "paid"
        self.state = "Done"
        self.send("inform", msg.sender,
                  {"paid": True, "order_id": oid},
                  conversation_id=msg.conversation_id)