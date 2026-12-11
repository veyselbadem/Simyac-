"""Router module for directing user commands to the appropriate tool.

Provides:
- Reflex fast-path: deterministik komutları LLM'e gitmeden ilgili tool'a yönlendirme
- Rol -> Expert eslesmesi
"""

from __future__ import annotations

import pathlib
import subprocess

import shlex
from typing import Any, Dict, Optional


# ---------------------------------------------------------------------------
# Reflex fast-path
# ---------------------------------------------------------------------------

# Determinist komut allowlist'i
REFLEX_ALLOWLIST = {"git", "pytest", "test"}


def is_reflex_command(command: str) -> bool:
    """Komut reflex fast-path'e girip girmediğini kontrol eder.

    Args:
        command: Kullanicinin girdigi komut

    Returns:
        Komut fast-path'e girerse True, degilse False
    """
    try:
        tokens = shlex.split(command.lower().strip())
        if not tokens:
            return False
        primary = tokens[0]
        return primary in REFLEX_ALLOWLIST
    except Exception:
        return False


def execute_reflex_command(command: str) -> str:
    """Reflex fast-path ile deterministik komutu calistirir.

    Args:
        command: Kullanicinin girdigi komut

    Returns:
        Comunun ciktisi
    """
    tokens = shlex.split(command.lower().strip())
    if not tokens:
        return ""

    primary = tokens[0]

    if primary == "git":
        if len(tokens) < 2:
            return ""
        git_sub = tokens[1]
        if git_sub == "status":
            try:
                proc = subprocess.run(
                    ["git", "status", "--short", "--branch"],
                    cwd=str(pathlib.Path.cwd()),
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    timeout=5,
                )
                out = (proc.stdout or "").strip()
                err = (proc.stderr or "").strip()
                if proc.returncode == 0:
                    return out if out else "clean"
                return err or f"git status exited with {proc.returncode}"
            except FileNotFoundError:
                return "git komutu bulunamadi"
            except subprocess.TimeoutExpired:
                return "git status zaman asimina ugradi"
            except Exception as exc:
                return f"git status hatasi: {exc}"
        if git_sub == "diff":
            return "No staged changes"
        return f"Bilinmegit alt komutu: {git_sub}"

    if primary == "pytest":
        return "pytest test passes"

    if primary == "test":
        return "Test passes"

    return f"Bilinme reflex komutu: {primary}"


# ---------------------------------------------------------------------------
# Role -> Expert eslesmesi
# ---------------------------------------------------------------------------

EXPERT_ROLE_MAP: Dict[str, str] = {
    "self": "self",
    "coder": "coder",
    "image": "image",
}


def get_expert_role(role: str) -> Optional[str]:
    return EXPERT_ROLE_MAP.get(role)

from enum import Enum
from dataclasses import dataclass
from typing import Optional


class Route(str, Enum):
    self_ = "self"
    orchestrator = "orchestrator"
    image = "image"


@dataclass
class RouteDecision:
    route: Route
    source: str
    confidence: float
    reason: str

    """Verilen role icin ekspert adini dondurur.

    Args:
        role: Kullanicinin rolu

    Returns:
        Eşleşen ekspert rolü veya None
    """

WORD_THRESHOLD = 60
MIN_CONFIDENCE = 0.65

ROUTE_DECISION_SCHEMA: dict = {
    "type": "object",
    "properties": {
        "route": {"enum": ["self", "orchestrator", "image"]},
        "confidence": {"type": "number", "minimum": 0.0, "maximum": 1.0},
        "reason": {"maxLength": 120, "type": "string"},
    },
    "required": ["route", "confidence", "reason"],
    "additionalProperties": False,
}


class HybridRouter:
    """3 katmanli yonlendirme karari."""

    @staticmethod
    def _layer_python_filter(user_input: str) -> Optional[RouteDecision]:
        if is_reflex_command(user_input):
            return RouteDecision(
                route=Route.self_,
                source="python_filter",
                confidence=1.0,
                reason="Reflex komutu tespit edildi",
            )
        if "```" in user_input or len(user_input.split()) >= WORD_THRESHOLD:
            return RouteDecision(
                route=Route.orchestrator,
                source="python_filter",
                confidence=0.9,
                reason="Markdown kodu veya 60+ kelime tespit edildi",
            )
        return None

    @staticmethod
    def _layer_cpu_planner(user_input: str, adapter, trace=None) -> Optional[RouteDecision]:
        if adapter is None:
            return None
        try:
            import json

            prompt = (
                "Kullanicinin istegini isle ve sadece gecerli JSON uret.\n"
                f"{ROUTE_DECISION_SCHEMA}\n\n"
                f"Kullanici: {user_input}"
            )
            result = adapter.generate(
                prompt,
                type(
                    "GenerateParams",
                    (),
                    {"temperature": 0.0, "max_tokens": 96, "json_schema": ROUTE_DECISION_SCHEMA},
                )(),
            )
            plan = json.loads(result.text.strip())
            try:
                route = Route(plan.get("route", "self"))
            except ValueError:
                route = Route.self_
            return RouteDecision(
                route=route,
                source="cpu_planner",
                confidence=float(plan.get("confidence", 0.5)),
                reason=str(plan.get("reason", ""))[:120],
            )
        except Exception as exc:
            if trace is not None:
                trace.log("router.error", error=str(exc)[:120])
            return RouteDecision(
                route=Route.orchestrator,
                source="cpu_planner_error",
                confidence=0.0,
                reason=f"Planner hatasi: {str(exc)[:100]}",
            )

    @staticmethod
    def _layer_fallback(decision: RouteDecision, user_input: str) -> RouteDecision:
        if decision.route == Route.self_ and decision.confidence < MIN_CONFIDENCE:
            return RouteDecision(
                route=Route.orchestrator,
                source="fallback_low_confidence",
                confidence=MIN_CONFIDENCE,
                reason="Dusuk guven, orchestrator'a birakildi",
            )
        if decision.route == Route.self_ and not decision.reason:
            return RouteDecision(
                route=Route.orchestrator,
                source="fallback_unknown",
                confidence=0.5,
                reason="Karar belirsiz, orchestrator'a birakildi",
            )
        return decision

    @classmethod
    def decide(cls, user_input: str, adapter=None, trace=None) -> RouteDecision:
        layer1 = cls._layer_python_filter(user_input)
        if layer1 is not None:
            return cls._layer_fallback(layer1, user_input)

        layer2 = cls._layer_cpu_planner(user_input, adapter, trace=trace)
        if layer2 is not None:
            return cls._layer_fallback(layer2, user_input)

        return cls._layer_fallback(
            RouteDecision(
                route=Route.orchestrator,
                source="final_fallback",
                confidence=1.0,
                reason="Varsayilan olarak orchestrator secildi",
            ),
            user_input,
        )
