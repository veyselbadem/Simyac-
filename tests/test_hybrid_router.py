from simyaci.core.router import HybridRouter, Route, RouteDecision


class _BrokenAdapter:
    def generate(self, *args, **kwargs):
        raise RuntimeError("adapter down")


def test_long_text_routes_to_orchestrator():
    long_input = " ".join(["kelime"] * 65)
    decision = HybridRouter.decide(long_input)
    assert decision.route == Route.orchestrator
    assert decision.source == "python_filter"


def test_code_block_routes_to_orchestrator():
    decision = HybridRouter.decide("Bunu düzelt:\n```python\nprint(1)\n```")
    assert decision.route == Route.orchestrator
    assert decision.source == "python_filter"


def test_low_confidence_self_falls_to_orchestrator():
    decision = RouteDecision(route=Route.self_, source="test", confidence=0.5, reason="low")
    fallback = HybridRouter._layer_fallback(decision, "test")
    assert fallback.route == Route.orchestrator


def test_adapter_error_falls_to_orchestrator():
    decision = HybridRouter.decide("kısa bir soru", adapter=_BrokenAdapter())
    assert decision.route == Route.orchestrator
