import sys
sys.path.insert(0, "c:\\Simyaci")

from simyaci.core.live_bridge import LiveBridge, _load_models_config

# Test the config loader
profiles = _load_models_config()
print("Profiles from _load_models_config:")
for key, val in profiles.items():
    type_val = val.get("type", "")
    starts_live = type_val.startswith("live")
    print(f"  {key}: type={type_val}, starts_with_live={starts_live}")

# Test LiveBridge
lb = LiveBridge()
print("\nLiveBridge mode:", lb.mode)
result = lb.chat("Merhaba")
print("Chat result:", result)
print("Mode is live:", result.get("mode") == "live")