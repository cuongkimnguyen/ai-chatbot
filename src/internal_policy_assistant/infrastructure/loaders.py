from __future__ import annotations

import hashlib
import logging
from pathlib import Path

from internal_policy_assistant.domain.models import LoadedDocument

logger = logging.getLogger(__name__)


class DocumentLoader:
    """Loads .txt and .md files as plain text."""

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


class DocxLoader:
    """Loads .docx files and converts paragraphs to markdown-like text.

    Paragraph styles are mapped as follows:
      Title           → # heading
      Heading 1       → ## heading
      Heading 2       → ### heading
      Heading 3/4     → #### heading
      List Paragraph  → - bullet
      Normal / Body Text / everything else → plain paragraph

    The resulting text is suitable for both PageIndex section parsing
    (when the document has heading styles) and TextChunker sentence splitting.

    A lightweight metadata block is prepended so PageIndex can attach a
    policy_id and title to every section even when no YAML frontmatter exists.
    """

    SUPPORTED_SUFFIXES = {".docx"}

    # Heading style name prefixes recognised from python-docx
    _HEADING_STYLES: dict[str, str] = {
        "title": "#",
        "heading 1": "##",
        "heading 2": "###",
        "heading 3": "####",
        "heading 4": "#####",
    }

    def load_file(self, path: Path) -> LoadedDocument:
        try:
            import docx as python_docx  # noqa: PLC0415
        except ImportError as exc:
            raise ImportError(
                "python-docx is required for .docx support. "
                "Install with: pip install python-docx"
            ) from exc

        doc = python_docx.Document(str(path))
        company = path.stem  # e.g. "Discord", "Zoom"
        doc_id = hashlib.md5(str(path.resolve()).encode("utf-8")).hexdigest()

        # Build a minimal frontmatter so PageIndex attaches metadata to sections
        lines: list[str] = [
            "---",
            f"policy_id: {_slugify(company)}",
            f"title: {company} Terms of Service",
            "version: 1.0",
            "effective_date: 2024-01-01",
            "owner: Legal",
            "status: active",
            "---",
            "",
        ]

        prev_was_heading = False
        for para in doc.paragraphs:
            text = para.text.strip()
            if not text:
                prev_was_heading = False
                continue

            style_lower = para.style.name.lower()
            prefix = self._HEADING_STYLES.get(style_lower)

            if prefix:
                lines.append(f"\n{prefix} {text}")
                prev_was_heading = True
            elif style_lower == "list paragraph":
                lines.append(f"- {text}")
                prev_was_heading = False
            else:
                # For plain paragraphs, add a blank line before if
                # the previous element was a heading (avoids orphaned text).
                if prev_was_heading:
                    lines.append("")
                lines.append(text)
                prev_was_heading = False

        content = "\n".join(lines)

        return LoadedDocument(
            doc_id=doc_id,
            source_path=str(path),
            file_name=path.name,
            content=content,
            section_title=company,
        )

    def load_directory(self, directory: Path) -> list[LoadedDocument]:
        if not directory.exists():
            raise FileNotFoundError(f"Data directory not found: {directory}")

        documents: list[LoadedDocument] = []
        for path in sorted(directory.rglob("*.docx")):
            if path.is_file():
                try:
                    documents.append(self.load_file(path))
                except Exception as exc:  # noqa: BLE001
                    logger.warning("Skipping %s — failed to load: %s", path.name, exc)
        return documents


class PolicyLoader:
    """Unified loader that dispatches to DocumentLoader or DocxLoader by extension.

    Usage::

        loader = PolicyLoader()
        docs = loader.load_directory(Path("data/policies/"))
    """

    def __init__(self) -> None:
        self._text_loader = DocumentLoader()
        self._docx_loader = DocxLoader()

    def load_file(self, path: Path) -> LoadedDocument:
        if path.suffix.lower() == ".docx":
            return self._docx_loader.load_file(path)
        return self._text_loader.load_file(path)

    def load_directory(self, directory: Path) -> list[LoadedDocument]:
        if not directory.exists():
            raise FileNotFoundError(f"Data directory not found: {directory}")

        documents: list[LoadedDocument] = []
        for path in sorted(directory.rglob("*")):
            if not path.is_file():
                continue
            suffix = path.suffix.lower()
            if suffix == ".docx":
                try:
                    documents.append(self._docx_loader.load_file(path))
                except Exception as exc:  # noqa: BLE001
                    logger.warning("Skipping %s: %s", path.name, exc)
            elif suffix in DocumentLoader.SUPPORTED_SUFFIXES:
                documents.append(self._text_loader.load_file(path))
        return documents


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------


def _slugify(name: str) -> str:
    """Convert a company name to a safe policy_id, e.g. 'Baidu AI Cloud' → 'BAIDU-AI-CLOUD'."""
    return name.upper().replace(" ", "-").replace(".", "-")
