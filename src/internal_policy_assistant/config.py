from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()


@dataclass(slots=True)
class Settings:
    # Chat model credentials
    openai_api_key: str | None = os.getenv("OPENAI_API_KEY")
    openai_base_url: str = os.getenv("OPENAI_BASE_URL", "https://aiportalapi.stu-platform.live/jpe")
    openai_chat_model: str = os.getenv("OPENAI_CHAT_MODEL", "GPT-5-mini")

    # Embedding model credentials — may differ from the chat model's key and endpoint.
    # If OPENAI_EMBEDDING_API_KEY is not set, falls back to OPENAI_API_KEY.
    # If OPENAI_EMBEDDING_BASE_URL is not set, falls back to OPENAI_BASE_URL.
    openai_embedding_model: str = os.getenv("OPENAI_EMBEDDING_MODEL", "text-embedding-3-large")
    openai_embedding_api_key: str | None = os.getenv(
        "OPENAI_EMBEDDING_API_KEY", os.getenv("OPENAI_API_KEY")
    )
    openai_embedding_base_url: str = os.getenv(
        "OPENAI_EMBEDDING_BASE_URL",
        os.getenv("OPENAI_BASE_URL", "https://aiportalapi.stu-platform.live/jpe"),
    )

    chroma_host: str = os.getenv("CHROMA_HOST", "localhost")
    chroma_port: int = int(os.getenv("CHROMA_PORT", "8000"))
    chroma_collection: str = os.getenv("CHROMA_COLLECTION", "internal_policy_chunks")
    chroma_persist_dir: str = os.getenv("CHROMA_PERSIST_DIR", "./.chroma")
    vectorstore_mode: str = os.getenv("VECTORSTORE_MODE", "http")

    top_k: int = int(os.getenv("TOP_K", "3"))
    chunk_size: int = int(os.getenv("CHUNK_SIZE", "700"))
    chunk_overlap: int = int(os.getenv("CHUNK_OVERLAP", "100"))
    data_dir: Path = Path(os.getenv("DATA_DIR", "./data"))

    tts_output_dir: str = os.getenv("TTS_OUTPUT_DIR", "./outputs/audio")
    tts_model: str = os.getenv("TTS_MODEL", "facebook/mms-tts-eng")
    conversation_log_path: str = os.getenv("CONVERSATION_LOG_PATH", "./logs/conversations.jsonl")

    # Leave ticket defaults — used when the user does not provide their employee ID.
    default_employee_id: str = os.getenv("DEFAULT_EMPLOYEE_ID", "EMP-UNKNOWN")

    # MCP server URLs — override in .env for Docker Compose
    mcp_knowledge_url: str = os.getenv("MCP_KNOWLEDGE_URL", "http://localhost:8101/sse")
    mcp_employee_url: str = os.getenv("MCP_EMPLOYEE_URL", "http://localhost:8102/sse")
    mcp_ticket_url: str = os.getenv("MCP_TICKET_URL", "http://localhost:8103/sse")
    mcp_approval_url: str = os.getenv("MCP_APPROVAL_URL", "http://localhost:8104/sse")
    mcp_notify_url: str = os.getenv("MCP_NOTIFY_URL", "http://localhost:8105/sse")
    mcp_admin_url: str = os.getenv("MCP_ADMIN_URL", "http://localhost:8106/sse")

    # Agent observability — step traces written here (separate from conversations.jsonl).
    agent_trace_log_path: str = os.getenv("AGENT_TRACE_LOG_PATH", "./logs/agent_traces.jsonl")


def get_settings() -> Settings:
    return Settings()
