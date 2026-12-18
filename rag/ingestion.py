"""Document ingestion boundary for future PDF/embedding backends."""

from pathlib import Path
import shutil


def list_policy_documents() -> list[str]:
    return sorted(path.name for path in (Path(__file__).resolve().parents[1] / "documents" / "banking_policies").glob("*"))


def store_policy_pdf(source, filename: str) -> str:
    """Store an uploaded PDF in the controlled policy directory."""
    if not filename.lower().endswith(".pdf"):
        raise ValueError("Only PDF policy documents are accepted")
    target_dir = Path(__file__).resolve().parents[1] / "documents" / "banking_policies"
    target_dir.mkdir(parents=True, exist_ok=True)
    safe_name = Path(filename).name
    target = target_dir / safe_name
    with target.open("wb") as destination:
        shutil.copyfileobj(source, destination)
    return safe_name


def extract_pdf_pages(path: Path) -> list[dict[str, str | int]]:
    """Extract page-aware text for indexing and citations."""
    from pypdf import PdfReader
    return [{"page": number, "text": page.extract_text() or ""} for number, page in enumerate(PdfReader(str(path)).pages, 1)]


def index_policy_pdf(path: Path) -> int:
    """Index PDF chunks into Chroma when available; return indexed chunk count."""
    from rag.vector_store import get_vector_store
    pages = extract_pdf_pages(path)
    collection = get_vector_store()
    documents, ids, metadatas = [], [], []
    for page in pages:
        text = str(page["text"]).strip()
        if text:
            documents.append(text[:4000])
            ids.append(f"{path.name}:{page['page']}")
            metadatas.append({"source": path.name, "page": page["page"]})
    if documents:
        collection.upsert(ids=ids, documents=documents, metadatas=metadatas)
    return len(documents)
