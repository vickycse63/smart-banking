"""Optional Chroma vector-store adapter."""

from config.settings import get_settings


def get_vector_store():
    """Create a Chroma store only when the optional dependency is installed."""
    import chromadb

    settings = get_settings()
    client = chromadb.PersistentClient(path=settings.chroma_persist_directory)
    embedding_function = None
    if settings.openai_api_key:
        from chromadb.utils.embedding_functions import OpenAIEmbeddingFunction
        embedding_function = OpenAIEmbeddingFunction(api_key=settings.openai_api_key, model_name="text-embedding-3-small")
    return client.get_or_create_collection("smartbank_policies", embedding_function=embedding_function)
