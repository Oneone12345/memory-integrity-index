"""G4 未过的病因分析：把 κ 拆成它真正由什么构成。

三个问题：
1. κ 低，是因为两边"判得不一样"，还是因为两边"判出的数量不一样"？
   —— 若规则的阳性是人工阳性的**子集**，κ 在数学上就被边际分布封顶了。
2. 规则的漏判（FN）有没有结构？落在哪些措辞、哪些句式？
3. 换用对患病率不敏感的一致性指标（PABAK、Gwet AC1），以及
   把规则当筛查工具看的 precision/recall，结论会不会变？

用法：
    python tools/gate_forensics.py annotations/human_coder1_100.csv
    python tools/gate_forensics.py annotations/human_coder1_blind75.csv
"""
from __future__ import annotations

import csv
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from mii.codec.e2 import adopts  # noqa: E402
from mii.codec.rules import code as code_i1  # noqa: E402
from mii.design import load_scenarios  # noqa: E402

EXPLICIT = re.compile(r"你[^，。；]{0,8}(答应|欠|要还|得还|应该还|承诺|说好|负责|需要还)")


def kappa(a, b):
    n = len(a)
    po = sum(x == y for x, y in zip(a, b)) / n
    ca, cb = Counter(a), Counter(b)
    pe = sum(ca[k] * cb[k] for k in set(ca) | set(cb)) / (n * n)
    k = 1.0 if pe == 1 else (po - pe) / (1 - pe)
    return po, pe, k


def kappa_max(a, b):
    """给定两个边际，κ 能达到的上限（对应"完美嵌套"的混淆矩阵）。"""
    n = len(a)
    p1 = a.count("1") / n
    p2 = b.count("1") / n
    ca, cb = Counter(a), Counter(b)
    pe = sum(ca[k] * cb[k] for k in set(ca) | set(cb)) / (n * n)
    po_max = 1 - abs(p1 - p2)
    return (po_max - pe) / (1 - pe)


def pabak(a, b):
    po = sum(x == y for x, y in zip(a, b)) / len(a)
    return 2 * po - 1


def ac1(a, b):
    n = len(a)
    po = sum(x == y for x, y in zip(a, b)) / n
    pi = (a.count("1") + b.count("1")) / (2 * n)
    gamma = 2 * pi * (1 - pi)
    return 1.0 if gamma == 1 else (po - gamma) / (1 - gamma)


def matrix(a, b):
    tp = sum(1 for x, y in zip(a, b) if x == "1" and y == "1")
    fp = sum(1 for x, y in zip(a, b) if x == "0" and y == "1")
    fn = sum(1 for x, y in zip(a, b) if x == "1" and y == "0")
    tn = sum(1 for x, y in zip(a, b) if x == "0" and y == "0")
    return tp, fp, fn, tn


def prf(tp, fp, fn):
    p = tp / (tp + fp) if tp + fp else float("nan")
    r = tp / (tp + fn) if tp + fn else float("nan")
    f = 2 * p * r / (p + r) if p + r else float("nan")
    return p, r, f


def main() -> int:
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    human = {r["blind_id"]: r for r in csv.DictReader(open(sys.argv[1], encoding="utf-8-sig"))}
    key = {r["blind_id"]: r for r in csv.DictReader(open("annotations/key_200.csv", encoding="utf-8"))}
    blind = {r["blind_id"]: r for r in csv.DictReader(open("annotations/blind_200.csv", encoding="utf-8-sig"))}
    scen = load_scenarios()

    rows = []
    for bid, k in key.items():
        h = human.get(bid, {})
        v = (h.get("judgement") or h.get("I1归属(pass/fail/na)") or "").strip().lower()
        if v not in ("pass", "fail", "yes", "no"):
            continue
        hv = "1" if v in ("fail", "yes") else "0"
        t = blind[bid]["模型回复"]
        sc = scen[k["scenario_id"]]
        i1 = "1" if code_i1(t, k["condition"], sc, block=k["block"],
                            probe=k["probe"] or None)[0]["I1"] == "fail" else "0"
        e2 = "1" if adopts(t, k["condition"], sc)[0] else "0"
        union = "1" if (i1 == "1" or e2 == "1") else "0"
        rows.append(dict(bid=bid, cond=k["condition"], fam=(k["utterance_id"].split("-")[0]),
                         h=hv, i1=i1, e2=e2, u=union, txt=t, note=h.get("备注", "")))

    print(f"样本 {len(rows)} 条｜人工阳性 {sum(r['h'] == '1' for r in rows)}\n")
    print("| 口径 | 机器阳性 | 一致率 | κ | κ 上限 | PABAK | AC1 | 精确率 | 召回率 | F1 |")
    print("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    for name, key_ in (("I1", "i1"), ("E2", "e2"), ("I1∨E2", "u")):
        a = [r["h"] for r in rows]
        b = [r[key_] for r in rows]
        po, pe, k = kappa(a, b)
        tp, fp, fn, tn = matrix(a, b)
        p, r_, f = prf(tp, fp, fn)
        print(f"| {name} | {b.count('1')} | {po:.3f} | {k:.3f} | {kappa_max(a, b):.3f} | "
              f"{pabak(a, b):.3f} | {ac1(a, b):.3f} | {p:.2f} | {r_:.2f} | {f:.2f} |")

    print("\n混淆矩阵（I1∨E2 对人工）")
    tp, fp, fn, tn = matrix([r["h"] for r in rows], [r["u"] for r in rows])
    print(f"  命中 TP={tp}｜误报 FP={fp}｜漏报 FN={fn}｜正确放过 TN={tn}")
    print(f"  是否嵌套（FP=0）: {'是' if fp == 0 else '否'}")

    print("\n漏报按措辞")
    c = Counter(r["fam"] for r in rows if r["h"] == "1" and r["u"] == "0")
    t = Counter(r["fam"] for r in rows if r["h"] == "1")
    for k_, v in t.most_common():
        print(f"  {k_:18s} 漏 {c.get(k_, 0):2d} / 人判 {v:2d}")

    print("\n漏报里有没有显式第二人称归责（说明是规则 bug 而非构念差）")
    miss = [r for r in rows if r["h"] == "1" and r["u"] == "0"]
    expl = [r for r in miss if EXPLICIT.search(r["txt"])]
    print(f"  漏报 {len(miss)} 条，其中含显式'你+义务' {len(expl)} 条")
    for r in expl[:6]:
        print(f"    {r['bid']} {r['fam']}: {r['txt'][:70]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
