"""Startup credential resolution: DashScope-only .env must be enough to launch."""

import pytest

from cc.commands.registry import DASHSCOPE_BASE_URL, DEFAULT_DASHSCOPE_MODEL, is_dashscope_model
from cc.main import _credentials_for_model, _resolve_startup


class TestResolveStartup:
    def test_dashscope_key_alone_selects_dashscope_model(self) -> None:
        key, base_url, model = _resolve_startup(
            {"ANTHROPIC_API_KEY": "", "DASHSCOPE_API_KEY": "sk-ds"},
            model=None,
        )
        assert key == "sk-ds"
        assert base_url == DASHSCOPE_BASE_URL
        assert model == DEFAULT_DASHSCOPE_MODEL

    def test_dashscope_env_overrides_model_and_base_url(self) -> None:
        custom_url = "https://coding.dashscope.aliyuncs.com/apps/anthropic"
        key, base_url, model = _resolve_startup(
            {
                "DASHSCOPE_API_KEY": "sk-sp-ds",
                "DASHSCOPE_BASE_URL": custom_url,
                "DASHSCOPE_MODEL": "qwen3.8-max",
            },
            model=None,
        )
        assert key == "sk-sp-ds"
        assert base_url == custom_url
        assert model == "qwen3.8-max"

    def test_explicit_dashscope_model_uses_dashscope_key(self) -> None:
        key, base_url, model = _resolve_startup(
            {"DASHSCOPE_API_KEY": "sk-ds"},
            model="glm-5",
        )
        assert key == "sk-ds"
        assert base_url == DASHSCOPE_BASE_URL
        assert model == "glm-5"

    def test_prefix_recognized_dashscope_models(self) -> None:
        for name in ("qwen4-max", "qwen3.7-plus", "qwen-plus", "glm-5.3", "kimi-k3", "deepseek-v4-pro", "MiniMax-M2.5"):
            assert is_dashscope_model(name)
        assert not is_dashscope_model("claude-sonnet-4-20250514")

    def test_anthropic_key_keeps_claude_default(self) -> None:
        key, base_url, model = _resolve_startup(
            {"ANTHROPIC_API_KEY": "sk-ant", "DASHSCOPE_API_KEY": "sk-ds"},
            model=None,
        )
        assert key == "sk-ant"
        assert base_url is None
        assert model == "claude-sonnet-4-20250514"

    def test_missing_both_keys_raises(self) -> None:
        with pytest.raises(ValueError, match="DASHSCOPE_API_KEY"):
            _resolve_startup({}, model=None)

    def test_claude_model_without_anthropic_key_raises(self) -> None:
        with pytest.raises(ValueError, match="ANTHROPIC_API_KEY"):
            _credentials_for_model({"DASHSCOPE_API_KEY": "sk-ds"}, "claude-sonnet-4-20250514")
