"""Central configuration, read from environment variables and an optional .env file."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[2]


class ConfigError(RuntimeError):
    """Raised when the service cannot start because configuration is missing or invalid."""


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(PROJECT_ROOT / ".env"), env_file_encoding="utf-8", extra="ignore"
    )

    # LLM provider selection. Primary is used first; the fallback takes over if the primary
    # can't be configured (missing key) or fails after its retries.
    llm_provider: Literal["mistral", "nvidia", "gemini", "mock"] = "mistral"
    llm_fallback_provider: Literal["none", "mistral", "nvidia", "gemini"] = "nvidia"

    mistral_api_key: SecretStr | None = None
    mistral_base_url: str = "https://api.mistral.ai/v1"
    mistral_model: str = "mistral-large-4-0"  # Mistral Large 4 (docs.mistral.ai, v26.10)

    nvidia_api_key: SecretStr | None = None
    nvidia_base_url: str = "https://integrate.api.nvidia.com/v1"
    # Backup: Nemotron 3.5 Lightning 30B A3B. Alternative: meta/llama-3.3-70b-instruct
    nvidia_model: str = "nvidia/nemotron-3.5-lightning-30b-a3b"
    nvidia_disable_thinking: bool = True  # keeps reasoning text out of the JSON answer

    gemini_api_key: SecretStr | None = None
    gemini_base_url: str = "https://generativelanguage.googleapis.com/v1beta/openai/"
    gemini_model: str = "gemini-2.5-flash"

    llm_timeout_s: float = 60.0
    llm_max_retries: int = 2
    llm_backoff_base_s: float = 1.0
    llm_temperature: float = 0.0
    llm_max_tokens: int = 4096  # headroom: reasoning tokens count toward the completion limit
    llm_json_mode: bool = True  # request response_format=json_object on calls without tools
    max_tool_rounds: int = 3

    # Embeddings and retrieval
    embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2"
    top_k: int = 5
    relevance_threshold: float = 0.30

    # Chunking (token counts are estimates: ~1.3 tokens per word)
    chunk_max_tokens: int = 400
    chunk_overlap_tokens: int = 60

    # Tool
    tool_timeout_s: float = 2.0
    tool_fault: Literal["none", "timeout", "error"] = "none"

    # Paths (relative paths are resolved against the project root)
    data_dir: Path = Path("data/raw")
    index_dir: Path = Path("data/index")
    log_path: Path = Path("logs/requests.jsonl")

    # Prices, USD per 1M tokens, for cost reporting only
    price_input_per_m: float = 0.0
    price_output_per_m: float = 0.0

    def resolve(self, p: Path) -> Path:
        return p if p.is_absolute() else PROJECT_ROOT / p


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
