import logging
from dataclasses import dataclass
from openai import AsyncOpenAI

from rp.config import settings


@dataclass
class Reply:
    content: str
    summary: str | None          # stored in Message.meta, never sent back
    model: str                     # what the API says it used; may differ from what you asked
    finish_reason: str | None      # "stop" = done, "length" = cut off by max_tokens
    prompt_tokens: int | None      # from usage, to compare with ctx.prompt_tokens
    completion_tokens: int | None
    reasoning_tokens: int | None
    cached_tokens: int | None
    meta: dict | None


logger = logging.getLogger(__name__)


class LLMClient:
    def __init__(self, base_url: str, api_key: str, model: str):
        self.model = model
        self._client = AsyncOpenAI(
            base_url=base_url,
            api_key=api_key or "none",      # llama.cpp ignores it, but the SDK requires a value
            timeout=120.0,
            max_retries=2,
        )

    async def complete(
        self, messages: list[dict], *,
        max_tokens: int | None = None, temperature: float | None = None,
        prompt_cache_key: str | None = None,
    ) -> Reply:
        kwargs = {}
        if max_tokens is not None:
            kwargs["max_tokens"] = max_tokens
        if temperature is not None:
            kwargs["temperature"] = temperature
        if prompt_cache_key is not None:
            kwargs["prompt_cache_key"] = prompt_cache_key
        kwargs["include"] = ["reasoning.encrypted_content"]
        kwargs["store"] = False
        kwargs["stream"] = False

        response = await self._client.responses.create(
            model=self.model, input=messages, **kwargs
        )
        # Debug
        if settings.debug:
            print(response.model_dump())

        message = response.output_text
        details = response.usage.output_tokens_details if response.usage else None
        reasoning_tokens = getattr(details, "reasoning_tokens", None)
        details = response.usage.input_tokens_details if response.usage else None
        cached_tokens = getattr(details, "cached_tokens", None)

        if response.incomplete_details is not None:
            logger.warning("Reply was incomplete by the following reason (%s)", max_tokens)

        return Reply(
            content=message or "",
            summary=getattr(response, "summary", None)
                      or getattr(message, "reasoning", None),
            model=response.model,
            finish_reason=response.incomplete_details if response.incomplete_details else None,
            prompt_tokens=response.usage.input_tokens if response.usage else None,
            completion_tokens=(response.usage.output_tokens - reasoning_tokens) if response.usage else None,
            reasoning_tokens=reasoning_tokens,
            cached_tokens=cached_tokens,
            meta=getattr(response, "meta", None),
        )

    async def close(self) -> None:
        await self._client.close()


