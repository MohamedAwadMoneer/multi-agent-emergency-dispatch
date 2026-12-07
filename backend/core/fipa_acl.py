"""FIPA ACL messages and the audit-log MessageBus.

Every inter-agent exchange goes through this bus, so the dashboard can show a
complete, ordered trace of the conversation.  Messages are validated by the
Pydantic model in ``models.FIPAMessage``, which enforces the seven protocol
fields and the six allowed performatives.
"""

from __future__ import annotations

from typing import Dict, Iterable, List, Optional

from .models import FIPAMessage, HOSPITAL_BROADCAST, Performative


def make_message(
    performative: Performative,
    sender: str,
    receiver: str,
    content: Dict,
    conversation_id: str,
    step: int,
) -> FIPAMessage:
    return FIPAMessage(
        performative=performative,
        sender=sender,
        receiver=receiver,
        content=content,
        conversation_id=conversation_id,
        step=step,
    )


class MessageBus:
    """Synchronous mailbox bus with a full audit log."""

    def __init__(self) -> None:
        self.log: List[FIPAMessage] = []
        self._queues: Dict[str, List[FIPAMessage]] = {}

    def register(self, agent_id: str) -> None:
        self._queues.setdefault(agent_id, [])

    @property
    def agents(self) -> List[str]:
        return list(self._queues)

    def send(self, message: FIPAMessage) -> None:
        """Deliver to one agent, or broadcast to every hospital agent."""
        self.log.append(message)
        if message.receiver == HOSPITAL_BROADCAST:
            targets = [a for a in self._queues if a.startswith("Hospital_")]
        elif message.receiver == "ALL":
            targets = list(self._queues)
        else:
            targets = [message.receiver]
        for target in targets:
            self._queues.setdefault(target, []).append(message)

    def deliver(self, agent_id: str) -> List[FIPAMessage]:
        box = self._queues.get(agent_id, [])
        self._queues[agent_id] = []
        return box

    def pending(self, agent_id: str) -> bool:
        return bool(self._queues.get(agent_id))

    def deliver_all(self, agents: Iterable) -> None:
        """Hand every queued message to its agent until the bus goes quiet."""
        agents = list(agents)
        for _ in range(12):
            quiet = True
            for agent in agents:
                for message in self.deliver(agent.agent_id):
                    quiet = False
                    agent.on_message(message)
            if quiet:
                return

    # ------------------------------------------------------------- read side
    def history(self, since_step: Optional[int] = None,
                conversation_id: Optional[str] = None,
                limit: Optional[int] = None) -> List[FIPAMessage]:
        rows = self.log
        if since_step is not None:
            rows = [m for m in rows if m.step >= since_step]
        if conversation_id:
            rows = [m for m in rows if m.conversation_id == conversation_id]
        if limit is not None:
            rows = rows[-limit:]
        return rows

    def log_rows(self, since_index: int = 0) -> List[Dict]:
        return [m.to_log_row() for m in self.log[since_index:]]

    def by_performative(self) -> Dict[str, int]:
        counts: Dict[str, int] = {}
        for message in self.log:
            key = message.performative.value
            counts[key] = counts.get(key, 0) + 1
        return counts

    def clear(self) -> None:
        self.log.clear()
        for key in self._queues:
            self._queues[key] = []
