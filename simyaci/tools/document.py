from dataclasses import dataclass, field
from pathlib import Path

def chunk_text(text: str, chunk_size: int = 1000, overlap: int = 150) -> list[str]:
    if not text:
        return []
    step = max(1, chunk_size - overlap)
    return [text[i:i + chunk_size] for i in range(0, len(text), step)]

@dataclass
class DocumentResult:
    ok: bool
    output: str = ""
    error: str = ""
    chunks: list[str] = field(default_factory=list)

class DocumentTool:
    SUPPORTED = {".txt", ".md", ".pdf", ".docx"}

    def __init__(self, base_dir: str | Path = ".", chunk_size: int = 1000, overlap: int = 150):
        self.base_dir = Path(base_dir).resolve()
        self.chunk_size = chunk_size
        self.overlap = overlap

    def read(self, filepath: str | Path) -> DocumentResult:
        try:
            target = (self.base_dir / filepath).resolve() if not Path(filepath).is_absolute() else Path(filepath).resolve()
            if not target.is_relative_to(self.base_dir):
                return DocumentResult(ok=False, error="Path traversal tespit edildi.")
            if not target.exists():
                return DocumentResult(ok=False, error="Dosya bulunamadi.")
            ext = target.suffix.lower()
            if ext not in self.SUPPORTED:
                return DocumentResult(ok=False, error=f"Desteklenmeyen format: {ext}")
            if ext in {".txt", ".md"}:
                content = target.read_text(encoding="utf-8")
            elif ext == ".pdf":
                import fitz
                with fitz.open(target) as doc:
                    content = "\n".join(page.get_text() for page in doc)
            else:
                import docx
                doc = docx.Document(target)
                content = "\n".join(p.text for p in doc.paragraphs)
            chunks = chunk_text(content, self.chunk_size, self.overlap)
            return DocumentResult(ok=True, output=content, chunks=chunks)
        except Exception as e:
            return DocumentResult(ok=False, error=str(e))
