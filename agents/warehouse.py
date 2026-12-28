# agents/warehouse.py
from typing import Dict, List
from agents.base import Agent
from messages import ACLMessage


class WarehouseAgent(Agent):
    def __init__(self, agent_id, bus, stock: Dict[str, int]):
        super().__init__(agent_id, bus)
        self.stock = dict(stock)
        self.reserved: Dict[str, List[str]] = {}      # order_id -> [items]
        self.holder: Dict[str, str] = {}              # item -> order_id

    def handle(self, msg: ACLMessage):
        if msg.performative != "request":
            return
        if msg.content.get("action") != "check_and_reserve":
            return
        elif msg.content.get("action") == "reserve_for_winner":
            oid = msg.content["order_id"]
            items = msg.content["items"]
            for it in items:
                self.stock[it] = self.stock.get(it, 0) - 1
                self.holder[it] = oid
            self.reserved[oid] = items
            self.send("inform", msg.sender,
                      {"reserved": True, "order_id": oid},
                      conversation_id=msg.conversation_id)
        oid = msg.content["order_id"]
        items = msg.content["items"]
        self.state = "Checking"

        need: Dict[str, int] = {}
        for it in items:
            need[it] = need.get(it, 0) + 1

        # проверка наличия
        for k, v in need.items():
            if self.stock.get(k, 0) < v:
                # найти, кто держит дефицитный товар (если есть)
                held_by = self.holder.get(k)
                self.state = "Blocked"
                self.send("failure", msg.sender,
                          {"reason": "not_available",
                           "order_id": oid,
                           "item": k,
                           "held_by": held_by},
                          conversation_id=msg.conversation_id)
                return

        for k, v in need.items():
            self.stock[k] -= v
            self.holder[k] = oid
        self.reserved[oid] = items
        self.state = "Reserved"
        self.send("inform", msg.sender,
                  {"reserved": True, "order_id": oid},
                  conversation_id=msg.conversation_id)

    def release(self, order_id: str):
        """Освободить резерв (если заказ уступил товар)."""
        items = self.reserved.pop(order_id, [])
        for it in items:
            self.stock[it] = self.stock.get(it, 0) + 1
            if self.holder.get(it) == order_id:
                self.holder.pop(it, None)