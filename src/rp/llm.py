import logging
from dataclasses import dataclass
from openai import AsyncOpenAI


@dataclass
class Reply:
    content: str
    reasoning: str | None          # stored in Message.meta, never sent back
    model: str                     # what the API says it used; may differ from what you asked
    finish_reason: str | None      # "stop" = done, "length" = cut off by max_tokens
    prompt_tokens: int | None      # from usage, to compare with ctx.prompt_tokens
    completion_tokens: int | None
    reasoning_tokens: int | None
    cached_tokens: int | None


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
    ) -> Reply:
        kwargs = {}
        if max_tokens is not None:
            kwargs["max_tokens"] = max_tokens
        if temperature is not None:
            kwargs["temperature"] = temperature

        response = await self._client.chat.completions.create(
            model=self.model, messages=messages, **kwargs
        )
        # print(response.model_dump())

        choice = response.choices[0]
        message = choice.message
        details = response.usage.completion_tokens_details if response.usage else None
        reasoning_tokens = getattr(details, "reasoning_tokens", None)
        details = response.usage.prompt_tokens_details if response.usage else None
        cached_tokens = getattr(details, "cached_tokens", None)

        if choice.finish_reason == "length":
            logger.warning("Reply cut off by max_tokens (%s)", max_tokens)


        return Reply(
            content=message.content or "",
            reasoning=getattr(message, "reasoning_content", None)
                      or getattr(message, "reasoning", None),
            model=response.model,
            finish_reason=choice.finish_reason,
            prompt_tokens=response.usage.prompt_tokens if response.usage else None,
            completion_tokens=response.usage.completion_tokens if response.usage else None,
            reasoning_tokens=reasoning_tokens,
            cached_tokens=cached_tokens,
        )

    async def close(self) -> None:
        await self._client.close()
