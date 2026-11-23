"""Request-local usage collection, independent of metric files and their availability."""
from contextlib import contextmanager
from contextvars import ContextVar
from decimal import Decimal

from pydantic import BaseModel, ConfigDict


class UsageRecord(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    stage: str
    provider: str
    model: str
    prompt_version: str | None
    prompt_file: str | None
    prompt_sha256: str | None
    prompt_tokens: int | None
    completion_tokens: int | None
    total_tokens: int | None
    latency_s: float
    latency_ms: int | None = None
    cost_usd: float | None


class UsageMetadata(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    responses: list[UsageRecord]
    prompt_tokens: int | None
    completion_tokens: int | None
    total_tokens: int | None
    cost_usd: float | None
    usage_complete: bool
    cost_complete: bool


_current = ContextVar("usage_records", default=None)


@contextmanager
def collect_usage():
    records = []
    token = _current.set(records)
    try:
        yield records
    finally:
        _current.reset(token)


def capture_usage(record):
    records = _current.get()
    if records is not None:
        records.append(UsageRecord(
            stage=record["system_prompt"]["stage"],
            prompt_version=record["system_prompt"]["version"],
            latency_ms=record.get("latency_ms", round(record["latency_s"] * 1000)),
            **{key: record[key] for key in (
                "provider", "model", "prompt_file", "prompt_sha256", "prompt_tokens",
                "completion_tokens", "total_tokens", "latency_s", "cost_usd",
            )},
        ))


def summarize_usage(records):
    def total(field):
        values = [getattr(record, field) for record in records]
        if not values or any(value is None for value in values):
            return None
        if field == "cost_usd":
            return float(sum((Decimal(str(value)) for value in values), Decimal(0)))
        return sum(values)
    totals = {field: total(field) for field in (
        "prompt_tokens", "completion_tokens", "total_tokens", "cost_usd",
    )}
    return UsageMetadata(
        responses=list(records), **totals,
        usage_complete=all(totals[field] is not None for field in (
            "prompt_tokens", "completion_tokens", "total_tokens")),
        cost_complete=totals["cost_usd"] is not None,
    )
