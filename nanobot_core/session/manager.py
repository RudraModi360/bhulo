"""Session manager for conversation history."""

import json
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any


@dataclass
class Session:
    """A conversation session."""
    
    key: str
    messages: list[dict[str, str]] = field(default_factory=list)
    created_at: datetime = field(default_factory=datetime.now)
    updated_at: datetime = field(default_factory=datetime.now)
    
    def add_message(self, role: str, content: str) -> None:
        """Add a message to the session."""
        self.messages.append({"role": role, "content": content})
        self.updated_at = datetime.now()
    
    def get_history(self, max_messages: int = 20) -> list[dict[str, Any]]:
        """Get recent messages for LLM context."""
        return self.messages[-max_messages:]
    
    def clear(self) -> None:
        """Clear all messages."""
        self.messages = []
        self.updated_at = datetime.now()


class SessionManager:
    """Manages conversation sessions with persistence."""
    
    def __init__(self, workspace: Path):
        self.workspace = workspace
        self.sessions_dir = workspace / ".sessions"
        self.sessions_dir.mkdir(parents=True, exist_ok=True)
        self._cache: dict[str, Session] = {}
    
    def _session_path(self, key: str) -> Path:
        """Get the file path for a session."""
        safe_key = key.replace("/", "_").replace(":", "_")
        return self.sessions_dir / f"{safe_key}.json"
    
    def get_or_create(self, key: str) -> Session:
        """Get an existing session or create a new one."""
        if key in self._cache:
            return self._cache[key]
        
        session_path = self._session_path(key)
        
        if session_path.exists():
            try:
                data = json.loads(session_path.read_text())
                session = Session(
                    key=key,
                    messages=data.get("messages", []),
                    created_at=datetime.fromisoformat(data.get("created_at", datetime.now().isoformat())),
                    updated_at=datetime.fromisoformat(data.get("updated_at", datetime.now().isoformat())),
                )
            except Exception:
                session = Session(key=key)
        else:
            session = Session(key=key)
        
        self._cache[key] = session
        return session
    
    def save(self, session: Session) -> None:
        """Save a session to disk."""
        session_path = self._session_path(session.key)
        data = {
            "key": session.key,
            "messages": session.messages,
            "created_at": session.created_at.isoformat(),
            "updated_at": session.updated_at.isoformat(),
        }
        session_path.write_text(json.dumps(data, indent=2))
    
    def delete(self, key: str) -> None:
        """Delete a session."""
        if key in self._cache:
            del self._cache[key]
        
        session_path = self._session_path(key)
        if session_path.exists():
            session_path.unlink()
    
    def list_sessions(self) -> list[str]:
        """List all session keys."""
        sessions = []
        for path in self.sessions_dir.glob("*.json"):
            try:
                data = json.loads(path.read_text())
                sessions.append(data.get("key", path.stem))
            except Exception:
                sessions.append(path.stem)
        return sessions
