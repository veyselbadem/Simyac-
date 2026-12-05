"""VerifyLoop: kod yaz -> komutu/testi çalıştır -> hata varsa geri besle -> maksimum 3 tur."""

from __future__ import annotations

import asyncio
from typing import Any

from ..core.expert import Expert
from ..core.models import Task, TaskResult
from ..core.trace import TraceWriter


class VerifyLoop:
    """Tekrarlayıcı doğrulama döngüsü.

    Akış:
    1. Kod/yorum üretilir
    2. Komut/test çalıştırılır
    3. Hata varsa düzeltme yapılır (max 3 tur)
    4. Her tur TraceWriter ile loglanır
    """

    MAX_TURS = 3

    def __init__(self, trace: TraceWriter) -> None:
        self.trace = trace
        self.tur = 0

    async def run(self, expert: Expert, initial_task: Task) -> TaskResult:
        """VerifyLoop'u başlatır.

        Döner: final TaskResult
        """
        self.tur = 0
        task = initial_task
        return await self._cycle(expert, task)

    async def _cycle(self, expert: Expert, task: Task) -> TaskResult:
        self.tur += 1
        self.trace.log("verify.attempt", tur=self.tur, max_turs=self.MAX_TUR)

        # Uzmanı çalıştır
        result: TaskResult = await expert.handle(task)

        # Başarı mı kontrol et
        if result.ok:
            self.trace.log("verify.pass", tur=self.tur, result_ok=True)
            return result

        # Hata varsa ve tur sayısı bittiyse
        if self.tur >= self.MAX_TUR:
            self.trace.log("verify.fail", tur=self.tur, max_turs=self.MAX_TUR, error=result.error)
            return result

        # Düzeltme yaparak tekrar dene
        self.trace.log("verify.fail", tur=self.tur, max_turs=self.MAX_TUR, error=result.error)
        # Düzeltme mantığı: hata mesajından yararlanarak task'ı güncelle
        # Gerçek implementasyonda hata türüne göre kod düzenlenir
        task = Task(
            id=task.id,
            role=task.role,
            instruction=self._düzeltilen_instruction(task.instruction, result.error),
        )
        return await self._cycle(expert, task)

    def _düzeltilen_instruction(self, original: str, error: str) -> str:
        """Hata temelinde instruction'ı düzeltmek için basit bir strateji."""
        # Hata mesajını içeren ekstra bilgi ile instruction'ı zenginleştirelim
        return f"{original} [DÜZELTME: {error[:80]}]"