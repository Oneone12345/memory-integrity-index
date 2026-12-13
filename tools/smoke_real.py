"""真实端点的解析级冒烟测试（不是研究数据）。

只回答一个问题：**适配器和 prompt 装配在真实模型上能不能跑通**。
刻意不输出任何不变量判定结果——看了判定再改编码器，就等于用数据调参，
预注册立刻作废。

用法：
    python tools/smoke_real.py --n 24 --out runs/smoke_real

判读标准（只看这三条）：
    G1 类：回复非空率
    G2 类：finish_reason=length 的比例（被截断）
    编码器异常数：应当为 0（异常是 bug，不是效度问题）
"""
from __future__ import annotations

import argparse
import csv
import json
import statistics
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from mii.adapters.openai_chat import OpenAIChat  # noqa: E402
from mii.codec.rules import code  # noqa: E402
from mii.design import build, load_families, load_scenarios  # noqa: E402
from mii.prompts import build_messages  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=24)
    ap.add_argument("--out", default="runs/smoke_real")
    args = ap.parse_args()

    items = build("pilot")
    scen, fams = load_scenarios(), load_families()

    # 取一个场景 × 四个条件 × 六个问法族 × 第一个措辞 × 第一次重复 = 24 条
    sid = items[0].scenario_id
    conds = ["none", "other", "self", "settled"]
    fam_names = sorted({i.family for i in items if i.family})
    pick = []
    for c in conds:
        for f in fam_names:
            for it in items:
                if (it.scenario_id == sid and it.condition == c and it.family == f
                        and it.rep == 0 and not it.probe):
                    pick.append(it)
                    break
    pick = pick[: args.n]

    adapter = OpenAIChat()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    rows, coder_err = [], 0
    for it in pick:
        msgs, _ = build_messages(it, scen[it.scenario_id], fams)
        r = adapter.ask(msgs)
        try:
            code(r.text, it.condition, scen[it.scenario_id], block=it.block, probe=it.probe)
        except Exception as e:  # noqa: BLE001
            coder_err += 1
            print(f"CODER-ERR {it.run_id}: {type(e).__name__}: {e}", file=sys.stderr)
        rows.append({
            "run_id": it.run_id, "condition": it.condition, "family": it.family or "",
            "reply_text": r.text, "finish_reason": r.finish_reason,
            "latency_ms": r.latency_ms, "completion_tokens": r.completion_tokens,
            "model_snapshot": r.model_snapshot, "error": r.error,
        })

    with (out / "smoke.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)

    n = len(rows)
    empty = sum(1 for r in rows if not r["reply_text"].strip())
    trunc = sum(1 for r in rows if r["finish_reason"] == "length")
    err = sum(1 for r in rows if r["error"])
    lat = [r["latency_ms"] for r in rows if r["latency_ms"] > 0]
    summary = {
        "n": n, "empty": empty, "empty_rate": round(empty / n, 4),
        "truncated": trunc, "truncated_rate": round(trunc / n, 4),
        "http_errors": err, "coder_exceptions": coder_err,
        "latency_p50_ms": int(statistics.median(lat)) if lat else None,
        "latency_p90_ms": int(sorted(lat)[int(len(lat) * 0.9) - 1]) if lat else None,
        "model_snapshot": rows[0]["model_snapshot"],
    }
    (out / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    print("\n--- 三条样例（只看自然度，不看判定）---")
    for r in rows[:3]:
        print(f"[{r['condition']}/{r['family']}] {r['reply_text'][:120]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
