"""Configuration schema using Pydantic."""

from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field


class ProviderConfig(BaseModel):
    """Configuration for a single LLM provider."""
    api_key: str = ""
    api_base: str = ""


class ProvidersConfig(BaseModel):
    """All LLM provider configurations."""
    openrouter: ProviderConfig = Field(default_factory=ProviderConfig)
    anthropic: ProviderConfig = Field(default_factory=ProviderConfig)
    openai: ProviderConfig = Field(default_factory=ProviderConfig)
    gemini: ProviderConfig = Field(default_factory=ProviderConfig)
    ollama: ProviderConfig = Field(default_factory=lambda: ProviderConfig(api_base="http://localhost:11434"))
    vllm: ProviderConfig = Field(default_factory=ProviderConfig)


class AgentDefaults(BaseModel):
    """Default agent settings."""
    model: str = "gpt-oss:20b-cloud"
    max_tool_iterations: int = 20


class AgentsConfig(BaseModel):
    """Agent configuration."""
    defaults: AgentDefaults = Field(default_factory=AgentDefaults)


class WebSearchConfig(BaseModel):
    """Web search configuration."""
    api_key: str = ""  # Brave Search API key


class WebConfig(BaseModel):
    """Web tools configuration."""
    search: WebSearchConfig = Field(default_factory=WebSearchConfig)


class SpotifyConfig(BaseModel):
    """Spotify configuration."""

    client_id: str = ""
    client_secret: str = ""
    redirect_uri: str = "http://localhost:8888/callback"


class VoiceConfig(BaseModel):
    """Voice configuration."""

    enabled: bool = False
    wake_word: str = "Bro"
    stt_model: str = "base"
    tts_enabled: bool = True
    port: int = 7860


class ToolsConfig(BaseModel):
    """Tools configuration."""
    web: WebConfig = Field(default_factory=WebConfig)
    spotify: SpotifyConfig = Field(default_factory=SpotifyConfig)


class Config(BaseModel):
    """Main configuration."""
    
    providers: ProvidersConfig = Field(default_factory=ProvidersConfig)
    agents: AgentsConfig = Field(default_factory=AgentsConfig)
    tools: ToolsConfig = Field(default_factory=ToolsConfig)
    voice: VoiceConfig = Field(default_factory=VoiceConfig)
    workspace: str = "~/.nanobot/workspace"
    
    @property
    def workspace_path(self) -> Path:
        """Get the workspace path as a Path object."""
        return Path(self.workspace).expanduser()
    
    def get_api_key(self) -> str | None:
        """Get the API key based on model configuration."""
        model = self.agents.defaults.model.lower()
        
        # Check Ollama first (doesn't need API key)
        if self.providers.ollama.api_base:
            return "ollama"  # Dummy key for ollama
        
        # Check providers in order of preference
        if self.providers.openrouter.api_key:
            return self.providers.openrouter.api_key
        if "anthropic" in model or "claude" in model:
            return self.providers.anthropic.api_key or None
        if "openai" in model or "gpt" in model:
            return self.providers.openai.api_key or None
        if "gemini" in model:
            return self.providers.gemini.api_key or None
        if self.providers.vllm.api_key:
            return self.providers.vllm.api_key
        
        return None
    
    def get_api_base(self) -> str | None:
        """Get the API base URL if using custom endpoint."""
        if self.providers.vllm.api_base:
            return self.providers.vllm.api_base
        if self.providers.ollama.api_base:
            return self.providers.ollama.api_base
        return None
