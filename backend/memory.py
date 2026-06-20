"""
memory.py
Multi-turn conversation memory for the RAG chatbot.
Feature: F07
"""

from collections import defaultdict
from typing import List, Tuple


class ConversationMemory:
    """
    Session-keyed conversation history store.
    Stores the last N (default: 3) question-answer pairs per session.
    """

    def __init__(self, max_turns: int = 3):
        """
        Args:
            max_turns: Maximum number of Q+A turns to remember per session.
        """
        self.max_turns = max_turns
        # Dict mapping session_id → list of (question, answer) tuples
        self._store: dict[str, List[Tuple[str, str]]] = defaultdict(list)

    def add(self, session_id: str, question: str, answer: str) -> None:
        """
        Append a Q+A pair to the session history.
        Automatically trims to keep only the last `max_turns` pairs.

        Args:
            session_id: Unique session identifier (UUID from frontend)
            question: User's question
            answer: Chatbot's answer
        """
        self._store[session_id].append((question, answer))
        # Keep only the most recent N turns
        if len(self._store[session_id]) > self.max_turns:
            self._store[session_id] = self._store[session_id][-self.max_turns:]

    def get(self, session_id: str) -> str:
        """
        Return the formatted conversation history for a session.
        Returns an empty string if no history exists.

        Format:
            Previous conversation:
            Q: <question>
            A: <answer>
            ---

        Args:
            session_id: Unique session identifier

        Returns:
            str: Formatted history string to prepend to Gemini prompt
        """
        history = self._store.get(session_id, [])
        if not history:
            return ""

        lines = ["Previous conversation:"]
        for q, a in history:
            lines.append(f"Q: {q}")
            lines.append(f"A: {a}")
            lines.append("---")
        return "\n".join(lines)

    def clear(self, session_id: str) -> None:
        """
        Clear all conversation history for a given session.

        Args:
            session_id: Session to clear
        """
        if session_id in self._store:
            del self._store[session_id]

    def get_turns(self, session_id: str) -> List[Tuple[str, str]]:
        """
        Return raw list of (question, answer) tuples for a session.

        Args:
            session_id: Session identifier

        Returns:
            List of (question, answer) tuples
        """
        return self._store.get(session_id, [])

    def session_count(self) -> int:
        """Return the number of active sessions."""
        return len(self._store)
