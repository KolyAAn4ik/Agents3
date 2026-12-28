# mechanisms/negotiation.py
"""
Протокол переговоров при конфликте за дефицитный товар.

Ситуация: заказ o_new хочет товар, который уже зарезервирован заказом o_old.
WarehouseAgent возвращает failure(not_available, held_by=o_old).

Протокол (упрощённый, но явный):
  1. Coordinator инициирует переговоры между претендентами.
  2. Каждому претенденту отправляется propose с вариантами:
       - yield   (уступить товар)
       - wait    (подождать, пока товар освободится)
       - counter (встречное предложение: приоритет / бюджет / дедлайн)
  3. Претенденты отвечают accept / reject / counter_propose.
  4. Coordinator применяет правила арбитража:
       - больший приоритет;
       - при равенстве — меньший дедлайн;
       - при равенстве — больший бюджет;
       - при равенстве — кто раньше сделал заказ.
  5. Победитель получает товар, проигравший — компенсацию
     (скидка 10% или отложенная доставка).
  6. Применяются санкции: если агент нарушил договорённость
     (не оплатил в срок) — штраф и снижение репутации.
"""

from typing import Dict, Any, List


def start_negotiation(coordinator, order_id: str, held_by: str,
                      conv_id: str):
    """
    Запустить переговоры между новым заказом и тем, кто держит ресурс.
    coordinator — CoordinatorAgent
    order_id   — заказ, которому отказали
    held_by    — заказ, который держит товар
    conv_id    — conversation_id исходного запроса
    """
    o_new = coordinator.orders.get(order_id)
    o_old = coordinator.orders.get(held_by)
    if not o_new or not o_old:
        return

    coordinator.negotiation_state[order_id] = {
        "held_by": held_by,
        "conv_id": conv_id,
        "proposals": {},
        "counter_proposals": {},
        "stage": "collecting",
    }

    # Разослать propose обоим претендентам
    for oid, order in ((order_id, o_new), (held_by, o_old)):
        customer = order["customer"]
        coordinator.send("propose", customer, {
            "action": "negotiate_item",
            "order_id": oid,
            "options": ["yield", "wait", "counter"],
            "priority": order["order"].get("priority", 1),
            "deadline": order["order"].get("deadline", 10),
            "budget": order["order"].get("amount", 0),
        }, conversation_id=conv_id)


def arbitrate(proposals: Dict[str, Dict[str, Any]]) -> str:
    """
    Явные правила арбитража.
    proposals: {order_id: {priority, deadline, budget, created_at}}
    Возвращает order_id победителя.
    """
    if not proposals:
        return None

    def key(oid):
        p = proposals[oid]
        # больше приоритет -> лучше; меньше дедлайн -> лучше;
        # больше бюджет -> лучше; раньше создан -> лучше
        return (-p.get("priority", 1),
                p.get("deadline", 10),
                -p.get("budget", 0),
                p.get("created_at", 0))

    return min(proposals.keys(), key=key)


def apply_sanction(coordinator, order_id: str, reason: str):
    """
    Санкция за нарушение договорённости: штраф + снижение репутации.
    """
    rep = coordinator.reputation.get(order_id, 1.0)
    coordinator.reputation[order_id] = max(0.0, rep - 0.2)
    coordinator.sanctions.append({
        "order_id": order_id,
        "reason": reason,
        "penalty": 0.1 * coordinator.orders[order_id]["order"].get("amount", 0),
    })