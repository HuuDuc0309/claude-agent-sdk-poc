"""Quản lý vòng đời các phiên chat đang mở."""

from __future__ import annotations

import logging

from app.sdk.session import ChatSession, EventSink

logger = logging.getLogger(__name__)


class SessionManager:
    def __init__(self) -> None:
        self._sessions: dict[str, ChatSession] = {}

    async def create(self, sink: EventSink) -> ChatSession:
        session = ChatSession(sink)
        await session.start()
        self._sessions[session.id] = session
        logger.info("session %s started (total=%d)", session.id, len(self._sessions))
        return session

    def get(self, session_id: str) -> ChatSession | None:
        return self._sessions.get(session_id)

    def all(self) -> list[ChatSession]:
        return list(self._sessions.values())

    async def close(self, session_id: str) -> None:
        session = self._sessions.pop(session_id, None)
        if session:
            await session.stop()
            logger.info("session %s closed (remaining=%d)", session_id, len(self._sessions))

    async def close_all(self) -> None:
        for session_id in list(self._sessions):
            await self.close(session_id)


manager = SessionManager()