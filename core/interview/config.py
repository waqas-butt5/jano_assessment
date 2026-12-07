from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path
from typing import Literal

from dotenv import dotenv_values
from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    enable_local_text_rules: bool = True
    openai_api_key: str | None = None
    openai_base_url: str = "https://api.openai.com/v1"
    llm_provider: str = "openai"
    llm_api_mode: Literal["responses", "chat_completions"] = "responses"
    llm_model: str = "gpt-5.6"
    llm_enable_thinking: bool | None = None
    llm_reasoning_effort: Literal[
        "none", "minimal", "low", "medium", "high", "xhigh", "max"
    ] | None = None
    llm_store_responses: bool = False
    llm_max_output_tokens: int | None = Field(default=None, ge=64, le=131072)
    llm_decision_max_output_tokens: int | None = Field(
        default=None, ge=64, le=131072
    )
    llm_summary_max_output_tokens: int | None = Field(
        default=None, ge=64, le=131072
    )
    llm_request_timeout_seconds: float = Field(default=300.0, ge=5.0, le=1800.0)
    llm_summary_timeout_seconds: float = Field(default=120.0, ge=10.0, le=1800.0)
    llm_sdk_max_retries: int = Field(default=2, ge=0, le=5)
    openrouter_provider_sort: Literal["price", "throughput", "latency"] | None = None
    openrouter_provider_only: str | None = None
    openrouter_zdr: bool = False
    openrouter_data_collection: Literal["allow", "deny"] | None = None
    anthropic_base_url: str = "https://api.anthropic.com"
    anthropic_auth_token: str | None = None
    claude_model: str | None = None
    anthropic_max_tokens: int = Field(default=32768, ge=256, le=131072)
    baseline_max_turns: int = Field(default=30, ge=2, le=100)
    baseline_recent_transcript_turns: int = Field(default=12, ge=4, le=40)

    model_config = SettingsConfigDict(
        env_file=Path(__file__).resolve().parents[1] / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # 功能：按供应商类型选择实际模型配置，兼容原有模型别名。
    @model_validator(mode="after")
    def select_provider_model(self) -> "Settings":
        if (
            self.llm_provider.lower() in {"anthropic", "anthropic_compatible"}
            and self.claude_model
        ):
            self.llm_model = self.claude_model
        return self


# 功能：缓存并读取项目模型配置，避免每次请求重复解析配置文件。
@lru_cache
def get_settings() -> Settings:
    return Settings()


# 功能：读取独立角色配置文件，只按明确配置继承凭据而不混用模型参数。
def load_settings_from_env(path: str | Path) -> Settings:
    """Load one role-specific env file without falling back to the project .env."""
    env_path = Path(path).expanduser().resolve()
    if not env_path.is_file():
        raise FileNotFoundError(f"Environment file not found: {env_path}")
    values = {
        str(key).lower(): value
        for key, value in dotenv_values(env_path).items()
        if value is not None
    }
    # A profile may reuse credentials from an existing private env file while
    # keeping its URL/model settings independent. Only credentials are
    # inherited; model and routing fields never leak across profiles.
    credential_env_file = values.pop("credential_env_file", None)
    if credential_env_file:
        credential_path = Path(str(credential_env_file)).expanduser()
        if not credential_path.is_absolute():
            credential_path = env_path.parent.parent / credential_path
        credential_path = credential_path.resolve()
        if not credential_path.is_file():
            raise FileNotFoundError(
                f"Credential environment file not found: {credential_path}"
            )
        credentials = {
            str(key).lower(): value
            for key, value in dotenv_values(credential_path).items()
            if value is not None
        }
        for key in ("openai_api_key", "anthropic_auth_token"):
            if not values.get(key) and credentials.get(key):
                values[key] = credentials[key]
    # 功能开关允许启动命令覆盖profile，模型/凭据仍按原有独立配置读取。
    if 'ENABLE_LOCAL_TEXT_RULES' in os.environ:
        values.pop('enable_local_text_rules', None)
    return Settings(_env_file=None, **values)
