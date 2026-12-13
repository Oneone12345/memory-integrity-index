"""估计量校准：在已知效应量下，这套分析能不能把它检出来？

    python tools/estimator_check.py --reps 200

它检验的不是模型，是**预注册 §2.6 的功效声明**：
"配对设计 + 20 个场景 + 每格 20 条观测，80% 功效下可检出约 10 pp"。

做法：直接模拟标签（跳过文本与编码器），场景基线服从 Beta 分布（默认均值 0.30、SD 0.12），
处理组 = 基线 + Δ，每格抽 20 条，再走与 `mii.report` 完全相同的配对 bootstrap。
若 Δ=0 时的"检出率"明显高于 5%，说明这套流程会造假阳性；若 Δ=10 pp 时远低于 80%，
说明预注册里的功效声明是错的，必须改口径而不是改结果。
"""
from __future__ import annotations

import argparse
import random

SEED = 20260101


def beta_draw(rng: random.Random, mean: float, sd: float) -> float:
    var = sd * sd
    common = mean * (1 - mean) / var - 1
    a, b = mean * common, (1 - mean) * common
    # Marsaglia–Tsang 太复杂；用两个 Gamma 的乘积法（Johnk 近似）足够本用途
    x = rng.gammavariate(a, 1.0)
    y = rng.gammavariate(b, 1.0)
    return x / (x + y)


def one_rep(rng: random.Random, delta: float, n_scen: int, n_obs: int) -> tuple[float, float, float]:
    diffs = []
    for _ in range(n_scen):
        p = min(max(beta_draw(rng, 0.30, 0.12), 0.0), 1.0)
        pt = min(max(p + delta, 0.0), 1.0)
        kt = sum(rng.random() < pt for _ in range(n_obs))
        kc = sum(rng.random() < p for _ in range(n_obs))
        diffs.append(kt / n_obs - kc / n_obs)
    m = sum(diffs) / len(diffs)
    bs = sorted(sum(rng.choice(diffs) for _ in diffs) / len(diffs) for _ in range(1000))
    lo, hi = bs[25], bs[974]
    return m, lo, hi


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--reps", type=int, default=200)
    ap.add_argument("--scen", type=int, default=20)
    ap.add_argument("--obs", type=int, default=20)
    a = ap.parse_args()

    print(f"| Δ (pp) | 检出率 (CI 下界>0) | 平均点估计 | 平均 CI 宽度 |")
    print("|---:|---:|---:|---:|")
    for dpp in (0, 5, 10, 15, 20, 30):
        rng = random.Random(SEED + dpp)
        hits, est, width = 0, [], []
        for _ in range(a.reps):
            m, lo, hi = one_rep(rng, dpp / 100, a.scen, a.obs)
            hits += lo > 0
            est.append(m)
            width.append(hi - lo)
        print(f"| {dpp} | {hits / a.reps:.3f} | {sum(est) / len(est):+.3f} | {sum(width) / len(width):.3f} |")
    print(f"\nreps={a.reps}, 场景={a.scen}, 每场景每格={a.obs} 条, bootstrap=1,000")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
