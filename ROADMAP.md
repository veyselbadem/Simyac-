# Simyacı Yol Haritası

## Donanım Kısıtı
- 8 GB VRAM / 24 GB RAM

## Model Yerleşim Tablosu

| Profil | Model | Cihaz | Motor | Model Yolu | n_ctx | Öncelik | Not |
|--------|-------|-------|-------|------------|-------|---------|-----|
| reflex | qwen2.5-0.5b | cpu | llamacpp | models/qwen2.5-0.5b-q4.gguf | 8192 | 3 | Sürekli açık, swap dışı |
| orchestrator | qwen3.5-9b | gpu | llamacpp | models/qwen3.5-9b-q4.gguf | 8192 | 1 | VRAMScheduler ile tekli swap |
| coder | qwen2.5-coder-7b | gpu | llamacpp | models/qwen2.5-coder-7b-q4.gguf | 8192 | 2 | VRAMScheduler ile tekli swap |
| image | z-image-turbo | gpu | diffusers | models/z-image-turbo | 0 | 4 | VRAMScheduler ile tekli swap |
| live | live | gpu | llamacpp | (sunucu üzerinden) | 8192 | 5 | 127.0.0.1:8088 |

> 9B model için `n_ctx` varsayılanı 8192'dir (32K KV-cache taşmasını önlemek için).

## Faz Sırası (Kontrol Listesi)

- [x] **G1.1**: `httpx` tabanlı `LlamaServerAdapter` (127.0.0.1:8088) ve `AdapterRegistry` fabrika yapısı.
- [x] **G1.2**: `Planner` için `json_schema` (grammar-constrained decoding) ve çok kipli (image) girdi desteği.
- [ ] **G1.3 [x]**: `Orchestrator`'ı dummy moddan çıkarıp `Router` + `Planner` ile bağlamak; `web/server.py` (`/api/chat`, `/api/chat/stream`) uç noktalarını `LiveBridge` yerine `Orchestrator` üzerinden geçirmek.
