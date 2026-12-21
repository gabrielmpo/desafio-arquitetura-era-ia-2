import json

import httpx
from opentelemetry import trace

from . import config
from .redact import redact_text

_client = httpx.Client(
    base_url=config.PROVIDER_BASE_URL,
    headers={"Authorization": f"Bearer {config.PROVIDER_API_KEY}"},
    timeout=20.0,
)


def _usage_int(usage: dict, key: str) -> int:
    value = usage.get(key)
    return int(value or 0)


def chat(messages: list[dict]) -> tuple[str, dict]:
    """Devolve o texto gerado e o objeto usage do provider."""
    response = _client.post("/chat/completions", json={"model": config.CHAT_MODEL, "messages": messages})
    response.raise_for_status()
    body = response.json()
    usage = body.get("usage") or {}
    details = usage.get("prompt_tokens_details") or {}
    span = trace.get_current_span()
    span.set_attribute("gen_ai.request.model", config.CHAT_MODEL)
    span.set_attribute("gen_ai.usage.input_tokens", _usage_int(usage, "prompt_tokens"))
    span.set_attribute("gen_ai.usage.output_tokens", _usage_int(usage, "completion_tokens"))
    span.set_attribute("gen_ai.usage.cache_read.input_tokens", int(details.get("cached_tokens") or 0))
    if config.capture_content():
        rendered = json.dumps(messages, ensure_ascii=False)
        span.set_attribute("app.messages", redact_text(rendered))
    return body["choices"][0]["message"]["content"], usage


def embed(texts: list[str]) -> list[list[float]]:
    response = _client.post("/embeddings", json={"model": config.EMBEDDING_MODEL, "input": texts})
    response.raise_for_status()
    data = sorted(response.json()["data"], key=lambda item: item["index"])
    return [item["embedding"] for item in data]
