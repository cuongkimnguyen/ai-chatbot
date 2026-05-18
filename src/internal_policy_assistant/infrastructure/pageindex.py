"""PageIndex: section-aware retriever for structured policy markdown.

Parses markdown files that follow the convention in
``docs/hackathon/pageindex_policy_structure.md`` — YAML frontmatter plus
nested ``#``-headings with optional section IDs (e.g. ``### LEAVE-001-S1 …``).

The index is a flat list of ``PolicySection`` objects built at load time.
Search is keyword/section-ID based (no embeddings needed).
"""

from __future__ import annotations

import re
from datetime import date
from pathlib import Path
from typing import Sequence

from internal_policy_assistant.domain.models import Evidence, PolicyMeta, PolicySection

# ---------------------------------------------------------------------------
# Frontmatter parser (lightweight — no PyYAML dependency required)
# ---------------------------------------------------------------------------

_FRONTMATTER_RE = re.compile(r"\A---\s*\n(.*?)\n---\s*\n", re.DOTALL)
_HEADING_RE = re.compile(r"^(#{1,6})\s+(.+)$", re.MULTILINE)
_SECTION_ID_RE = re.compile(r"^([A-Z]+-\d+-S\d+)\b")
_QUERY_TOKEN_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]+")
_STOPWORDS = {
    "a", "an", "and", "any", "are", "be", "by", "for", "from", "how", "in",
    "into", "is", "it", "me", "my", "not", "of", "on", "or", "our", "please",
    "the", "their", "this", "to", "what", "when", "where", "which", "with", "you",
}
_GENERIC_QUERY_TERMS = {"policy", "policies", "article", "articles", "section", "sections", "rule", "rules"}


def _parse_frontmatter(text: str) -> tuple[dict[str, str], str]:
    """Return (metadata_dict, body_without_frontmatter)."""
    m = _FRONTMATTER_RE.match(text)
    if not m:
        return {}, text
    raw = m.group(1)
    meta: dict[str, str] = {}
    for line in raw.splitlines():
        if ":" in line:
            key, _, value = line.partition(":")
            meta[key.strip()] = value.strip()
    return meta, text[m.end() :]


def _meta_from_dict(d: dict[str, str]) -> PolicyMeta:
    return PolicyMeta(
        policy_id=d.get("policy_id", ""),
        title=d.get("title", ""),
        version=d.get("version", ""),
        effective_date=d.get("effective_date", ""),
        owner=d.get("owner", ""),
        status=d.get("status", ""),
    )


# ---------------------------------------------------------------------------
# Section parser
# ---------------------------------------------------------------------------


def parse_policy_sections(text: str, source_path: str = "") -> list[PolicySection]:
    """Parse a structured policy markdown string into ``PolicySection`` list.

    Each heading becomes a section.  The body text between two consecutive
    headings is attached to the *first* heading.
    """
    meta_dict, body = _parse_frontmatter(text)
    policy = _meta_from_dict(meta_dict) if meta_dict else None

    headings: list[tuple[int, str, int]] = []  # (level, heading_text, char_offset)
    for m in _HEADING_RE.finditer(body):
        level = len(m.group(1))
        headings.append((level, m.group(2).strip(), m.start()))

    if not headings:
        return []

    sections: list[PolicySection] = []
    parent_stack: list[str] = []  # heading text at each depth

    for idx, (level, heading_text, start) in enumerate(headings):
        # content = text between this heading and the next (or end)
        content_start = body.index("\n", start) + 1 if "\n" in body[start:] else len(body)
        content_end = headings[idx + 1][2] if idx + 1 < len(headings) else len(body)
        content = body[content_start:content_end].strip()

        # Maintain parent stack
        while len(parent_stack) >= level:
            parent_stack.pop()
        parent_heading = parent_stack[-1] if parent_stack else None
        parent_stack.append(heading_text)

        # Extract section ID from heading if present (e.g. "LEAVE-001-S1 Eligible Employees")
        sid_match = _SECTION_ID_RE.match(heading_text)
        section_id = sid_match.group(1) if sid_match else f"S-L{level}-{idx}"

        sections.append(
            PolicySection(
                section_id=section_id,
                heading=heading_text,
                level=level,
                content=content,
                parent_heading=parent_heading,
                policy=policy,
                source_path=source_path,
            )
        )

    return sections


# ---------------------------------------------------------------------------
# PageIndex
# ---------------------------------------------------------------------------


