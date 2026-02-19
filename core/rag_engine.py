"""RAG engine — retrieves from ChromaDB collections and generates answers via Ollama."""
from __future__ import annotations

from pathlib import Path
from typing import Any

import toml
from llama_index.core import Settings, VectorStoreIndex
from llama_index.core.schema import TextNode
from llama_index.vector_stores.chroma import ChromaVectorStore
import chromadb
from chromadb.utils.embedding_functions import OllamaEmbeddingFunction
from loguru import logger

from core.embeddings import get_embed_model
from core.llm_client import get_llm
from core import vector_store as vs

_settings = toml.load(Path(__file__).parents[1] / "config" / "settings.toml")
_TOP_K = _settings["retrieval"]["top_k"]
_RESPONSE_MODE = _settings["retrieval"]["response_mode"]
_PERSIST_DIR = str(Path(__file__).parents[1] / _settings["chroma"]["persist_dir"])


def _configure_llamaindex(model: str | None = None) -> None:
    Settings.embed_model = get_embed_model()
    Settings.llm = get_llm(model)


def query_collections(
    question: str,
    collections: list[str],
    model: str | None = None,
) -> dict[str, Any]:
    """Retrieve from one or more ChromaDB collections and generate an answer.

    Returns:
        {
            "answer": str,
            "sources": [{"text": ..., "metadata": ..., "collection": ...}]
        }
    """
    _configure_llamaindex(model)

    all_docs: list[dict[str, Any]] = []
    for col_name in collections:
        try:
            docs = vs.query(col_name, question, n=_TOP_K)
            for d in docs:
                d["collection"] = col_name
            all_docs.extend(docs)
        except Exception as exc:
            logger.warning(f"Query failed for collection '{col_name}': {exc}")

    if not all_docs:
        return {
            "answer": "I could not find relevant information in the available sources.",
            "sources": [],
        }

    # Sort by distance (lower = more similar in cosine space)
    all_docs.sort(key=lambda d: d.get("distance", 1.0))
    top_docs = all_docs[:_TOP_K]

    # Build context string for the LLM
    context_parts = []
    for i, d in enumerate(top_docs, 1):
        src = d.get("metadata", {}).get("filename", d.get("collection", "unknown"))
        context_parts.append(f"[{i}] (source: {src})\n{d['text']}")
    context = "\n\n---\n\n".join(context_parts)

    prompt = (
        f"Use the following context to answer the question.\n"
        f"If the answer is not in the context, say so.\n\n"
        f"Context:\n{context}\n\n"
        f"Question: {question}\n\nAnswer:"
    )

    llm = get_llm(model)
    response = llm.complete(prompt)
    answer = str(response).strip()

    return {
        "answer": answer,
        "sources": [
            {
                "text": d["text"][:300],
                "metadata": d.get("metadata", {}),
                "collection": d.get("collection", ""),
            }
            for d in top_docs
        ],
    }
