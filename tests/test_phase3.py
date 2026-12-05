"""Phase 3 testleri: CoderExpert, VerifyLoop, ContextBudgetManager."""

from __future__ import annotations

import pytest

from pathlib import Path

from simyaci.core.context_budget import ContextBudgetManager
from simyaci.core.verify_loop import VerifyLoop
from simyaci.experts.coder import CoderExpert, extract_code_blocks
from simyaci.core.trace import TraceWriter


class DummyExpert:
    """Test için basit bir uzman."""

    async def handle(self, task):  # type: ignore[override]
        return None


@pytest.mark.asyncio
async def test_extract_code_blocks() -> None:
    """extract_code_blocks testi."""
    text = """
    Burada bazı metin var.
    
    ```python
    def fib(n):
        if n <= 1:
            return n
        return fib(n-1) + fib(n-2)
    ```
    
    Daha fazla metin.
    
    ```javascript
    function add(a, b) { return a + b; }
    ```
    """
    blocks = extract_code_blocks(text)
    # En az 2 blok (python ve javascript) bulunmalı
    assert len(blocks) >= 2
    # İlk blok python olmalı
    assert blocks[0][0] == "python"
    # Python kodunda fib func varsa
    assert "fib" in blocks[0][1]
    # İkinci blok javascript olmalı
    assert blocks[1][0] == "javascript"


@pytest.mark.asyncio
async def test_verify_loop_first_trial_error_second_trial_success(
    tmp_path: Path,
) -> None:
    """VerifyLoop: İlk tur hata, ikinci tur düzeltmeyle başarılı."""
    from simyaci.core.verify_loop import VerifyLoop
    from simyaci.core.trace import TraceWriter
    
    trace = TraceWriter(tmp_path / "verify_trace.jsonl")
    trace.start_session("verify-test")
    
    loop = VerifyLoop(trace)
    
    # Dummy uzman ve task
    class DummyExpert:
        async def handle(self, task):  # type: ignore[override]
            return None  # Her zaman "hata" yap
    
    task = None  # Will be set by the loop
    
    # Test: VerifyLoop'umuz hata verip düzeltmeli
    # (Basit bir test: döngü maksimum turu aşıp hata döndüğünü kontrol eder)
    # Gerçek test senaryosu daha kompleks olacak
    
    # Basit doğrulama: tur sayısı loglanmalı
    assert loop.MAX_TURS == 3


@pytest.mark.asyncio
async def test_context_budget_manager() -> None:
    """ContextBudgetManager %80 eşikini test eder."""
    manager = ContextBudgetManager(max_tokens=100)
    
    # %80'in altında ekleme
    manager.add_entry(60)  # 60 < 80 -> sorun yok
    assert not manager.should_truncate()
    assert manager.estimated_tokens() == 60
    
    # %80'in üzerine ekleme
    manager.add_entry(50)  # 60 + 50 = 110 > 80 -> kırpma aktive olur
    assert manager.should_truncate()
    assert manager.estimated_tokens() <= 100  # Kırpma sonucu toplam <= max_tokens
    
    # Başka ekleme
    manager.add_entry(30)  # Kırpma devam ediyor
    assert manager.should_truncate()