class PageIndex:
    """In-memory index of ``PolicySection`` objects from structured markdown.

    Supports:
    - keyword search across section text
    - section ID lookup
    - effective-date filtering
    - policy comparison (return sections from multiple policies)
    """

    def __init__(self) -> None:
        self._sections: list[PolicySection] = []
        self._by_id: dict[str, PolicySection] = {}
        self._by_policy: dict[str, list[PolicySection]] = {}

    # -- loading -----------------------------------------------------------

    def load_file(self, path: Path) -> int:
        """Parse one markdown file and add its sections. Returns count added."""
        text = path.read_text(encoding="utf-8")
        sections = parse_policy_sections(text, source_path=str(path))
        for s in sections:
            self._sections.append(s)
            self._by_id[s.section_id] = s
            pid = s.policy.policy_id if s.policy else ""
            self._by_policy.setdefault(pid, []).append(s)
        return len(sections)

    def load_directory(self, directory: Path) -> int:
        """Load all ``.md`` files under *directory*. Returns total sections."""
        total = 0
        if not directory.exists():
            return 0
        for p in sorted(directory.rglob("*.md")):
            total += self.load_file(p)
        return total

    @property
    def section_count(self) -> int:
        return len(self._sections)

    @property
    def policy_ids(self) -> list[str]:
        return list(self._by_policy.keys())

    # -- search ------------------------------------------------------------

    def search(
        self,
        query: str,
        *,
        top_k: int = 5,
        active_only: bool = True,
        effective_before: date | None = None,
    ) -> list[PolicySection]:
        """Keyword search across section headings and content.

        Scoring: count of query-term hits in the section's full_text (case-insensitive).
        Ties are broken by section order (earlier = higher).
        """
        terms = [
            token.lower()
            for token in _QUERY_TOKEN_RE.findall(query)
            if len(token) > 2
            and token.lower() not in _STOPWORDS
            and token.lower() not in _GENERIC_QUERY_TERMS
        ]
        if not terms:
            return []

        scored: list[tuple[float, int, PolicySection]] = []
        for idx, section in enumerate(self._sections):
            if active_only and section.policy and section.policy.status != "active":
                continue
            if effective_before and section.policy:
                try:
                    eff = date.fromisoformat(section.policy.effective_date)
                    if eff > effective_before:
                        continue
                except ValueError:
                    pass

            # Heading matches are weighted 3× — a query term in a section
            # title is a much stronger relevance signal than body mentions.
            heading_lower = section.heading.lower()
            content_lower = section.content.lower()
            heading_score = sum(heading_lower.count(t) for t in terms) * 5
            body_score = sum(content_lower.count(t) for t in terms)
            score = heading_score + body_score
            min_score = 1 if len(terms) == 1 else 2
            if score >= min_score:
                scored.append((score, idx, section))

        scored.sort(key=lambda x: (-x[0], x[1]))
        return [s for _, _, s in scored[:top_k]]

    def get_section(self, section_id: str) -> PolicySection | None:
        """Lookup a section by its ID (e.g. ``LEAVE-001-S1``)."""
        return self._by_id.get(section_id)

    def get_policy_sections(self, policy_id: str) -> list[PolicySection]:
        """Return all sections belonging to a policy."""
        return list(self._by_policy.get(policy_id, []))

    def compare_policies(
        self, policy_id_a: str, policy_id_b: str, topic: str = ""
    ) -> list[PolicySection]:
        """Return sections from both policies, optionally filtered by topic keyword."""
        sections_a = self.get_policy_sections(policy_id_a)
        sections_b = self.get_policy_sections(policy_id_b)
        combined = sections_a + sections_b
        if topic:
            topic_lower = topic.lower()
            combined = [s for s in combined if topic_lower in s.full_text.lower()]
        return combined

    # -- evidence conversion -----------------------------------------------

    @staticmethod
    def sections_to_evidence(sections: Sequence[PolicySection]) -> list[Evidence]:
        """Convert PolicySection list to Evidence list for tool responses."""
        evidence: list[Evidence] = []
        for s in sections:
            p = s.policy
            evidence.append(
                Evidence(
                    text=s.full_text,
                    section_id=s.section_id,
                    heading=s.heading,
                    policy_id=p.policy_id if p else "",
                    title=p.title if p else "",
                    version=p.version if p else "",
                    effective_date=p.effective_date if p else "",
                    owner=p.owner if p else "",
                    status=p.status if p else "",
                    source_path=s.source_path,
                )
            )
        return evidence
