from __future__ import annotations

import json
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path

from internal_policy_assistant.workflow.state import ChatGraphState


class ConversationLogger:
    def __init__(self, log_path: str = "./logs/conversations.jsonl") -> None:
        self.log_path = Path(log_path)
        self.log_path.parent.mkdir(parents=True, exist_ok=True)

    def log_turn(self, state: ChatGraphState) -> None:
        payload = {
            "timestamp": datetime.now(UTC).isoformat(),
            "session_id": state.session_id,
            "turn_id": state.turn_id,
            "user_query": state.user_query,
            # RAG fields
            "citations": state.citations,
            "answer_text": state.answer_text,
            "audio_path": state.audio_path,
            "retrieved_chunks": [
                {"chunk_id": c.chunk_id, "score": c.score, "metadata": c.metadata}
                for c in state.retrieved_chunks
            ],
            "history": [asdict(item) for item in state.history],
            "errors": state.errors,
            # Leave ticket fields
            "detected_intent": state.intent,
            "extracted_fields": state.ticket_fields,
            "missing_fields": state.missing_fields,
            "confirmation_status": ("awaiting" if state.awaiting_confirmation else "not_awaiting"),
            "final_ticket_payload": state.ticket_fields if state.submission_result else None,
            "ticket_creation_result": state.submission_result,
        }
        with self.log_path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(payload, ensure_ascii=False) + "\n")
