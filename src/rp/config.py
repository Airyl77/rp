from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=Path(__file__).parent / ".env")

    database_url: str
    db_echo: bool = False
    context_limit: int = 32_000  # the model's context window
    reply_reserve: int = 1_500  # room kept for the reply
    safety_margin: float = 0.08  # template overhead + estimate drift
    window_max: int = 40  # summarize once this many raw messages pile up
    chunk_size: int = 20  # how many of the oldest raw messages one summary covers
    llm_base_url: str = "https://api.x.ai/v1" # "https://api.anonrouter.ai/v1"
    llm_api_key: str = ""
    llm_model: str = ""  # set the exact model ID in .env
    debug: bool = False
    prompt_overhead: int = 0

settings = Settings()
