"""Versioned prompt files. The version string is logged with every request."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from raapid.schemas import model_output_schema_text

_DIR = Path(__file__).parent
PROMPT_VERSIONS = ("v1", "v2")


@lru_cache(maxsize=None)
def _read(name: str) -> str:
    return (_DIR / name).read_text(encoding="utf-8").replace("{{SCHEMA}}", model_output_schema_text())


def get_system_prompt(version: str) -> str:
    if version not in PROMPT_VERSIONS:
        raise ValueError(f"Unknown prompt version '{version}'. Choose one of {PROMPT_VERSIONS}.")
    return _read(f"{version}_system.md")


def get_repair_prompt() -> str:
    return _read("repair.md")
