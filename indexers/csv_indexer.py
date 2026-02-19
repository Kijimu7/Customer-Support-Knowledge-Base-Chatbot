"""CSV indexer — chunks CSV rows and upserts into ChromaDB csv_docs collection."""
from __future__ import annotations

from pathlib import Path

import pandas as pd
from loguru import logger

from core.vector_store import upsert, make_doc_id

_COLLECTION = "csv_docs"
_CHUNK_ROWS = 10


def index_csv_file(path: str) -> int:
    """Parse a CSV file and upsert all chunks into csv_docs.

    Returns the number of chunks indexed.
    """
    p = Path(path)
    if not p.exists():
        logger.warning(f"CSV file not found: {path}")
        return 0

    try:
        df = pd.read_csv(path, dtype=str).fillna("")
    except Exception as exc:
        logger.error(f"Failed to read CSV {path}: {exc}")
        return 0

    cols = list(df.columns)
    header = "Columns: " + ", ".join(cols)
    docs = []

    for chunk_start in range(0, len(df), _CHUNK_ROWS):
        chunk = df.iloc[chunk_start : chunk_start + _CHUNK_ROWS]
        rows_text = "\n".join(
            " | ".join(str(v) for v in row) for row in chunk.itertuples(index=False)
        )
        text = f"{header}\n{rows_text}"
        doc_id = make_doc_id(path, str(chunk_start))
        docs.append(
            {
                "id": doc_id,
                "text": text,
                "metadata": {
                    "source": path,
                    "filename": p.name,
                    "source_type": "csv",
                    "chunk_start": str(chunk_start),
                },
            }
        )

    upsert(_COLLECTION, docs)
    logger.info(f"Indexed {len(docs)} chunks from '{p.name}'")
    return len(docs)
