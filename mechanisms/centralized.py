"""
Централизованная диспетчеризация.
Диспетчер сам выбирает курьера по правилу: первый свободный.
Никаких переговоров — только request -> inform/failure.
"""


def assign(coordinator, order_id: str, address: str):
    """
    Вызывается диспетчером. Возвращает id курьера или None.
    Здесь только логика выбора: перебор известных курьеров.
    """
    for cid in coordinator.known_couriers:
        # диспетчер отправляет запрос напрямую
        coordinator.send("request", cid,
                         {"action": "assign_courier",
                          "order_id": order_id,
                          "address": address})
        # ждать ответ будем в handle() — здесь только инициация
        return cid
    return None