"""
Google Gemini provider.

Uses google-generativeai SDK. Configured via GEMINI_API_KEY and GEMINI_MODEL.
"""
from __future__ import annotations

from app.core.config import settings
from app.core.errors import LLMUnavailableError
from app.core.logging_config import get_logger
from app.llm.base import LLMMessage, LLMProvider, LLMResponse

log = get_logger(__name__)


class GeminiProvider(LLMProvider):
    def __init__(self) -> None:
        self._client = None
        self._model = None

    def _ensure_client(self):
        if self._client is not None:
            return
        if not settings.gemini_api_key:
            raise LLMUnavailableError()
        try:
            import google.generativeai as genai  # noqa: PLC0415

            genai.configure(api_key=settings.gemini_api_key)
            self._client = genai
            self._model = genai.GenerativeModel(
                model_name=settings.gemini_model,
                generation_config={
                    "temperature": 0.1,
                    "top_p": 0.95,
                    "max_output_tokens": 4096,
                },
                safety_settings=[
                    {"category": "HARM_CATEGORY_HARASSMENT", "threshold": "BLOCK_NONE"},
                    {"category": "HARM_CATEGORY_HATE_SPEECH", "threshold": "BLOCK_NONE"},
                    {"category": "HARM_CATEGORY_SEXUALLY_EXPLICIT", "threshold": "BLOCK_NONE"},
                    {"category": "HARM_CATEGORY_DANGEROUS_CONTENT", "threshold": "BLOCK_NONE"},
                ],
            )
            log.info("gemini_provider_ready", model=settings.gemini_model)
        except ImportError as exc:
            raise LLMUnavailableError() from exc

    def is_available(self) -> bool:
        return bool(settings.gemini_api_key)

    @property
    def provider_name(self) -> str:
        return f"gemini/{settings.gemini_model}"

    async def complete(
        self,
        messages: list[LLMMessage],
        temperature: float = 0.1,
        max_tokens: int = 2048,
    ) -> LLMResponse:
        self._ensure_client()

        # Gemini uses a different conversation format
        # System message is prepended to the first user message
        system_parts = [m.content for m in messages if m.role == "system"]
        conv_messages = [m for m in messages if m.role != "system"]

        history = []
        final_user_message = ""

        for i, msg in enumerate(conv_messages):
            if msg.role == "user":
                content = msg.content
                if i == 0 and system_parts:
                    # Prepend system context to the first user message
                    content = "\n\n".join(system_parts) + "\n\n" + content
                if i == len(conv_messages) - 1:
                    final_user_message = content
                else:
                    history.append({"role": "user", "parts": [content]})
            elif msg.role == "assistant":
                history.append({"role": "model", "parts": [msg.content]})

        try:
            chat = self._model.start_chat(history=history)
            response = chat.send_message(final_user_message or "Hello")

            return LLMResponse(
                content=response.text,
                model=self.provider_name,
                input_tokens=getattr(response.usage_metadata, "prompt_token_count", None),
                output_tokens=getattr(response.usage_metadata, "candidates_token_count", None),
            )
        except Exception as exc:
            log.error("gemini_completion_failed", error=str(exc))
            raise LLMUnavailableError() from exc
