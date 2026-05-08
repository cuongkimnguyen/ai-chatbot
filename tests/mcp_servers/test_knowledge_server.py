"""Unit tests for knowledge MCP server tool functions."""
from unittest.mock import MagicMock
import pytest

from mcp_servers.knowledge.server import search_knowledge_fn, compare_policies_fn


def _make_chunk(text, metadata):
    chunk = MagicMock()
    chunk.text = text
    chunk.metadata = metadata
    return chunk

def _make_result(*chunks):
    result = MagicMock()
    result.chunks = list(chunks)
    return result


class TestSearchKnowledge:
    def test_returns_formatted_evidence_when_chunks_found(self):
        mock_tool = MagicMock()
        mock_tool.run.return_value = _make_result(
            _make_chunk("Annual leave is 20 days.", {
                "policy_id": "LEAVE-001", "section_id": "2.1", "version": "v3",
                "effective_date": "2025-01-01", "file_name": "leave_policy.md",
                "heading": "Annual Leave Entitlement",
            })
        )
        result = search_knowledge_fn("annual leave entitlement", knowledge_tool=mock_tool)
        assert "[Source: leave_policy.md" in result
        assert "LEAVE-001" in result
        assert "Annual leave is 20 days." in result

    def test_returns_not_found_message_when_no_chunks(self):
        mock_tool = MagicMock()
        mock_tool.run.return_value = _make_result()
        result = search_knowledge_fn("nonexistent topic", knowledge_tool=mock_tool)
        assert "No relevant information" in result

    def test_returns_error_message_on_exception(self):
        mock_tool = MagicMock()
        mock_tool.run.side_effect = RuntimeError("ChromaDB down")
        result = search_knowledge_fn("leave policy", knowledge_tool=mock_tool)
        assert "Knowledge search failed" in result


class TestComparePolicies:
    def test_returns_chunks_from_both_policies(self):
        mock_tool = MagicMock()
        mock_tool.compare.return_value = _make_result(
            _make_chunk("Leave is 20 days.", {"policy_id": "LEAVE-001", "section_id": "2.1", "heading": ""}),
            _make_chunk("WFH is 2 days/week.", {"policy_id": "WFH-001", "section_id": "3.1", "heading": ""}),
        )
        result = compare_policies_fn("LEAVE-001", "WFH-001", knowledge_tool=mock_tool)
        assert "LEAVE-001" in result
        assert "WFH-001" in result

    def test_returns_not_found_when_no_chunks(self):
        mock_tool = MagicMock()
        mock_tool.compare.return_value = _make_result()
        result = compare_policies_fn("LEAVE-001", "WFH-001", knowledge_tool=mock_tool)
        assert "No comparable sections" in result

    def test_returns_error_message_on_exception(self):
        mock_tool = MagicMock()
        mock_tool.compare.side_effect = RuntimeError("comparison service down")
        result = compare_policies_fn("LEAVE-001", "WFH-001", knowledge_tool=mock_tool)
        assert "Policy comparison failed" in result
