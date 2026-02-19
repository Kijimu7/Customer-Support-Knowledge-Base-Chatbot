"""ChromaDB wrapper — upsert, delete, and query document collections."""
from __future__ import annotations

import hashlib
import os
from pathlib import Path
from typing import Any

import chromadb
from chromadb.utils.embedding_functions import OllamaEmbeddingFunction
from loguru import logger

import toml

_settings = toml.load(Path(__file__).parents[1] / "config" / "settings.toml")
_PERSIST_DIR = str(Path(__file__).parents[1] / _settings["chroma"]["persist_dir"])
_EMBED_MODEL = _settings["embeddings"]["model"]

_client: chromadb.PersistentClient | None = None
_ef: OllamaEmbeddingFunction | None = None


def _get_client() -> chromadb.PersistentClient:
    global _client
    if _client is None:
        Path(_PERSIST_DIR).mkdir(parents=True, exist_ok=True)
        _client = chromadb.PersistentClient(path=_PERSIST_DIR)
    return _client


def _get_ef() -> OllamaEmbeddingFunction:
    global _ef
    if _ef is None:
        _ef = OllamaEmbeddingFunction(
            url="http://localhost:11434/api/embeddings",
            model_name=_EMBED_MODEL,
        )
    return _ef


def _get_collection(name: str) -> chromadb.Collection:
    return _get_client().get_or_create_collection(
        name=name,
        embedding_function=_get_ef(),
        metadata={"hnsw:space": "cosine"},
    )


def upsert(collection: str, docs: list[dict[str, Any]]) -> None:
    """Upsert documents into a collection.

    Each doc dict must have:
        id        : str   (stable, content-addressable ID)
        text      : str   (document content)
        metadata  : dict  (source, filename, source_type, …)
    """
    if not docs:
        return
    col = _get_collection(collection)
    col.upsert(
        ids=[d["id"] for d in docs],
        documents=[d["text"] for d in docs],
        metadatas=[d.get("metadata", {}) for d in docs],
    )
    logger.debug(f"Upserted {len(docs)} docs into '{collection}'")


def delete_by_source(collection: str, source_path: str) -> None:
    """Remove all documents whose metadata['source'] matches source_path."""
    col = _get_collection(collection)
    results = col.get(where={"source": source_path})
    ids = results.get("ids", [])
    if ids:
        col.delete(ids=ids)
        logger.info(f"Deleted {len(ids)} docs from '{collection}' (source={source_path})")


def query(collection: str, text: str, n: int = 5) -> list[dict[str, Any]]:
    """Semantic search; returns list of {text, metadata, distance}."""
    col = _get_collection(collection)
    results = col.query(query_texts=[text], n_results=min(n, col.count() or 1))
    docs = []
    for i, doc in enumerate(results.get("documents", [[]])[0]):
        docs.append(
            {
                "text": doc,
                "metadata": (results.get("metadatas", [[]])[0] or [{}])[i],
                "distance": (results.get("distances", [[]])[0] or [1.0])[i],
            }
        )
    return docs


def doc_count(collection: str) -> int:
    """Return number of documents in a collection (0 if collection missing)."""
    try:
        return _get_collection(collection).count()
    except Exception:
        return 0


def make_doc_id(*parts: str) -> str:
    """Stable MD5-based document ID from one or more string parts."""
    return hashlib.md5("|".join(parts).encode()).hexdigest()
