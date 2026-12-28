# agents/coordinator.py
from typing import Dict, Any, List
from agents.base import Agent
from messages import ACLMessage
from mechanisms import centralized, contract_net, auction, negotiation


class CoordinatorAgent(Agent):
    def __init__(self, agent_id, bus, known_couriers: List[str],
                 mechanism: str = "centralized",
                 warehouse="warehouse", payment="payment"):
        super().__init__(agent_id, bus)
        assert mechanism in ("centralized", "contract_net",
                             "auction", "negotiation")
        self.mechanism = mechanism
        self.known_couriers = list(known_couriers)
        self.warehouse = warehouse
        self.payment = payment

        self.orders: Dict[str, Dict[str, Any]] = {}
        self.pending: Dict[str, str] = {}
        self.delivery_stage: Dict[str, Dict[str, Any]] = {}
        self.coordination_cost: float = 0.0

        # --- новое для ЛР3 ---
        self.negotiation_state: Dict[str, Dict[str, Any]] = {}
        self.reputation: Dict[str, float] = {}
        self.sanctions: List[Dict[str, Any]] = []
        self._created_counter: int = 0

    # ------------------------------------------------------------ handle
    def handle(self, msg: ACLMessage):
        p = msg.performative
        if p == "request" and msg.content.get("action") == "create_order":
            self._on_create_order(msg)
        elif p == "inform":
            self._on_inform(msg)
        elif p == "failure":
            self._on_failure(msg)
        elif p == "propose":
            if self.mechanism == "contract_net":
                self._on_propose(msg)
            else:
                self._on_negotiation_propose(msg)
        elif p == "bid":
            self._on_bid(msg)
        elif p in ("accept", "reject", "counter_propose"):
            self._on_negotiation_response(msg)

    # ------------------------------------------------------------ создание
    def _on_create_order(self, msg: ACLMessage):
        order = msg.content["order"]
        oid = order["id"]
        self._created_counter += 1
        order.setdefault("created_at", self._created_counter)
        self.orders[oid] = {"order": order, "stage": "warehouse",
                            "customer": msg.sender,
                            "conv": msg.conversation_id}
        self.pending[msg.conversation_id] = oid
        self.state = "Dispatching"
        self.coordination_cost += 1.0
        self.send("request", self.warehouse,
                  {"action": "check_and_reserve",
                   "order_id": oid, "items": order["items"]},
                  conversation_id=msg.conversation_id)

    # ------------------------------------------------------------ inform
    def _on_inform(self, msg: ACLMessage):
        oid = self.pending.get(msg.conversation_id)
        if oid is None:
            return
        order = self.orders[oid]["order"]
        stage = self.orders[oid]["stage"]

        if stage == "warehouse":
            self.orders[oid]["stage"] = "payment"
            self.coordination_cost += 1.0
            self.send("request", self.payment,
                      {"action": "authorize",
                       "order_id": oid, "amount": order["amount"]},
                      conversation_id=msg.conversation_id)

        elif stage == "payment":
            self.orders[oid]["stage"] = "delivery"
            self._start_delivery(oid, order["address"], msg.conversation_id)

        elif stage == "delivery":
            self.orders[oid]["stage"] = "done"
            self.coordination_cost += 1.0
            self.send("inform", self.orders[oid]["customer"],
                      {"action": "order_completed", "order_id": oid},
                      conversation_id=msg.conversation_id)
            self.state = "Idle"

    # ------------------------------------------------------------ failure
    def _on_failure(self, msg: ACLMessage):
        oid = self.pending.get(msg.conversation_id)
        if oid is None:
            return
        stage = self.orders[oid]["stage"]
        reason = msg.content.get("reason")

        # --- ЛР3: конфликт за товар -> переговоры ---
        if (stage == "warehouse"
                and reason == "not_available"
                and self.mechanism == "negotiation"):
            held_by = msg.content.get("held_by")
            if held_by:
                self.orders[oid]["stage"] = "negotiating"
                negotiation.start_negotiation(self, oid, held_by,
                                              msg.conversation_id)
                self.coordination_cost += 2.0
                return
            # если держателя нет — ресурс просто отсутствует
            self.orders[oid]["stage"] = "failed"
            self.send("inform", self.orders[oid]["customer"],
                      {"action": "order_failed", "order_id": oid,
                       "reason": "not_available"},
                      conversation_id=msg.conversation_id)
            return

        # --- ЛР2: курьер занят ---
        if stage == "delivery" and self.mechanism == "centralized" \
                and reason == "busy":
            self.orders[oid]["stage"] = "delivery_retry"
            self._start_delivery(oid, self.orders[oid]["order"]["address"],
                                 msg.conversation_id, skip=msg.sender)
            return

        self.orders[oid]["stage"] = "failed"
        self.coordination_cost += 1.0
        self.send("inform", self.orders[oid]["customer"],
                  {"action": "order_failed", "order_id": oid,
                   "reason": reason},
                  conversation_id=msg.conversation_id)

    # ------------------------------------------------------------ доставка (как в ЛР2)
    def _start_delivery(self, oid, address, conv_id, skip=None):
        if self.mechanism == "centralized":
            self.delivery_stage[oid] = {"tried": set() if skip is None else {skip}}
            self._centralized_next(oid, address, conv_id)
        elif self.mechanism == "contract_net":
            self.delivery_stage[oid] = {"proposals": [], "conv_id": conv_id}
            contract_net.start_cfp(self, oid, address)
            self.coordination_cost += len(self.known_couriers)
        elif self.mechanism == "auction":
            self.delivery_stage[oid] = {"bids": [], "conv_id": conv_id}
            auction.start_auction(self, oid, address)
            self.coordination_cost += len(self.known_couriers)
        elif self.mechanism == "negotiation":
            # для ЛР3 доставка может использовать любой механизм ЛР2;
            # по умолчанию — централизованный
            self.delivery_stage[oid] = {"tried": set()}
            self._centralized_next(oid, address, conv_id)

    def _centralized_next(self, oid, address, conv_id):
        stage = self.delivery_stage.setdefault(oid, {"tried": set()})
        for cid in self.known_couriers:
            if cid in stage["tried"]:
                continue
            stage["tried"].add(cid)
            self.coordination_cost += 1.0
            self.send("request", cid,
                      {"action": "assign_courier",
                       "order_id": oid, "address": address},
                      conversation_id=conv_id)
            return
        self.orders[oid]["stage"] = "failed"
        self.coordination_cost += 1.0
        self.send("inform", self.orders[oid]["customer"],
                  {"action": "order_failed", "order_id": oid,
                   "reason": "no_courier"},
                  conversation_id=conv_id)

    # ------------------------------------------------------------ переговоры
    def _on_negotiation_propose(self, msg: ACLMessage):
        """Ответ клиента на propose: accept / reject / counter."""
        # обрабатывается в _on_negotiation_response
        pass

    def _on_negotiation_response(self, msg: ACLMessage):
        if self.mechanism != "negotiation":
            return
        oid = self.pending.get(msg.conversation_id)
        if oid is None:
            return

        # найти переговоры, в которых участвует этот заказ
        neg = None
        for k, st in self.negotiation_state.items():
            if k == oid or st.get("held_by") == oid:
                neg = (k, st)
                break
        if neg is None:
            return
        key, state = neg

        p = msg.performative
        if p == "accept":
            state["proposals"][oid] = {
                "priority": msg.content.get("priority", 1),
                "deadline": msg.content.get("deadline", 10),
                "budget": msg.content.get("budget", 0),
                "created_at": self.orders[oid]["order"].get("created_at", 0),
                "accepted": True,
            }
        elif p == "counter_propose":
            state["counter_proposals"][oid] = msg.content
            state["proposals"][oid] = {
                "priority": msg.content.get("priority", 1),
                "deadline": msg.content.get("deadline", 10),
                "budget": msg.content.get("budget", 0),
                "created_at": self.orders[oid]["order"].get("created_at", 0),
                "accepted": False,
            }
        elif p == "reject":
            # отказ от переговоров — заказ проигрывает автоматически
            state["proposals"][oid] = {
                "priority": -1, "deadline": 999, "budget": 0,
                "created_at": 0, "accepted": False,
            }

        # если оба претендента ответили — арбитраж
        if len(state["proposals"]) >= 2:
            self._finalize_negotiation(key)

    def _finalize_negotiation(self, key: str):
        state = self.negotiation_state[key]
        winner = negotiation.arbitrate(state["proposals"])
        loser = next(o for o in state["proposals"] if o != winner)

        # победитель получает товар
        self.send("request", self.warehouse,
                  {"action": "reserve_for_winner",
                   "order_id": winner,
                   "items": self.orders[winner]["order"]["items"]},
                  conversation_id=state["conv_id"])
        # проигравшему — компенсация и уведомление
        self.send("inform", self.orders[loser]["customer"],
                  {"action": "order_compensated",
                   "order_id": loser,
                   "compensation": "10% discount",
                   "reason": "lost_arbitration"},
                  conversation_id=state["conv_id"])
        self.orders[loser]["stage"] = "failed_compensated"

        # зафиксировать репутацию
        self.reputation[winner] = self.reputation.get(winner, 1.0) + 0.1
        if state["proposals"][loser].get("accepted") is False:
            negotiation.apply_sanction(self, loser, "did_not_yield")

        self.orders[winner]["stage"] = "payment"
        self.send("request", self.payment,
                  {"action": "authorize",
                   "order_id": winner,
                   "amount": self.orders[winner]["order"]["amount"]},
                  conversation_id=state["conv_id"])
        del self.negotiation_state[key]

    # ------------------------------------------------------------ contract net / auction (без изменений)
    def _on_propose(self, msg: ACLMessage):
        if self.mechanism != "contract_net":
            return
        oid = self.pending.get(msg.conversation_id)
        if oid is None or oid not in self.delivery_stage:
            return
        self.delivery_stage[oid]["proposals"].append(msg.content)

    def _on_bid(self, msg: ACLMessage):
        if self.mechanism != "auction":
            return
        oid = self.pending.get(msg.conversation_id)
        if oid is None or oid not in self.delivery_stage:
            return
        self.delivery_stage[oid]["bids"].append(msg.content)

    def finalize_all(self):
        if self.mechanism == "contract_net":
            for oid, stage in list(self.delivery_stage.items()):
                if self.orders[oid]["stage"] == "delivery" and "proposals" in stage:
                    self._finalize_cnp(oid)
        elif self.mechanism == "auction":
            for oid, stage in list(self.delivery_stage.items()):
                if self.orders[oid]["stage"] == "delivery" and "bids" in stage:
                    self._finalize_auction(oid)

    def _finalize_cnp(self, oid):
        stage = self.delivery_stage[oid]
        winner = contract_net.choose_winner(stage["proposals"])
        if winner is None:
            self.orders[oid]["stage"] = "failed"
            self.send("inform", self.orders[oid]["customer"],
                      {"action": "order_failed", "order_id": oid,
                       "reason": "no_proposals"},
                      conversation_id=stage["conv_id"])
            return
        for p in stage["proposals"]:
            if p["courier"] == winner["courier"]:
                self.send("accept_proposal", p["courier"],
                          {"order_id": oid, "courier": p["courier"]},
                          conversation_id=stage["conv_id"])
            else:
                self.send("reject_proposal", p["courier"],
                          {"order_id": oid},
                          conversation_id=stage["conv_id"])
        del self.delivery_stage[oid]

    def _finalize_auction(self, oid):
        stage = self.delivery_stage[oid]
        winner = auction.choose_winner(stage["bids"])
        if winner is None:
            self.orders[oid]["stage"] = "failed"
            self.send("inform", self.orders[oid]["customer"],
                      {"action": "order_failed", "order_id": oid,
                       "reason": "no_bids"},
                      conversation_id=stage["conv_id"])
            return
        for b in stage["bids"]:
            if b["courier"] == winner["courier"]:
                self.send("win", b["courier"],
                          {"order_id": oid, "courier": b["courier"]},
                          conversation_id=stage["conv_id"])
            else:
                self.send("lose", b["courier"],
                          {"order_id": oid},
                          conversation_id=stage["conv_id"])
        del self.delivery_stage[oid]