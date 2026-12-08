"""
OpenAI-compatible provider.

Works with OpenAI API and any OpenAI-compatible endpoint:
- OpenAI (openai.com)
- Local Ollama (http://localhost:11434/v1)
- LM Studio (http://localhost:1234/v1)
- Groq, Together AI, etc.

Configure via OPENAI_API_KEY, OPENAI_BASE_URL, OPENAI_MODEL
(or LOCAL_LLM_* for local models).
"""
from __future__ import annotations

from app.core.config import settings
from app.core.errors import LLMUnavailableError
from app.core.logging_config import get_logger
from app.llm.base import LLMMessage, LLMProvider, LLMResponse

log = get_logger(__name__)


class OpenAICompatibleProvider(LLMProvider):
    def __init__(self, local: bool = False) -> None:
        self._local = local
        self._client = None

    def _ensure_client(self):
        if self._client is not None:
            return
        try:
            import httpx  # noqa: PLC0415

            self._httpx = httpx
        except ImportError as exc:
            raise LLMUnavailableError() from exc

    @property
    def _base_url(self) -> str:
        if self._local:
            return f"{settings.local_llm_base_url}/v1"
        return settings.openai_base_url

    @property
    def _api_key(self) -> str:
        if self._local:
            return "ollama"  # Ollama ignores the key but httpx needs a value
        return settings.openai_api_key

    @property
    def _model(self) -> str:
        if self._local:
            return settings.local_llm_model
        return settings.openai_model

    def is_available(self) -> bool:
        if self._local:
            return bool(settings.local_llm_base_url)
        return bool(settings.openai_api_key)

    @property
    def provider_name(self) -> str:
        return f"openai-compat/{self._model}"

    async def complete(
        self,
        messages: list[LLMMessage],
        temperature: float = 0.1,
        max_tokens: int = 2048,
    ) -> LLMResponse:
        self._ensure_client()

        payload = {
            "model": self._model,
            "messages": [{"role": m.role, "content": m.content} for m in messages],
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        headers = {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
        }

        try:
            async with self._httpx.AsyncClient(timeout=60.0) as client:
                resp = await client.post(
                    f"{self._base_url}/chat/completions",
                    json=payload,
                    headers=headers,
                )
                resp.raise_for_status()
                data = resp.json()

            choice = data["choices"][0]["message"]["content"]
            usage = data.get("usage", {})
            return LLMResponse(
                content=choice,
                model=self.provider_name,
                input_tokens=usage.get("prompt_tokens"),
                output_tokens=usage.get("completion_tokens"),
            )
        except Exception as exc:
            log.error("openai_completion_failed", error=str(exc))
            raise LLMUnavailableError() from exc
