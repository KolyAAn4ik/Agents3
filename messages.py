from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Dict
import uuid


@dataclass
class ACLMessage:
    """Упрощённое FIPA-ACL сообщение."""
    performative: str          # request, inform, failure, cfp, propose, ...
    sender: str
    receiver: str
    content: Dict[str, Any] = field(default_factory=dict)
    conversation_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    timestamp: float = field(default_factory=lambda: datetime.now().timestamp())

    def __repr__(self) -> str:
        return (f"[{self.performative}] {self.sender} -> {self.receiver} "
                f"content={self.content}")