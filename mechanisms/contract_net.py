"""
Контрактная сеть (Contract Net Protocol) — упрощённая реализация.
Этапы:
  1. Диспетчер рассылает cfp всем известным курьерам.
  2. Курьеры отвечают propose (цена + ETA) или молчат (заняты).
  3. Диспетчер собирает предложения, выбирает лучшее (min price, затем min eta).
  4. Победителю — accept_proposal, остальным — reject_proposal.
  5. Победитель отвечает inform(assigned).
"""


def start_cfp(coordinator, order_id: str, address: str):
    """Инициировать сбор предложений."""
    for cid in coordinator.known_couriers:
        coordinator.send("cfp", cid,
                         {"action": "deliver",
                          "order_id": order_id,
                          "address": address})


def choose_winner(proposals):
    """
    proposals: list of dict {courier, price, eta, order_id}
    Правило: минимальная цена, при равенстве — минимальное ETA.
    """
    if not proposals:
        return None
    return min(proposals, key=lambda p: (p["price"], p["eta"]))