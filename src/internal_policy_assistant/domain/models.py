from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(slots=True)
class LoadedDocument:
    doc_id: str
    source_path: str
    file_name: str
    content: str
    section_title: str | None = None


@dataclass(slots=True)
class Chunk:
    chunk_id: str
    doc_id: str
    file_name: str
    source_path: str
    text: str
    section_title: str | None = None
    metadata: dict[str, str] = field(default_factory=dict)


@dataclass(slots=True)
class RetrievedChunk:
    chunk_id: str
    text: str
    metadata: dict[str, str]
    score: float


@dataclass(slots=True)
class AnswerResult:
    answer: str
    citations: list[str]
    retrieved_chunks: list[RetrievedChunk]


@dataclass(slots=True)
class PolicyMeta:
    """Frontmatter metadata from a structured policy document."""

    policy_id: str
    title: str
    version: str
    effective_date: str
    owner: str
    status: str


@dataclass(slots=True)
class PolicySection:
    """A single section extracted from a structured policy markdown file."""

    section_id: str  # e.g. "LEAVE-001-S1"
    heading: str  # full heading text
    level: int  # heading depth (1-4)
    content: str  # body text under this heading
    parent_heading: str | None  # parent heading text
    policy: PolicyMeta | None = None  # backlink to document metadata
    source_path: str = ""

    @property
    def full_text(self) -> str:
        """Heading + content for search/display."""
        return f"{self.heading}\n{self.content}".strip()


@dataclass(slots=True)
class Evidence:
    """Structured evidence returned with every policy answer."""

    text: str
    section_id: str
    heading: str
    policy_id: str
    title: str
    version: str
    effective_date: str
    owner: str
    status: str
    source_path: str
    score: float = 0.0
