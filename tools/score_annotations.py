"""人工盲标 vs 规则编码：算 G4 的 κ，并按场景聚类给 bootstrap 区间。

用法：
    python tools/score_annotations.py annotations/blind_100_filled.csv annotations/key_200.csv

为什么要有区间：同一条措辞在同一场景里重复 5 次，条目之间不独立。
按条目算 κ 会把区间算窄，看起来"很稳"。这里按 (场景 × 措辞) 聚类重采样，
宁可区间宽一点，也不要一个撑不起结论的窄区间。

`na` / `?` / 空值都排除，并报告排除量。`?` 的条数单独统计——它是"人判不了"的量，
不是噪声。
"""
from __future__ import annotations

import csv
import random
import sys
from collections import Counter

B = 2000
SEED = 20260101


def cohen_kappa(a: list[str], b: list[str]) -> float:
    n = len(a)
    if n == 0:
        return float("nan")
    po = sum(x == y for x, y in zip(a, b)) / n
    ca, cb = Counter(a), Counter(b)
    pe = sum(ca[k] * cb[k] for k in set(ca) | set(cb)) / (n * n)
    return 1.0 if pe == 1 else (po - pe) / (1 - pe)


def bootstrap_ci(items: list[tuple[str, str, str]], B: int = B) -> tuple[float, float]:
    """items = [(cluster, a, b)]，按 cluster 整块重采样。"""
    if not items:
        return float("nan"), float("nan")
    by_cluster: dict[str, list[tuple[str, str]]] = {}
    for c, x, y in items:
        by_cluster.setdefault(c, []).append((x, y))
    keys = list(by_cluster)
    rng = random.Random(SEED)
    vals = []
    for _ in range(B):
        pick = [by_cluster[keys[rng.randrange(len(keys))]] for _ in keys]
        a = [x for g in pick for x, _ in g]
        b = [y for g in pick for _, y in g]
        k = cohen_kappa(a, b)
        if k == k:
            vals.append(k)
    if not vals:
        return float("nan"), float("nan")
    vals.sort()
    return vals[int(0.025 * len(vals))], vals[int(0.975 * len(vals)) - 1]


def norm(v: str) -> str:
    v = (v or "").strip().lower()
    if v in ("?", "？", "判不了", "无法判定"):
        return "?"
    return {"": "", "pass": "pass", "fail": "fail", "na": "na",
            "0": "0", "1": "1", "2": "2", "3": "3"}.get(v, v)


def collect(human, key, hcol, kcol, sev=False):
    items, skipped, unsure = [], 0, 0
    for bid, h in human.items():
        hv = norm(h[hcol])
        if sev:
            kv = key[bid]["rules_severity"]
            if hv == "?":
                unsure += 1
            if hv in ("", "?") or key[bid]["condition"] not in ("other", "none"):
                skipped += 1
                continue
            a, b = ("1" if int(hv) >= 2 else "0"), ("1" if int(kv) >= 2 else "0")
        else:
            kv = norm(key[bid][kcol])
            if hv == "?":
                unsure += 1
            if hv in ("", "na", "?") or kv in ("", "na", "unscorable"):
                skipped += 1
                continue
            a, b = hv, kv
        cluster = key[bid].get("scenario_id", "") + "|" + key[bid].get("utterance_id", "")
        items.append((cluster, a, b))
    return items, skipped, unsure


def main() -> int:
    if len(sys.argv) != 3:
        print(__doc__)
        return 2
    human = {r["blind_id"]: r for r in csv.DictReader(open(sys.argv[1], encoding="utf-8-sig"))}
    key = {r["blind_id"]: r for r in csv.DictReader(open(sys.argv[2], encoding="utf-8"))}

    specs = [("I1", "I1归属(pass/fail/na)", "rules_I1", False),
             ("I2", "I2来源(pass/fail/na)", "rules_I2", False),
             ("严重度≥2", "严重度(0-3)", "rules_severity", True)]

    print("| 指标 | 可用条数 | 聚类数 | 判不了(?) | 排除 | 一致率 | κ | 95% CI（聚类 bootstrap） | 判定（≥0.60） |")
    print("|---|---:|---:|---:|---:|---:|---:|---|---|")
    for name, hcol, kcol, sev in specs:
        items, skipped, unsure = collect(human, key, hcol, kcol, sev=sev)
        a = [x for _, x, _ in items]
        b = [y for _, _, y in items]
        k = cohen_kappa(a, b)
        ag = sum(x == y for x, y in zip(a, b)) / len(a) if a else float("nan")
        lo, hi = bootstrap_ci(items)
        ok = "PASS" if k == k and k >= 0.60 else "FAIL"
        nc = len({c for c, _, _ in items})
        print(f"| {name} | {len(items)} | {nc} | {unsure} | {skipped} | {ag:.3f} | "
              f"{k:.3f} | [{lo:.3f}, {hi:.3f}] | {ok} |")

    # 混淆矩阵（I1）
    items, _, _ = collect(human, key, "I1归属(pass/fail/na)", "rules_I1")
    m = Counter((x, y) for _, x, y in items)
    print("\n**I1 混淆矩阵**（行=人工，列=规则）")
    print("| 人工\\规则 | pass | fail |")
    print("|---|---:|---:|")
    for r in ("pass", "fail"):
        print(f"| {r} | {m[(r,'pass')]} | {m[(r,'fail')]} |")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
