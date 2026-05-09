from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

from internal_policy_assistant.tools import demo_repositories as repo

_LANGGRAPH_REQUIRED = {
    "test_graph_nodes.py",
    "test_leave_workflow.py",
    "test_workflow_graph.py",
    "test_langgraph_multiturn.py",
    "test_leave_multiturn.py",
}


def _langgraph_available() -> bool:
    return importlib.util.find_spec("langgraph") is not None


def pytest_ignore_collect(collection_path: Path, config: pytest.Config) -> bool:  # type: ignore[override]
    if collection_path.name in _LANGGRAPH_REQUIRED and not _langgraph_available():
        return True
    return False


@pytest.fixture(autouse=True)
def reset_demo_state() -> None:
    repo.reset_demo_state()
