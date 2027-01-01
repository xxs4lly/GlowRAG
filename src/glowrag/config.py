from functools import lru_cache
from pathlib import Path

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime configuration, read from GLOWRAG_* variables or .env."""

    model_config = SettingsConfigDict(
        env_prefix="GLOWRAG_", env_file=".env", env_ignore_empty=True, extra="ignore"
    )

    database_url: str = "postgresql://glowrag:glowrag@localhost:5433/glowrag"
    cache_dir: Path = Path.home() / ".cache" / "glowrag"

    # Any OpenAI-compatible server. Unset means extractive answers, with no LLM.
    llm_base_url: str | None = None
    llm_model: str = "qwen2.5:7b"
    llm_api_key: SecretStr | None = None
    llm_timeout_s: float = 120

    # Best cosine similarity below this means "no evidence". Tuned on the dev split.
    min_similarity: float = 0.6


@lru_cache
def get_settings() -> Settings:
    return Settings()
