from pathlib import Path

from internal_policy_assistant.infrastructure.loaders import DocumentLoader


def test_load_single_file(tmp_path: Path) -> None:
    file_path = tmp_path / "policy.md"
    file_path.write_text("# Policy\nHello world", encoding="utf-8")

    loader = DocumentLoader()
    doc = loader.load_file(file_path)

    assert doc.file_name == "policy.md"
    assert "Hello world" in doc.content
    assert doc.source_path.endswith("policy.md")


def test_load_directory_only_supported_files(tmp_path: Path) -> None:
    (tmp_path / "a.md").write_text("A", encoding="utf-8")
    (tmp_path / "b.txt").write_text("B", encoding="utf-8")
    (tmp_path / "c.pdf").write_text("ignored", encoding="utf-8")

    loader = DocumentLoader()
    docs = loader.load_directory(tmp_path)

    assert len(docs) == 2
    file_names = sorted(doc.file_name for doc in docs)
    assert file_names == ["a.md", "b.txt"]
