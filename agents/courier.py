from typing import Dict, Any, List
from agents.base import Agent
from messages import ACLMessage


class CourierAgent(Agent):
    """
    Курьер — участник распределения задач.
    Хранит:
      - состояние (Free / Assigned)
      - «цену» (стоимость доставки) — используется в контрактной сети и аукционе
      - скорость (условная, влияет на выбор)
    Поддерживает протоколы:
      - centralized: получает request(assign_courier) напрямую
      - contract_net: получает cfp -> отвечает propose
      - auction: получает announce -> делает bid
    """

    def __init__(self, agent_id: str, bus, price: float, speed: float):
        super().__init__(agent_id, bus)
        self.price = price          # базовая стоимость
        self.speed = speed          # условная скорость
        self.state = "Free"
        self.assigned_orders: List[str] = []

    # ---------- централизованный режим ----------
    def _handle_centralized(self, msg: ACLMessage):
        if msg.performative == "request" and msg.content.get("action") == "assign_courier":
            oid = msg.content["order_id"]
            if self.state != "Free":
                self.send("failure", msg.sender,
                          {"reason": "busy", "order_id": oid},
                          conversation_id=msg.conversation_id)
                return
            self.state = "Assigned"
            self.assigned_orders.append(oid)
            self.send("inform", msg.sender,
                      {"assigned": self.id, "order_id": oid},
                      conversation_id=msg.conversation_id)

    # ---------- контрактная сеть ----------
    def _handle_contract_net(self, msg: ACLMessage):
        if msg.performative == "cfp" and msg.content.get("action") == "deliver":
            oid = msg.content["order_id"]
            if self.state != "Free":
                # не отвечаем — нет ресурса
                return
            # «предложение»: цена + оценка времени
            proposal = {
                "order_id": oid,
                "courier": self.id,
                "price": self.price,
                "eta": 1.0 / self.speed,
            }
            self.send("propose", msg.sender, proposal,
                      conversation_id=msg.conversation_id)

        elif msg.performative == "accept_proposal":
            oid = msg.content["order_id"]
            self.state = "Assigned"
            self.assigned_orders.append(oid)
            self.send("inform", msg.sender,
                      {"assigned": self.id, "order_id": oid},
                      conversation_id=msg.conversation_id)

        elif msg.performative == "reject_proposal":
            pass  # остаёмся свободны

    # ---------- аукцион ----------
    def _handle_auction(self, msg: ACLMessage):
        if msg.performative == "announce" and msg.content.get("action") == "deliver":
            oid = msg.content["order_id"]
            if self.state != "Free":
                return
            # ставка = цена (курьер хочет получить заказ подешевле для клиента)
            bid = {"order_id": oid, "courier": self.id, "price": self.price}
            self.send("bid", msg.sender, bid,
                      conversation_id=msg.conversation_id)

        elif msg.performative == "win":
            oid = msg.content["order_id"]
            self.state = "Assigned"
            self.assigned_orders.append(oid)
            self.send("inform", msg.sender,
                      {"assigned": self.id, "order_id": oid},
                      conversation_id=msg.conversation_id)

        elif msg.performative == "lose":
            pass

    def handle(self, msg: ACLMessage):
        # Маршрутизация по performative — так курьер поддерживает все 3 протокола
        if msg.performative in ("request", "failure", "inform"):
            self._handle_centralized(msg)
        elif msg.performative in ("cfp", "propose", "accept_proposal", "reject_proposal"):
            self._handle_contract_net(msg)
        elif msg.performative in ("announce", "bid", "win", "lose"):
            self._handle_auction(msg)