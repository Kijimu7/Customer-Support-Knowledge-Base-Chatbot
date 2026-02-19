"""Chat page — natural-language Q&A with source attribution."""
from __future__ import annotations

import sys
from pathlib import Path

_ROOT = Path(__file__).parents[2]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

import streamlit as st

st.set_page_config(page_title="Chat — FAQ Assistant", page_icon="💬", layout="wide")

# Ensure system is initialised (picks up the cached resource from app.py)
from frontend.app import init_system
init_system()

from core.query_router import route
from core.rag_engine import query_collections
from core.mcp_client import call_tool
from core.llm_client import get_llm
import toml

_settings = toml.load(_ROOT / "config" / "settings.toml")


# ---------------------------------------------------------------------------
# Session state
# ---------------------------------------------------------------------------

if "messages" not in st.session_state:
    st.session_state.messages = []


# ---------------------------------------------------------------------------
# SQL answer helper
# ---------------------------------------------------------------------------

def _answer_with_sql(question: str, schema: str) -> dict:
    """Generate SQL via LLM, execute it, then summarise the result."""
    llm = get_llm()
    sql_prompt = (
        f"Given this PostgreSQL schema:\n{schema}\n\n"
        f"Write a single SELECT query to answer: {question}\n"
        "Return only the SQL, no explanation."
    )
    sql_response = llm.complete(sql_prompt)
    sql = str(sql_response).strip().strip("```sql").strip("```").strip()

    try:
        raw = call_tool("postgres", "execute_sql", {"sql": sql})
        result_text = str(raw)
    except Exception as exc:
        result_text = f"SQL execution failed: {exc}"

    summary_prompt = (
        f"Question: {question}\nSQL used: {sql}\nResult:\n{result_text}\n\n"
        "Answer the question concisely based on the SQL result."
    )
    answer = str(llm.complete(summary_prompt)).strip()
    return {
        "answer": answer,
        "sources": [{"text": f"SQL: {sql}\n\nResult: {result_text[:300]}", "collection": "postgres", "metadata": {}}],
    }


# ---------------------------------------------------------------------------
# UI
# ---------------------------------------------------------------------------

st.title("💬 Chat")
st.caption("Ask questions about your PostgreSQL database, CSV files, emails, Drive, and Dropbox.")

# Render conversation history
for msg in st.session_state.messages:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])
        if msg.get("sources"):
            with st.expander(f"Sources ({len(msg['sources'])})"):
                for src in msg["sources"]:
                    col = src.get("collection", "unknown")
                    fname = src.get("metadata", {}).get("filename") or src.get("metadata", {}).get("subject", "")
                    label = f"**[{col}]** {fname}" if fname else f"**[{col}]**"
                    st.markdown(label)
                    st.code(src.get("text", "")[:400], language=None)

# Chat input
if prompt := st.chat_input("Ask a question..."):
    # Show user message
    st.session_state.messages.append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)

    # Generate answer
    with st.chat_message("assistant"):
        with st.spinner("Thinking..."):
            routing = route(prompt)
            strategy = routing["strategy"]
            result: dict = {"answer": "", "sources": []}

            if strategy == "sql":
                try:
                    schema = str(call_tool("postgres", "get_schema", {}))
                    result = _answer_with_sql(prompt, schema)
                except Exception as exc:
                    result = {"answer": f"Could not reach PostgreSQL: {exc}", "sources": []}

            elif strategy == "hybrid":
                # Run RAG and SQL in parallel (sequential here for simplicity)
                rag_result = query_collections(prompt, routing["collections"])
                try:
                    schema = str(call_tool("postgres", "get_schema", {}))
                    sql_result = _answer_with_sql(prompt, schema)
                    # Merge context
                    combined_context = (
                        f"From documents:\n{rag_result['answer']}\n\n"
                        f"From database:\n{sql_result['answer']}"
                    )
                    llm = get_llm()
                    merged = llm.complete(
                        f"Combine the following two answers into one coherent response:\n\n"
                        f"{combined_context}\n\nQuestion: {prompt}\n\nCombined answer:"
                    )
                    result = {
                        "answer": str(merged).strip(),
                        "sources": rag_result["sources"] + sql_result["sources"],
                    }
                except Exception:
                    result = rag_result

            else:  # rag
                result = query_collections(prompt, routing["collections"])

        st.markdown(result["answer"])
        if result.get("sources"):
            with st.expander(f"Sources ({len(result['sources'])})"):
                for src in result["sources"]:
                    col = src.get("collection", "unknown")
                    fname = src.get("metadata", {}).get("filename") or src.get("metadata", {}).get("subject", "")
                    label = f"**[{col}]** {fname}" if fname else f"**[{col}]**"
                    st.markdown(label)
                    st.code(src.get("text", "")[:400], language=None)

    st.session_state.messages.append({
        "role": "assistant",
        "content": result["answer"],
        "sources": result.get("sources", []),
    })
