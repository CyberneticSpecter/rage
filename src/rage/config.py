from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import Field


class Settings(BaseSettings):
    """rage env settings."""

    threads: int = Field(default=4)
    cores: int = Field(default=8)
    ocr_model: str = Field(default="~/.myna")
    overwrite_parses: bool = Field(default=False)
    top_k: int = Field(default=20)
    model_config = SettingsConfigDict(env_prefix="rage_")


config = Settings()
