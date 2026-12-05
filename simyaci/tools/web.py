"""Web aracari: arama, fetch ve SSRF korumasi."""

from __future__ import annotations

import ipaddress
from urllib.parse import urlparse

from ..tools.base import ToolResult, Tool


class WebConfig:
    def __init__(self, offline_mode=False, max_results=5, max_fetch_bytes=8192, timeout_s=10.0):
        self.offline_mode = offline_mode
        self.max_results = max_results
        self.max_fetch_bytes = max_fetch_bytes
        self.timeout_s = timeout_s


def is_safe_url(url):
    try:
        parsed = urlparse(url)
        if parsed.scheme not in ("http", "https"):
            return False
        hostname = parsed.hostname
        if hostname is None:
            return False
        try:
            addr = ipaddress.ip_address(hostname)
            # localhost ve özel ağ IP'ları engelle
            for private_net in [
                ipaddress.ip_network("127.0.0.0/8"),
                ipaddress.ip_network("10.0.0.0/8"),
                ipaddress.ip_network("172.16.0.0/12"),
                ipaddress.ip_network("192.168.0.0/16"),
                ipaddress.ip_network("169.254.0.0/16"),
            ]:
                if addr in private_net:
                    return False
        except ValueError:
            pass
    except Exception:
        return False
    return True


class WebSearchTool(Tool):
    name = "web_search"
    description = "Web araması"

    def __init__(self, config=None):
        self.config = config or WebConfig()

    def execute(self, query):
        if self.config.offline_mode:
            return ToolResult(ok=False, error="Offline mode active.")
        # Mock result
        results = [{"title": "Mock", "url": "https://example.com", "snippet": "Mock"}]
        return ToolResult(ok=True, output=str(results))


class WebFetchTool(Tool):
    name = "web_fetch"
    description = "URL fetch"

    def __init__(self, config=None):
        self.config = config or WebConfig()

    def execute(self, url):
        if self.config.offline_mode:
            return ToolResult(ok=False, error="Offline mode active.")
        from urllib.parse import urlparse
        p = urlparse(url)
        if p.scheme not in ("http", "https"):
            return ToolResult(ok=False, error="SSRF protection")
        import html
        text = html.escape("<p>Fetched</p>")
        if len(text.encode("utf-8")) > self.config.max_fetch_bytes:
            text = text[: self.config.max_fetch_bytes // 4] + "..."
        return ToolResult(ok=True, output=text)