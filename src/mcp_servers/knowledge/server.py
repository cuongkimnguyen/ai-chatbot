"""Knowledge MCP server — exposes search_knowledge and compare_policies."""
from __future__ import annotations
import logging
import os
import sys
from typing import Any
from mcp.server.fastmcp import FastMCP

logger = logging.getLogger(__name__)


def search_knowledge_fn(query: str, *, knowledge_tool: Any) -> str:
    """Search the knowledge base. Returns formatted evidence or an error string."""
    try:
        result = knowledge_tool.run(query)
    except Exception as exc:
        return f"Knowledge search failed: {exc}"
    if not result.chunks:
        return "No relevant information found in the knowledge base for this query."
    parts: list[str] = []
    for chunk in result.chunks:
        meta = chunk.metadata
        header_parts = [f"Source: {meta.get('file_name', 'unknown')}"]
        for key, label in [("policy_id", "Policy"), ("section_id", "Section"), ("version", "Version"), ("effective_date", "Effective")]:
            val = meta.get(key, "")
            if val:
                header_parts.append(f"{label}: {val}")
        header = " | ".join(header_parts)
        body = chunk.text.strip()
        heading = meta.get("heading", "")
        if heading:
            body = f"**{heading}**\n{body}"
        parts.append(f"[{header}]\n{body}")
    return "\n\n---\n\n".join(parts)


def compare_policies_fn(policy_a: str, policy_b: str, topic: str = "", *, knowledge_tool: Any) -> str:
    """Compare two policies. Returns interleaved evidence chunks."""
    try:
        result = knowledge_tool.compare(policy_a, policy_b, topic)
    except Exception as exc:
        return f"Policy comparison failed: {exc}"
    if not result.chunks:
        return f"No comparable sections found between {policy_a} and {policy_b}."
    parts: list[str] = []
    for chunk in result.chunks:
        meta = chunk.metadata
        label = f"[{meta.get('policy_id', '?')} / {meta.get('section_id', '?')}]"
        body = chunk.text.strip()
        heading = meta.get("heading", "")
        if heading:
            body = f"**{heading}**\n{body}"
        parts.append(f"{label}\n{body}")
    return "\n\n---\n\n".join(parts)


mcp_server = FastMCP("knowledge")
_knowledge_tool: Any = None


@mcp_server.tool()
def search_knowledge(query: str) -> str:
    """Search the internal policy knowledge base for company policy information.
    Always use this tool before answering any policy question.
    Returns relevant text excerpts with source metadata.
    """
    if _knowledge_tool is None:
        return "Knowledge tool not initialized. Server startup may have failed."
    return search_knowledge_fn(query, knowledge_tool=_knowledge_tool)


@mcp_server.tool()
def compare_policies(policy_a: str, policy_b: str, topic: str = "") -> str:
    """Compare two policies side by side, optionally filtered by topic.
    Args:
        policy_a: First policy ID (e.g. 'LEAVE-001').
        policy_b: Second policy ID (e.g. 'WFH-001').
        topic: Optional keyword to narrow the comparison.
    """
    if _knowledge_tool is None:
        return "Knowledge tool not initialized. Server startup may have failed."
    return compare_policies_fn(policy_a, policy_b, topic, knowledge_tool=_knowledge_tool)


def main() -> None:
    global _knowledge_tool
    project_root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    if project_root not in sys.path:
        sys.path.insert(0, project_root)
    from internal_policy_assistant.config import get_settings
    from internal_policy_assistant.infrastructure.embeddings import OpenAIEmbeddingProvider
    from internal_policy_assistant.infrastructure.hybrid_retriever import HybridRetriever, PageIndexRetriever, VectorRetriever
    from internal_policy_assistant.infrastructure.pageindex import PageIndex
    from internal_policy_assistant.infrastructure.vectorstore import ChromaVectorStore
    from internal_policy_assistant.tools.knowledge_search import KnowledgeSearchTool
    settings = get_settings()
    api_key = settings.openai_api_key or ""
    embedder = OpenAIEmbeddingProvider(api_key=settings.openai_embedding_api_key or api_key, base_url=settings.openai_embedding_base_url, model=settings.openai_embedding_model)
    vectorstore = None
    try:
        vectorstore = ChromaVectorStore(collection_name=settings.chroma_collection, mode=settings.vectorstore_mode, host=settings.chroma_host, port=settings.chroma_port, persist_directory=settings.chroma_persist_dir)
    except Exception as exc:
        logger.warning("ChromaDB unavailable — vector fallback disabled: %s", exc)
    page_index = PageIndex()
    page_index.load_directory(settings.data_dir / "policies")
    pi_retriever = PageIndexRetriever(page_index) if page_index else None
    vec_retriever = VectorRetriever(embedder, vectorstore, top_k=settings.top_k) if vectorstore else None
    hybrid = HybridRetriever(pageindex=pi_retriever, vector=vec_retriever)
    _knowledge_tool = KnowledgeSearchTool(embedding_provider=embedder, vectorstore=vectorstore, top_k=settings.top_k, hybrid_retriever=hybrid)
    port = int(os.getenv("MCP_KNOWLEDGE_PORT", "8101"))
    mcp_server.run(transport="sse", host="0.0.0.0", port=port)


if __name__ == "__main__":
    main()
