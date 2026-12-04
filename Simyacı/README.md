# Simyacı

Yerel (process içinde çalışan) Python tabanlı kod ajanı projesinin çekirdek iskeleti. Bu fazda hiçbir gerçek model entegrasyonu yok; sadece arayüzler (ABC), registry, trace ve dummy implementasyonlar mevcuttur. Model motoru (llama-cpp-python / GGUF) sonraki fazda bağlanacaktır.

## Kurulum

```bash
pip install -e .
```

## Test

```bash
pytest -q
```

## Yeni adaptör nasıl eklenir?

1. `simyaci/core/adapter.py` içindeki `ModelAdapter` ABC'sini miras alan bir sınıf yazın (`load`, `unload`, `generate`, `generate_stream`, `is_loaded` metotlarını uygulayın).
2. `simyaci/core/registry.py` içindeki `AdapterRegistry.register()` ile adaptör instance'ını kayıt defterine ekleyin.
3. `config/simyaci.toml` dosyasına `[adapters.<id>]` bölümüyle `ModelConfig` ekleyin (fabrika ile otomatik üretim G1.1'de gelecek).

## Trace event isimleri

| Event | Alanlar | Açıklama |
|-------|---------|----------|
| `adapter.register` | (adapter_id, name) | Registry'ye yeni adaptör kaydedildi |
| `adapter.unregister` | (adapter_id) | Adaptör kayıt defterinden çıkarıldı |
| `adapter.load` | (adapter_id, model) | Model belleğe yüklendi |
| `adapter.unload` | (adapter_id) | Model bellekten kaldırıldı |
| `adapter.swap` | (from, to, reason) | Aktif model değiştirildi (scheduler) |
| `scheduler.acquire` | (adapter_id, waited_ms, refcount) | Scheduler'dan erişim alındı |
| `scheduler.release` | (adapter_id, refcount) | Scheduler erişimi serbest bırakıldı |
| `scheduler.idle_unload` | (adapter_id, idle_s) | İşler kalmadığı için model devre dışı bırakıldı |
| `orchestrator.plan` | (task_id, role, instruction) | Orchestrator plan oluşturdu |
| `task.start` | (task_id, role) | Görev başladı (G0.3) |
| `task.done` | (task_id, status, duration_ms) | Görev tamamlandı (G0.3) |
| `task.error` | (task_id, error_class, error_msg) | Görevde hata oluştu (G0.3) |
| `generate.start` | (adapter_id, tokens_in) | Üretim başladı |
| `generate.end` | (adapter_id, tokens_out, duration_ms) | Üretim bitti |
| `generate_stream.start` | (adapter_id) | Akışlı üretim başladı |
| `generate_stream.end` | (adapter_id) | Akışlı üretim bitti |
| `adapter.release` | (adapter_id) | Scheduler kilidi serbest bırakıldı (kullanılmayacak, scheduler.release tercih edilir) |
| `adapter.error` | (adapter_id, error) | Hata oluştu |

Not: Bu fazda `adapter.*` ve `scheduler.*` event'leri implement edilir. `task.*` event'leri G0.3'te Orchestrator tarafında eklenecektir.

Her trace satırı JSONL formatındadır ve `ts` (ISO8601) ve `event` alanlarını içerir.