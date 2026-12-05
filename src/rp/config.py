from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file="../../.env")

    database_url: str = "postgresql+asyncpg://rp:rp@localhost:5432/rp"
    db_echo: bool = False

settings = Settings()