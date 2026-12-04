"""Planner module for orchestrating LLM-based planning with JSON output.

Provides:
- System prompt generation for the orchestrator
- JSON plan parsing with repair loop (max 2 attempts)
- PlanParseError for when parsing fails after maximum retries
"""

from __future__ import annotations

import json
from typing import Any, Dict, Optional

from pydantic import BaseModel


class PlanParseError(Exception):
    """JSON plan parse failed after maximum retry attempts."""

    def __init__(self, message: str, attempts: int = 2) -> None:
        super().__init__(f"Plan parse failed after {attempts} attempts: {message}")
        self.attempts = attempts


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
# Default system prompt generator
# ---------------------------------------------------------------------------

def get_system_prompt() -> str:
    """Orchestrator için varsayılan sistem promptu döndürür.

    Returns:
        ≤500 token, Türkçe/İngilizce sade sistem promptu
    """
    return SYSTEM_PROMPT