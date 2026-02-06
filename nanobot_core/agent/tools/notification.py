"""Notification tool for agent."""

from typing import Any
from nanobot_core.agent.tools.base import Tool
from nanobot_core.utils.notifications import send_window_notification

class NotificationTool(Tool):
    """Tool to send a Windows toast notification."""
    
    @property
    def name(self) -> str:
        return "send_notification"
    
    @property
    def description(self) -> str:
        return "Send a Windows toast notification (popup) to the user."
    
    @property
    def parameters(self) -> dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "title": {
                    "type": "string",
                    "description": "Title of the notification"
                },
                "message": {
                    "type": "string",
                    "description": "Content of the notification"
                }
            },
            "required": ["title", "message"]
        }
    
    async def execute(self, title: str, message: str, **kwargs: Any) -> str:
        if send_window_notification(title, message):
            return f"Notification '{title}' sent successfully."
        return "Failed to send notification."
