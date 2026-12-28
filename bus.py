from collections import defaultdict, deque, Counter
from typing import Callable, Deque, Dict, List
from messages import ACLMessage


class MessageBus:
    """
    Асинхронная шина сообщений с логированием трасс и сбором метрик.
    Метрики: число сообщений, число сообщений по типам, число по парам.
    """

    def __init__(self):
        self._queues: Dict[str, Deque[ACLMessage]] = defaultdict(deque)
        self._agents: Dict[str, Callable[[ACLMessage], None]] = {}
        self.trace: List[ACLMessage] = []
        self._lock = False

    def register(self, agent_id: str, handler: Callable[[ACLMessage], None]):
        self._agents[agent_id] = handler

    def send(self, msg: ACLMessage):
        self.trace.append(msg)
        self._queues[msg.receiver].append(msg)

    def dispatch(self, max_steps: int = 10000) -> int:
        """Доставить все сообщения. Защита от зацикливания — max_steps."""
        delivered = 0
        steps = 0
        while steps < max_steps:
            non_empty = [aid for aid, q in self._queues.items() if q]
            if not non_empty:
                break
            for aid in non_empty:
                q = self._queues[aid]
                while q:
                    msg = q.popleft()
                    handler = self._agents.get(aid)
                    if handler is None:
                        print(f"[BUS] Нет агента {aid}, сообщение потеряно: {msg}")
                        continue
                    handler(msg)
                    delivered += 1
                    steps += 1
        return delivered

    # ---------------- метрики ----------------
    def total_messages(self) -> int:
        return len(self.trace)

    def messages_by_performative(self) -> Dict[str, int]:
        c = Counter(m.performative for m in self.trace)
        return dict(c)

    def messages_by_pair(self) -> Dict[tuple, int]:
        c = Counter((m.sender, m.receiver) for m in self.trace)
        return dict(c)

    def reset_trace(self):
        self.trace.clear()