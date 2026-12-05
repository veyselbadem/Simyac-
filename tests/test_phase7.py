"""Phase 7 testleri: Model config ve Web arayüzü."""

import tomllib


def test_config_four_profiles():
    """config/simyaci.toml içinde 4 profilin doğrulaması."""
    with open("simyaci/config/simyaci.toml", "rb") as f:
        cfg = tomllib.load(f)
    models = cfg["models"]
    assert "orchestrator" in models
    assert "coder" in models
    assert "reflex" in models
    assert "image" in models


def test_config_profiles_have_required_fields():
    """Her model profilinin gerekli alanlara sahip olduğunu test et."""
    with open("simyaci/config/simyaci.toml", "rb") as f:
        cfg = tomllib.load(f)
    models = cfg["models"]
    for name, profile in models.items():
        assert "type" in profile, f"{name} eksik type"
        assert "description" in profile, f"{name} eksik description"
        assert "max_tokens" in profile, f"{name} eksik max_tokens"