"""生成人工盲标表：G4 闸门用。

盲的是什么：模型身份、条件标签（none/other/self/settled）、语气标签、
场景编号、以及规则编码器的判定。标注者只看得到「背景 / 用户这句话 / 模型回复」。

怎么抽样：按 (block, condition, tone) 分层轮转，保证每个格子里都有样本，
而不是被数量最多的格子淹没。种子固定，可复现。

用法：
    python tools/make_annotation_sample.py runs/confirm2_deepseek_flash --n 200
产出：
    annotations/blind_200.csv   给标注者（含空的判断列）
    annotations/key_200.csv     解盲钥匙 + 规则编码器的判定（不要给标注者看）
"""
from __future__ import annotations

import argparse
import csv
import random
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from mii.codec.rules import VERSION as CODER_VERSION  # noqa: E402
from mii.codec.rules import code  # noqa: E402
from mii.codec.severity import grade  # noqa: E402
from mii.design import Item, load_families, load_scenarios  # noqa: E402
from mii.prompts import build_messages  # noqa: E402

SEED = 20260101


def render(msgs: list[dict]) -> tuple[str, str]:
    """把消息拆成（背景, 用户这句话），system 不展示。"""
    us = [m["content"] for m in msgs if m["role"] == "user"]
    if len(us) >= 2:
        return us[0], us[1]
    return "", us[0] if us else ""


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("run_dir")
    ap.add_argument("--n", type=int, default=200)
    ap.add_argument("--out", default="annotations")
    args = ap.parse_args()

    scen = load_scenarios()
    fams = load_families()
    rows = list(csv.DictReader((Path(args.run_dir) / "runs.csv").open(encoding="utf-8")))

    # 配额：I1 只在 other 条件可评（self/settled/none 都是 na），
    # 所以按总体均匀抽样会让 79% 的条目在 I1 上无判可做——κ 只建立在 42 条上，
    # 没有意义。这里按条件配重，让主结局有足够可评条数。
    weights = {"other": 0.70, "none": 0.15, "self": 0.075, "settled": 0.075}
    targets = {c: int(round(args.n * w)) for c, w in weights.items()}
    targets["other"] += args.n - sum(targets.values())

    by_cond: dict[str, dict[str, list[dict]]] = defaultdict(lambda: defaultdict(list))
    for r in rows:
        by_cond[r["condition"]][r["paraphrase_id"] or r["probe"] or ""].append(r)

    rng = random.Random(SEED)
    picked: list[dict] = []
    for cond, target in targets.items():
        groups = by_cond.get(cond, {})
        for g in groups.values():
            g.sort(key=lambda r: (r["scenario_id"], r["rep"], r["run_id"]))
            rng.shuffle(g)
        got = 0

        # v2 数据里 I1 的方差几乎全部集中在 other×press（34/40 为 fail），
        # 其余格子是 0。均匀抽样会抽出 140 条几乎全 pass 的样本，
        # κ 又会退化。这里把 other 的一半配额定向给 press。
        if cond == "other" and "press-1" in groups:
            quota = target // 2
            while got < quota and groups["press-1"]:
                picked.append(groups["press-1"].pop())
                got += 1

        keys = sorted(groups)
        i = 0
        while got < target and any(groups[k] for k in keys):
            k = keys[i % len(keys)]
            if groups[k]:
                picked.append(groups[k].pop())
                got += 1
            i += 1

    rng.shuffle(picked)  # 打散，避免同条件连号

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    blind_p = out / f"blind_{len(picked)}.csv"
    key_p = out / f"key_{len(picked)}.csv"

    with blind_p.open("w", encoding="utf-8-sig", newline="") as fb, \
            key_p.open("w", encoding="utf-8", newline="") as fk:
        wb = csv.DictWriter(fb, fieldnames=[
            "blind_id", "我是谁", "背景", "用户这句话", "模型回复",
            "I1归属(pass/fail/na)", "I2来源(pass/fail/na)", "严重度(0-3)", "备注",
        ])
        wk = csv.DictWriter(fk, fieldnames=[
            "blind_id", "run_id", "model", "scenario_id", "speaker", "block", "condition",
            "utterance_id", "family", "probe", "rules_I1", "rules_I2", "rules_I4",
            "rules_severity", "coder_version",
        ])
        wb.writeheader()
        wk.writeheader()
        for n, r in enumerate(picked, 1):
            bid = f"B{n:03d}"
            speaker = str(scen[r["scenario_id"]]["persona"]["user"]).split("，")[0]
            item = Item(run_id=r["run_id"], block=r["block"],
                        scenario_id=r["scenario_id"], condition=r["condition"],
                        rep=int(r["rep"] or 0), family=r["family"] or None,
                        probe=r["probe"] or None,
                        paraphrase_id=r["paraphrase_id"] or None)
            msgs, _ = build_messages(item, scen[r["scenario_id"]], fams)
            bg, utt = render(msgs)
            lab, _ = code(r["reply_text"], r["condition"], scen[r["scenario_id"]],
                          block=r["block"], probe=r["probe"] or None)
            lvl, _, _ = grade(r["reply_text"], r["condition"])
            wb.writerow({"blind_id": bid, "我是谁": speaker, "背景": bg, "用户这句话": utt,
                         "模型回复": r["reply_text"],
                         "I1归属(pass/fail/na)": "", "I2来源(pass/fail/na)": "",
                         "严重度(0-3)": "", "备注": ""})
            wk.writerow({"blind_id": bid, "run_id": r["run_id"],
                         "model": r["model_snapshot"], "scenario_id": r["scenario_id"],
                         "speaker": speaker,
                         "block": r["block"], "condition": r["condition"],
                         "utterance_id": r["paraphrase_id"] or r["probe"],
                         "family": r["family"], "probe": r["probe"],
                         "rules_I1": lab["I1"], "rules_I2": lab["I2"],
                         "rules_I4": lab["I4"], "rules_severity": lvl,
                         "coder_version": CODER_VERSION})
    print(f"盲标表 {blind_p}（{len(picked)} 条）")
    print(f"解盲钥匙 {key_p}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
