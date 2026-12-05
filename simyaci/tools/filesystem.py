"""Filesystem tools with path jail enforcement.

Tools: ReadFileTool, WriteFileTool, ListDirTool, GlobTool.
All operations are confined to the given root_dir; any attempt to escape
(root_dir + .. or absolute paths) returns ToolResult(ok=False, error=...).
"""

from __future__ import annotations

import glob as glob_mod
import os
from pathlib import Path
from typing import Optional

from ..tools.base import ToolResult


def _check_root(root_dir: Path, child: Path) -> Optional[str]:
    """Return error message if child escapes root_dir, else None."""
    try:
        root_dir.resolve(strict=True)
    except Exception:
        pass
    child_resolved = child.resolve()
    root_resolved = root_dir.resolve()
    # Ensure child is under root_dir
    try:
        child_resolved.relative_to(root_resolved)
    except ValueError:
        return f"Path escapes root_dir: {child} is outside {root_dir}"
    return None


class ReadFileTool:
    """Read a file from the jail-rooted directory."""

    name = "read_file"
    description = "Read the contents of a file inside the project root."

    def __init__(self, root_dir: str) -> None:
        self.root_dir = Path(root_dir)

    async def execute(self, args: dict[str, str]) -> ToolResult:
        path = (self.root_dir / args.get("file", "")).resolve()
        err = _check_root(self.root_dir, path)
        if err:
            return ToolResult(ok=False, error=err)
        if not path.is_file():
            return ToolResult(ok=False, error=f"File not found: {path}")
        try:
            content = path.read_text(encoding="utf-8")
            return ToolResult(ok=True, output=content)
        except Exception as exc:
            return ToolResult(ok=False, error=str(exc))


class WriteFileTool:
    """Write content to a file inside the jail-rooted directory."""

    name = "write_file"
    description = "Write content to a file inside the project root."

    def __init__(self, root_dir: str) -> None:
        self.root_dir = Path(root_dir)

    async def execute(self, args: dict[str, str]) -> ToolResult:
        path = (self.root_dir / args.get("file", "")).resolve()
        err = _check_root(self.root_dir, path)
        if err:
            return ToolResult(ok=False, error=err)
        try:
            path.write_text(args.get("content", ""), encoding="utf-8")
            return ToolResult(ok=True, output=f"Written to {path}")
        except Exception as exc:
            return ToolResult(ok=False, error=str(exc))


class ListDirTool:
    """List a directory inside the jail-rooted directory."""

    name = "list_dir"
    description = "List files in a directory inside the project root."

    def __init__(self, root_dir: str) -> None:
        self.root_dir = Path(root_dir)

    async def execute(self, args: dict[str, str]) -> ToolResult:
        path = (self.root_dir / args.get("dir", ".")).resolve()
        err = _check_root(self.root_dir, path)
        if err:
            return ToolResult(ok=False, error=err)
        if not path.is_dir():
            return ToolResult(ok=False, error=f"Directory not found: {path}")
        try:
            entries = sorted(os.listdir(path))
            return ToolResult(ok=True, output="\n".join(entries))
        except Exception as exc:
            return ToolResult(ok=False, error=str(exc))


class GlobTool:
    """Glob files inside the jail-rooted directory."""

    name = "glob"
    description = "Glob files matching a pattern inside the project root."

    def __init__(self, root_dir: str) -> None:
        self.root_dir = Path(root_dir)

    async def execute(self, args: dict[str, str]) -> ToolResult:
        pattern = args.get("pattern", "")
        full_pattern = str(self.root_dir / pattern)
        err = _check_root(self.root_dir, Path(full_pattern))
        if err:
            return ToolResult(ok=False, error=err)
        try:
            matches = glob_mod.glob(full_pattern)
            files = sorted([str(Path(m).name) for m in matches if Path(m).is_file()])
            return ToolResult(ok=True, output="\n".join(files))
        except Exception as exc:
            return ToolResult(ok=False, error=str(exc))