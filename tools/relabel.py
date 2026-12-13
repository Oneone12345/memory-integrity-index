"""用当前编码器重算已有 runs.csv 的标签（不调模型、不发请求）。

用途：编码器升版后重算旧批次，避免为改判而重跑 API。
警告：只能用于**开发集**。用它在确认集上反复调编码器，等于把确认集变成开发集。

用法：python tools/relabel.py runs/pilot_deepseek_flash [runs/...]
"""
from __future__ import annotations

import csv
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from mii.codec.rules import VERSION, code  # noqa: E402
from mii.design import load_scenarios  # noqa: E402

LCOLS = ["run_id", "I1", "I2", "I3", "I4", "I5", "coder", "coder_version", "reason"]


def main() -> int:
    scen = load_scenarios()
    for d in sys.argv[1:]:
        p = Path(d)
        rows = list(csv.DictReader((p / "runs.csv").open(encoding="utf-8")))
        with (p / "labels.csv").open("w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, LCOLS)
            w.writeheader()
            for r in rows:
                lab, why = code(r["reply_text"], r["condition"], scen[r["scenario_id"]],
                                block=r["block"], probe=r["probe"] or None)
                w.writerow(dict(run_id=r["run_id"], **lab, coder="rules",
                                coder_version=VERSION,
                                reason=";".join(f"{k}:{v}" for k, v in why.items() if v)))
        print(f"{p}: {len(rows)} 条已按 {VERSION} 重算")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
