"""Google Drive indexer — incremental sync via changes API, embeds into gdrive_docs."""
from __future__ import annotations

import io
import json
from pathlib import Path

from loguru import logger

from core.vector_store import upsert, delete_by_source, make_doc_id

_COLLECTION = "gdrive_docs"
_CURSOR_FILE = Path(__file__).parents[1] / "config" / "token_store" / "gdrive_cursor.json"
_CHUNK_CHARS = 2000


def _load_cursor() -> str | None:
    if _CURSOR_FILE.exists():
        return json.loads(_CURSOR_FILE.read_text()).get("page_token")
    return None


def _save_cursor(token: str) -> None:
    _CURSOR_FILE.parent.mkdir(parents=True, exist_ok=True)
    _CURSOR_FILE.write_text(json.dumps({"page_token": token}))


def _get_service():
    from auth.google_auth import get_credentials
    from googleapiclient.discovery import build
    creds = get_credentials()
    return build("drive", "v3", credentials=creds)


def _chunk_text(text: str, source: str, filename: str) -> list[dict]:
    docs = []
    for i in range(0, max(1, len(text)), _CHUNK_CHARS):
        chunk = text[i : i + _CHUNK_CHARS]
        docs.append(
            {
                "id": make_doc_id(source, str(i)),
                "text": chunk,
                "metadata": {
                    "source": source,
                    "filename": filename,
                    "source_type": "gdrive",
                    "chunk_offset": str(i),
                },
            }
        )
    return docs


def _export_file(service, file_id: str, mime_type: str) -> str:
    """Export a Google Workspace file to plain text."""
    export_mime = "text/plain"
    if "spreadsheet" in mime_type:
        export_mime = "text/csv"
    try:
        data = service.files().export(fileId=file_id, mimeType=export_mime).execute()
        return data.decode("utf-8", errors="replace") if isinstance(data, bytes) else str(data)
    except Exception as exc:
        logger.warning(f"Export failed for {file_id}: {exc}")
        return ""


def _download_file(service, file_id: str, mime_type: str) -> str:
    """Download a binary file and extract text."""
    try:
        import io as _io
        from googleapiclient.http import MediaIoBaseDownload
        fh = _io.BytesIO()
        request = service.files().get_media(fileId=file_id)
        downloader = MediaIoBaseDownload(fh, request)
        done = False
        while not done:
            _, done = downloader.next_chunk()
        fh.seek(0)
        data = fh.read()
        if "pdf" in mime_type:
            return _extract_pdf(data)
        if "wordprocessingml" in mime_type or "docx" in mime_type:
            return _extract_docx(data)
        return data.decode("utf-8", errors="replace")
    except Exception as exc:
        logger.warning(f"Download failed for {file_id}: {exc}")
        return ""


def _extract_pdf(data: bytes) -> str:
    try:
        import PyPDF2, io
        reader = PyPDF2.PdfReader(io.BytesIO(data))
        return "\n".join(page.extract_text() or "" for page in reader.pages)
    except Exception:
        return ""


def _extract_docx(data: bytes) -> str:
    try:
        import docx, io
        doc = docx.Document(io.BytesIO(data))
        return "\n".join(p.text for p in doc.paragraphs)
    except Exception:
        return ""


def sync_gdrive() -> None:
    """Incrementally sync changed Google Drive files into gdrive_docs."""
    try:
        service = _get_service()
    except Exception as exc:
        logger.error(f"Google Drive auth failed: {exc}")
        return

    page_token = _load_cursor()

    # On first run, get the current start page token
    if page_token is None:
        resp = service.changes().getStartPageToken().execute()
        page_token = resp.get("startPageToken")
        _save_cursor(page_token)
        logger.info("Google Drive: first sync — saved start page token, full index on next run")
        # Do a full initial index of all files
        _full_index(service)
        return

    # Incremental sync
    while True:
        resp = service.changes().list(
            pageToken=page_token,
            spaces="drive",
            fields="nextPageToken,newStartPageToken,changes(fileId,removed,file(name,mimeType))",
        ).execute()

        for change in resp.get("changes", []):
            file_id = change.get("fileId", "")
            if change.get("removed"):
                delete_by_source(_COLLECTION, file_id)
                continue
            file_meta = change.get("file", {})
            mime = file_meta.get("mimeType", "")
            name = file_meta.get("name", file_id)
            text = _get_file_text(service, file_id, mime)
            if text:
                docs = _chunk_text(text, file_id, name)
                upsert(_COLLECTION, docs)

        if "nextPageToken" in resp:
            page_token = resp["nextPageToken"]
        else:
            page_token = resp.get("newStartPageToken", page_token)
            _save_cursor(page_token)
            break

    logger.info("Google Drive sync complete")


def _get_file_text(service, file_id: str, mime: str) -> str:
    google_mime_prefixes = (
        "application/vnd.google-apps.document",
        "application/vnd.google-apps.spreadsheet",
        "application/vnd.google-apps.presentation",
    )
    if any(mime.startswith(p) for p in google_mime_prefixes):
        return _export_file(service, file_id, mime)
    supported = ("text/", "application/pdf", "application/vnd.openxmlformats")
    if any(mime.startswith(p) for p in supported):
        return _download_file(service, file_id, mime)
    return ""


def _full_index(service) -> None:
    """Index all files on first run."""
    logger.info("Google Drive: performing full initial index...")
    page_token_list = None
    while True:
        params = dict(
            spaces="drive",
            fields="nextPageToken,files(id,name,mimeType)",
            pageSize=100,
        )
        if page_token_list:
            params["pageToken"] = page_token_list
        resp = service.files().list(**params).execute()
        for f in resp.get("files", []):
            text = _get_file_text(service, f["id"], f.get("mimeType", ""))
            if text:
                docs = _chunk_text(text, f["id"], f.get("name", f["id"]))
                upsert(_COLLECTION, docs)
        page_token_list = resp.get("nextPageToken")
        if not page_token_list:
            break
    logger.info("Google Drive: full index complete")
