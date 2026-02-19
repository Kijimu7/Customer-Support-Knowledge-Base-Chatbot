"""Gmail indexer — incremental sync via historyId, embeds threads into gmail_docs."""
from __future__ import annotations

import base64
import json
from pathlib import Path

import html2text
from loguru import logger

from core.vector_store import upsert, make_doc_id

_COLLECTION = "gmail_docs"
_HISTORY_FILE = Path(__file__).parents[1] / "config" / "token_store" / "gmail_history.json"
_CHUNK_CHARS = 2000
_MAX_THREADS = 200


def _load_history_id() -> str | None:
    if _HISTORY_FILE.exists():
        return json.loads(_HISTORY_FILE.read_text()).get("history_id")
    return None


def _save_history_id(hid: str) -> None:
    _HISTORY_FILE.parent.mkdir(parents=True, exist_ok=True)
    _HISTORY_FILE.write_text(json.dumps({"history_id": hid}))


def _get_service():
    from auth.google_auth import get_credentials
    from googleapiclient.discovery import build
    creds = get_credentials()
    return build("gmail", "v1", credentials=creds)


def _decode_body(payload: dict) -> str:
    """Recursively extract text from a Gmail message payload."""
    mime = payload.get("mimeType", "")
    body_data = payload.get("body", {}).get("data", "")
    parts = payload.get("parts", [])

    if body_data:
        try:
            raw = base64.urlsafe_b64decode(body_data + "==").decode("utf-8", errors="replace")
            if "html" in mime:
                return html2text.html2text(raw)
            return raw
        except Exception:
            pass

    text_parts = []
    for part in parts:
        text_parts.append(_decode_body(part))
    return "\n".join(text_parts)


def _thread_to_docs(thread_id: str, messages: list[dict]) -> list[dict]:
    """Convert a thread's messages into indexable chunks."""
    chunks = []
    full_text_parts = []

    for msg in messages:
        headers = {h["name"]: h["value"] for h in msg.get("payload", {}).get("headers", [])}
        subject = headers.get("Subject", "(no subject)")
        sender = headers.get("From", "unknown")
        date = headers.get("Date", "")
        body = _decode_body(msg.get("payload", {}))
        full_text_parts.append(f"From: {sender}\nDate: {date}\nSubject: {subject}\n\n{body}")

    full_text = "\n\n---\n\n".join(full_text_parts)
    # Get subject from first message for metadata
    first_headers = {
        h["name"]: h["value"]
        for h in messages[0].get("payload", {}).get("headers", [])
    } if messages else {}
    subject = first_headers.get("Subject", "(no subject)")

    for i in range(0, max(1, len(full_text)), _CHUNK_CHARS):
        chunk = full_text[i : i + _CHUNK_CHARS]
        chunks.append(
            {
                "id": make_doc_id(thread_id, str(i)),
                "text": chunk,
                "metadata": {
                    "source": thread_id,
                    "subject": subject,
                    "source_type": "gmail",
                    "chunk_offset": str(i),
                },
            }
        )
    return chunks


def sync_gmail() -> None:
    """Incrementally sync new/changed Gmail threads into gmail_docs."""
    try:
        service = _get_service()
    except Exception as exc:
        logger.error(f"Gmail auth failed: {exc}")
        return

    history_id = _load_history_id()

    if history_id is None:
        # First run — do a full initial index of recent threads
        logger.info("Gmail: first sync — indexing recent threads")
        _full_index(service)
        return

    try:
        resp = service.users().history().list(
            userId="me",
            startHistoryId=history_id,
            historyTypes=["messageAdded"],
        ).execute()
    except Exception as exc:
        logger.error(f"Gmail history fetch failed: {exc}. Re-initialising.")
        _full_index(service)
        return

    thread_ids: set[str] = set()
    for record in resp.get("history", []):
        for msg_added in record.get("messagesAdded", []):
            thread_ids.add(msg_added["message"].get("threadId", ""))

    for tid in thread_ids:
        if not tid:
            continue
        try:
            thread = service.users().threads().get(
                userId="me", id=tid, format="full"
            ).execute()
            messages = thread.get("messages", [])
            docs = _thread_to_docs(tid, messages)
            upsert(_COLLECTION, docs)
        except Exception as exc:
            logger.warning(f"Failed to index thread {tid}: {exc}")

    new_history_id = resp.get("historyId", history_id)
    _save_history_id(new_history_id)
    logger.info(f"Gmail sync complete. {len(thread_ids)} threads updated.")


def _full_index(service) -> None:
    """Index the most recent threads on first run."""
    page_token = None
    indexed = 0
    while indexed < _MAX_THREADS:
        params = dict(userId="me", maxResults=min(50, _MAX_THREADS - indexed))
        if page_token:
            params["pageToken"] = page_token
        resp = service.users().threads().list(**params).execute()

        for thread_summary in resp.get("threads", []):
            tid = thread_summary["id"]
            try:
                thread = service.users().threads().get(
                    userId="me", id=tid, format="full"
                ).execute()
                messages = thread.get("messages", [])
                if messages:
                    # Save history ID from first message
                    if not _load_history_id():
                        hid = messages[-1].get("historyId", "")
                        if hid:
                            _save_history_id(hid)
                docs = _thread_to_docs(tid, messages)
                upsert(_COLLECTION, docs)
                indexed += 1
            except Exception as exc:
                logger.warning(f"Failed to index thread {tid}: {exc}")

        page_token = resp.get("nextPageToken")
        if not page_token:
            break

    logger.info(f"Gmail: full index complete. {indexed} threads indexed.")
