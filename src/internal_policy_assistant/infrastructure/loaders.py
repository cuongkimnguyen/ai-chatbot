from __future__ import annotations

import hashlib
from pathlib import Path

from internal_policy_assistant.domain.models import LoadedDocument


class DocumentLoader:
    SUPPORTED_SUFFIXES = {".txt", ".md"}

    def load_directory(self, directory: Path) -> list[LoadedDocument]:
        if not directory.exists():
            raise FileNotFoundError(f"Data directory not found: {directory}")

        documents: list[LoadedDocument] = []
        for path in sorted(directory.rglob("*")):
            if path.is_file() and path.suffix.lower() in self.SUPPORTED_SUFFIXES:
                documents.append(self.load_file(path))
        return documents

    def load_file(self, path: Path) -> LoadedDocument:
        content = path.read_text(encoding="utf-8")
        doc_id = hashlib.md5(str(path.resolve()).encode("utf-8")).hexdigest()

        return LoadedDocument(
            doc_id=doc_id,
            source_path=str(path),
            file_name=path.name,
            content=content,
        )
