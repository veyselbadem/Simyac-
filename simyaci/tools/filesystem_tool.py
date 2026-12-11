from __future__ import annotations

import os
import shutil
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
            onedrive_desktop = Path.home() / "OneDrive" / "Desktop"
            user_desktop = Path.home() / "Desktop"
            simyaci_outputs = Path("C:/Simyaci/outputs")
            for root in [onedrive_desktop, user_desktop, simyaci_outputs]:
                if root.is_dir() and root.resolve() not in self._roots:
                    self._roots.append(root.resolve())

    def _check_root(self, target: Path) -> Optional[str]:
        if not self._roots:
            return None
        resolved = target.resolve()
        for root in self._roots:
            try:
                resolved.relative_to(root)
                return None
            except ValueError:
                continue
        allowed_str = ", ".join(str(r) for r in self._roots)
        return f"Access denied: '{resolved}' is outside allowed roots ({allowed_str})"

    def _safe_path(self, user_path: str, default_root: Path | None = None) -> Path:
        p = Path(user_path)
        if p.is_absolute():
            resolved = p.resolve()
            err = self._check_root(resolved)
            if err:
                raise PermissionError(err)
            return resolved

        root = (default_root or (self._roots[0] if self._roots else Path.cwd())).resolve()
        if root.name.lower() == "desktop" and len(p.parts) > 1:
            if p.parts[0].lower() in ("desktop", "masaustu", "masaüstü"):
                p = Path(*p.parts[1:])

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
        except Exception as e:
            return ToolResult(ok=False, error=str(e))

    def write_file(self, path: str, content: str) -> ToolResult:
        try:
            target = self._safe_path(path)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content, encoding="utf-8")
            return ToolResult(ok=True, output=f"Written to: {target}")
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
        except Exception as e:
            return ToolResult(ok=False, error=str(e))

    def list_dir(self, path: str = "") -> ToolResult:
        try:
            target = self._safe_path(path) if path else self._roots[0] if self._roots else Path.cwd()
            if not target.is_dir():
                return ToolResult(ok=False, error=f"Directory not found: {target}")
            entries = sorted(os.listdir(target))
            return ToolResult(ok=True, output="\n".join(entries))
        except Exception as e:
            return ToolResult(ok=False, error=str(e))

    def move_item(self, src: str, dst: str) -> ToolResult:
        try:
            src_path = self._safe_path(src)
            dst_path = self._safe_path(dst)
            if not src_path.exists():
                return ToolResult(ok=False, error=f"Source not found: {src_path}")
            if dst_path.exists():
                return ToolResult(ok=False, error=f"Destination already exists: {dst_path}")
            dst_path.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(src_path), str(dst_path))
            return ToolResult(ok=True, output=f"Moved: {src_path} -> {dst_path}")
        except Exception as e:
            return ToolResult(ok=False, error=str(e))

    @property
    def allowed_roots(self) -> list[str]:
        return [str(r) for r in self._roots]