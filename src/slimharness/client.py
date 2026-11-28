from __future__ import annotations

import os
import re
import time
from typing import Protocol

import httpx
from pydantic import BaseModel, Field

ENV_PATTERN = re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*)\}")


def expand_env(value: str) -> str:
    """Expand ${VAR} placeholders from environment variables."""
    def _replace(match: re.Match[str]) -> str:
        key = match.group(1)
        return os.environ.get(key, match.group(0))

    return ENV_PATTERN.sub(_replace, value)


def estimate_tokens(text: str) -> int:
    """Fast heuristic token estimator (~4 chars/token) used only if provider omits usage."""
    if not text:
        return 0
    return max(1, (len(text) + 3) // 4)


class ModelTier(BaseModel):
    name: str = "fast"
    base_url: str = "https://api.openai.com/v1"
    api_key: str = "${OPENAI_API_KEY}"
    model: str = "gpt-4o-mini"
    input_per_1m: float = Field(default=0.15, ge=0.0)
    output_per_1m: float = Field(default=0.60, ge=0.0)
    temperature: float = Field(default=0.1, ge=0.0, le=2.0)
    max_tokens: int = Field(default=4096, ge=64)
    timeout_s: float = Field(default=90.0, gt=0.0)
    max_retries: int = Field(default=3, ge=1)
    retry_delay_s: float = Field(default=2.0, ge=0.0)


class LLMResponse(BaseModel):
    content: str
    model: str
    tier_name: str
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int
    cost_usd: float
    latency_ms: int
    usage_estimated: bool = False


class LLMCaller(Protocol):
    def complete(self, tier: ModelTier, system_prompt: str, user_prompt: str) -> LLMResponse: ...


class LLMClient:
    """Minimal stateless OpenAI-compatible HTTP client with retry and token accounting."""

    RETRYABLE_STATUS = {408, 429, 500, 502, 503, 504}

    def __init__(self, http_client: httpx.Client | None = None) -> None:
        self._http = http_client

    def complete(self, tier: ModelTier, system_prompt: str, user_prompt: str) -> LLMResponse:
        base_url = expand_env(tier.base_url).rstrip("/")
        api_key = expand_env(tier.api_key)
        model_name = expand_env(tier.model)
        url = f"{base_url}/chat/completions"

        payload = {
            "model": model_name,
            "temperature": tier.temperature,
            "max_tokens": tier.max_tokens,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        }

        last_err: Exception | None = None
        client = self._http or httpx.Client(timeout=tier.timeout_s)
        should_close = self._http is None

        try:
            for attempt in range(1, tier.max_retries + 1):
                start = time.perf_counter()
                try:
                    resp = client.post(url, json=payload, headers=headers, timeout=tier.timeout_s)
                    if resp.status_code in self.RETRYABLE_STATUS and attempt < tier.max_retries:
                        time.sleep(tier.retry_delay_s * attempt)
                        continue
                    resp.raise_for_status()
                    data = resp.json()
                    latency_ms = int((time.perf_counter() - start) * 1000)

                    choices = data.get("choices") or []
                    if not choices:
                        raise RuntimeError(f"Empty choices returned by {url}")
                    content = str(choices[0].get("message", {}).get("content", ""))

                    usage = data.get("usage") or {}
                    raw_prompt = usage.get("prompt_tokens")
                    raw_comp = usage.get("completion_tokens")
                    estimated = False
                    if isinstance(raw_prompt, int) and isinstance(raw_comp, int) and (raw_prompt + raw_comp) > 0:
                        prompt_tokens = raw_prompt
                        completion_tokens = raw_comp
                    else:
                        prompt_tokens = estimate_tokens(system_prompt + "\n" + user_prompt)
                        completion_tokens = estimate_tokens(content)
                        estimated = True

                    total_tokens = prompt_tokens + completion_tokens
                    cost_usd = (
                        (prompt_tokens / 1_000_000) * tier.input_per_1m
                        + (completion_tokens / 1_000_000) * tier.output_per_1m
                    )

                    return LLMResponse(
                        content=content,
                        model=model_name,
                        tier_name=tier.name,
                        prompt_tokens=prompt_tokens,
                        completion_tokens=completion_tokens,
                        total_tokens=total_tokens,
                        cost_usd=round(cost_usd, 6),
                        latency_ms=latency_ms,
                        usage_estimated=estimated,
                    )
                except (httpx.TimeoutException, httpx.TransportError, httpx.HTTPStatusError) as exc:
                    last_err = exc
                    if attempt < tier.max_retries:
                        time.sleep(tier.retry_delay_s * attempt)
                        continue
                    raise
        finally:
            if should_close:
                client.close()

        raise RuntimeError(f"LLM call failed after {tier.max_retries} attempts: {last_err}")
