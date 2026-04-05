from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "AI Code Reviewer and Bug Fixing System"
    default_llm_provider: str = Field(default="openai", alias="DEFAULT_LLM_PROVIDER")
    openai_api_key: str | None = Field(default=None, alias="OPENAI_API_KEY")
    openai_model: str = Field(default="gpt-4.1-mini", alias="OPENAI_MODEL")
    openai_base_url: str | None = Field(default=None, alias="OPENAI_BASE_URL")
    huggingface_api_token: str | None = Field(default=None, alias="HUGGINGFACE_API_TOKEN")
    huggingface_model: str = Field(
        default="mistralai/Mixtral-8x7B-Instruct-v0.1",
        alias="HUGGINGFACE_MODEL",
    )
    request_timeout_seconds: int = Field(default=90, alias="REQUEST_TIMEOUT_SECONDS")
    max_file_bytes: int = Field(default=100_000, alias="MAX_FILE_BYTES")
    github_api_url: str = Field(default="https://api.github.com", alias="GITHUB_API_URL")


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
