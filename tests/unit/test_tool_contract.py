"""Tests for tools/tool_contract.py."""

from internal_policy_assistant.tools.tool_contract import ToolResult, format_result, make_result


class TestMakeResult:
    def test_default_success(self):
        r = make_result(message="ok")
        assert r["success"] is True
        assert r["message"] == "ok"
        assert r["demo_mode"] is True
        assert "trace_id" in r
        assert r["requires_confirmation"] is False

    def test_failure(self):
        r = make_result(success=False, message="bad")
        assert r["success"] is False

    def test_data_dict(self):
        r = make_result(data={"a": 1})
        assert r["data"] == {"a": 1}

    def test_data_list(self):
        r = make_result(data=[{"x": 1}, {"x": 2}])
        assert len(r["data"]) == 2

    def test_requires_confirmation(self):
        r = make_result(requires_confirmation=True)
        assert r["requires_confirmation"] is True

    def test_trace_id_unique(self):
        r1 = make_result()
        r2 = make_result()
        assert r1["trace_id"] != r2["trace_id"]


class TestFormatResult:
    def test_demo_mode_label(self):
        r = make_result(message="hello", demo_mode=True)
        text = format_result(r)
        assert "[DEMO_MODE]" in text

    def test_confirmation_label(self):
        r = make_result(message="confirm?", requires_confirmation=True)
        text = format_result(r)
        assert "[CONFIRMATION REQUIRED]" in text

    def test_error_label(self):
        r = make_result(success=False, message="oops")
        text = format_result(r)
        assert "ERROR" in text

    def test_dict_data_formatted(self):
        r = make_result(data={"leave": 10})
        text = format_result(r)
        assert "leave: 10" in text

    def test_list_data_formatted(self):
        r = make_result(data=[{"id": "A"}, {"id": "B"}])
        text = format_result(r)
        assert "id: A" in text
        assert "id: B" in text

    def test_trace_id_in_output(self):
        r = make_result(message="x")
        text = format_result(r)
        assert "(trace:" in text
