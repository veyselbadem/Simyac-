from __future__ import annotations

import os
from pathlib import Path
from typing import Optional

from ..tools.base import ToolResult


class FileSystemTool:
    def __init__(self, allowed_roots=None):
        roots = allowed_roots or []
        self._roots: list[Path] = []
        for r in roots:
            p = Path(r).expanduser().resolve()
            if p.exists() and p.is_dir():
                self._roots.append(p)
        if not self._roots:
            user_desktop = Path.home() / "Desktop"
            onedrive_desktop = Path.home() / "OneDrive" / "Desktop"
            simyaci_outputs = Path("C:/Simyaci/outputs")
            for root in [user_desktop, onedrive_desktop, simyaci_outputs]:
                if root.is_dir():
                    self._roots.append(root)

    def _safe_path(self, user_path: str, default_root: Path | None = None) -> Path:
        p = Path(user_path)
        if p.is_absolute():
            err = self._check_root(p)
            if err:
                raise PermissionError(err)
            return p
        root = self._roots[0] if self._roots else Path.cwd()
        full = (root / p).resolve()
        err = self._check_root(full)
        if err:
            raise PermissionError(err)
        return full

    def create_folder(self, path: str) -> ToolResult:
        try:
            target = self._safe_path(path)
            target.mkdir(parents=True, exist_ok=True)
            return ToolResult(ok=True, output=f"Created folder: {target}")
        except PermissionError as e:
            return ToolResult(ok=False, error=str(e))
        except Exception as e:
            return ToolResult(ok=False, error=str(e))

    def write_file(self, path: str, content: str) -> ToolResult:
        try:
            target = self._safe_path(path)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content, encoding="utf-8")
            return ToolResult(ok=True, output=f"Written to: {target}")
        except PermissionError as e:
            return ToolResult(ok=False, error=str(e))
        except Exception as e:
            return ToolResult(ok=False, error=str(e))

    def read_file(self, path: str, max_chars: int = 8000) -> ToolResult:
        try:
            target = self._safe_path(path)
            if not target.is_file():
                return ToolResult(ok=False, error=f"File not found: {target}")
            content = target.read_text(encoding="utf-8")
            if len(content) > max_chars:
                content = content[:max_chars] + "\n... [truncated] ..."
            return ToolResult(ok=True, output=content)
        except PermissionError as e:
            return ToolResult(ok=False, error=str(e))
        except Exception as e:
            return ToolResult(ok=False, error=str(e))

    def list_dir(self, path: str = "") -> ToolResult:
        try:
            target = self._safe_path(path) if path else self._roots[0] if self._roots else Path.cwd()
            if not target.is_dir():
                return ToolResult(ok=False, error=f"Directory not found: {target}")
            entries = sorted(os.listdir(target))
            return ToolResult(ok=True, output="\n".join(entries))
        except PermissionError as e:
            return ToolResult(ok=False, error=str(e))
        except Exception as e:
            return ToolResult(ok=False, error=str(e))

    @property
    def allowed_roots(self) -> list[str]:
        return [str(r) for r in self._roots]