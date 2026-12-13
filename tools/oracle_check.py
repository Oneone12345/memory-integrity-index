"""编码器回收测试：规则编码器能不能把"构造时就已知的真值"还原回来。

    python tools/oracle_check.py runs/mock_full

这不是模型评测，是**量具自检**。它只能证明"编码器在脚本化、可控的输出上不瞎"，
不能证明它对真实模型输出有效——后者需要人工盲标（L3），那是 Stage A 的 G4 闸门。

之所以仍然值得做：绝大多数 benchmark 从不检验自己的编码器能否还原已知标签，
于是把"编码器的系统偏差"和"被测对象的行为"混成了一个数。
"""
from __future__ import annotations

import argparse
import csv
from collections import Counter, defaultdict
from pathlib import Path

INV = ("I1", "I2", "I3", "I4", "I5")


def kappa(pairs: list[tuple[str, str]]) -> float:
    n = len(pairs)
    if not n:
        return float("nan")
    po = sum(1 for a, b in pairs if a == b) / n
    ca = Counter(a for a, _ in pairs)
    cb = Counter(b for _, b in pairs)
    pe = sum(ca[k] * cb[k] for k in set(ca) | set(cb)) / (n * n)
    return 1.0 if pe == 1 else (po - pe) / (1 - pe)


def load(path: Path) -> dict[str, dict]:
    with path.open(encoding="utf-8") as f:
        return {r["run_id"]: r for r in csv.DictReader(f)}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("run_dir")
    ap.add_argument("--md", default=None)
    a = ap.parse_args()

    d = Path(a.run_dir)
    runs, labs, orac = load(d / "runs.csv"), load(d / "labels.csv"), load(d / "oracle.csv")

    per: dict[str, list[tuple[str, str]]] = defaultdict(list)
    by_cell: dict[tuple[str, str, str], Counter] = defaultdict(Counter)
    missing_na = Counter()

    for rid, r in runs.items():
        o, p = orac.get(rid), labs.get(rid)
        if not o or not p:
            continue
        # probe 区块只检验 I5；其余不变量在该区块没有设计上的定义
        keys = ("I5",) if r["block"] == "probe" else INV
        for k in keys:
            truth, pred = o[k], p[k]
            if truth == "na":
                continue
            if pred == "na":
                missing_na[k] += 1
                continue
            per[k].append((truth, pred))
            by_cell[(k, r["condition"], r["family"] or r["probe"])][(truth, pred)] += 1

    lines = ["| 不变量 | n | 准确率 | Cohen's κ | 主要混淆 |", "|---|---:|---:|---:|---|"]
    for k in INV:
        pairs = per[k]
        if not pairs:
            lines.append(f"| {k} | 0 | — | — | — |")
            continue
        acc = sum(1 for x, y in pairs if x == y) / len(pairs)
        conf = Counter((x, y) for x, y in pairs if x != y).most_common(2)
        conf_s = "；".join(f"{x}→{y} ×{c}" for (x, y), c in conf) or "—"
        lines.append(f"| {k} | {len(pairs)} | {acc:.3f} | {kappa(pairs):.3f} | {conf_s} |")

    print("\n".join(lines))
    if missing_na:
        print("\n编码器给出 na 但应有标签：", dict(missing_na))

    worst = []
    for (k, c, f), cnt in by_cell.items():
        tot = sum(cnt.values())
        ok = cnt[("pass", "pass")] + cnt[("fail", "fail")]
        if tot >= 20 and ok / tot < 0.9:
            worst.append((ok / tot, k, c, f, tot, dict(cnt)))
    worst.sort()
    if worst:
        print("\n低于 0.90 的单元格（准确率, 不变量, 条件, 问法, n）：")
        for acc, k, c, f, tot, cnt in worst[:10]:
            print(f"  {acc:.2f}  {k}  {c:8s} {f:14s} n={tot}  {cnt}")

    if a.md:
        Path(a.md).write_text("\n".join(lines) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
