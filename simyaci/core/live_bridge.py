import tomllib
from pathlib import Path

class LiveBridge:
    def __init__(self, config_path: str | Path = "simyaci/config/simyaci.toml"):
        self.config_path = Path(config_path)
        self.profiles: dict = {}
        self.mode: str = "mock"
        self.load()

    def load(self) -> None:
        if self.config_path.exists():
            data = tomllib.loads(self.config_path.read_text(encoding="utf-8"))
            self.profiles = data.get("models", data)
        orch = self.profiles.get("orchestrator", {})
        model_path = orch.get("path") or orch.get("model_path")
        if model_path and Path(model_path).exists():
            self.mode = "live"
        else:
            self.mode = "mock"

    def health_summary(self) -> dict:
        return {
            "model_mode": self.mode,
            "profiles_loaded": list(self.profiles.keys()),
            "config_exists": self.config_path.exists(),
        }
