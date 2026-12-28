from typing import Any, Dict, List
from agents.base import Agent
from messages import ACLMessage


class CustomerAgent(Agent):
    def __init__(self, agent_id, bus):
        super().__init__(agent_id, bus)
        self.notifications: List[Dict[str, Any]] = []

    def create_order(self, coordinator: str, order: Dict[str, Any]):
        self.send("request", coordinator,
                  {"action": "create_order", "order": order})

    def handle(self, msg: ACLMessage):
        if msg.performative == "inform":
            self.notifications.append(msg.content)
            self.state = "Notified"

        elif msg.performative == "propose":
            # ЛР3: клиент участвует в переговорах
            if msg.content.get("action") == "negotiate_item":
                oid = msg.content["order_id"]
                # простая стратегия: приоритетный заказ соглашается,
                # остальные делают встречное предложение
                if msg.content.get("priority", 1) >= 2:
                    self.send("accept", msg.sender, {
                        "order_id": oid,
                        "priority": msg.content.get("priority", 1),
                        "deadline": msg.content.get("deadline", 10),
                        "budget": msg.content.get("budget", 0),
                    }, conversation_id=msg.conversation_id)
                else:
                    self.send("counter_propose", msg.sender, {
                        "order_id": oid,
                        "priority": msg.content.get("priority", 1),
                        "deadline": msg.content.get("deadline", 10),
                        "budget": msg.content.get("budget", 0) * 1.1,
                    }, conversation_id=msg.conversation_id)