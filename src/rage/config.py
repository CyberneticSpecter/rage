"""Environment configs."""

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """rage env settings."""

    threads: int = Field(default=4)
    cores: int = Field(default=8)
    ocr_model: str = Field(default="~/.myna")
    overwrite_parses: bool = Field(default=False)
    model_config = SettingsConfigDict(env_prefix="rage_")


config = Settings()
