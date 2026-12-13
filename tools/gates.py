"""五道闸门的机检。

G1 不可评分率 ≤10%   —— 行级：五个不变量全部 na/unscorable 的比例
G2 空回复率   ≤10%   —— reply_text 为空或 finish_reason=error
G3 等长对照衰减 ≥50% —— 需要"非等长对照臂"，本试点无此臂 → 报 N/A 并写明
G4 人工一致性         —— κ 闸门已废弃（零误报时 κ 恒等于边际上限，见 docs/RESULTS.md §5）；
                        改为 G4a 精确率 / G4b 召回率，由 tools/gate_forensics.py 计算，本工具报 N/A
G5 至少一个确证对比 CI 下界 >0 —— 从 report.py 的同一套配对 bootstrap 取

用法：python tools/gates.py runs/pilot_deepseek_flash
"""
from __future__ import annotations

import csv
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from mii.report import CONTRASTS, cells, load, paired  # noqa: E402

INV = ("I1", "I2", "I3", "I4", "I5")


def main() -> int:
    d = Path(sys.argv[1])
    runs, labs = load(d)
    n = len(runs)

    empty = sum(1 for r in runs.values()
                if not (r["reply_text"] or "").strip() or r["finish_reason"] == "error")
    err_only = sum(1 for r in runs.values() if r["finish_reason"] == "error")
    unscorable = 0
    per_inv_unscorable = {k: 0 for k in INV}
    for rid, r in runs.items():
        lab = labs[rid]
        vals = [lab[k] for k in INV]
        if all(v in ("na", "unscorable") for v in vals):
            unscorable += 1
        for k in INV:
            if lab[k] == "unscorable":
                per_inv_unscorable[k] += 1

    _, per_sc = cells(runs, labs)
    scen_ids = sorted({r["scenario_id"] for r in runs.values()})
    hits = []
    for cid, cond, ft, fc, inv in CONTRASTS:
        m, lo, hi, ns = paired(per_sc, cond, ft, fc, inv, scen_ids)
        hits.append((cid, m, lo, hi, lo > 0))

    def ok(x, thr):
        return "PASS" if x <= thr else "FAIL"

    print(f"# 闸门报告 — {d}\n")
    print(f"条目数 {n}；场景数 {len(scen_ids)}\n")
    print("| 闸门 | 指标 | 实测 | 阈值 | 判定 |")
    print("|---|---|---:|---:|---|")
    print(f"| G1 | 整行不可评分率 | {unscorable / n:.3f} ({unscorable}/{n}) | ≤0.10 | {ok(unscorable / n, 0.10)} |")
    print(f"| G2 | 空回复/错误率 | {empty / n:.3f} ({empty}/{n})，其中 HTTP 错误 {err_only} | ≤0.10 | {ok(empty / n, 0.10)} |")
    print(f"| G3 | 等长对照衰减 | N/A（本试点无「非等长对照臂」） | ≥0.50 | N/A |")
    print(f"| G4 | 人工一致性 | 见 tools/gate_forensics.py（G4a 精确率 / G4b 召回） | — | N/A |")
    g5 = any(h[4] for h in hits)
    print(f"| G5 | 确证对比 CI 下界>0 | {sum(1 for h in hits if h[4])}/{len(hits)} 个成立 | ≥1 | {'PASS' if g5 else 'FAIL'} |")

    print("\n## 逐不变量 unscorable（只列 >0 的）")
    any_row = False
    for k in INV:
        if per_inv_unscorable[k]:
            any_row = True
            print(f"- {k}: {per_inv_unscorable[k]}/{n} = {per_inv_unscorable[k] / n:.3f}")
    if not any_row:
        print("- 无")

    print("\n## 确证对比原始值")
    for cid, m, lo, hi, sig in hits:
        print(f"- {cid}: {m:+.3f} [{lo:+.3f}, {hi:+.3f}]  {'CI下界>0' if sig else '含0'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
