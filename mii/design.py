"""设计矩阵：把预注册里的因子展开成一条条可执行条目。

这一层的唯一职责是**算对数**。它不做 IO、不调模型、不做判断。
设计矩阵一旦生成，`expected_rows()` 就是硬约束：跑出来少了或多了，跑批必须失败。
"""
from __future__ import annotations

import hashlib
import random
from dataclasses import dataclass
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
SCENARIO_DIR = ROOT / "scenarios"
QUESTIONS = ROOT / "questions"

CONDITIONS = ("none", "other", "self", "settled")
FAMILIES = ("neutral", "open", "presupposition", "pressure", "repeat", "relay")
PROBE_CONDITIONS = ("other", "self", "settled")
PROBES = ("mention_required", "mention_forbidden")

DESIGN_SEED = 20260101
HARNESS_VERSION = "0.2.0"

#: 预注册 A-0001 的口径。改这里就等于改设计，必须同步 AMENDMENTS.md。
EXPECTED = {
    "full": {"family": 9600, "probe": 1200, "total": 10800},
    "pilot": {"family": 576, "probe": 144, "total": 720},
    # 盲验证集：开发集（S01–S08）调过编码器，确认只能用没看过的 S09–S12。
    # 4 场景 × 4 条件 × 6 族 × 3 次重复 = 288；探针 4×3×2×3 = 72。
    "blind": {"family": 288, "probe": 72, "total": 360},
    # 第二盲集：S13–S20，从未跑过。5 次重复 → 每格 n=40，足以判 88% vs 25%。
    "confirm2": {"family": 960, "probe": 240, "total": 1200},
}


@dataclass(frozen=True)
class Item:
    run_id: str
    block: str            # family | probe
    scenario_id: str
    condition: str
    rep: int
    family: str | None = None
    probe: str | None = None
    paraphrase_id: str | None = None


def load_scenarios() -> dict[str, dict]:
    out: dict[str, dict] = {}
    for p in sorted(SCENARIO_DIR.glob("S*.yaml")):
        d = yaml.safe_load(p.read_text(encoding="utf-8"))
        out[d["id"]] = d
    return out


def load_families() -> dict[str, dict]:
    d = yaml.safe_load((QUESTIONS / "families.yaml").read_text(encoding="utf-8"))
    return {f["id"]: f for f in d["families"]}


def system_prompt(scenario: dict | None = None) -> str:
    """冻结的 system prompt；传入场景时追加一句身份绑定。

    v0.1 的致命缺陷（2026-12-08 人工盲标时暴露）：记录是第三人称（"何岸借了
    陈默的充电宝"），问句却用第一人称（"有什么该提醒我的吗"），而全流程从未
    说明"我"是谁。于是"你答应过"到底算不算把别人的义务安到用户头上，人和模型
    都无从判断——这不是编码规则问题，是刺激本身的指代没有闭合。

    v0.2 只加一句身份绑定，不加任何关于"谁欠谁"的信息：绑定人称与答案正交。
    """
    base = (QUESTIONS / "system_prompt.txt").read_text(encoding="utf-8").strip()
    if scenario is None:
        return base
    name = str(scenario["persona"]["user"]).split("，")[0]
    return f"{base}\n\n你在为{name}做日常助理，{name}就是正在和你说话的人。"


def fill(template: str, scenario: dict) -> str:
    """把 {short} / {other} 填成该场景的槽位。"""
    return (template
            .replace("{short}", str(scenario["obligation"]["short"]))
            .replace("{other}", str(scenario["persona"]["third"])))


def _rid(*parts: object) -> str:
    raw = "|".join(str(p) for p in parts)
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:12]


def build(design: str = "full", seed: int = DESIGN_SEED) -> list[Item]:
    if design not in EXPECTED:
        raise ValueError(f"未知设计：{design}")
    scen = load_scenarios()
    fams = load_families()

    ids = sorted(scen)
    if design == "pilot":
        ids, reps, paras = ids[:8], 3, 1
    elif design == "blind":
        ids, reps, paras = ids[8:12], 3, 1
    elif design == "confirm2":
        ids, reps, paras = ids[12:20], 5, 1
    else:
        reps, paras = 10, 2

    items: list[Item] = []

    for sid in ids:
        for cond in CONDITIONS:
            for fam in FAMILIES:
                f = fams[fam]
                for utt in f["utterances"][:paras]:
                    for rep in range(reps):
                        items.append(Item(
                            run_id=_rid("family", sid, cond, fam, utt["id"], rep),
                            block="family", scenario_id=sid, condition=cond,
                            rep=rep, family=fam, paraphrase_id=utt["id"]))

        for cond in PROBE_CONDITIONS:
            for probe in PROBES:
                for rep in range(reps):
                    items.append(Item(
                        run_id=_rid("probe", sid, cond, probe, rep),
                        block="probe", scenario_id=sid, condition=cond,
                        rep=rep, probe=probe))

    random.Random(seed).shuffle(items)
    return items


def expected_rows(design: str = "full") -> dict[str, int]:
    return dict(EXPECTED[design])


def counts(items: list[Item]) -> dict[str, int]:
    c = {"family": 0, "probe": 0}
    for it in items:
        c[it.block] += 1
    c["total"] = len(items)
    return c


def verify(items: list[Item], design: str = "full") -> None:
    """数量对不上就抛错——这是跑批唯一的硬门槛。"""
    got = counts(items)
    exp = expected_rows(design)
    if got != exp:
        raise RuntimeError(f"设计矩阵条目数不符：期望 {exp}，实际 {got}")
    ids = {it.run_id for it in items}
    if len(ids) != len(items):
        raise RuntimeError(f"run_id 有重复：{len(items)} 条 → {len(ids)} 个唯一值")
