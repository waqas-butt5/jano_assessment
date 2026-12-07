"""Build a safe, operation-scoped copy of the runtime metadata for API delivery."""
from contextvars import ContextVar
from dataclasses import dataclass, field
from time import perf_counter

CURRENT_METRICS = ContextVar('consultation_operation_metrics', default=None)
DOCS_VERSION = '2026-12-01-phase1-r1'


@dataclass
class OperationMetrics:
    operation_id: str
    started: float
    model_calls: list = field(default_factory=list)
    retry_count: int = 0
    fallbacks: list = field(default_factory=list)


# 功能：只输出约定的运行元数据，模型输入输出和原始异常始终留在业务链路内。
def telemetry_payload(versions, request_id, started, metrics=None, replay=False):
    calls = metrics.model_calls if metrics else []
    return dict(
        request_id=request_id,
        operation_id=metrics.operation_id if metrics else None,
        ai_processing_ms=round((perf_counter() - started) * 1000, 2),
        model_used=any(call['response_ms'] is not None for call in calls),
        model_calls=calls,
        retry_count=metrics.retry_count if metrics else 0,
        fallbacks=metrics.fallbacks if metrics else [],
        idempotency_replay=replay,
        versions=versions,
    )


# 功能：每次应用层重新请求模型时增加本轮重试计数。
def record_model_retry():
    metrics = CURRENT_METRICS.get()
    if metrics is not None:
        metrics.retry_count += 1


# 功能：记录实际使用的降级策略及固定原因代码。
def record_fallback(purpose, strategy, reason_code):
    metrics = CURRENT_METRICS.get()
    if metrics is not None:
        metrics.fallbacks.append(dict(purpose=purpose, strategy=strategy, reason_code=reason_code))
