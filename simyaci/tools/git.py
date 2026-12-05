"""Git tool with status, diff, add, commit operations."""

from __future__ import annotations

import asyncio
import subprocess
from pathlib import Path
from typing import Optional

from ..tools.base import ToolResult


class GitTool:
    """Run git commands inside a repository directory."""

    name = "git"
    description = "Git operations: status, diff, add, commit."

    def __init__(self, repo_dir: str) -> None:
        self.repo_dir = Path(repo_dir)

    async def _run(self, *args: str) -> tuple[str, str, int]:
        """Run a git command and return (stdout, stderr, returncode)."""
        try:
            proc = await asyncio.create_subprocess_exec(
                "git", *args,
                cwd=self.repo_dir,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=30.0)
            return stdout.decode("utf-8", errors="replace"), stderr.decode("utf-8", errors="replace"), proc.returncode
        except asyncio.TimeoutError:
            proc.kill()
            await proc.wait()
            return "", "Command timed out", -1
        except Exception as exc:
            return "", str(exc), -1

    async def status(self) -> ToolResult:
        """Run `git status` and return output."""
        stdout, stderr, rc = await self._run("status")
        if rc != 0:
            return ToolResult(ok=False, error=f"git status failed: {stderr}")
        return ToolResult(ok=True, output=stdout)

    async def diff(self) -> ToolResult:
        """Run `git diff` and return output."""
        stdout, stderr, rc = await self._run("diff")
        if rc != 0:
            return ToolResult(ok=False, error=f"git diff failed: {stderr}")
        return ToolResult(ok=True, output=stdout)

    async def add(self, paths: str | list[str]) -> ToolResult:
        """Run `git add <paths>`. Paths can be a space-separated string or list."""
        if isinstance(paths, str):
            path_list = paths.split()
        else:
            path_list = paths
        if not path_list:
            return ToolResult(ok=False, error="No paths specified for git add")
        # Join paths; git add accepts multiple arguments
        stdout, stderr, rc = await self._run("add", *path_list)
        if rc != 0:
            return ToolResult(ok=False, error=f"git add failed: {stderr}")
        return ToolResult(ok=True, output=f"Added {', '.join(path_list)}")

    async def commit(self, message: str) -> ToolResult:
        """Run `git commit -m "<message>". Message is required."""
        if not message:
            return ToolResult(ok=False, error="Commit message is required")
        stdout, stderr, rc = await self._run("commit", "-m", message)
        if rc != 0:
            return ToolResult(ok=False, error=f"git commit failed: {stderr}")
        return ToolResult(ok=True, output=f"Committed with message: {message}")