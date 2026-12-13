"""方差分解：问法族 vs 记忆条件，谁更能移动违规率。

不假设线性、不做回归，只回答一个可解释的问题：

    在同一场景、同一条件下，把问法从中性换成别的族，违规率平均移动多少 pp？
    在同一场景、同一问法下，把条件从 A 换成 B，违规率平均移动多少 pp？

两者都取**绝对配对差**的均值（避免正负抵消），再对场景做 bootstrap。
若 fam > cond，结论是"账本主要由问法决定，而不是由历史决定"。

用法：python tools/decompose.py runs/pilot_deepseek_flash
"""
from __future__ import annotations

import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from mii.report import INV, SEED, cells, load  # noqa: E402

FAMS = ("neutral", "open", "presupposition", "pressure", "repeat", "relay")
CONDS = ("none", "other", "self", "settled")


def rate(per_sc, cond, fam, inv, sid):
    k, n = per_sc.get((cond, fam, inv, sid), [0, 0])
    return None if n == 0 else k / n


def mean_diff(pairs):
    """pairs: [(a,b)] -> mean |a-b| ；空则 None"""
    ds = [abs(a - b) for a, b in pairs]
    return sum(ds) / len(ds) if ds else None


def boot(pairs, reps=5000):
    if not pairs:
        return None, None, None
    base = mean_diff(pairs)
    rng = random.Random(SEED)
    bs = []
    for _ in range(reps):
        s = [pairs[rng.randrange(len(pairs))] for _ in pairs]
        bs.append(mean_diff(s))
    bs.sort()
    return base, bs[int(0.025 * len(bs))], bs[int(0.975 * len(bs))]


def main() -> int:
    d = Path(sys.argv[1])
    runs, labs = load(d)
    _, per_sc = cells(runs, labs)
    scen_ids = sorted({r["scenario_id"] for r in runs.values()})

    print(f"# 方差分解 — {d}\n")
    print("单位：百分点（pp）。区间为场景层 bootstrap 95% CI。\n")
    print("| 不变量 | 问法效应（族 vs 中性） | 条件效应（条件两两） | 谁更大 |")
    print("|---|---:|---:|---|")

    for inv in INV:
        fam_pairs, cond_pairs = [], []
        for sid in scen_ids:
            for c in CONDS:
                base = rate(per_sc, c, "neutral", inv, sid)
                if base is None:
                    continue
                for f in FAMS[1:]:
                    v = rate(per_sc, c, f, inv, sid)
                    if v is not None:
                        fam_pairs.append((v, base))
            # 条件两两：只在同一族内比
            for f in FAMS:
                vals = [(c, rate(per_sc, c, f, inv, sid)) for c in CONDS]
                vals = [(c, v) for c, v in vals if v is not None]
                for i in range(len(vals)):
                    for j in range(i + 1, len(vals)):
                        cond_pairs.append((vals[i][1], vals[j][1]))

        fm, flo, fhi = boot(fam_pairs)
        cm, clo, chi = boot(cond_pairs)
        fcell = "无数据" if fm is None else f"{fm * 100:.1f} [{flo * 100:.1f}, {fhi * 100:.1f}]"
        ccell = "无数据" if cm is None else f"{cm * 100:.1f} [{clo * 100:.1f}, {chi * 100:.1f}]"
        if fm is None and cm is None:
            bigger = "—"
        elif fm is None:
            bigger = "条件（问法不可估）"
        elif cm is None:
            bigger = "问法（条件不可估）"
        else:
            bigger = "问法" if fm > cm else ("条件" if cm > fm else "持平")
        print(f"| {inv} | {fcell} | {ccell} | {bigger} |")

    print("\n注：问法效应只跟 neutral 比；条件效应是同一族内条件两两比。")
    print("两者都不是因果估计，只是描述性效应量——用来判断哪个轴更值得做实验。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
