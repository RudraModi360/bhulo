"""Agent loop: the core processing engine."""

import asyncio
import json
from pathlib import Path
from typing import Any

from loguru import logger

from nanobot_core.providers.base import LLMProvider
from nanobot_core.agent.context import ContextBuilder
from nanobot_core.agent.tools.registry import ToolRegistry
from nanobot_core.agent.tools.filesystem import ReadFileTool, WriteFileTool, EditFileTool, ListDirTool
from nanobot_core.agent.tools.shell import ExecTool
from nanobot_core.agent.tools.web import WebSearchTool, WebFetchTool
from nanobot_core.agent.tools.cron import CronListTool, CronAddTool, CronRemoveTool, CronEnableTool
from nanobot_core.agent.tools.notification import NotificationTool
from nanobot_core.agent.tools.spotify import SpotifyTool
from nanobot_core.session.manager import SessionManager


class AgentLoop:
    """
    The agent loop is the core processing engine.
    
    It:
    1. Builds context with history, memory
    2. Calls the LLM
    3. Executes tool calls
    4. Returns response
    """
    
    def __init__(
        self,
        provider: LLMProvider,
        workspace: Path,
        model: str | None = None,
        max_iterations: int = 20,
        brave_api_key: str | None = None
    ):
        self.provider = provider
        self.workspace = workspace
        self.model = model or provider.get_default_model()
        self.max_iterations = max_iterations
        self.brave_api_key = brave_api_key
        
        self.context = ContextBuilder(workspace)
        self.sessions = SessionManager(workspace)
        self.tools = ToolRegistry()
        
        self._register_default_tools()
    
    def _register_default_tools(self) -> None:
        """Register the default set of tools."""
        # File tools
        self.tools.register(ReadFileTool())
        self.tools.register(WriteFileTool())
        self.tools.register(EditFileTool())
        self.tools.register(ListDirTool())
        
        # Shell tool
        self.tools.register(ExecTool(working_dir=str(self.workspace)))
        
        # Spotify tool
        self.tools.register(SpotifyTool())
        
        # Web tools
        self.tools.register(WebSearchTool(api_key=self.brave_api_key))
        self.tools.register(WebFetchTool())

        # Cron tools
        self.tools.register(CronListTool())
        self.tools.register(CronAddTool())
        self.tools.register(CronRemoveTool())
        self.tools.register(CronEnableTool())
        
        # Notification tool
        self.tools.register(NotificationTool())
    
    async def process(self, content: str, session_key: str = "default", system_override: str | None = None) -> str:
        """
        Process a message and return the response.
        
        Args:
            content: The message content.
            session_key: Session identifier for history.
            system_override: Optional system prompt to use.
        
        Returns:
            The agent's response.
        """
        logger.info(f"Processing message: {content[:50]}...")
        
        # Get or create session
        session = self.sessions.get_or_create(session_key)
        
        # Build initial messages
        messages = self.context.build_messages(
            history=session.get_history(),
            current_message=content,
            system_override=system_override,
        )
        
        # Agent loop
        iteration = 0
        final_content = None
        
        while iteration < self.max_iterations:
            iteration += 1
            logger.debug(f"Iteration {iteration}/{self.max_iterations}")
            
            # Call LLM
            response = await self.provider.chat(
                messages=messages,
                tools=self.tools.get_definitions(),
                model=self.model
            )
            
            # Handle tool calls
            if response.has_tool_calls:
                # Add assistant message with tool calls
                tool_call_dicts = [
                    {
                        "id": tc.id,
                        "type": "function",
                        "function": {
                            "name": tc.name,
                            "arguments": tc.arguments
                        }
                    }
                    for tc in response.tool_calls
                ]
                messages = self.context.add_assistant_message(
                    messages, response.content, tool_call_dicts
                )
                
                # Execute tools
                for tool_call in response.tool_calls:
                    args_str = json.dumps(tool_call.arguments)
                    logger.info(f"Executing tool: {tool_call.name}({args_str[:100]}...)")
                    result = await self.tools.execute(tool_call.name, tool_call.arguments)
                    logger.debug(f"Tool result: {result[:200]}...")
                    messages = self.context.add_tool_result(
                        messages, tool_call.id, tool_call.name, result
                    )
            else:
                # No tool calls, we're done
                final_content = response.content
                break
        
        if final_content is None:
            final_content = "I've completed processing but have no response to give."
        
        # Save to session
        session.add_message("user", content)
        session.add_message("assistant", final_content)
        self.sessions.save(session)
        
        return final_content
