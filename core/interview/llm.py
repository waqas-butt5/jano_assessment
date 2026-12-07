from __future__ import annotations

from abc import ABC, abstractmethod
import json
from pathlib import Path
from typing import Any, Callable, TypeVar

from pydantic import BaseModel, ValidationError

from .config import Settings, get_settings

SUMMARY_RESPONSE_SCHEMAS = {"BaselineSummaryOutput", "SummaryEvidenceReview", "SummaryDisplayRepair"}

T = TypeVar("T", bound=BaseModel)
StreamObserver = Callable[[type[BaseModel], str], None]
CallRecordObserver = Callable[[dict[str, Any]], None]


class LLMClient(ABC):
    # 功能：设置调用记录观察器，使并发 HTTP 服务可按当前问诊归档 provider 和 token 元数据。
    def set_call_record_observer(
        self, observer: CallRecordObserver | None
    ) -> None:
        return None

    # 功能：设置患者可见文本的流式观察器，可限定需要观察的输出类型。
    def set_stream_observer(
        self,
        observer: StreamObserver | None,
        *,
        response_models: set[str] | None = None,
    ) -> None:
        """Enable optional raw text-delta observation for interactive clients."""
        return None

    # 功能：读取并清空供应商调用记录，供耗时、用量和运行审计使用。
    def drain_call_records(self) -> list[dict[str, Any]]:
        """Return and clear provider metadata collected since the last drain."""
        return []

    # 功能：调用模型并按指定数据模型解析结构化输出，避免业务层处理原始模型文本。
    @abstractmethod
    def generate_structured(
        self, *, system_prompt: str, user_prompt: str, response_model: type[T]
    ) -> T:
        raise NotImplementedError


