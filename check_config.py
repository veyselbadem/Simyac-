import tomllib

with open("c:/Simyaci/simyaci/config/simyaci.toml", "rb") as f:
    d = tomllib.load(f)

models = d.get("models", {})
print("Models dict:", models)
for key, val in models.items():
    print(f"  {key}: type={val.get('type')}, description={val.get('description')}")