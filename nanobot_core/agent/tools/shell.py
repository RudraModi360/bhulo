"""Shell execution tool."""

import asyncio
import subprocess
from typing import Any

from nanobot_core.agent.tools.base import Tool


class ExecTool(Tool):
    """Execute shell commands."""
    
    def __init__(self, working_dir: str | None = None, timeout: int = 60):
        self.working_dir = working_dir
        self.timeout = timeout
    
    @property
    def name(self) -> str:
        return "exec"
    
    @property
    def description(self) -> str:
        return f"Execute a shell command. Timeout: {self.timeout}s. Output truncated at 10KB."
    
    @property
    def parameters(self) -> dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "command": {
                    "type": "string",
                    "description": "The shell command to execute"
                },
                "working_dir": {
                    "type": "string",
                    "description": "Working directory for the command (optional)"
                }
            },
            "required": ["command"]
        }
    
    async def execute(self, command: str, working_dir: str | None = None, **kwargs) -> str:
        cwd = working_dir or self.working_dir
        
        try:
            # Run command with timeout
            process = await asyncio.create_subprocess_shell(
                command,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                cwd=cwd
            )
            
            try:
                stdout, stderr = await asyncio.wait_for(
                    process.communicate(),
                    timeout=self.timeout
                )
            except asyncio.TimeoutError:
                process.kill()
                return f"Error: Command timed out after {self.timeout}s"
            
            output_parts = []
            
            if stdout:
                stdout_text = stdout.decode("utf-8", errors="replace")
                if len(stdout_text) > 10000:
                    stdout_text = stdout_text[:10000] + "\n[... output truncated ...]"
                output_parts.append(stdout_text)
            
            if stderr:
                stderr_text = stderr.decode("utf-8", errors="replace")
                if stderr_text.strip():
                    output_parts.append(f"[stderr]\n{stderr_text}")
            
            if process.returncode != 0:
                output_parts.append(f"\n[exit code: {process.returncode}]")
            
            return "\n".join(output_parts) if output_parts else "(no output)"
            
        except Exception as e:
            return f"Error executing command: {str(e)}"
