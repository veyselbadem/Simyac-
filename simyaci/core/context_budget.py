"""ContextBudgetManager: token sayacı ve %80 eşikindeki özetleme."""

from __future__ import annotations


class ContextBudgetManager:
    """Yaklaşık token sayacı ve eski mesajları kırpma/özetleme yeteneği."""

    def __init__(self, max_tokens: int) -> None:
        self.max_tokens = max_tokens
        # Maksum izin verilen token'lar %80'e yuvarlanmış değer
        self.limit = int(max_tokens * 0.8)
        self._current: int = 0
        self._entries: list[int] = []
        self._exceeded: bool = False  # Ever exceeded the limit

    def add_entry(self, estimated_tokens: int) -> None:
        """Yeni bir girdi (mesaj/komut) için token sayısını ekle.

        Limit aşıldıysa en eski entry'lar FIFO sırasıyla kaldırılır.
        """
        self._current += estimated_tokens
        self._entries.append(estimated_tokens)
        # Limit aşıldıysı işaretle
        if self._current > self.limit:
            self._exceeded = True
        # Halihazırda aşıldıysa en eski entry'ları kaldır
        while self._current > self.limit and self._entries:
            removed = self._entries.pop(0)
            self._current -= removed

    def should_truncate(self) -> bool:
        """Token %80 eşikinin aşıldıysa True döndür.

        Eğer ever (ever) limit aşıldıysa True döner.
        Aksi takdirde current limit'i aşıp aşıpmadığına bakar.
        """
        return self._exceeded or self._current > self.limit

    def estimated_tokens(self) -> int:
        """Mevcut tahmini token sayısını döndür.

        Kırpma uygulanmışsa, bu değer %80 eşikinin altında olacaktır.
        """
        return self._current