"""
Английский аукцион (упрощённо, один раунд).
Этапы:
  1. Диспетчер рассылает announce всем курьерам.
  2. Курьеры делают bid (цена).
  3. Диспетчер выбирает минимальную ставку (кто дешевле — тот выиграл).
  4. Победителю — win, остальным — lose.
  5. Победитель отвечает inform(assigned).
"""


def start_auction(coordinator, order_id: str, address: str):
    for cid in coordinator.known_couriers:
        coordinator.send("announce", cid,
                         {"action": "deliver",
                          "order_id": order_id,
                          "address": address})


def choose_winner(bids):
    """Минимальная ставка побеждает."""
    if not bids:
        return None
    return min(bids, key=lambda b: b["price"])