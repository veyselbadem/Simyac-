"""CoderExpert - kod üretim ve düzenleme uzmanı."""

from __future__ import annotations

from ..core.expert import Expert
from ..core.models import Task, TaskResult
from typing import List


def extract_code_blocks(text: str) -> list[tuple[str, str]]:
    """Metindeki Markdown kod bloklarını (dil, kod) olarak ayıklar.

    ```language kod ``` veya ``` kod ``` formatlarındaki blokları bulur.
    """
    blocks: list[tuple[str, str]] = []
    parts = text.split("```")
    
    for i, part in enumerate(parts):
        if i % 2 == 1:  # Odd indices are inside code blocks
            first_line = part.strip().split("\n")[0] if part.strip() else ""
            if first_line:
                potential_lang = first_line.strip()
                if potential_lang and " " not in potential_lang:
                    language = potential_lang
                    code_lines = part.strip().split("\n")[1:]
                else:
                    language = "bilinmeyen"
                    code_lines = part.strip().split("\n")
                code = "\n".join(code_lines).strip() if code_lines else ""
                if code:
                    blocks.append((language, code))
            else:
                # No language specified, use "bilinmeyen"
                code_lines = part.strip().split("\n") if part.strip() else []
                code = "\n".join(code_lines).strip() if code_lines else ""
                if code:
                    blocks.append(("bilinmeyen", code))
    
    return blocks


class CoderExpert(Expert):
    """kod üretim ve düzenleme uzmanı."""

    async def handle(self, task: Task) -> TaskResult:
        instruction = task.instruction
        output_text = f"Kod üretim isteği: {instruction}"
        return TaskResult(task_id=task.id, output=output_text)