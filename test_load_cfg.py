import os
import tomllib

config_path = "c:/Simyaci/simyaci/config/simyaci.toml"
if not os.path.isabs(config_path):
    base_dir = os.path.dirname(os.path.dirname(os.path.abspath("c:\\Simyaci\\simyaci\\core\\live_bridge.py")))
    config_path = os.path.join(base_dir, config_path)

print("Config path:", config_path)
print("Exists:", os.path.exists(config_path))

with open(config_path, "rb") as f:
    data = tomllib.load(f)

models = data.get("models", {})
print("Models:", models)

profiles = {k: v for k, v in models.items()}
print("Profiles:")
for key, val in profiles.items():
    type_val = val.get("type", "")
    starts_live = type_val.startswith("live")
    print(f"  {key}: type={type_val}, starts_with_live={starts_live}")
    
any_live = any(p.get("type", "").startswith("live") for p in profiles.values())
print(f"\nAny live profile: {any_live}")