"""Shell tool with command allowlist and optional approval callback.

ShellTool: allowlist=["pytest", "python", "git"], timeout_s=30.0,
approval_callback: Callable[[str], Awaitable[bool]] | None = None
Allowlist dışı komutlarda approval_callback çağrılır; yoksa veya False dönerse reddedilir.
stdout ve stderr 2048 baytta kesilir.
"""

from __future__ import annotations

import asyncio
import subprocess
from typing import Callable, Optional

from ..tools.base import ToolResult


class ShellTool:
    """Run allowed shell commands with timeout and optional approval.

    - allowlist: command name must start with one of these prefixes
    - timeout_s: maximum seconds before the process is killed
    - approval_callback: async callable(command_str) -> bool; if None,
      disallowed commands are rejected immediately
    """

    allowlist = ["pytest", "python", "git"]
    timeout_s = 30.0

    def __init__(
        self,
        approval_callback: Optional[Callable[[str], bool]] = None,
    ) -> None:
        self.approval_callback = approval_callback

    async def execute(self, args: dict[str, str]) -> ToolResult:
        command = args.get("command", "")
        # Check allowlist: command must start with one of the allowed prefixes
        parts = command.strip().split()
        if not parts:
            return ToolResult(ok=False, error="Empty command")

        # Check if the first word (command) starts with an allowed prefix
        cmd_name = parts[0]
        allowed = False
        for prefix in self.allowlist:
            if cmd_name == prefix or cmd_name.startswith(prefix + " "):
                allowed = True
                break

        if not allowed:
            # If there's an approval_callback, ask for approval
            if self.approval_callback is not None:
                try:
                    approved = await self.approval_callback(command)
                except Exception:
                    approved = False
                if not approved:
                    return ToolResult(ok=False, error=f"Command not approved: {command}")
                # If approved, proceed anyway
            else:
                # No callback and disallowed → reject
                return ToolResult(
                    ok=False,
                    error=f"Command not allowed (not in allowlist): {cmd_name}",
                )

        # Execute the command with timeout
        try:
            proc = await asyncio.wait_for(
                asyncio.create_subprocess_exec(
                    *parts,
                    stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.PIPE,
                ),
                timeout=self.timeout_s,
            )
        except asyncio.TimeoutError:
            return ToolResult(ok=False, error="Command timed out")
        except Exception as exc:
            return ToolResult(ok=False, error=str(exc))

        # Read output, truncate to 2048 bytes
        try:
            stdout, stderr = await asyncio.wait_for(
                proc.communicate(), timeout=self.timeout_s
            )
        except asyncio.TimeoutError:
            proc.kill()
            await proc.wait()
            return ToolResult(ok=False, error="Command timed out while reading output")

        stdout_text = stdout.decode("utf-8", errors="replace")[:2048]
        stderr_text = stderr.decode("utf-8", errors="replace")[:2048]

        combined_output = f"stdout: {stdout_text}\nstderr: {stderr_text}"
        return ToolResult(ok=True, output=combined_output)