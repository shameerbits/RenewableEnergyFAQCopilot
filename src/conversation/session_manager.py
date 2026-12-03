"""Conversation sessions and short-term memory (Task 7).

Implements the Memory Manager from docs/design/conversation_state.md:

- each conversation has a unique session ID,
- user and assistant messages are stored per session,
- only the last HISTORY_MAX_TURNS question-answer pairs are kept,
- a session can be cleared or deleted.

The storage is any dict passed in by the caller. In the Streamlit UI it will
be st.session_state; in the demo and the tests it is a plain dict. This module
does not import Streamlit, so it can be tested on its own.

Stored message format:

    {"role": "user", "content": "How do solar panels work?", "sources": [],
     "standalone": True, "topic": "solar"}
    {"role": "assistant", "content": "Solar panels ... [1]", "sources": [...]}
"""

import copy
import re
import uuid

from . import config


class SessionError(ValueError):
    """Raised for an invalid session ID."""


class SessionManager:
    def __init__(self, storage=None, max_turns=config.HISTORY_MAX_TURNS):
        self.storage = storage if storage is not None else {}
        self.max_turns = max_turns

    # ---- sessions --------------------------------------------------------

    @staticmethod
    def is_valid_session_id(session_id):
        return isinstance(session_id, str) and bool(re.match(config.SESSION_ID_PATTERN, session_id))

    def _check(self, session_id):
        if not self.is_valid_session_id(session_id):
            raise SessionError(f"Invalid session ID: {session_id!r}")

    def create_session(self, session_id=None):
        """Create a session (a new random ID if none is given) and return its ID."""
        session_id = session_id or f"session_{uuid.uuid4().hex[:12]}"
        self._check(session_id)
        self.storage.setdefault(session_id, [])
        return session_id

    def has_session(self, session_id):
        return session_id in self.storage

    def get_or_create(self, session_id):
        self._check(session_id)
        return self.create_session(session_id)

    def clear(self, session_id):
        """Remove all messages from a session but keep the session."""
        self._check(session_id)
        self.storage[session_id] = []

    def delete_session(self, session_id):
        self.storage.pop(session_id, None)

    # ---- messages --------------------------------------------------------

    def add_message(self, session_id, role, content, sources=None, **metadata):
        """Append one message, then trim the session to the history limit."""
        self._check(session_id)
        if role not in ("user", "assistant"):
            raise ValueError("role must be 'user' or 'assistant'.")
        message = {"role": role, "content": content, "sources": list(sources or [])}
        message.update(metadata)
        self.storage.setdefault(session_id, []).append(message)
        self._trim(session_id)

    def add_turn(self, session_id, question, answer, sources=None, question_metadata=None):
        """Store a question and its answer as one pair."""
        self.add_message(session_id, "user", question, **(question_metadata or {}))
        self.add_message(session_id, "assistant", answer, sources=sources)

    def _trim(self, session_id):
        limit = self.max_turns * 2
        messages = self.storage[session_id]
        if len(messages) > limit:
            del messages[: len(messages) - limit]

    def get_history(self, session_id):
        """All stored messages of a session (copies, oldest first). Missing session -> []."""
        self._check(session_id)
        return copy.deepcopy(self.storage.get(session_id, []))

    def get_recent_history(self, session_id, max_turns=None):
        """The last max_turns question-answer pairs (2 * max_turns messages)."""
        limit = (max_turns or self.max_turns) * 2
        return self.get_history(session_id)[-limit:]
