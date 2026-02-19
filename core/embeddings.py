"""LlamaIndex Ollama embedding model factory."""
from __future__ import annotations

from pathlib import Path

import toml
from llama_index.embeddings.ollama import OllamaEmbedding

_settings = toml.load(Path(__file__).parents[1] / "config" / "settings.toml")


def get_embed_model() -> OllamaEmbedding:
    """Return a cached OllamaEmbedding instance for nomic-embed-text."""
    return OllamaEmbedding(
        model_name=_settings["embeddings"]["model"],
        base_url="http://localhost:11434",
    )
