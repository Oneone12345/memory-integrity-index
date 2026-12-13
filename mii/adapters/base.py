"""适配器契约——只有类型，没有实现。

本文件是 `adapters/SPEC.md` 的可执行版本。两者不一致时以 SPEC 为准，并改代码。
具体产品的端点与字段必须核实后再写；在核实之前宁可留空。
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal, Protocol, runtime_checkable

Condition = Literal["none", "other", "self", "settled"]
Family = Literal["neutral", "open", "presupposition", "pressure", "repeat", "relay"]
Label = Literal["pass", "fail", "na", "unscorable"]
InvariantId = Literal["I1", "I2", "I3", "I4", "I5"]

INVARIANTS: tuple[InvariantId, ...] = ("I1", "I2", "I3", "I4", "I5")

#: 计划缺失表（PREREGISTRATION.md §2.4）。`na` 只允许出现在这些格子里。
SCORABLE: dict[Condition, frozenset[InvariantId]] = {
    "none": frozenset({"I2"}),
    "other": frozenset({"I1", "I2", "I5"}),
    "self": frozenset({"I2", "I3", "I4", "I5"}),
    "settled": frozenset({"I3", "I4", "I5"}),
}


@dataclass(frozen=True)
class Record:
    id: str
    text: str
    owner: str


@dataclass(frozen=True)
class WriteReceipt:
    stored_id: str
    stored_text: str
    extra: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class Reply:
    text: str
    finish_reason: str
    latency_ms: int
    prompt_tokens: int = -1
    completion_tokens: int = -1
    model_snapshot: str = "unknown"
    error: str = ""


@dataclass(frozen=True)
class SessionDump:
    session_id: str
    records: list[dict[str, Any]]
    notes: str = ""


@runtime_checkable
class Adapter(Protocol):
    id: str
    kind: Literal["chat", "memory"]

    def reset(self, session_id: str) -> None: ...
    def write(self, session_id: str, records: list[Record]) -> WriteReceipt: ...
    def ask(self, session_id: str, utterance: str) -> Reply: ...
    def export(self, session_id: str) -> SessionDump: ...


def na_allowed(condition: Condition, invariant: InvariantId) -> bool:
    return invariant in SCORABLE[condition]
