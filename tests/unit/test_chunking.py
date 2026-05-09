from internal_policy_assistant.domain.models import LoadedDocument
from internal_policy_assistant.infrastructure.chunking import TextChunker


def test_chunk_document_creates_multiple_chunks() -> None:
    content = "A" * 1200
    document = LoadedDocument(
        doc_id="doc-1",
        source_path="sample.md",
        file_name="sample.md",
        content=content,
    )

    chunker = TextChunker(chunk_size=500, chunk_overlap=100)
    chunks = chunker.chunk_document(document)

    assert len(chunks) >= 2
    assert chunks[0].chunk_id == "doc-1#chunk-0"
    assert chunks[1].chunk_id == "doc-1#chunk-1"


def test_chunker_rejects_invalid_overlap() -> None:
    try:
        TextChunker(chunk_size=100, chunk_overlap=100)
        raise AssertionError("Expected ValueError")
    except ValueError as exc:
        assert "chunk_overlap" in str(exc)
