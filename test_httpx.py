import httpx
import time

time.sleep(1)

# Test health endpoint
try:
    r = httpx.get('http://127.0.0.1:8088/health', timeout=5.0)
    print(f"Health: status={r.status_code}, body={r.text}")
except Exception as e:
    print(f"Health error: {e}")

# Test chat endpoint
try:
    r = httpx.post('http://127.0.0.1:8088/v1/chat', json={"message": "Merhaba"}, timeout=10.0)
    print(f"Chat: status={r.status_code}, body={r.text}")
except Exception as e:
    print(f"Chat error: {e}")