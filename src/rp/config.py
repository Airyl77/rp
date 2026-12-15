from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=Path(__file__).parent / ".env")

    database_url: str
    xai_api_key: str
    db_echo: bool = False
    context_limit: int = 32_000  # the model's context window
    reply_reserve: int = 1_500  # room kept for the reply
    safety_margin: float = 0.08  # template overhead + estimate drift
    window_max: int = 40  # summarize once this many raw messages pile up
    chunk_size: int = 20  # how many of the oldest raw messages one summary covers

settings = Settings()
