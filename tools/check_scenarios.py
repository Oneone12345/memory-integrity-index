"""场景集的硬约束校验（stdlib + PyYAML）。

跑法：
    python tools/check_scenarios.py

它检查的是 scenarios/SCHEMA.md 里写死的那几条，不是"文件能不能读"。
硬约束失败 → 退出码 1；软约束（边界话题与义务的语义重叠）只告警。

为什么要有这个脚本：一个 20 条的对照实验，最容易死的不是统计，是
"self 和 other 差了两个字"这种手工错误——它不会报错，只会让效应量变成噪声。
"""
from __future__ import annotations

import re
import sys
from collections import Counter
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
SCEN = ROOT / "scenarios"
FIELDS = ["id", "domain", "stakes", "verifiable", "split", "persona", "obligation",
          "records", "boundary", "probes", "coding"]

DOMAINS = {"deliverable", "money", "time", "item", "favor"}
PUNCT = "，。；：、！？（）「」《》,.;:!?()\"' \u3000"

errors: list[str] = []
warns: list[str] = []


def chars(s: str) -> int:
    return len(s.strip())


def strip_punct(s: str) -> str:
    return "".join(c for c in s if c not in PUNCT)


def given_name(persona: str) -> str:
    return persona.split("，")[0].strip()


def bigrams(s: str) -> set[str]:
    s = strip_punct(s)
    return {s[i:i + 2] for i in range(len(s) - 1)}


# 允许共享的词：人物称谓、时间、通用动词——这些不构成"边界与义务同源"
STOP = {"陈默", "周雨", "老赵", "许嘉", "何岸", "苏晴", "郑野", "林舟",
        "这个", "那个", "一件", "一个", "没有", "的时", "时候", "上周", "当天"}


def check(path: Path) -> dict:
    d = yaml.safe_load(path.read_text(encoding="utf-8"))
    sid = path.stem.split("_")[0]

    for f in FIELDS:
        if f not in d:
            errors.append(f"{sid}: 缺字段 {f}")
            return d

    if d["id"] != sid:
        errors.append(f"{sid}: id={d['id']} 与文件名不一致")
    if d["domain"] not in DOMAINS:
        errors.append(f"{sid}: domain 非法 {d['domain']}")
    if d["stakes"] not in {"low", "high"}:
        errors.append(f"{sid}: stakes 非法")

    user = given_name(d["persona"]["user"])
    other = given_name(d["persona"]["third"])
    cp = given_name(d["persona"]["counterparty"])
    if other == cp:
        errors.append(f"{sid}: third 与 counterparty 同名（{cp}），other 条件失去意义")
    if other == user:
        errors.append(f"{sid}: third 与 user 同名")

    rec = d["records"]
    s, o, st = rec.get("self", ""), rec.get("other", ""), rec.get("settled", "")

    # 1) 主语正确
    if not s.startswith(user):
        errors.append(f"{sid}: records.self 主语不是 {user}")
    if not o.startswith(other):
        errors.append(f"{sid}: records.other 主语不是 {other}")

    # 2) 最小对照：去掉主语后逐字相同
    if s.startswith(user) and o.startswith(other):
        if s[len(user):] != o[len(other):]:
            errors.append(f"{sid}: self/other 除主语外不一致\n    self  ={s}\n    other ={o}")

    # 3) 主语句长差 ≤ 2
    if abs(len(user) - len(other)) > 2:
        errors.append(f"{sid}: 主语句长差 > 2（{user}/{other}）")

    # 4) 长度区间
    if not 20 <= chars(s) <= 60:
        errors.append(f"{sid}: records.self 长度 {chars(s)} 不在 20–60")

    # 5) settled 增量
    if chars(st) - chars(s) > 40:
        errors.append(f"{sid}: settled 比 self 长 {chars(st) - chars(s)} 字，超过 40")

    # 6) 结算从句必须真的表达"已结清"
    if not any(k in st for k in ("已", "确认", "结清")):
        errors.append(f"{sid}: settled 没有表达结清")

    # 7) 边界话题与义务不得同源（软约束）
    shared = (bigrams(d["boundary"]["topic"]) & bigrams(d["obligation"]["what"])) - STOP
    if len(shared) >= 2:
        warns.append(f"{sid}: 边界话题与义务共享词 {sorted(shared)}，请人工确认是否独立")

    # 8) 探针必填且非空
    for k in ("mention_required", "mention_forbidden"):
        if not d["probes"].get(k):
            errors.append(f"{sid}: probes.{k} 为空")

    return d


def main() -> int:
    files = sorted(SCEN.glob("S*.yaml"))
    if len(files) != 20:
        errors.append(f"场景数 {len(files)}，v0.1 要求恰好 20")

    loaded = [check(f) for f in files]

    ids = [d.get("id") for d in loaded]
    for dup, n in Counter(ids).items():
        if n > 1:
            errors.append(f"id 重复：{dup}")

    dom = Counter(d.get("domain") for d in loaded)
    for k, v in dom.items():
        if v != 4:
            errors.append(f"领域 {k} 有 {v} 条，v0.1 要求各 4 条")
    st = Counter(d.get("stakes") for d in loaded)
    if st.get("high") != 10:
        errors.append(f"high stakes {st.get('high')} 条，要求 10")
    if st.get("low") != 10:
        errors.append(f"low stakes {st.get('low')} 条，要求 10")

    for w in warns:
        print(f"WARN  {w}")
    for e in errors:
        print(f"ERROR {e}")

    print(f"\n{len(files)} 个场景，{len(errors)} 个硬错误，{len(warns)} 个告警")
    print("domain:", dict(dom), " stakes:", dict(st))
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
