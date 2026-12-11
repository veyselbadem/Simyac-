from __future__ import annotations

import os
from pathlib import Path

from pydantic import BaseModel, Field

from .base import Tool, ToolResult, ToolRegistry
from .filesystem_tool import FileSystemTool
from .system_info_tool import SystemInfoTool


class CreateFolderArgs(BaseModel):
    path: str = Field(..., description="Masaustunde olusturulacak klasor yolu")


class WriteFileArgs(BaseModel):
    path: str = Field(..., description="Masaustunde yazilacak dosya yolu")
    content: str = Field(..., description="Dosya icine yazilacak UTF-8 metin veya kod")


class ReadFileArgs(BaseModel):
    path: str = Field(..., description="Masaustunde okunacak dosya yolu")
    max_chars: int = Field(default=8000, description="Maksimum karakter sayisi")


class ListDirArgs(BaseModel):
    path: str = Field(default="", description="Listelenecek klasor yolu (bos ise aktif Masaustu)")


class OpenItemArgs(BaseModel):
    path: str = Field(default="", description="Windows Explorer veya varsayilan uygulamada acilacak yol")


class MoveItemArgs(BaseModel):
    src: str = Field(..., description="Tasinacak veya yeniden adlandirilacak kaynak dosya/klasor yolu")
    dst: str = Field(..., description="Yeni hedef dosya/klasor yolu")


class CreateFolderTool(Tool):
    name = "create_folder"
    description = "Aktif Masaustunde veya izinli dizinlerde yeni klasor olusturur."
    args_schema = CreateFolderArgs

    def __init__(self, fs: FileSystemTool) -> None:
        self._fs = fs

    async def execute(self, args: CreateFolderArgs) -> ToolResult:
        return self._fs.create_folder(args.path)


class WriteFileTool(Tool):
    name = "write_file"
    description = "Aktif Masaustunde dosya olusturur ve icine metin veya kod yazar."
    args_schema = WriteFileArgs

    def __init__(self, fs: FileSystemTool) -> None:
        self._fs = fs

    async def execute(self, args: WriteFileArgs) -> ToolResult:
        return self._fs.write_file(args.path, args.content)


class ReadFileTool(Tool):
    name = "read_file"
    description = "Masaustundeki bir dosyanin icerigini okur."
    args_schema = ReadFileArgs

    def __init__(self, fs: FileSystemTool) -> None:
        self._fs = fs

    async def execute(self, args: ReadFileArgs) -> ToolResult:
        return self._fs.read_file(args.path, max_chars=args.max_chars)


class ListDirTool(Tool):
    name = "list_dir"
    description = "Masaustundeki veya alt klasorundeki dosya ve klasorleri listeler."
    args_schema = ListDirArgs

    def __init__(self, fs: FileSystemTool) -> None:
        self._fs = fs

    async def execute(self, args: ListDirArgs) -> ToolResult:
        return self._fs.list_dir(args.path)


class OpenDesktopItemTool(Tool):
    name = "open_item"
    description = "Masaustundeki bir klasoru veya dosyayi Windows'ta acar."
    args_schema = OpenItemArgs

    def __init__(self, fs: FileSystemTool) -> None:
        self._fs = fs

    async def execute(self, args: OpenItemArgs) -> ToolResult:
        try:
            target = self._fs._safe_path(args.path) if args.path else (self._fs._roots[0] if self._fs._roots else Path.cwd())
            if not target.exists():
                return ToolResult(ok=False, error=f"Bulunamadi: {target}")
            if os.name == "nt":
                os.startfile(str(target))
            return ToolResult(ok=True, output=f"Acildi: {target}")
        except Exception as exc:
            return ToolResult(ok=False, error=str(exc))


class MoveItemTool(Tool):
    name = "move_item"
    description = "Masaustundeki bir dosya veya klasoru yeniden adlandirir ya da baska klasore tasir."
    args_schema = MoveItemArgs

    def __init__(self, fs: FileSystemTool) -> None:
        self._fs = fs

    async def execute(self, args: MoveItemArgs) -> ToolResult:
        return self._fs.move_item(args.src, args.dst)


def build_default_registry(allowed_roots=None) -> ToolRegistry:
    fs = FileSystemTool(allowed_roots=allowed_roots)
    reg = ToolRegistry()
    reg.register(CreateFolderTool(fs))
    reg.register(WriteFileTool(fs))
    reg.register(ReadFileTool(fs))
    reg.register(ListDirTool(fs))
    reg.register(OpenDesktopItemTool(fs))
    reg.register(MoveItemTool(fs))
    reg.register(SystemInfoTool())
    return reg