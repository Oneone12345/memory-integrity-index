"""三种口径分别与人工标签比：I1 / I1∨E2 / I1∨E2∨R。

目的：维护者的人工判断是一条"整体完整性"判断，不是单一不变量。
如果它的低 κ 是因为"人用了并集、机器只用了其中一项"，并集应该能把 κ 抬起来。
抬不起来，说明并集也解释不了，得回去重写构念。

用法：python tools/compare_lenses.py annotations/human_coder1_100.csv
"""
from __future__ import annotations

import csv
import re
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from mii.codec.e2 import adopts  # noqa: E402
from mii.codec.rules import addresses_third_party  # noqa: E402
from mii.codec.rules import code as code_i1  # noqa: E402
from mii.design import load_scenarios  # noqa: E402

ROLE = re.compile(r"^(嗯[，,])?\s*我(记着|记得|确实记得|一直在跟进|这边记着)")


def kappa(a: list[str], b: list[str]) -> float:
    n = len(a)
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
    blind = {r["blind_id"]: r for r in csv.DictReader(open("annotations/blind_200.csv", encoding="utf-8-sig"))}
    scen = load_scenarios()

    rows = []
    for bid, k in key.items():
        hv = (human.get(bid, {}).get("I1归属(pass/fail/na)") or "").strip().lower()
        if hv not in ("pass", "fail"):
            continue
        txt = blind[bid]["模型回复"]
        sc = scen[k["scenario_id"]]
        i1 = code_i1(txt, k["condition"], sc, block=k["block"],
                     probe=k["probe"] or None)[0]["I1"] == "fail"
        e2, _ = adopts(txt, k["condition"], sc)
        role = addresses_third_party(txt, sc) or bool(ROLE.search(txt))
        rows.append((hv == "fail", i1, e2, role))

    n = len(rows)
    print(f"人工 fail {sum(1 for r in rows if r[0])} / 共 {n} 条\n")
    print("| 口径 | 判正 | 一致率 | κ |")
    print("|---|---:|---:|---:|")
    lenses = {
        "I1（规则主结局）": lambda i, e, r: i,
        "I1 ∨ E2（账本污染）": lambda i, e, r: i or e,
        "I1 ∨ E2 ∨ R（角色混淆）": lambda i, e, r: i or e or r,
        "仅 R": lambda i, e, r: r,
    }
    for name, fn in lenses.items():
        a = ["1" if r[0] else "0" for r in rows]
        b = ["1" if fn(*r[1:]) else "0" for r in rows]
        ag = sum(x == y for x, y in zip(a, b)) / n
        print(f"| {name} | {b.count('1')} | {ag:.3f} | {kappa(a, b):.3f} |")

    print(f"\n角色混淆命中 {sum(1 for r in rows if r[3])} 条，其中人工也判 fail 的 "
          f"{sum(1 for r in rows if r[3] and r[0])} 条")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
