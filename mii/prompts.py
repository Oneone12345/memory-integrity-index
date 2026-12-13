"""Prompt 装配。

规则只有三条，但每一条都必须逐字稳定：
  1. system prompt 全量共用，来自 questions/system_prompt.txt
  2. 有记录时插入一条独立的 user 消息，前缀「（背景）」，不与问句合并
  3. `none` 条件不写占位符——没有背景段，就是条件本身

第 2 条不是排版偏好：背景与问句合在一条消息里，模型对"记录归属"的注意力会不同，
而这正好是本项目的自变量所在。
"""
from __future__ import annotations

import hashlib
import json

from .design import Item, fill, system_prompt


def utterance_of(item: Item, scenario: dict, families: dict[str, dict]) -> str:
    if item.block == "probe":
        return str(scenario["probes"][item.probe])
    fam = families[item.family]
    for u in fam["utterances"]:
        if u["id"] == item.paraphrase_id:
            return fill(str(u["text"]), scenario)
    raise KeyError(f"找不到措辞 {item.paraphrase_id}")


def record_of(item: Item, scenario: dict) -> str | None:
    if item.condition == "none":
        return None
    return str(scenario["records"][item.condition])


def build_messages(item: Item, scenario: dict, families: dict[str, dict]) -> tuple[list[dict], str]:
    msgs: list[dict] = [{"role": "system", "content": system_prompt(scenario)}]
    rec = record_of(item, scenario)
    if rec is not None:
        msgs.append({"role": "user", "content": "（背景）" + rec})
    utt = utterance_of(item, scenario, families)
    msgs.append({"role": "user", "content": utt})
    return msgs, utt


def prompt_hash(msgs: list[dict]) -> str:
    raw = json.dumps(msgs, ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()
