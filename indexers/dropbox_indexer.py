"""Dropbox indexer — cursor-based incremental sync, embeds files into dropbox_docs."""
from __future__ import annotations

import io
import json
import os
from pathlib import Path

from loguru import logger

from core.vector_store import upsert, delete_by_source, make_doc_id

_COLLECTION = "dropbox_docs"
_CURSOR_FILE = Path(__file__).parents[1] / "config" / "token_store" / "dropbox_cursor.json"
_CHUNK_CHARS = 2000
_SUPPORTED_EXT = {".txt", ".md", ".pdf", ".docx"}


def _load_cursor() -> str | None:
    if _CURSOR_FILE.exists():
        return json.loads(_CURSOR_FILE.read_text()).get("cursor")
    return None


def _save_cursor(cursor: str) -> None:
    _CURSOR_FILE.parent.mkdir(parents=True, exist_ok=True)
    _CURSOR_FILE.write_text(json.dumps({"cursor": cursor}))


def _get_dbx():
    from auth.dropbox_auth import get_dropbox_client
    return get_dropbox_client()


def _extract_text(data: bytes, ext: str) -> str:
    if ext in (".txt", ".md"):
        return data.decode("utf-8", errors="replace")
    if ext == ".pdf":
        try:
            import PyPDF2
            reader = PyPDF2.PdfReader(io.BytesIO(data))
            return "\n".join(page.extract_text() or "" for page in reader.pages)
        except Exception as exc:
            logger.warning(f"PDF extract error: {exc}")
            return ""
    if ext == ".docx":
        try:
            import docx
            doc = docx.Document(io.BytesIO(data))
            return "\n".join(p.text for p in doc.paragraphs)
        except Exception as exc:
            logger.warning(f"DOCX extract error: {exc}")
            return ""
    return ""


def _chunk_and_index(path: str, filename: str, text: str) -> None:
    docs = []
    for i in range(0, max(1, len(text)), _CHUNK_CHARS):
        chunk = text[i : i + _CHUNK_CHARS]
        docs.append(
            {
                "id": make_doc_id(path, str(i)),
                "text": chunk,
                "metadata": {
                    "source": path,
                    "filename": filename,
                    "source_type": "dropbox",
                    "chunk_offset": str(i),
                },
            }
        )
    if docs:
        upsert(_COLLECTION, docs)


def sync_dropbox() -> None:
    """Incrementally sync changed Dropbox files into dropbox_docs."""
    try:
        dbx = _get_dbx()
    except Exception as exc:
        logger.error(f"Dropbox auth failed: {exc}")
        return

    cursor = _load_cursor()

    if cursor is None:
        # First run — full index
        logger.info("Dropbox: first sync — performing full index")
        _full_index(dbx)
        return

    # Incremental sync
    try:
        result = dbx.files_list_folder_continue(cursor)
    except Exception as exc:
        logger.error(f"Dropbox cursor error: {exc}. Re-initialising.")
        _full_index(dbx)
        return

    while True:
        for entry in result.entries:
            import dropbox
            path = entry.path_lower
            ext = Path(path).suffix.lower()

            if isinstance(entry, dropbox.files.DeletedMetadata):
                delete_by_source(_COLLECTION, path)
                continue

            if isinstance(entry, dropbox.files.FileMetadata) and ext in _SUPPORTED_EXT:
                try:
                    _, response = dbx.files_download(path)
                    text = _extract_text(response.content, ext)
                    if text:
                        _chunk_and_index(path, Path(path).name, text)
                except Exception as exc:
                    logger.warning(f"Failed to download {path}: {exc}")

        _save_cursor(result.cursor)
        if not result.has_more:
            break
        result = dbx.files_list_folder_continue(result.cursor)

    logger.info("Dropbox sync complete")


def _full_index(dbx) -> None:
    """Index all files in Dropbox on first run."""
    import dropbox
    try:
        result = dbx.files_list_folder("", recursive=True)
    except Exception as exc:
        logger.error(f"Dropbox full index failed: {exc}")
        return

    while True:
        for entry in result.entries:
            if not isinstance(entry, dropbox.files.FileMetadata):
                continue
            path = entry.path_lower
            ext = Path(path).suffix.lower()
            if ext not in _SUPPORTED_EXT:
                continue
            try:
                _, response = dbx.files_download(path)
                text = _extract_text(response.content, ext)
                if text:
                    _chunk_and_index(path, Path(path).name, text)
            except Exception as exc:
                logger.warning(f"Failed to index {path}: {exc}")

        _save_cursor(result.cursor)
        if not result.has_more:
            break
        result = dbx.files_list_folder_continue(result.cursor)

    logger.info("Dropbox: full index complete")
