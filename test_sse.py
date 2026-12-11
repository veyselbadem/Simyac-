import httpx, json, sys, time

url = "http://127.0.0.1:8091/api/chat/stream"
payload = {"message": "Merhaba, kısaca kendini tanıt.", "session_id": "cline-test"}
counts = {"reasoning": 0, "token": 0, "tool_call": 0, "error": 0, "done": 0, "unknown": 0}
first_tokens = []
errors = []

print(f"POST {url}", flush=True)
t0 = time.time()
try:
    with httpx.stream("POST", url, json=payload,
                      timeout=httpx.Timeout(connect=10.0, read=180.0, write=10.0, pool=10.0)) as r:
        print(f"HTTP {r.status_code}", flush=True)
        if r.status_code != 200:
            print(r.read().decode(errors="replace"), flush=True)
            sys.exit(1)
        for line in r.iter_lines():
            if not line.startswith("data: "):
                continue
            s = line[6:].strip()
            if s == "[DONE]":
                print("[DONE] alındı", flush=True)
                break
            try:
                ev = json.loads(s)
            except json.JSONDecodeError:
                counts["unknown"] += 1
                continue
            t = ev.get("type", "unknown")
            counts[t] = counts.get(t, 0) + 1
            if t == "token" and len(first_tokens) < 20:
                first_tokens.append(ev.get("content", ""))
            if t == "error":
                errors.append(ev.get("content", ""))  # FIX: "content" not "message"
except Exception as e:
    print(f"HATA: {type(e).__name__}: {e}", flush=True)
    sys.exit(2)

elapsed = time.time() - t0
print(f"\n--- SONUÇ ({elapsed:.1f}s) ---", flush=True)
print(f"reasoning: {counts['reasoning']}", flush=True)
print(f"token:     {counts['token']}", flush=True)
print(f"tool_call: {counts['tool_call']}", flush=True)
print(f"error:     {counts['error']}", flush=True)
print(f"done:      {counts['done']}", flush=True)
print(f"unknown:   {counts['unknown']}", flush=True)
if first_tokens:
    print(f"\nİlk token'lar: {''.join(first_tokens)[:200]}", flush=True)
if errors:
    print(f"\nHatalar: {errors}", flush=True)

ok = counts["done"] > 0 and (counts["reasoning"] > 0 or counts["token"] > 0) and counts["error"] == 0
print(f"\nSONUÇ: {'✅ BAŞARILI' if ok else '❌ BAŞARISIZ'}", flush=True)
sys.exit(0 if ok else 3)