"""Keyword-based query router — classifies intent and selects data sources."""
from __future__ import annotations

import re
from typing import Any

# Keywords that suggest direct SQL is needed
_SQL_KEYWORDS = {
    "database", "table", "record", "count", "how many", "list all",
    "invoice", "customer", "order", "row", "column", "query", "select",
    "sum", "average", "total", "max", "min", "group by",
}

# RAG collections available
_ALL_RAG_COLLECTIONS = ["csv_docs", "gdrive_docs", "gmail_docs", "dropbox_docs"]


def route(question: str) -> dict[str, Any]:
    """Classify the question and return routing instructions.

    Returns:
        {
            "strategy":     "rag" | "sql" | "hybrid",
            "collections":  list[str],   # RAG collections to query
            "use_postgres": bool,
        }
    """
    q = question.lower()
    words = set(re.findall(r"\b\w+\b", q))
    phrases = [kw for kw in _SQL_KEYWORDS if " " in kw and kw in q]
    single = words & {kw for kw in _SQL_KEYWORDS if " " not in kw}
    sql_hit = bool(single | set(phrases))

    # Detect whether there's also an open-ended component
    open_ended = any(
        q.startswith(p)
        for p in ("what", "why", "how", "explain", "describe", "summarize", "tell me")
    )

    if sql_hit and open_ended:
        strategy = "hybrid"
    elif sql_hit:
        strategy = "sql"
    else:
        strategy = "rag"

    return {
        "strategy": strategy,
        "collections": _ALL_RAG_COLLECTIONS,
        "use_postgres": strategy in ("sql", "hybrid"),
    }
