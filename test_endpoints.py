import httpx
import json

# Test /v1/chat/completions with messages format
try:
    r = httpx.post(
        'http://127.0.0.1:8088/v1/chat/completions', 
        json={"messages": [{"role": "user", "content": "Merhaba"}]},
        timeout=10.0
    )
    print(f"/v1/chat/completions (messages): status={r.status_code}, body={r.text[:200]}")
except Exception as e:
    print(f"/v1/chat/completions (messages): error={e}")

# Test /v1/completions with prompt format
try:
    r = httpx.post(
        'http://127.0.0.1:8088/v1/completions', 
        json={"prompt": "Merhaba"},
        timeout=10.0
    )
    print(f"/v1/completions (prompt): status={r.status_code}, body={r.text[:200]}")
except Exception as e:
    print(f"/v1/completions (prompt): error={e}")