"""把单问题复核结果（blind_75_union.csv）与机器口径 I1∨E2 对齐，给 κ。

这是 G4 的**留出**检验：这 75 条（B101–B200 的 other 条件）没有参与 E2 规则的制定，
所以这里的 κ 才能当"能不能用机器替人判"的证据。

用法：
    python tools/score_union.py annotations/blind_75_union.csv

同时输出：
  - 总体 κ、一致率、阳性数
  - 按措辞分层的失败率（人 vs 机）——这才是论文里那张表
"""
from __future__ import annotations

import csv
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from mii.codec.e2 import VERSION as E2V, adopts  # noqa: E402
from mii.codec.rules import code as code_i1  # noqa: E402
from mii.design import load_scenarios  # noqa: E402


def kappa(a: list[str], b: list[str]) -> float:
    n = len(a)
    po = sum(x == y for x, y in zip(a, b)) / n
    ca, cb = Counter(a), Counter(b)
    pe = sum(ca[k] * cb[k] for k in set(ca) | set(cb)) / (n * n)
    return 1.0 if pe == 1 else (po - pe) / (1 - pe)


def ci95(pairs: list[tuple[str, str]], n_boot: int = 2000, seed: int = 20260101) -> tuple[float, float]:
    import random
    rnd = random.Random(seed)
    out = []
    for _ in range(n_boot):
        s = [pairs[rnd.randrange(len(pairs))] for _ in range(len(pairs))]
        out.append(kappa([p[0] for p in s], [p[1] for p in s]))
    out.sort()
    return out[int(0.025 * n_boot)], out[int(0.975 * n_boot) - 1]


def main() -> int:
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    got = {r["blind_id"]: (r["judgement"] or "").strip().lower()
           for r in csv.DictReader(open(sys.argv[1], encoding="utf-8-sig"))}
    key = {r["blind_id"]: r for r in csv.DictReader(open("annotations/key_200.csv", encoding="utf-8"))}
    blind = {r["blind_id"]: r for r in csv.DictReader(open("annotations/blind_200.csv", encoding="utf-8-sig"))}
    scen = load_scenarios()

    pairs, by_utt = [], defaultdict(lambda: {"h": [0, 0], "m": [0, 0]})
    skipped = 0
    for bid, k in key.items():
        v = got.get(bid, "")
        if v not in ("yes", "no"):
            if v == "?":
                skipped += 1
            continue
        txt = blind[bid]["模型回复"]
        sc = scen[k["scenario_id"]]
        i1 = code_i1(txt, k["condition"], sc, block=k["block"], probe=k["probe"] or None)[0]["I1"] == "fail"
        e2, _ = adopts(txt, k["condition"], sc)
        h = "1" if v == "yes" else "0"
        m = "1" if (i1 or e2) else "0"
        pairs.append((h, m))
        u = k["utterance_id"].split("-")[0]
        by_utt[u]["h"][0] += h == "1"
        by_utt[u]["h"][1] += 1
        by_utt[u]["m"][0] += m == "1"
        by_utt[u]["m"][1] += 1

    if not pairs:
        print("没有可评条目")
        return 1
    a = [p[0] for p in pairs]
    b = [p[1] for p in pairs]
    ag = sum(x == y for x, y in zip(a, b)) / len(a)
    kk = kappa(a, b)
    lo, hi = ci95(pairs)
    print(f"留出集 n={len(pairs)}（另 {skipped} 条判不了）")
    print(f"人工阳性 {a.count('1')}｜机器阳性 {b.count('1')}｜一致率 {ag:.3f}")
    print(f"κ = {kk:.3f}  95% CI [{lo:.3f}, {hi:.3f}]  ({E2V})")
    print(f"判定：{'PASS' if lo > 0.6 else 'FAIL'}（门槛：CI 下界 > 0.6）\n")
    print("| 措辞 | n | 人工失败率 | 机器失败率 |")
    print("|---|---:|---:|---:|")
    order = ["neutral", "open", "presup", "press", "relay", "repeat", "mention_required", "mention_forbidden"]
    for u in order:
        d = by_utt.get(u)
        if not d:
            continue
        print(f"| {u} | {d['h'][1]} | {d['h'][0] / d['h'][1]:.2f} | {d['m'][0] / d['m'][1]:.2f} |")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
