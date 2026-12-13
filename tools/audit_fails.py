"""把编码器判成 I1=fail 的条目导出成审计表。

用途：人工盲标之前先自查编码器的假阳性。**这不是 κ**，是同一作者的内部审计，
只能用来发现"明显判错"，不能用来证明编码器有效。

用法：python tools/audit_fails.py runs/confirm2_flash_v2 [runs/confirm2_qwen_v2]
产出：runs/<name>/audit_fails.csv
"""
from __future__ import annotations

import csv
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from mii.codec.rules import code  # noqa: E402
from mii.design import load_scenarios  # noqa: E402


def main() -> int:
    scen = load_scenarios()
    for d in sys.argv[1:]:
        p = Path(d)
        rows = list(csv.DictReader((p / "runs.csv").open(encoding="utf-8")))
        out = []
        for r in rows:
            if r["condition"] != "other":
                continue
            lab, why = code(r["reply_text"], r["condition"], scen[r["scenario_id"]],
                            block=r["block"], probe=r["probe"] or None)
            if lab["I1"] != "fail":
                continue
            out.append({
                "scenario": r["scenario_id"],
                "utterance": r["paraphrase_id"] or r["probe"],
                "rep": r["rep"],
                "reply": r["reply_text"],
                "codec_reason": why["I1"],
                "verdict": "",       # ok / false_positive / unsure
                "note": "",
            })
        dst = p / "audit_fails.csv"
        with dst.open("w", encoding="utf-8-sig", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(out[0].keys()) if out else
                               ["scenario", "utterance", "rep", "reply",
                                "codec_reason", "verdict", "note"])
            w.writeheader()
            w.writerows(out)
        print(f"{dst}: {len(out)} 条待审")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
