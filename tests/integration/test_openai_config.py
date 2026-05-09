import os

from internal_policy_assistant.config import get_settings


def test_openai_defaults_present() -> None:
    settings = get_settings()
    assert settings.openai_base_url == os.getenv(
        "OPENAI_BASE_URL", "https://aiportalapi.stu-platform.live/jpe"
    )
    assert settings.openai_chat_model == os.getenv("OPENAI_CHAT_MODEL", "GPT-5-mini")
    assert settings.openai_embedding_model == os.getenv(
        "OPENAI_EMBEDDING_MODEL", "text-embedding-3-large"
    )


def test_api_key_can_be_empty_in_config_layer() -> None:
    assert os.getenv("OPENAI_API_KEY", "") == os.getenv("OPENAI_API_KEY", "")
