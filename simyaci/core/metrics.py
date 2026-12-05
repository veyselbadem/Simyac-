"""Metrics: JSONL trace dosyasını özetlemek için fonksiyonlar."""

from __future__ import annotations

from collections import defaultdict
from typing import Any, Dict, List


def summarize_trace(path: str) -> Dict[str, Any]:
    """JSONL trace dosyasını okuyup model swap sayısı ve ortalama swap süresini (ms) özetler.

    Returns:
        dict with:
        - total_swaps: toplam swap sayısı
        - average_swap_ms: ortalama swap süresi (ms)
        - swaps_by_from: from adapter id'ine göre swap sayısı
        - swaps_by_to: to adapter id'ine göre swap sayısı
    """
    swaps_by_from: Dict[str, int] = defaultdict(int)
    swaps_by_to: Dict[str, int] = defaultdict(int)
    total_swap_time_ms: float = 0.0
    total_swaps: int = 0

    try:
        with open(path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    import json
                    data = json.loads(line)
                    if data.get("event") == "adapter.swap":
                        total_swaps += 1
                        from_id = data.get("from", "")
                        to_id = data.get("to", "")
                        swaps_by_from[from_id] += 1
                        swaps_by_to[to_id] += 1
                        total_swap_time_ms += data.get("duration_ms", 0) or 0
                except (json.JSONDecodeError, KeyError):
                    continue
    except FileNotFoundError:
        return {
            "total_swaps": 0,
            "average_swap_ms": 0.0,
            "swaps_by_from": {},
            "swaps_by_to": {},
        }

    average_swap_ms: float = total_swap_time_ms / total_swaps if total_swaps > 0 else 0.0

    return {
        "total_swaps": total_swaps,
        "average_swap_ms": average_swap_ms,
        "swaps_by_from": dict(swaps_by_from),
        "swaps_by_to": dict(swaps_by_to),
    }