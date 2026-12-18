"""Small policy retrieval service with optional Chroma integration boundary."""

from pathlib import Path

POLICY_DIR = Path(__file__).resolve().parents[1] / "documents" / "banking_policies"


def search_policies(query: str, limit: int = 1) -> list[dict[str, str | int]]:
    """Return matching synthetic policy excerpts and source names.

    This deterministic lexical retriever keeps local development usable without an API key;
    the ingestion module provides the Chroma/OpenAI embedding upgrade path.
    """
    terms = {word.lower() for word in query.split() if len(word) > 2}
    # Prefer semantic Chroma retrieval when OpenAI embeddings are configured;
    # keep the local page-aware lexical path as a deterministic offline fallback.
    try:
        from config.settings import get_settings
        if get_settings().openai_api_key:
            from rag.vector_store import get_vector_store
            matches = get_vector_store().query(query_texts=[query], n_results=limit)
            documents = (matches.get("documents") or [[]])[0]
            metadatas = (matches.get("metadatas") or [[]])[0]
            if documents:
                return [{"source": meta.get("source", "policy document"), "page": meta.get("page", 1), "excerpt": doc[:700], "score": 1} for doc, meta in zip(documents, metadatas)]
    except Exception:
        pass
    results = []
    for path in sorted(POLICY_DIR.glob("*.md")):
        text = path.read_text(encoding="utf-8")
        score = sum(text.lower().count(term) for term in terms)
        if score:
            excerpt = " ".join(text.split())[:700]
            results.append({"source": path.name, "page": 1, "excerpt": excerpt, "score": score})
    for path in sorted(POLICY_DIR.glob("*.pdf")):
        try:
            from pypdf import PdfReader
            pages = PdfReader(str(path)).pages
        except Exception:
            pages = []
        for page_number, page in enumerate(pages, 1):
            text = page.extract_text() or ""
            score = sum(text.lower().count(term) for term in terms)
            if score:
                results.append({"source": path.name, "page": page_number, "excerpt": " ".join(text.split())[:700], "score": score})
    # Return the strongest citation by default so the assistant does not overwhelm
    # employees with loosely related policy documents.
    return sorted(results, key=lambda item: int(item["score"]), reverse=True)[:limit]
