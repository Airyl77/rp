from typing import Protocol
import httpx
from tokenizers import Tokenizer

from rp.config import settings


class TokenCounter(Protocol):
    name: str                                    # stored in token_count_model
    prompt_overhead: int
    async def count(self, text: str) -> int: ...


class EstimateCounter:
    """Rough fallback: no network, no tokenizer. For tests and offline use."""
    name = "estimate"
    prompt_overhead = 0

    def __init__(self, latin_ratio: float = 4.5, cyrillic_ratio: float = 2.5):
        self.latin_ratio = latin_ratio
        self.cyrillic_ratio = cyrillic_ratio

    async def count(self, text: str) -> int:
        cyrillic = sum(1 for ch in text if "\u0400" <= ch <= "\u04ff")
        other = len(text) - cyrillic
        return max(1, (round(cyrillic / self.cyrillic_ratio + other / self.latin_ratio) + self.prompt_overhead))


class XaiCounter:
    name = "xAI Grok"
    prompt_overhead = 0

    def __init__(self, api_key: str, model: str):
        self.name = f"xai:{model}"
        self._model = model
        self._client = httpx.AsyncClient(
            base_url="https://api.x.ai/v1",
            headers={"Authorization": f"Bearer {api_key}"},
            timeout=30.0,
        )

    async def count(self, text: str) -> int:
        response = await self._client.post(
            "/tokenize-text", json={"model": self._model, "text": text}
        )
        response.raise_for_status()
        return len(response.json()["token_ids"]) + self.prompt_overhead

    async def close(self) -> None:
        await self._client.aclose()


class HFCounter:
    def __init__(self):
        self.name = "Qwen4-35B-A3B"
        self._tokenizer = Tokenizer.from_file("tokenizer.json")

    async def count(self, text: str) -> int:
        return len(self._tokenizer.encode(text, add_special_tokens=False).ids)
