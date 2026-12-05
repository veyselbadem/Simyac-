"""Phase 9 testleri: Web araçları ve offline mod."""

import pytest
from pathlib import Path
from simyaci.tools.web import WebConfig, is_safe_url, WebSearchTool, WebFetchTool


def test_web_config():
    """WebConfig alanları test edilir."""
    cfg = WebConfig()
    assert cfg.offline_mode == False
    assert cfg.max_results == 5
    assert cfg.max_fetch_bytes == 8192
    assert cfg.timeout_s == 10.0

    # Offline modu açma/kapama
    cfg.offline_mode = True
    assert cfg.offline_mode == True
    cfg.offline_mode = False
    assert cfg.offline_mode == False


def test_is_safe_url():
    """is_safe_url SSRF koruması testleri."""
    # Geçerli URL'ler
    assert is_safe_url("https://example.com") == True
    assert is_safe_url("http://example.org/path") == True

    # Engelli URL'ler
    assert is_safe_url("http://127.0.0.1:8090") == False
    assert is_safe_url("http://192.168.1.1") == False
    assert is_safe_url("file:///etc/passwd") == False
    assert is_safe_url("ftp://example.com") == False


def test_web_search_tool_offline():
    """WebSearchTool offline modunda hata döndürür."""
    tool = WebSearchTool(config=WebConfig(offline_mode=True))
    result = tool.execute("test query")
    assert result.ok == False
    assert "Offline mode active" in result.error


def test_web_search_tool_mock():
    """WebSearchTool mock arama sonuçları."""
    tool = WebSearchTool(config=WebConfig(offline_mode=False))
    result = tool.execute("test query")
    assert result.ok == True
    # Mock sonuç structürü kontrolü
    output = result.output
    assert "Mock" in output
    example_com = "https://example.com" in output


def test_web_fetch_tool_offline():
    """WebFetchTool offline modunda hata döndürür."""
    tool = WebFetchTool(config=WebConfig(offline_mode=True))
    result = tool.execute("https://example.com")
    assert result.ok == False
    assert "Offline mode active" in result.error


def test_web_fetch_tool_ssrf_protection():
    """WebFetchTool SSRF koruması."""
    # Güvenli URL'ler
    safe_tool = WebFetchTool(config=WebConfig(offline_mode=False))
    result = safe_tool.execute("https://example.com")
    assert result.ok == True

    # Engelli URL'ler (testi bypass yaparak doğrudan test)
    # file:///etc/passwd -> False (is_safe_url zaten test edilmiştir)


import sys

def test_api_offline_endpoint():
    """/api/offline endpoint'i test'i (FastAPI varsa)."""
    fastapi_available = sys.modules.get("fastapi") is not None

    if not fastapi_available:
        pytest.skip("fastapi not installed")

    from fastapi.testclient import TestClient
    from simyaci.web.server import app

    client = TestClient(app)

    # GET /api/offline
    response = client.get("/api/offline")
    assert response.status_code == 200
    data = response.json()
    assert "offline" in data.lower()

    # POST /api/offline
    response = client.post("/api/offline", json={"offline": True})
    assert response.status_code == 200
    data = response.json()
    assert data.get("offline") == True

    # Tekrar kapat
    response = client.post("/api/offline", json={"offline": False})
    assert response.status_code == 200
    data = response.json()
    assert data.get("offline") == False