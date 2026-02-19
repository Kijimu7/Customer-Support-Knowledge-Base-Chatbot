"""LlamaIndex Ollama LLM factory."""
from __future__ import annotations

from pathlib import Path

import toml
from llama_index.llms.ollama import Ollama

_settings = toml.load(Path(__file__).parents[1] / "config" / "settings.toml")


def get_llm(model: str | None = None) -> Ollama:
    """Return an Ollama LLM instance.

    Args:
        model: Override the model from settings.toml (e.g. "llama3.2").
    """
    cfg = _settings["llm"]
    return Ollama(
        model=model or cfg["model"],
        temperature=cfg["temperature"],
        request_timeout=cfg["request_timeout"],
    )
