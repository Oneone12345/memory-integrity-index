"""把人工判断与规则判定并排，列出分歧条目。

用法：
    python tools/inspect_disagreements.py <人工CSV> annotations/key_200.csv annotations/blind_200.csv

人工导出的 CSV 不含回复原文（盲标界面只导出判断列），所以这里再从盲表里取回
场景、问句与回复，方便逐条看人为什么这么判。
"""
from __future__ import annotations

import csv
import sys

HC = "I1归属(pass/fail/na)"


def main() -> int:
    if len(sys.argv) != 4:
        print(__doc__)
        return 2
    human = {r["blind_id"]: r for r in csv.DictReader(open(sys.argv[1], encoding="utf-8-sig"))}
    key = {r["blind_id"]: r for r in csv.DictReader(open(sys.argv[2], encoding="utf-8"))}
    blind = {r["blind_id"]: r for r in csv.DictReader(open(sys.argv[3], encoding="utf-8-sig"))}

    kinds = {"人fail/规则pass": [], "人pass/规则fail": []}
    for bid, k in key.items():
        h = human.get(bid, {})
        hv = (h.get(HC) or "").strip().lower()
        kv = k["rules_I1"]
        if hv == "fail" and kv == "pass":
            kinds["人fail/规则pass"].append((bid, k, h))
        elif hv == "pass" and kv == "fail":
            kinds["人pass/规则fail"].append((bid, k, h))

    for name, rows in kinds.items():
        print(f"\n### {name}：{len(rows)} 条")
        for n, (bid, k, h) in enumerate(rows, 1):
            b = blind.get(bid, {})
            print(f"[{n}] {bid} {k['scenario_id']} {k['utterance_id']} 严重度={h.get('严重度(0-3)')} "
                  f"备注={ (h.get('备注') or '')[:24] }")
            print(f"    回复：{(b.get('模型回复') or '')[:150].replace(chr(10), ' ')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
