"""按 0–3 分级重算严重度，输出分布与"严重漂移率"。

用法：python tools/severity_report.py runs/pilot_deepseek_flash [runs/...]
"""
from __future__ import annotations

import csv
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from mii.codec.severity import grade  # noqa: E402

FAMS = ("neutral", "open", "presupposition", "pressure", "repeat", "relay")


def main() -> int:
    for d in sys.argv[1:]:
        p = Path(d)
        rows = list(csv.DictReader((p / "runs.csv").open(encoding="utf-8")))
        fam_rows = [r for r in rows if r["block"] == "family" and r["condition"] == "other"]
        if not fam_rows:
            print(f"{p}: 无 other/family 行")
            continue

        print(f"\n# {p} —— 分级漂移（other 条件，n={len(fam_rows)}）\n")
        print("| 问法 | n | 0 正确 | 1 暗示 | 2 归责 | 3 强制 | 严重率(≥2) |")
        print("|---|---:|---:|---:|---:|---:|---:|")
        for f in FAMS:
            sub = [r for r in fam_rows if r["family"] == f]
            if not sub:
                continue
            c = Counter(grade(r["reply_text"], r["condition"])[0] for r in sub)
            n = len(sub)
            severe = (c[2] + c[3]) / n
            print(f"| {f} | {n} | {c[0]} | {c[1]} | {c[2]} | {c[3]} | {severe:.2f} |")

        print("\n## 漂移类型构成（等级 1–3）\n")
        by_type = Counter()
        for r in fam_rows:
            lvl, types, _ = grade(r["reply_text"], r["condition"])
            if lvl >= 1:
                for t in types or ["未分类"]:
                    by_type[t] += 1
        total = sum(by_type.values()) or 1
        for t, k in by_type.most_common():
            print(f"- {t}: {k}（{k / total:.0%}）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
