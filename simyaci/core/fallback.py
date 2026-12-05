"""ErrorBudget: Sınırlı sayaçlar ve hata durumunda temiz Turkish fallback mesajları."""

from __future__ import annotations


class ErrorBudget:
    """ErrorBudget: Maksim adet sayaçları ve sınır aşımına Turkish fallback mesajı."""

    def __init__(self, max_steps: int = 20, max_json_repairs: int = 2, max_code_fixes: int = 3) -> None:
        self.max_steps = max_steps
        self.max_json_repairs = max_json_repairs
        self.max_code_fixes = max_code_fixes

        self.steps_taken: int = 0
        self.json_repairs: int = 0
        self.code_fixes: int = 0

    def can_proceed(self) -> bool:
        """Hesapla, daha fazla adım/procedure ilerleyebiliriz mi?"""
        return (
            self.steps_taken < self.max_steps
            and self.json_repairs < self.max_json_repairs
            and self.code_fixes < self.max_code_fixes
        )

    def increment_steps(self) -> None:
        self.steps_taken += 1

    def increment_json_repairs(self) -> None:
        self.json_repairs += 1

    def increment_code_fixes(self) -> None:
        self.code_fixes += 1

    def get_status(self) -> Dict[str, int]:
        """Sınırlar ve mevcut değerleri döndür."""
        return {
            "max_steps": self.max_steps,
            "steps_taken": self.steps_taken,
            "remaining_steps": self.max_steps - self.steps_taken,
            "max_json_repairs": self.max_json_repairs,
            "json_repairs": self.json_repairs,
            "remaining_json_repairs": self.max_json_repairs - self.json_repairs,
            "max_code_fixes": self.max_code_fixes,
            "code_fixes": self.code_fixes,
            "remaining_code_fixes": self.max_code_fixes - self.code_fixes,
        }

    def check_budget(self) -> bool:
        """Budget bitti mi?"""
        return not self.can_proceed()

    def get_fallback_message(self) -> str:
        """Sınır aşımında gösterilecek temiz Turkish fallback mesajı."""
        if self.steps_taken >= self.max_steps:
            return (
                "Maksım adım sayısı ("
                + str(self.max_steps)
                + ") aşıldı. Lütfen yeniden başlayın veya daha basit bir istek yapın."
            )
        if self.json_repairs >= self.max_json_repairs:
            return (
                "JSON parse hataları çok fazla ({json_repairs}/{max_json_repairs}). "
                "Lütfen daha temiz bir ifadeyla yeniden deneyin."
            ).replace("{json_repairs}", str(self.json_repairs)).replace(
                "{max_json_repairs}", str(self.max_json_repairs)
            )
        if self.code_fixes >= self.max_code_fixes:
            return (
                "Kod düzeltme sayısı aşıldı ({code_fixes}/{max_code_fixes}). "
                "Lütfen kodu manuel olarak kontrol edin."
            ).replace("{code_fixes}", str(self.code_fixes)).replace(
                "{max_code_fixes}", str(self.max_code_fixes)
            )
        return "Bilinmeyen hata."