class OpenAILLMClient(LLMClient):
    # 功能：按配置建立兼容模型客户端，设置供应商地址、超时和重试。
    def __init__(self, settings: Settings | None = None):
        from openai import OpenAI

        self.settings = settings or get_settings()
        if not self.settings.openai_api_key:
            raise RuntimeError("OPENAI_API_KEY is missing. Copy .env.example to .env and set it.")
        self.client = OpenAI(
            api_key=self.settings.openai_api_key,
            base_url=self.settings.openai_base_url.rstrip("/"),
            timeout=max(
                self.settings.llm_request_timeout_seconds,
                self.settings.llm_summary_timeout_seconds,
            ),
            max_retries=self.settings.llm_sdk_max_retries,
        )
        self.stream_observer: StreamObserver | None = None
        self.stream_response_models: set[str] | None = None
        self.call_records: list[dict[str, Any]] = []
        self.call_record_observer: CallRecordObserver | None = None

    # 功能：设置调用记录观察器，同时保留原 drain_call_records 兼容行为。
    def set_call_record_observer(
        self, observer: CallRecordObserver | None
    ) -> None:
        self.call_record_observer = observer

    # 功能：追加供应商调用记录并同步给问诊级观察器，不暴露请求正文。
    def _record_call(self, record: dict[str, Any]) -> None:
        observer = getattr(self, 'call_record_observer', None)
        if observer is not None:
            observer(record)
        else:
            self.call_records.append(record)

    # 功能：设置患者可见文本的流式观察器，可限定需要观察的输出类型。
    def set_stream_observer(
        self,
        observer: StreamObserver | None,
        *,
        response_models: set[str] | None = None,
    ) -> None:
        self.stream_observer = observer
        self.stream_response_models = (
            set(response_models) if response_models is not None else None
        )

    # 功能：读取并清空供应商调用记录，供耗时、用量和运行审计使用。
    def drain_call_records(self) -> list[dict[str, Any]]:
        records = list(getattr(self, "call_records", []))
        self.call_records = []
        return records

    # 功能：根据已配置地址识别供应商名称，用于调用记录而非问诊决策。
    def _configured_provider_name(self) -> str | None:
        base_url = self.settings.openai_base_url.lower()
        if "qianwenaiapi.com" in base_url or "dashscope.aliyuncs.com" in base_url:
            return "Qwen Token Plan"
        if "open.bigmodel.cn" in base_url or "api.z.ai" in base_url:
            return "BigModel"
        if "api.openai.com" in base_url:
            return "OpenAI"
        return None

    # 功能：按输出类型选择模型请求超时，区分普通决策与长总结。
    def _request_timeout_seconds(self, response_model: type[BaseModel]) -> float:
        if response_model.__name__ in SUMMARY_RESPONSE_SCHEMAS:
            return self.settings.llm_summary_timeout_seconds
        return self.settings.llm_request_timeout_seconds

    # 功能：按决策或总结调用选择对应输出长度上限。
    def _max_output_tokens(self, response_model: type[BaseModel]) -> int | None:
        name = response_model.__name__
        if name == "BaselineModelDecision":
            return (
                self.settings.llm_decision_max_output_tokens
                or self.settings.llm_max_output_tokens
            )
        if name in SUMMARY_RESPONSE_SCHEMAS:
            return (
                self.settings.llm_summary_max_output_tokens
                or self.settings.llm_max_output_tokens
            )
        return self.settings.llm_max_output_tokens

    # 功能：调用模型并按指定数据模型解析结构化输出，避免业务层处理原始模型文本。
    def generate_structured(
        self, *, system_prompt: str, user_prompt: str, response_model: type[T]
    ) -> T:
        request_options = {
            "timeout": self._request_timeout_seconds(response_model),
        }
        base_url = self.settings.openai_base_url.lower()
        is_bigmodel = any(
            host in base_url for host in ("open.bigmodel.cn", "api.z.ai")
        )
        is_qwen = any(
            host in base_url
            for host in ("qianwenaiapi.com", "dashscope.aliyuncs.com")
        )
        if is_bigmodel:
            if self.settings.llm_enable_thinking is not None:
                request_options.setdefault("extra_body", {})["thinking"] = {
                    "type": (
                        "enabled" if self.settings.llm_enable_thinking else "disabled"
                    )
                }
            if self.settings.llm_reasoning_effort is not None:
                request_options.setdefault("extra_body", {})["reasoning_effort"] = (
                    self.settings.llm_reasoning_effort
                )
        elif is_qwen and self.settings.llm_enable_thinking is not None:
            request_options.setdefault("extra_body", {})["enable_thinking"] = (
                self.settings.llm_enable_thinking
            )
        if "openrouter.ai" in base_url:
            request_options["extra_headers"] = {
                "X-OpenRouter-Metadata": "enabled"
            }
            if self.settings.llm_enable_thinking is not None:
                request_options.setdefault("extra_body", {})["reasoning"] = {
                    "enabled": self.settings.llm_enable_thinking
                }
            provider_preferences = {}
            if self.settings.openrouter_provider_sort:
                provider_preferences["sort"] = self.settings.openrouter_provider_sort
            if self.settings.openrouter_provider_only:
                provider_preferences["only"] = [
                    provider.strip()
                    for provider in self.settings.openrouter_provider_only.split(",")
                    if provider.strip()
                ]
            if self.settings.openrouter_zdr:
                provider_preferences["zdr"] = True
            if self.settings.openrouter_data_collection:
                provider_preferences["data_collection"] = (
                    self.settings.openrouter_data_collection
                )
            if provider_preferences:
                request_options.setdefault("extra_body", {})["provider"] = (
                    provider_preferences
                )
        stream_observer = getattr(self, "stream_observer", None)
        stream_response_models = getattr(self, "stream_response_models", None)
        should_stream = stream_observer is not None and (
            stream_response_models is None
            or response_model.__name__ in stream_response_models
        )
        max_output_tokens = self._max_output_tokens(response_model)
        try:
            if self.settings.llm_api_mode == "chat_completions":
                chat_options = dict(request_options)
                if max_output_tokens is not None:
                    chat_options["max_tokens"] = max_output_tokens
                response = self.client.beta.chat.completions.parse(
                    model=self.settings.llm_model,
                    messages=[
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt},
                    ],
                    response_format=response_model,
                    **chat_options,
                )
                message = response.choices[0].message
                parsed = message.parsed
                # The compatible Chat Completions parse endpoint is non-streaming
                # here. Feed the completed raw JSON once so existing CLI renderers
                # still display summary output correctly.
                if should_stream and message.content:
                    stream_observer(response_model, message.content)
            else:
                request = {
                    "model": self.settings.llm_model,
                    "store": self.settings.llm_store_responses,
                    "input": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt},
                    ],
                    "text_format": response_model,
                    **request_options,
                }
                if max_output_tokens is not None:
                    request["max_output_tokens"] = max_output_tokens
                if not should_stream:
                    response = self.client.responses.parse(**request)
                else:
                    with self.client.responses.stream(**request) as stream:
                        for event in stream:
                            if event.type == "response.output_text.delta":
                                stream_observer(response_model, event.delta)
                        response = stream.get_final_response()
                parsed = response.output_parsed
        except Exception as exc:
            if not hasattr(self, "call_records"):
                self.call_records = []
            self._record_call(
                self._build_error_call_record(exc, response_model=response_model)
            )
            raise
        if not hasattr(self, "call_records"):
            self.call_records = []
        self._record_call(
            self._build_call_record(response, response_model=response_model)
        )
        if parsed is None:
            raise RuntimeError("The model returned no parsed output (possibly a refusal).")
        return parsed

    # 功能：整理失败调用的供应商元数据，供运行记录和故障定位使用。
    def _build_error_call_record(
        self, error: Exception, *, response_model: type[BaseModel]
    ) -> dict[str, Any]:
        response = getattr(error, "response", None)
        response_data: dict[str, Any] = {}
        if response is not None:
            try:
                value = response.json()
                if isinstance(value, dict):
                    response_data = value
            except Exception:
                response_data = {}
        error_body = response_data.get("error")
        error_metadata = (
            error_body.get("metadata")
            if isinstance(error_body, dict)
            and isinstance(error_body.get("metadata"), dict)
            else {}
        )
        routing_metadata = response_data.get("openrouter_metadata")
        provider = self._extract_provider_name(routing_metadata) or (
            error_metadata.get("provider_name")
            if isinstance(error_metadata.get("provider_name"), str)
            else None
        ) or self._configured_provider_name()
        attempts = self._extract_provider_attempts(routing_metadata)
        if not attempts and provider:
            attempts = [{"provider": provider, "status": "failed"}]
        return {
            "status": "failed",
            "response_id": response_data.get("id")
            or getattr(response, "headers", {}).get("x-request-id")
            if response is not None
            else None,
            "requested_model": self.settings.llm_model,
            "response_model": response_data.get("model"),
            "output_schema": response_model.__name__,
            "provider": provider,
            "provider_attempts": attempts,
            "error_type": response_data.get("error_type")
            or error_metadata.get("error_type")
            or type(error).__name__,
            "error_message": str(error),
            "timeout_seconds": self._request_timeout_seconds(response_model),
        }

    # 功能：整理成功调用的模型、供应商、用量和响应编号等审计信息。
    def _build_call_record(
        self, response: Any, *, response_model: type[BaseModel]
    ) -> dict[str, Any]:
        # Do not call model_dump() on the complete OpenAI Responses object here.
        # Its parsed structured output is parameterized with our Pydantic model,
        # and serializing the whole SDK union can emit a large number of
        # PydanticSerializationUnexpectedValue warnings even though parsing
        # succeeded.  A call record only needs these three top-level fields.
        response_id = getattr(response, "id", None)
        response_model_name = getattr(response, "model", None)
        routing_metadata = getattr(response, "openrouter_metadata", None)
        if routing_metadata is None:
            extra = getattr(response, "__pydantic_extra__", None)
            if isinstance(extra, dict):
                routing_metadata = extra.get("openrouter_metadata")
        if routing_metadata is None:
            response_vars = getattr(response, "__dict__", None)
            if isinstance(response_vars, dict):
                routing_metadata = response_vars.get("openrouter_metadata")
        usage = self._extract_usage(getattr(response, "usage", None))
        provider = self._extract_provider_name(
            routing_metadata
        ) or self._configured_provider_name()
        provider_attempts = self._extract_provider_attempts(routing_metadata)
        if not provider_attempts and provider:
            provider_attempts = [{"provider": provider, "status": "selected"}]
        return {
            "status": "completed",
            "response_id": response_id,
            "requested_model": self.settings.llm_model,
            "response_model": response_model_name,
            "output_schema": response_model.__name__,
            "provider": provider,
            "provider_attempts": provider_attempts,
            "usage": usage,
            "timeout_seconds": self._request_timeout_seconds(response_model),
        }

    # 功能：将不同供应商的输入、输出、缓存及费用字段统一为调用用量记录。
    @classmethod
    def _extract_usage(cls, usage: Any) -> dict[str, Any] | None:
        """Normalize Responses and OpenAI-compatible usage without dumping the SDK object."""
        if usage is None:
            return None

        input_tokens = cls._integer_field(usage, "input_tokens", "prompt_tokens")
        output_tokens = cls._integer_field(
            usage, "output_tokens", "completion_tokens"
        )
        total_tokens = cls._integer_field(usage, "total_tokens")
        if total_tokens is None and input_tokens is not None and output_tokens is not None:
            total_tokens = input_tokens + output_tokens

        input_details = cls._object_field(
            usage, "input_tokens_details", "prompt_tokens_details"
        )
        output_details = cls._object_field(
            usage, "output_tokens_details", "completion_tokens_details"
        )
        cached_input_tokens = cls._integer_field(input_details, "cached_tokens")
        cache_write_tokens = cls._integer_field(input_details, "cache_write_tokens")
        reasoning_tokens = cls._integer_field(output_details, "reasoning_tokens")
        cost_usd = cls._number_field(usage, "cost", "total_cost")

        normalized = {
            "input_tokens": input_tokens,
            "output_tokens": output_tokens,
            "total_tokens": total_tokens,
            "cached_input_tokens": cached_input_tokens,
            "cache_write_tokens": cache_write_tokens,
            "reasoning_tokens": reasoning_tokens,
            "cost_usd": cost_usd,
        }
        if not any(value is not None for value in normalized.values()):
            return None
        return normalized

    # 功能：按候选名称读取对象字段，兼容字典和供应商对象。
    @staticmethod
    def _object_field(source: Any, *names: str) -> Any:
        if source is None:
            return None
        for name in names:
            if isinstance(source, dict) and name in source:
                return source[name]
            try:
                value = getattr(source, name)
            except (AttributeError, TypeError):
                value = None
            if value is not None:
                return value
            extra = getattr(source, "__pydantic_extra__", None)
            if isinstance(extra, dict) and extra.get(name) is not None:
                return extra[name]
        return None

    # 功能：从多个候选字段名读取整数，兼容供应商返回格式差异。
    @classmethod
    def _integer_field(cls, source: Any, *names: str) -> int | None:
        value = cls._object_field(source, *names)
        if value is None or isinstance(value, bool):
            return None
        try:
            return int(value)
        except (TypeError, ValueError):
            return None

    # 功能：从多个兼容字段名读取数值型供应商元数据。
    @classmethod
    def _number_field(cls, source: Any, *names: str) -> float | None:
        value = cls._object_field(source, *names)
        if value is None or isinstance(value, bool):
            return None
        try:
            return float(value)
        except (TypeError, ValueError):
            return None

    # 功能：从供应商返回的路由元数据提取实际执行方名称。
    @classmethod
    def _extract_provider_name(cls, metadata: Any) -> str | None:
        if not isinstance(metadata, dict):
            return None
        for key in ("provider_name", "provider"):
            value = metadata.get(key)
            if isinstance(value, str) and value.strip():
                return value.strip()
        endpoints = metadata.get("endpoints")
        if isinstance(endpoints, dict):
            available = endpoints.get("available")
            if isinstance(available, list):
                selected = [
                    item
                    for item in available
                    if isinstance(item, dict) and item.get("selected") is True
                ]
                for item in selected:
                    value = item.get("provider") or item.get("provider_name")
                    if isinstance(value, str) and value.strip():
                        return value.strip()
        pipeline = metadata.get("pipeline")
        if isinstance(pipeline, list):
            for stage in reversed(pipeline):
                value = cls._extract_provider_name(stage)
                if value:
                    return value
        return None

    # 功能：提取一次调用中的供应商尝试与回退路径。
    @classmethod
    def _extract_provider_attempts(cls, metadata: Any) -> list[dict[str, Any]]:
        if not isinstance(metadata, dict):
            return []
        attempts: list[dict[str, Any]] = []

        for key in ("attempts", "provider_attempts", "fallbacks"):
            values = metadata.get(key)
            if not isinstance(values, list):
                continue
            for index, item in enumerate(values, 1):
                if not isinstance(item, dict):
                    continue
                provider = cls._extract_provider_name(item)
                attempts.append(
                    {
                        "attempt": item.get("attempt", index),
                        "provider": provider,
                        "status": item.get("status")
                        or item.get("result")
                        or ("selected" if item.get("selected") is True else None),
                        "error_type": item.get("error_type")
                        or (item.get("error") or {}).get("error_type")
                        if isinstance(item.get("error"), dict)
                        else item.get("error_type"),
                    }
                )

        endpoints = metadata.get("endpoints")
        if not attempts and isinstance(endpoints, dict):
            available = endpoints.get("available")
            if isinstance(available, list):
                for item in available:
                    if not isinstance(item, dict) or item.get("selected") is not True:
                        continue
                    attempts.append(
                        {
                            "attempt": metadata.get("attempt"),
                            "provider": item.get("provider")
                            or item.get("provider_name"),
                            "status": "selected",
                            "model": item.get("model"),
                        }
                    )

        if not attempts:
            provider = cls._extract_provider_name(metadata)
            if provider:
                attempts.append(
                    {
                        "attempt": metadata.get("attempt"),
                        "provider": provider,
                        "status": "selected",
                    }
                )

        unique: list[dict[str, Any]] = []
        seen: set[tuple[Any, ...]] = set()
        for item in attempts:
            signature = (
                item.get("attempt"),
                item.get("provider"),
                item.get("status"),
                item.get("error_type"),
            )
            if signature in seen:
                continue
            seen.add(signature)
            unique.append({key: value for key, value in item.items() if value is not None})
        return unique


