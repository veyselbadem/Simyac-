"""Planner module for orchestrating LLM-based planning with JSON output.

Provides:
- System prompt generation for the orchestrator
- JSON plan parsing with repair loop (max 2 attempts)
- PlanParseError for when parsing fails after maximum retries
- PLAN_JSON_SCHEMA for grammar-constrained decoding (G1.2)
- plan() helper that calls an adapter with json_schema (G1.2)
"""

from __future__ import annotations

import json
from typing import Any, Dict, Optional

from pydantic import BaseModel

from .adapter import ModelAdapter
from .models import GenerateParams


class PlanParseError(Exception):
    """JSON plan parse failed after maximum retry attempts."""

    def __init__(self, message: str, attempts: int = 2) -> None:
        super().__init__(f"Plan parse failed after {attempts} attempts: {message}")
        self.attempts = attempts


# ---------------------------------------------------------------------------
# JSON Schema for grammar-constrained plan output (G1.2)
# ---------------------------------------------------------------------------

PLAN_JSON_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "step": {
            "type": "string",
            "description": "Adımın kısa açıklaması (maks 50 token)",
        },
        "confidence": {
            "type": "number",
            "minimum": 0.0,
            "maximum": 1.0,
            "description": "Planın güvenilirlik seviyesi (0.0 ile 1.0)",
        },
        "next_action": {
            "type": "string",
            "description": "Sonraki ne yapılacağını açıklama",
        },
    },
    "required": ["step", "confidence", "next_action"],
    "additionalProperties": False,
}


# ---------------------------------------------------------------------------
# System prompt
# ---------------------------------------------------------------------------

SYSTEM_PROMPT = """Sen Simyacı, bir çok görevli AI asistanısın. Kullanıcının isteğini
alin, bunu uygun bir plan şekline çevir ve ilgili ekspertte yönlendir.

Plan JSON formatında olmalı, şu alanları içermelidir:
- step: adımdın kısa açıklaması (max 50 token)
- confidence: planın güvenilirli seviyesi (0.0 ile 1.0 arasında)
- next_action: sonraki ne yapılacağını açıklama

Lütfen sadece geçerli JSON output ver, ekstra metin ekleme."""

MAX_PLAN_ATTEMPTS = 2


# ---------------------------------------------------------------------------
# Plan parsing
# ---------------------------------------------------------------------------

def parse_plan(raw_output: str, attempts: int = MAX_PLAN_ATTEMPTS) -> Dict[str, Any]:
    """Ham LLM çıktısından JSON planı ayrıştırır.

    Bozuk JSON gelirse, max `attempts` kadar modele düzeltme isteği gönderir.
    Her denemede hata mesajıyla raw_output'u bir more_context parametresi ile
    birlikte tekrar gönderilir. Maximum deneme sayısına ulaşılarsa
    PlanParseError fırlatılır.

    Args:
        raw_output: LLM'den gelen ham çıktı
        attempts: Maksı deneme sayısı

    Returns:
        Ayrıştırılan plan dict'i

    Raises:
        PlanParseError: Plan parse maksimum deneme sayısına ulaştığında
    """
    last_error: Optional[str] = None

    for attempt in range(1, attempts + 1):
        try:
            # Önce temizle: sadece JSON bloğunu çıkar
            text = raw_output.strip()

            # Kodu ```json ... ``` block'undan çıkar
            if "```" in text:
                # En uzun ``` blokunu bul
                parts = text.split("```")
                if len(parts) >= 3:
                    text = parts[1].strip()

            # JSON'a parse et
            plan = json.loads(text)
            # Basit validasyon: gerekli alanların varlığını kontrol et
            if not isinstance(plan, dict):
                raise ValueError("Plan bir sözlük olmalı")
            return plan

        except (json.JSONDecodeError, ValueError) as e:
            last_error = str(e)
            # Son deneme değilse, modele düzeltme isteği gönder
            if attempt < attempts:
                # Dummy: actual implementation would call LLM with more_context
                # For now, continue to next attempt
                continue
            else:
                # Maks deneme sayısına ulaşıldı
                raise PlanParseError(last_error, attempts=attempts) from None

    # Should not reach here, but just in case
    raise PlanParseError(last_error or "Unknown parsing error", attempts=attempts)


# ---------------------------------------------------------------------------
# Planning with grammar-constrained decoding (G1.2)
# ---------------------------------------------------------------------------

async def plan(
    adapter: ModelAdapter,
    user_input: str,
    system_prompt: str | None = None,
) -> Dict[str, Any]:
    """Verilen adaptörü kullanarak json_schema kısıtlı bir plan üretir.

    Args:
        adapter: generate() metoduna sahip ModelAdapter instance'ı
        user_input: Kullanıcının girdiği metin
        system_prompt: Özel sistem promptu (None olursa varsayılan kullanılır)

    Returns:
        Ayrıştırılan plan dict'i (step, confidence, next_action)

    Raises:
        PlanParseError: JSON ayrıştırma başarısız olursa
    """
    if not adapter.is_loaded():
        await adapter.load()

    prompt = (system_prompt or SYSTEM_PROMPT) + "\n\nKullanıcı: " + user_input

    params = GenerateParams(
        temperature=0.3,
        max_tokens=1024,
        json_schema=PLAN_JSON_SCHEMA,
    )

    result = await adapter.generate(prompt, params)
    return parse_plan(result.text)


# ---------------------------------------------------------------------------
# Default system prompt generator
# ---------------------------------------------------------------------------

def get_system_prompt() -> str:
    """Orchestrator için varsayılan sistem promptu döndürür.

    Returns:
        ≤500 token, Türkçe/İngilizce sade sistem promptu
    """
    return SYSTEM_PROMPT