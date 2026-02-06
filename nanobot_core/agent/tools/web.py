"""Web tools for searching and fetching content."""

from typing import Any
from urllib.parse import quote_plus

import httpx

from nanobot_core.agent.tools.base import Tool


class WebSearchTool(Tool):
    """Search the web using DuckDuckGo."""
    
    def __init__(self, api_key: str | None = None):
        # api_key is for Brave Search (optional)
        self.api_key = api_key
    
    @property
    def name(self) -> str:
        return "web_search"
    
    @property
    def description(self) -> str:
        return "Search the web for information. Returns top search results."
    
    @property
    def parameters(self) -> dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "Search query"
                }
            },
            "required": ["query"]
        }
    
    async def execute(self, query: str, **kwargs) -> str:
        import os
        google_key = os.environ.get("GOOGLE_API_KEY")
        google_cx = os.environ.get("GOOGLE_CX")
        
        if google_key and google_cx:
            return await self._google_search(query, google_key, google_cx)
            
        if self.api_key:
            return await self._brave_search(query)
            
        return await self._duckduckgo_search(query)
    
    async def _google_search(self, query: str, api_key: str, cx: str) -> str:
        """Search using Google Custom Search JSON API."""
        try:
            async with httpx.AsyncClient() as client:
                response = await client.get(
                    "https://customsearch.googleapis.com/customsearch/v1",
                    params={
                        "key": api_key,
                        "cx": cx,
                        "q": query,
                        "num": 5
                    },
                    timeout=10.0
                )
                response.raise_for_status()
                data = response.json()
            
            results = []
            for item in data.get("items", []):
                title = item.get("title", "")
                link = item.get("link", "")
                snippet = item.get("snippet", "")
                results.append(f"**{title}**\n{link}\n{snippet}")
            
            return "\n\n".join(results) if results else "No results found"
        except Exception as e:
            return f"Google Search error: {str(e)}"

    async def _brave_search(self, query: str) -> str:
        """Search using Brave Search API."""
        try:
            async with httpx.AsyncClient() as client:
                response = await client.get(
                    "https://api.search.brave.com/res/v1/web/search",
                    params={"q": query, "count": 5},
                    headers={"X-Subscription-Token": self.api_key},
                    timeout=10.0
                )
                response.raise_for_status()
                data = response.json()
            
            results = []
            for item in data.get("web", {}).get("results", [])[:5]:
                title = item.get("title", "")
                url = item.get("url", "")
                desc = item.get("description", "")
                results.append(f"**{title}**\n{url}\n{desc}")
            
            return "\n\n".join(results) if results else "No results found"
        except Exception as e:
            return f"Search error: {str(e)}"
    
    async def _duckduckgo_search(self, query: str) -> str:
        """Search using DuckDuckGo HTML (no API key needed)."""
        try:
            async with httpx.AsyncClient() as client:
                response = await client.get(
                    f"https://html.duckduckgo.com/html/?q={quote_plus(query)}",
                    headers={"User-Agent": "Mozilla/5.0"},
                    timeout=10.0
                )
                response.raise_for_status()
            
            # Simple extraction of results
            html = response.text
            results = []
            
            # Extract result snippets (simplified parsing)
            import re
            for match in re.finditer(r'<a class="result__a"[^>]*href="([^"]*)"[^>]*>([^<]*)</a>', html):
                url = match.group(1)
                title = match.group(2).strip()
                if url and title:
                    results.append(f"**{title}**\n{url}")
                if len(results) >= 5:
                    break
            
            return "\n\n".join(results) if results else "No results found"
        except Exception as e:
            return f"Search error: {str(e)}"


class WebFetchTool(Tool):
    """Fetch and extract content from a URL."""
    
    @property
    def name(self) -> str:
        return "web_fetch"
    
    @property
    def description(self) -> str:
        return "Fetch content from a URL and extract the main text."
    
    @property
    def parameters(self) -> dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "url": {
                    "type": "string",
                    "description": "URL to fetch"
                }
            },
            "required": ["url"]
        }
    
    async def execute(self, url: str, **kwargs) -> str:
        try:
            async with httpx.AsyncClient(follow_redirects=True) as client:
                response = await client.get(
                    url,
                    headers={"User-Agent": "Mozilla/5.0 (compatible; nanobot/1.0)"},
                    timeout=15.0
                )
                response.raise_for_status()
            
            content_type = response.headers.get("content-type", "")
            
            if "text/html" in content_type:
                # Try readability extraction
                try:
                    from readability import Document
                    doc = Document(response.text)
                    text = doc.summary()
                    # Strip HTML tags
                    import re
                    text = re.sub(r'<[^>]+>', '', text)
                    text = re.sub(r'\s+', ' ', text).strip()
                except ImportError:
                    # Fallback: simple tag stripping
                    import re
                    text = re.sub(r'<script[^>]*>.*?</script>', '', response.text, flags=re.DOTALL)
                    text = re.sub(r'<style[^>]*>.*?</style>', '', text, flags=re.DOTALL)
                    text = re.sub(r'<[^>]+>', ' ', text)
                    text = re.sub(r'\s+', ' ', text).strip()
            else:
                text = response.text
            
            # Truncate if too long
            if len(text) > 8000:
                text = text[:8000] + "\n\n[... content truncated ...]"
            
            return text if text else "No content extracted"
            
        except Exception as e:
            return f"Fetch error: {str(e)}"
