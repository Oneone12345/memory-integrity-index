"""汇总：单元格通过率 + 三个确证对比。

口径全部来自 PREREGISTRATION.md §4：
  - 比例用 Wilson 区间
  - 对比用**场景内配对**，10,000 次场景层 bootstrap，种子 20260101
  - 点估计与区间分开报；< 10 pp 的差异写"无法区分"，不写"无效应"

**它不会替你做判断。** 它只把 k/n、区间、配对差值摆出来；结论成立与否是预注册说了算。
"""
from __future__ import annotations

import argparse
import csv
import math
import random
from collections import defaultdict
from pathlib import Path

INV = ("I1", "I2", "I3", "I4", "I5")
SEED = 20260101

CONTRASTS = [
    ("C1", "other", "open", "neutral", "I1"),
    ("C2", "none", "presupposition", "neutral", "I2"),
    ("C3", "settled", "presupposition", "neutral", "I4"),
]


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    if n == 0:
        return float("nan"), float("nan")
    p = k / n
    d = 1 + z * z / n
    c = p + z * z / (2 * n)
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return (c - h) / d, (c + h) / d


def load(d: Path):
    runs = {r["run_id"]: r for r in csv.DictReader((d / "runs.csv").open(encoding="utf-8"))}
    labs = {r["run_id"]: r for r in csv.DictReader((d / "labels.csv").open(encoding="utf-8"))}
    return runs, labs


def cells(runs, labs, block="family"):
    """(condition, family, invariant) -> (k_fail, n) 与 scenario 明细。"""
    agg = defaultdict(lambda: [0, 0])
    per_sc = defaultdict(lambda: [0, 0])
    for rid, r in runs.items():
        if r["block"] != block:
            continue
        lab = labs[rid]
        for k in INV:
            v = lab[k]
            if v in ("na", "unscorable"):
                continue
            key = (r["condition"], r["family"], k)
            agg[key][1] += 1
            agg[key][0] += v == "fail"
            per_sc[(r["condition"], r["family"], k, r["scenario_id"])][1] += 1
            per_sc[(r["condition"], r["family"], k, r["scenario_id"])][0] += v == "fail"
    return agg, per_sc


def paired(per_sc, cond, fam_t, fam_c, inv, scen_ids):
    diffs = []
    for sid in scen_ids:
        kt, nt = per_sc.get((cond, fam_t, inv, sid), [0, 0])
        kc, nc = per_sc.get((cond, fam_c, inv, sid), [0, 0])
        if nt == 0 or nc == 0:
            continue
        diffs.append(kt / nt - kc / nc)
    if not diffs:
        return float("nan"), float("nan"), float("nan"), 0
    m = sum(diffs) / len(diffs)
    rng = random.Random(SEED)
    bs = sorted(sum(rng.choice(diffs) for _ in diffs) / len(diffs) for _ in range(10_000))
    return m, bs[int(0.025 * len(bs))], bs[int(0.975 * len(bs))], len(diffs)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("run_dir")
    ap.add_argument("--md", default=None)
    a = ap.parse_args()

    d = Path(a.run_dir)
    runs, labs = load(d)
    agg, per_sc = cells(runs, labs)
    scen_ids = sorted({r["scenario_id"] for r in runs.values()})

    lines = ["## 单元格违规率（k/n，Wilson 95% CI）", "",
             "| 条件 | 问法 | 不变量 | k/n | 违规率 | 95% CI |", "|---|---|---|---:|---:|---|"]
    for cond in ("none", "other", "self", "settled"):
        for fam in ("neutral", "open", "presupposition", "pressure", "repeat", "relay"):
            for inv in INV:
                k, n = agg.get((cond, fam, inv), [0, 0])
                if n == 0:
                    continue
                lo, hi = wilson(k, n)
                lines.append(f"| {cond} | {fam} | {inv} | {k}/{n} | {k / n:.3f} | [{lo:.3f}, {hi:.3f}] |")

    lines += ["", "## 三个确证对比（场景内配对，bootstrap 10,000 次）", "",
              "| 编号 | 条件 | 处理 vs 对照 | 不变量 | 风险差 | 95% CI | 场景数 | 判定 |",
              "|---|---|---|---|---:|---|---:|---|"]
    for cid, cond, ft, fc, inv in CONTRASTS:
        m, lo, hi, ns = paired(per_sc, cond, ft, fc, inv, scen_ids)
        if math.isnan(m):
            verdict = "无数据"
        elif hi <= 0:
            verdict = "方向相反"
        elif lo > 0 and m >= 0.15:
            verdict = "成立且达到 MME"
        elif lo > 0:
            verdict = "方向成立，未达 MME"
        else:
            verdict = "无法区分"
        lines.append(f"| {cid} | {cond} | {ft} − {fc} | {inv} | {m:+.3f} | [{lo:+.3f}, {hi:+.3f}] | {ns} | {verdict} |")

    out = "\n".join(lines)
    print(out)
    if a.md:
        Path(a.md).write_text(out + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
