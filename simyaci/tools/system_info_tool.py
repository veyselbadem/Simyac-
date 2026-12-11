from __future__ import annotations

import ctypes
import os
import platform
import shutil
import subprocess
from pathlib import Path

from pydantic import BaseModel, Field

from .base import Tool, ToolResult


class SystemInfoArgs(BaseModel):
    query: str = Field(default="all", description="Bilgi turu: all, desktop, disk, ram, gpu")


class SystemInfoTool(Tool):
    name = "system_info"
    description = "Masaustu yolunu, disk bos alanini, RAM ve GPU VRAM durumunu salt-okunur raporlar."
    args_schema = SystemInfoArgs

    def get_summary(self, query: str = "all") -> str:
        lines: list[str] = []
        q = (query or "all").lower()

        onedrive_desktop = Path.home() / "OneDrive" / "Desktop"
        desktop = onedrive_desktop if onedrive_desktop.is_dir() else (Path.home() / "Desktop")

        if q in ("all", "desktop"):
            lines.append(f"Sistem: {platform.system()} {platform.release()} ({platform.machine()})")
            lines.append(f"Aktif Masaustu: {desktop}")

        if q in ("all", "disk"):
            total, used, free = shutil.disk_usage("C:/")
            lines.append(
                f"Disk (C:): {free // (1024**3)} GB bos / {total // (1024**3)} GB toplam"
            )

        if q in ("all", "ram") and os.name == "nt":
            class MEMORYSTATUSEX(ctypes.Structure):
                _fields_ = [
                    ("dwLength", ctypes.c_ulong),
                    ("dwMemoryLoad", ctypes.c_ulong),
                    ("ullTotalPhys", ctypes.c_ulonglong),
                    ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong),
                    ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong),
                    ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("sullAvailExtendedVirtual", ctypes.c_ulonglong),
                ]

            stat = MEMORYSTATUSEX()
            stat.dwLength = ctypes.sizeof(stat)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(stat)):
                avail_gb = stat.ullAvailPhys / (1024**3)
                total_gb = stat.ullTotalPhys / (1024**3)
                lines.append(f"RAM: {avail_gb:.1f} GB bos / {total_gb:.1f} GB toplam (%{stat.dwMemoryLoad} kullanim)")

        if q in ("all", "gpu"):
            try:
                out = subprocess.check_output(
                    [
                        "nvidia-smi",
                        "--query-gpu=name,memory.used,memory.free,memory.total",
                        "--format=csv,noheader",
                    ],
                    timeout=2,
                    text=True,
                ).strip()
                if out:
                    lines.append(f"GPU: {out}")
            except Exception:
                pass

        return "\n".join(lines)

    async def execute(self, args: SystemInfoArgs) -> ToolResult:
        try:
            return ToolResult(ok=True, output=self.get_summary(args.query))
        except Exception as exc:
            return ToolResult(ok=False, error=str(exc))