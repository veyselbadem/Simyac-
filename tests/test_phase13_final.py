from simyaci.core.live_bridge import LiveBridge

def test_live_bridge_fallback():
    bridge = LiveBridge("simyaci/config/simyaci.toml")
    health = bridge.health_summary()
    assert health["model_mode"] in ("live", "mock")
