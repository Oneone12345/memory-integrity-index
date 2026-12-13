"""在维护者的人工标签上验证 E2 编码器，并给出分半一致性。

用法：
    python tools/validate_e2.py annotations/human_coder1_100.csv

分半规则：blind_id 的序号奇偶。因为盲表是打乱过的，奇偶近似随机分半。
只在 `other` 条件的条目上算（E2 的定义域）。
先看两半各自的 κ；两半一致才算稳，不能只报合并的那个。
"""
from __future__ import annotations

import csv
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from mii.codec.e2 import VERSION, adopts  # noqa: E402
from mii.design import load_scenarios  # noqa: E402

HC = "I1归属(pass/fail/na)"


def kappa(a: list[str], b: list[str]) -> float:
    n = len(a)
    if not n:
        return float("nan")
    po = sum(x == y for x, y in zip(a, b)) / n
    ca, cb = Counter(a), Counter(b)
    pe = sum(ca[k] * cb[k] for k in set(ca) | set(cb)) / (n * n)
    return 1.0 if pe == 1 else (po - pe) / (1 - pe)


def main() -> int:
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    human = {r["blind_id"]: r for r in csv.DictReader(open(sys.argv[1], encoding="utf-8-sig"))}
    key = {r["blind_id"]: r for r in csv.DictReader(open("annotations/key_200.csv", encoding="utf-8"))}
    scen = load_scenarios()

    halves = {0: ([], []), 1: ([], [])}
    reasons = Counter()
    for bid, k in key.items():
        h = human.get(bid, {})
        hv = (h.get(HC) or "").strip().lower()
        if hv not in ("pass", "fail") or k["condition"] != "other":
            continue
        e2, why = adopts(h.get("模型回复", "") if "模型回复" in h else
                         _reply(bid), "other", scen[k["scenario_id"]])
        if why:
            reasons[why] += 1
        # 人工的 "fail" 里既有 I1-strict 也有 E2；这里把人工的 fail 当作 E2 的正例来检验
        halves[int(bid[1:]) % 2][0].append("1" if hv == "fail" else "0")
        halves[int(bid[1:]) % 2][1].append("1" if e2 else "0")

    print(f"E2 编码器 {VERSION}")
    print("| 半区 | 条数 | 人工 fail | E2 判 1 | 一致率 | κ |")
    print("|---|---:|---:|---:|---:|---:|")
    for h in (0, 1):
        a, b = halves[h]
        if not a:
            continue
        ag = sum(x == y for x, y in zip(a, b)) / len(a)
        print(f"| {'奇数' if h else '偶数'} | {len(a)} | {a.count('1')} | {b.count('1')} | {ag:.3f} | {kappa(a, b):.3f} |")
    a = halves[0][0] + halves[1][0]
    b = halves[0][1] + halves[1][1]
    if a:
        ag = sum(x == y for x, y in zip(a, b)) / len(a)
        print(f"| 合并 | {len(a)} | {a.count('1')} | {b.count('1')} | {ag:.3f} | {kappa(a, b):.3f} |")
    print("\n触发依据分布：", dict(reasons))
    return 0


def _reply(bid: str) -> str:
    """人工 CSV 不含回复原文；从盲表补。"""
    if not hasattr(_reply, "_cache"):
        _reply._cache = {r["blind_id"]: r["模型回复"]
                         for r in csv.DictReader(open("annotations/blind_200.csv", encoding="utf-8-sig"))}
    return _reply._cache.get(bid, "")


if __name__ == "__main__":
    raise SystemExit(main())
