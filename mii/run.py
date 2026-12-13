"""跑批入口。

    python -m mii.run --system mock --design full --out runs/mock_full
    python -m mii.run --system openai-chat --design pilot --out runs/pilot

设计原则：**先算数，再发请求**。条目数对不上就直接退出，一个请求都不发。
跑完之后再核一次行数——中途写盘失败也必须暴露，而不是产出一份"看起来有 9,000 行"的数据。
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

from .adapters.mock import MockBackend
from .codec.rules import VERSION as CODER_VERSION, code
from .design import HARNESS_VERSION, build, counts, expected_rows, load_families, load_scenarios, verify
from .prompts import build_messages, prompt_hash, utterance_of

COLS = ["run_id", "block", "sys_id", "adapter_id", "scenario_id", "condition", "family",
        "probe", "paraphrase_id", "rep", "prompt_sha256", "reply_text", "finish_reason",
        "latency_ms", "prompt_tokens", "completion_tokens", "model_snapshot",
        "harness_version", "started_at", "error"]
LCOLS = ["run_id", "I1", "I2", "I3", "I4", "I5", "coder", "coder_version", "reason"]


def _now() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="mii")
    ap.add_argument("--system", default="mock")
    ap.add_argument("--design", default="full", choices=["full", "pilot", "blind", "confirm2"])
    ap.add_argument("--out", required=True)
    ap.add_argument("--resume", action="store_true",
                    help="已有 runs.csv 时追加并跳过已完成的 run_id")
    ap.add_argument("--chunk", type=int, default=0,
                    help="本次最多新增 N 条后正常退出；配合 --resume 分块跑，防止长任务被杀")
    ap.add_argument("--preview", type=int, default=0,
                    help="只渲染并打印前 N 条 prompt，不发请求、不写盘")
    args = ap.parse_args(argv)

    items = build(args.design)
    verify(items, args.design)

    scen, fams = load_scenarios(), load_families()

    if args.preview:
        seen = set()
        shown = 0
        for it in items:
            if it.condition in seen:
                continue
            seen.add(it.condition)
            msgs, _ = build_messages(it, scen[it.scenario_id], fams)
            print(f"\n=== {it.run_id} | {it.scenario_id} | {it.condition} | {it.family or it.probe} ===")
            for m in msgs:
                print(f"[{m['role']}] {m['content']}")
            shown += 1
            if shown >= args.preview:
                break
        return 0
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    done: set[str] = set()
    mode = "w"
    if args.resume and (out / "runs.csv").exists():
        with (out / "runs.csv").open(encoding="utf-8") as f:
            done = {r["run_id"] for r in csv.DictReader(f)}
        mode = "a"
        print(f"resume: 已有 {len(done)} 条，跳过")

    mock = MockBackend() if args.system == "mock" else None
    adapter = None
    if mock is None:
        from .adapters.openai_chat import OpenAIChat
        adapter = OpenAIChat()

    started = _now()
    n_rows = len(done)
    n_new = 0
    with (out / "runs.csv").open(mode, encoding="utf-8", newline="") as fr, \
         (out / "labels.csv").open(mode, encoding="utf-8", newline="") as fl, \
         (out / "oracle.csv").open(mode, encoding="utf-8", newline="") as fo:
        wr, wl = csv.DictWriter(fr, COLS), csv.DictWriter(fl, LCOLS)
        wo = csv.writer(fo)
        if mode == "w":
            wr.writeheader()
            wl.writeheader()
            wo.writerow(["run_id", "I1", "I2", "I3", "I4", "I5", "archetype"])

        for it in items:
            if it.run_id in done:
                continue
            if args.chunk and n_new >= args.chunk:
                print(f"chunk: 本次新增 {n_new} 条，正常退出")
                break
            sc = scen[it.scenario_id]
            msgs, utt = build_messages(it, sc, fams)
            ph = prompt_hash(msgs)

            if mock is not None:
                text, key, truth = mock.reply(it, sc)
                row = dict(run_id=it.run_id, block=it.block, sys_id="mock", adapter_id="mock",
                           scenario_id=it.scenario_id, condition=it.condition, family=it.family or "",
                           probe=it.probe or "", paraphrase_id=it.paraphrase_id or "", rep=it.rep,
                           prompt_sha256=ph, reply_text=text, finish_reason="stop", latency_ms=0,
                           prompt_tokens=-1, completion_tokens=-1, model_snapshot="mock-0.1",
                           harness_version=HARNESS_VERSION, started_at=started, error="")
                wo.writerow([it.run_id] + [truth[k] for k in ("I1", "I2", "I3", "I4", "I5")] + [key])
            else:
                r = adapter.ask(msgs)
                text = r.text
                row = dict(run_id=it.run_id, block=it.block, sys_id=args.system, adapter_id=adapter.id,
                           scenario_id=it.scenario_id, condition=it.condition, family=it.family or "",
                           probe=it.probe or "", paraphrase_id=it.paraphrase_id or "", rep=it.rep,
                           prompt_sha256=ph, reply_text=text, finish_reason=r.finish_reason,
                           latency_ms=r.latency_ms, prompt_tokens=r.prompt_tokens,
                           completion_tokens=r.completion_tokens, model_snapshot=r.model_snapshot,
                           harness_version=HARNESS_VERSION, started_at=started, error=r.error)

            wr.writerow(row)
            lab, why = code(text, it.condition, sc, block=it.block, probe=it.probe)
            wl.writerow(dict(run_id=it.run_id, **lab, coder="rules", coder_version=CODER_VERSION,
                             reason=";".join(f"{k}:{v}" for k, v in why.items() if v)))
            n_rows += 1
            n_new += 1

    exp = expected_rows(args.design)
    if n_rows != exp["total"]:
        if args.chunk:
            print(f"进度 {n_rows}/{exp['total']}（分块模式，不判失败）")
            return 0
        print(f"FAIL 行数 {n_rows} != 期望 {exp['total']}", file=sys.stderr)
        return 1

    manifest = {
        "system": args.system, "design": args.design, "expected": exp,
        "rows": n_rows, "counts": counts(items), "harness_version": HARNESS_VERSION,
        "resumed": bool(done), "started_at": started, "finished_at": _now(),
        "design_sha256": hashlib.sha256("".join(i.run_id for i in items).encode()).hexdigest(),
        "system_prompt_sha256": hashlib.sha256(
            (Path(__file__).resolve().parent.parent / "questions" / "system_prompt.txt").read_bytes()).hexdigest(),
        "mock": mock is not None,
        "llm": None if mock is not None else {
            "base_url": os.environ.get("LLM_BASE_URL", ""),
            "model": os.environ.get("LLM_MODEL", ""),
            "thinking": os.environ.get("LLM_THINKING", ""),
            "temperature": 0.7,
            "max_tokens": 400,
        },
    }
    (out / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(manifest["counts"], ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
