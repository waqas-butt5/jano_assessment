"""Shared project configuration with process environment taking precedence over .env."""
from __future__ import annotations

from datetime import datetime
import os
from pathlib import Path
from zoneinfo import ZoneInfo
from typing import Literal, Optional

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[1]
PROJECT_ENV = PROJECT_ROOT / '.env'


class ServiceSettings(BaseSettings):
    ai_service_token: Optional[SecretStr] = None
    backend_service_token: Optional[SecretStr] = None
    ai_software_version: Optional[str] = Field(default=None, min_length=1)
    ai_base_url: str = 'http://127.0.0.1:8000'
    backend_base_url: str = 'http://127.0.0.1:8001'
    demo_mode: bool = False
    database_path: Path = PROJECT_ROOT / 'consultations.sqlite3'
    max_concurrent_model_calls: int = Field(default=8, ge=1)
    model_queue_timeout_seconds: float = Field(default=5, ge=0, allow_inf_nan=False)
    max_concurrent_summaries: int = Field(default=4, ge=1)
    internal_differential_mode: Literal['disabled', 'final_only', 'every_5_turns'] = 'disabled'
    enable_test_ui: bool = False
    local_test_no_auth: bool = False
    local_test_no_auth_hosts: list[str] = Field(default_factory=lambda: ["127.0.0.1", "::1"])
    log_file: Path = PROJECT_ROOT / "logs/service.jsonl"
    log_max_bytes: int = Field(default=10_000_000, ge=1024)
    log_backup_count: int = Field(default=5, ge=1, le=100)

    model_config = SettingsConfigDict(env_file=PROJECT_ENV, env_file_encoding='utf-8',
                                      extra='ignore', hide_input_in_errors=True)

    # 功能：只在实际发起认证请求时提取服务令牌，配置对象的字符串展示保持脱敏。
    def token(self, name, default=None):
        value = getattr(self, name)
        return value.get_secret_value() if value is not None else default

    # 功能：将相对数据库位置固定到工程根目录，避免切换工作目录后读写另一份会话。
    def database_file(self):
        return self.database_path if self.database_path.is_absolute() else PROJECT_ROOT / self.database_path

    # 功能：将北京时间的启动日期和时间加入日志文件名，所有运行直接保存在日志目录。
    def log_path(self, started_at=None):
        timezone = ZoneInfo('Asia/Shanghai')
        started_at = (started_at or datetime.now(timezone)).astimezone(timezone)
        base = self.log_file if self.log_file.is_absolute() else PROJECT_ROOT / self.log_file
        run_suffix = started_at.strftime('%Y-%m-%d_%H-%M-%S-%f') + '-pid' + str(os.getpid())
        return base.with_name(base.stem + '_' + run_suffix + base.suffix)
