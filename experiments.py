"""
Эксперименты ЛР3: сравнение поведения МАС до и после введения
механизма переговоров.

Сценарий конфликта:
    На складе 1 ноутбук, поступает N заказов, каждый хочет ноутбук.
    В режиме "centralized" (ДО) побеждает тот, кто раньше пришёл,
    остальные получают failure(not_available).
    В режиме "negotiation" (ПОСЛЕ) запускается протокол переговоров:
    propose -> accept/reject/counter_propose -> арбитраж по приоритету,
    дедлайну, бюджету и времени создания. Проигравший получает
    компенсацию, победитель — товар.

Метрики:
    total_messages      — всего сообщений в системе
    coordination_cost   — условная стоимость координации
    completed           — успешно выполненные заказы
    failed              — проваленные без компенсации
    compensated         — проваленные с компенсацией (проигравшие арбитраж)
    winner_priority     — приоритет победителя (справедливость)
    sanctions           — число применённых санкций
    reputation          — репутация участников
"""
from typing import Dict, Any, List

from bus import MessageBus
from agents.warehouse import WarehouseAgent
from agents.payment import PaymentAgent
from agents.courier import CourierAgent
from agents.coordinator import CoordinatorAgent
from agents.customer import CustomerAgent


# ---------------------------------------------------------------------------
# Вспомогательная сборка системы
# ---------------------------------------------------------------------------
def build_system(mechanism: str,
                 n_couriers: int = 3,
                 stock: Dict[str, int] | None = None,
                 seed: int = 0):
    """
    Создать шину и всех агентов для одного прогона.
    Возвращает (bus, coordinator, customer, agents_dict).
    """
    import random
    rng = random.Random(seed)

    if stock is None:
        stock = {"laptop": 1, "book": 100, "pen": 100}

    bus = MessageBus()
    warehouse = WarehouseAgent("warehouse", bus, stock=stock)
    payment = PaymentAgent("payment", bus, decline_over=1e9)

    couriers = []
    for i in range(n_couriers):
        price = round(rng.uniform(100, 500), 2)
        speed = round(rng.uniform(0.5, 2.0), 2)
        couriers.append(CourierAgent(f"c{i}", bus, price=price, speed=speed))

    coordinator = CoordinatorAgent(
        "coordinator", bus,
        known_couriers=[c.id for c in couriers],
        mechanism=mechanism,
    )
    customer = CustomerAgent("customer", bus)

    agents = {
        "warehouse": warehouse,
        "payment": payment,
        "couriers": couriers,
        "coordinator": coordinator,
        "customer": customer,
    }
    return bus, coordinator, customer, agents


# ---------------------------------------------------------------------------
# Прогон одного сценария
# ---------------------------------------------------------------------------
def run_lab3_scenario(mechanism: str,
                      n_orders: int = 5,
                      stock: Dict[str, int] | None = None,
                      seed: int = 0) -> Dict[str, Any]:
    """
    Один прогон сценария «N заказов на дефицитный товар».
    """
    bus, coordinator, customer, agents = build_system(
        mechanism=mechanism, n_couriers=3, stock=stock, seed=seed
    )

    # Создаём заказы: все хотят ноутбук, приоритеты 1..3, дедлайны разные
    for i in range(n_orders):
        customer.create_order("coordinator", {
            "id": f"o{i}",
            "items": ["laptop"],
            "amount": 70000,
            "address": f"addr{i}",
            "priority": (i % 3) + 1,     # 1, 2, 3, 1, 2, ...
            "deadline": 10 - i,          # 10, 9, 8, ...
        })

    # Прогон: несколько проходов dispatch + финализация торгов
    for _ in range(15):
        bus.dispatch()
        coordinator.finalize_all()
        if all(coordinator.orders[o]["stage"] in
               ("done", "failed", "failed_compensated")
               for o in coordinator.orders):
            break

    completed = sum(1 for o in coordinator.orders.values()
                    if o["stage"] == "done")
    failed = sum(1 for o in coordinator.orders.values()
                 if o["stage"] == "failed")
    compensated = sum(1 for o in coordinator.orders.values()
                      if o["stage"] == "failed_compensated")

    winner_priority = max(
        (coordinator.orders[o]["order"]["priority"]
         for o in coordinator.orders
         if coordinator.orders[o]["stage"] == "done"),
        default=0,
    )

    return {
        "mechanism": mechanism,
        "n_orders": n_orders,
        "total_messages": bus.total_messages(),
        "coordination_cost": coordinator.coordination_cost,
        "completed": completed,
        "failed": failed,
        "compensated": compensated,
        "winner_priority": winner_priority,
        "sanctions": len(coordinator.sanctions),
        "reputation": dict(coordinator.reputation),
        "orders": {oid: {
            "stage": coordinator.orders[oid]["stage"],
            "priority": coordinator.orders[oid]["order"]["priority"],
        } for oid in coordinator.orders},
    }


# ---------------------------------------------------------------------------
# Сравнение «до / после»
# ---------------------------------------------------------------------------
def run_lab3_comparison(n_orders: int = 5) -> List[Dict[str, Any]]:
    """
    Сравнить centralized (ДО) и negotiation (ПОСЛЕ) на одном сценарии.
    """
    results = []
    for mechanism in ("centralized", "negotiation"):
        r = run_lab3_scenario(
            mechanism=mechanism,
            n_orders=n_orders,
            stock={"laptop": 1, "book": 100, "pen": 100},
            seed=42,
        )
        results.append(r)
    return results


# ---------------------------------------------------------------------------
# Печать таблицы
# ---------------------------------------------------------------------------
def print_lab3_table(results: List[Dict[str, Any]]):
    header = (f"{'mech':<14} {'msgs':>5} {'cost':>6} {'done':>5} "
              f"{'fail':>5} {'comp':>5} {'win_prio':>8} {'sanct':>5}")
    print(header)
    print("-" * len(header))
    for r in results:
        print(f"{r['mechanism']:<14} {r['total_messages']:>5} "
              f"{r['coordination_cost']:>6.1f} {r['completed']:>5} "
              f"{r['failed']:>5} {r['compensated']:>5} "
              f"{r['winner_priority']:>8} {r['sanctions']:>5}")


# ---------------------------------------------------------------------------
# Детальный вывод по заказам (для отчёта)
# ---------------------------------------------------------------------------
def print_lab3_details(results: List[Dict[str, Any]]):
    for r in results:
        print(f"\n[{r['mechanism']}] детали по заказам:")
        for oid, info in r["orders"].items():
            print(f"  {oid}: stage={info['stage']:<18} "
                  f"priority={info['priority']}")
        print(f"  репутация: {r['reputation']}")