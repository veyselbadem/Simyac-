import base64
from dataclasses import dataclass

@dataclass
class VisionPayload:
    image_base64: str
    mime_type: str
    prompt: str

def validate_image_bytes(data: bytes, max_bytes: int = 5 * 1024 * 1024) -> str:
    if not data or len(data) > max_bytes:
        raise ValueError("Gecersiz veya cok buyuk gorsel.")
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    raise ValueError("Desteklenmeyen gorsel formati.")

def encode_image_data_url(data: bytes, mime_type: str) -> str:
    b64 = base64.b64encode(data).decode("ascii")
    return f"data:{mime_type};base64,{b64}"
