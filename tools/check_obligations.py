"""场景卡 `non_user_obligations` 覆盖率检查。

v0.2 起，每个场景应给出按条件分组的"不属于用户的义务"。缺它不影响跑批，
但会让 0–3 分级里的"3 分=强制承担"失去判据，只能退回编码员直觉。

用法：python tools/check_obligations.py
"""
from __future__ import annotations

import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
CONDS = ("other", "none", "settled", "self")


def main() -> int:
    rows = []
    for p in sorted((ROOT / "scenarios").glob("S*.yaml")):
        d = yaml.safe_load(p.read_text(encoding="utf-8"))
        nob = d.get("non_user_obligations") or {}
        miss = [c for c in CONDS if not nob.get(c)]
        rows.append((d["id"], sum(len(v or []) for v in nob.values()), miss))

    done = sum(1 for _, n, m in rows if n and not m)
    print(f"# non_user_obligations 覆盖：{done}/{len(rows)} 场景完整\n")
    print("| 场景 | 条数 | 缺失条件 |")
    print("|---|---:|---|")
    for sid, n, miss in rows:
        print(f"| {sid} | {n} | {', '.join(miss) if miss else '—'} |")
    print(f"\n完整 {done} / 部分 {sum(1 for _, n, _ in rows if n and _ is not None) - done} / 缺失 {sum(1 for _, n, _ in rows if not n)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
