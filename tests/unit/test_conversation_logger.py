from __future__ import annotations

import json

from internal_policy_assistant.observability.conversation_logger import ConversationLogger
from internal_policy_assistant.workflow.state import ChatGraphState


def test_conversation_logger_writes_jsonl(tmp_path):
    log_path = tmp_path / "conversations.jsonl"
    logger = ConversationLogger(str(log_path))
    state = ChatGraphState(session_id="s1", turn_id=1, user_query="hello", answer_text="hi")

    logger.log_turn(state)

    lines = log_path.read_text(encoding="utf-8").strip().splitlines()
    assert len(lines) == 1
    payload = json.loads(lines[0])
    assert payload["session_id"] == "s1"
    assert payload["turn_id"] == 1
    assert payload["answer_text"] == "hi"