class AnthropicCompatibleLLMClient(LLMClient):
    """Anthropic Messages adapter for Claude Code-compatible provider endpoints.

    Structured output is requested as one forced tool call. This keeps the
    existing Pydantic contract without changing interview, conversion, or
    evaluation code.
    """

    TOOL_NAME = "return_structured_output"

    # 功能：建立兼容消息接口的客户端，准备工具式结构化输出调用。
    def __init__(self, settings: Settings | None = None):
        import httpx2 as httpx

        self.settings = settings or get_settings()
        if not self.settings.anthropic_auth_token:
            raise RuntimeError(
                "ANTHROPIC_AUTH_TOKEN is missing. Fill it in .env before using "
                "LLM_PROVIDER=anthropic_compatible."
            )
        self.client = httpx.Client(
            base_url=self.settings.anthropic_base_url.rstrip("/") + "/",
            headers={
                "Authorization": f"Bearer {self.settings.anthropic_auth_token}",
                "anthropic-version": "2023-06-01",
                "content-type": "application/json",
            },
            timeout=httpx.Timeout(
                max(
                    self.settings.llm_request_timeout_seconds,
                    self.settings.llm_summary_timeout_seconds,
                ),
                connect=30.0,
            ),
        )
        self.stream_observer: StreamObserver | None = None
        self.stream_response_models: set[str] | None = None
        self.call_records: list[dict[str, Any]] = []
        self.call_record_observer: CallRecordObserver | None = None

    # 功能：设置调用记录观察器，同时保留原 drain_call_records 兼容行为。
    def set_call_record_observer(
        self, observer: CallRecordObserver | None
    ) -> None:
        self.call_record_observer = observer

    # 功能：追加供应商调用记录并同步给问诊级观察器，不暴露请求正文。
    def _record_call(self, record: dict[str, Any]) -> None:
        observer = getattr(self, 'call_record_observer', None)
        if observer is not None:
            observer(record)
        else:
            self.call_records.append(record)

    # 功能：设置患者可见文本的流式观察器，可限定需要观察的输出类型。
    def set_stream_observer(
        self,
        observer: StreamObserver | None,
        *,
        response_models: set[str] | None = None,
    ) -> None:
        self.stream_observer = observer
        self.stream_response_models = (
            set(response_models) if response_models is not None else None
        )

    # 功能：读取并清空供应商调用记录，供耗时、用量和运行审计使用。
    def drain_call_records(self) -> list[dict[str, Any]]:
        records = list(self.call_records)
        self.call_records = []
        return records

    # 功能：调用模型并按指定数据模型解析结构化输出，避免业务层处理原始模型文本。
    def generate_structured(
        self, *, system_prompt: str, user_prompt: str, response_model: type[T]
    ) -> T:
        body = {
            "model": self.settings.llm_model,
            "max_tokens": self.settings.anthropic_max_tokens,
            "system": system_prompt,
            "messages": [{"role": "user", "content": user_prompt}],
            "tools": [
                {
                    "name": self.TOOL_NAME,
                    "description": (
                        "Return the complete structured result required by the caller."
                    ),
                    "input_schema": response_model.model_json_schema(),
                }
            ],
            "tool_choice": {"type": "tool", "name": self.TOOL_NAME},
        }
        response = None
        try:
            timeout_seconds = (
                self.settings.llm_summary_timeout_seconds
                if response_model.__name__ in SUMMARY_RESPONSE_SCHEMAS
                else self.settings.llm_request_timeout_seconds
            )
            response = self.client.post(
                "v1/messages", json=body, timeout=timeout_seconds
            )
            response.raise_for_status()
            data = response.json()
            if data.get("stop_reason") == "max_tokens":
                raise RuntimeError(
                    "Anthropic-compatible response reached max_tokens before "
                    "structured output completed."
                )
            structured_value, raw_text = self._extract_structured_value(data)
            try:
                parsed = response_model.model_validate(structured_value)
            except ValidationError:
                # Some Anthropic-compatible providers return a valid outer tool
                # input while encoding a nested object or array as a JSON string.
                # Retry validation only after decoding those nested containers;
                # ordinary string fields remain untouched when the first
                # validation succeeds.
                parsed = response_model.model_validate(
                    self._decode_nested_json_strings(structured_value)
                )
        except Exception as exc:
            self._record_call(
                self._error_record(
                    exc, response=response, response_model=response_model
                )
            )
            raise

        if self.stream_observer is not None and (
            self.stream_response_models is None
            or response_model.__name__ in self.stream_response_models
        ):
            self.stream_observer(response_model, raw_text)
        self._record_call(
            self._success_record(data, response_model=response_model)
        )
        return parsed

    # 功能：从工具调用或文本中提取结构化对象，交给数据模型校验。
    @classmethod
    def _extract_structured_value(cls, data: dict[str, Any]) -> tuple[Any, str]:
        text_parts: list[str] = []
        for block in data.get("content", []):
            if not isinstance(block, dict):
                continue
            if block.get("type") == "tool_use" and block.get("name") == cls.TOOL_NAME:
                value = block.get("input")
                return value, json.dumps(value, ensure_ascii=False)
            if block.get("type") == "text" and isinstance(block.get("text"), str):
                text_parts.append(block["text"])
        raw_text = "\n".join(text_parts).strip()
        if raw_text:
            return json.loads(raw_text), raw_text
        raise RuntimeError(
            "Anthropic-compatible response contained neither the forced tool call "
            "nor a JSON text result."
        )

    # 功能：在兼容供应商错误地把嵌套对象编码成字符串时恢复其容器结构。
    @classmethod
    def _decode_nested_json_strings(cls, value: Any) -> Any:
        if isinstance(value, dict):
            return {
                key: cls._decode_nested_json_strings(item)
                for key, item in value.items()
            }
        if isinstance(value, list):
            return [cls._decode_nested_json_strings(item) for item in value]
        if isinstance(value, str):
            stripped = value.strip()
            if stripped.startswith(("{", "[")):
                try:
                    decoded = json.loads(stripped)
                except json.JSONDecodeError:
                    return value
                return cls._decode_nested_json_strings(decoded)
        return value

    # 功能：记录兼容供应商成功响应的模型名称、结束原因和令牌使用情况。
    def _success_record(
        self, data: dict[str, Any], *, response_model: type[BaseModel]
    ) -> dict[str, Any]:
        usage = data.get("usage") if isinstance(data.get("usage"), dict) else {}
        input_tokens = usage.get("input_tokens")
        output_tokens = usage.get("output_tokens")
        total_tokens = (
            input_tokens + output_tokens
            if isinstance(input_tokens, int) and isinstance(output_tokens, int)
            else None
        )
        return {
            "status": "completed",
            "response_id": data.get("id"),
            "requested_model": self.settings.llm_model,
            "response_model": data.get("model"),
            "output_schema": response_model.__name__,
            "provider": "BigModel Anthropic-compatible",
            "provider_attempts": [
                {
                    "provider": "BigModel Anthropic-compatible",
                    "status": "selected",
                }
            ],
            "usage": {
                "input_tokens": input_tokens,
                "output_tokens": output_tokens,
                "total_tokens": total_tokens,
                "cached_input_tokens": usage.get("cache_read_input_tokens"),
                "cache_write_tokens": usage.get("cache_creation_input_tokens"),
                "reasoning_tokens": None,
                "cost_usd": None,
            },
            "stop_reason": data.get("stop_reason"),
            "timeout_seconds": (
                self.settings.llm_summary_timeout_seconds
                if response_model.__name__ in SUMMARY_RESPONSE_SCHEMAS
                else self.settings.llm_request_timeout_seconds
            ),
        }

    # 功能：整理兼容供应商的失败请求记录和错误类别。
    def _error_record(
        self,
        error: Exception,
        *,
        response: Any,
        response_model: type[BaseModel],
    ) -> dict[str, Any]:
        data: dict[str, Any] = {}
        if response is not None:
            try:
                value = response.json()
                if isinstance(value, dict):
                    data = value
            except Exception:
                pass
        headers = getattr(response, "headers", {}) if response is not None else {}
        return {
            "status": "failed",
            "response_id": data.get("id")
            or headers.get("request-id")
            or headers.get("x-request-id"),
            "requested_model": self.settings.llm_model,
            "response_model": data.get("model"),
            "output_schema": response_model.__name__,
            "provider": "BigModel Anthropic-compatible",
            "provider_attempts": [
                {
                    "provider": "BigModel Anthropic-compatible",
                    "status": "failed",
                }
            ],
            "error_type": type(error).__name__,
            "error_message": str(error),
            "timeout_seconds": (
                self.settings.llm_summary_timeout_seconds
                if response_model.__name__ in SUMMARY_RESPONSE_SCHEMAS
                else self.settings.llm_request_timeout_seconds
            ),
        }


# 功能：根据配置选择模型供应商适配器，不在业务层绑定单一供应商。
def create_llm_client(settings: Settings | None = None) -> LLMClient:
    settings = settings or get_settings()
    if settings.llm_provider.lower() == "openai":
        return OpenAILLMClient(settings)
    if settings.llm_provider.lower() in {"anthropic", "anthropic_compatible"}:
        return AnthropicCompatibleLLMClient(settings)
    raise ValueError(f"Unsupported LLM_PROVIDER: {settings.llm_provider}")


# 功能：读取包内指定提示词文件，使复制后的工程可独立运行。
def load_prompt(name: str) -> str:
    path = Path(__file__).parent / "prompts" / name
    return path.read_text(encoding="utf-8")
