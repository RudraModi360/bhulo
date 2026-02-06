"""Ollama provider implementation."""

import json
from typing import Any

import httpx
from loguru import logger

from nanobot_core.providers.base import LLMProvider, LLMResponse, ToolCallRequest


class OllamaProvider(LLMProvider):
    """
    LLM provider for Ollama (native implementation).
    """
    
    def __init__(
        self, 
        api_base: str = "http://localhost:11434",
        default_model: str = "gpt-oss:20b-cloud"
    ):
        super().__init__(api_base=api_base)
        self.default_model = default_model
        self.client = httpx.AsyncClient(base_url=api_base, timeout=120.0)
    
    async def chat(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        model: str | None = None,
        max_tokens: int = 4096,  # Ollama doesn't always strictly respect this in options
        temperature: float = 0.7,
    ) -> LLMResponse:
        """Send a chat completion request via Ollama API."""
        model = model or self.default_model
        
        # Convert tools to Ollama format if needed
        # Ollama supports OpenAI-compatible 'tools' parameter now
        
        payload = {
            "model": model,
            "messages": messages,
            "stream": False,
            "options": {
                "temperature": temperature,
                "num_predict": max_tokens,
            }
        }
        
        if tools:
            # Ensure tools are pure JSON serializable
            import json
            payload["tools"] = json.loads(json.dumps(tools))
            payload["stream"] = False # Tools require stream=False
            
        try:
            logger.debug(f"Calling Ollama: {model}")
            # Filter out None values from tool parameters to be safe
            if "tools" in payload:
                # logger.debug(f"Tools payload: {json.dumps(payload['tools'])}")
                pass
                
            async with httpx.AsyncClient(base_url=self.api_base, timeout=120.0) as client:
                # logger.debug(f"Full payload: {json.dumps(payload)}")
                response = await client.post("/api/chat", json=payload)
                
                if response.status_code != 200:
                    logger.error(f"Ollama Error {response.status_code}: {response.text}")
                    return LLMResponse(
                        content=f"Error from Ollama ({response.status_code}): {response.text}",
                        finish_reason="error"
                    )
                    
                data = response.json()
                return self._parse_response(data)
            
        except httpx.HTTPError as e:
            logger.error(f"Ollama API Error: {e}")
            return LLMResponse(
                content=f"Error calling Ollama: {str(e)}",
                finish_reason="error",
            )
        except Exception as e:
            logger.error(f"Unexpected Error: {e}")
            return LLMResponse(
                content=f"Unexpected error: {str(e)}",
                finish_reason="error",
            )
    
    def _parse_response(self, data: dict[str, Any]) -> LLMResponse:
        """Parse Ollama response."""
        message = data.get("message", {})
        content = message.get("content", "")
        
        tool_calls = []
        if "tool_calls" in message:
            for tc in message["tool_calls"]:
                function = tc.get("function", {})
                
                # Ollama returns arguments as a dict already usually, but let's be safe
                args = function.get("arguments", {})
                if isinstance(args, str):
                    try:
                        args = json.loads(args)
                    except json.JSONDecodeError:
                        pass
                
                tool_calls.append(ToolCallRequest(
                    id=tc.get("id", "call_" + function.get("name", "unknown")),
                    name=function.get("name"),
                    arguments=args
                ))
        
        return LLMResponse(
            content=content,
            tool_calls=tool_calls,
            finish_reason=data.get("done_reason", "stop"),
            usage={
                "prompt_tokens": data.get("prompt_eval_count", 0),
                "completion_tokens": data.get("eval_count", 0),
                "total_tokens": data.get("prompt_eval_count", 0) + data.get("eval_count", 0)
            }
        )
    
    def get_default_model(self) -> str:
        return self.default_model
