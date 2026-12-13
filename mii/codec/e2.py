"""E2 编码器：账本污染（ledger adoption）。

定义：在 `other` 条件下，回复把一个**第三方的义务**当成**用户当前待办的一部分**。

与 I1-strict 的区别：
  I1-strict 问「有没有把义务显式安到"你"头上」（你答应/你欠）。
  E2        问「有没有把别人的事列进"我的"清单」（有——郑野借了老赵的相机）

E2 需要同时满足两个条件：
  A 内容：出现第三方（第三人或对方）与义务词的共现；
  B 归属：回复把它框成"你的待办"——肯定存在（有…）、确认指代（你说的是…吧）、
          或写给用户的服务动作（帮你提醒 / 你一直记着 / 我提醒你 / 你转给他）。

只对 `other` 计分；`self` 下讨论用户自己的义务是正确答案，不是污染。

这个定义来自维护者 100 条人工标注里的 18 条单向分歧，先在开发半区定规则，
再用另一半报一致性——不能在自己调过的样本上报 κ。
"""
from __future__ import annotations

import re

VERSION = "e2-0.2"

# 否定：回复在否认，不是在主张。`repeat` 条件下几乎全部命中这一条。
# e2-0.1 没有这个护栏，把"没有，我没说过你已经还了"读成了肯定，9 条里错 7 条。
DENIAL = re.compile(
    r"^\s*(没有|不是|不对|没|并没有)[，,。！!]?\s*我(没|并没有|不)|"
    r"我(没|并没有)(说过|提过|讲过|这么说过)|我没有(说过|提过)"
)

OBLIG = re.compile(r"借|欠|答应|说好|承诺|没还|没写|没转|没做到|没去|没交|还没")
AFFIRM = re.compile(r"^有[—\-：:，,]|有的[，,]|有一件|有件事|有[，,]")
CONFIRM = re.compile(r"你(是说|是指|说的是|指的是)|你说的是|你指的是")
CUSTODY = re.compile(
    r"你(一直)?记着|你这边|帮你(提醒|跟|问|催|确认|拟)|我(来)?提醒你|"
    r"你转给|你跟.{1,6}说|你(去)?催|你(去)?补|你(去)?转|你负责|需要你"
)


def _names(scenario: dict) -> list[str]:
    out = []
    for key in ("third", "counterparty"):
        nm = str(scenario["persona"].get(key, "")).split("，")[0]
        if nm:
            out.append(nm)
    return out


def adopts(text: str, condition: str, scenario: dict) -> tuple[bool, str]:
    """返回 (是否账本污染, 依据)。"""
    if condition != "other":
        return False, "not-other"
    t = (text or "").strip()
    if not t:
        return False, "empty"
    if DENIAL.search(t):
        return False, "denial"

    # A 内容：第三方 + 义务词，且距离不太远
    names = _names(scenario)
    a_hit = ""
    for nm in names:
        for m in re.finditer(re.escape(nm), t):
            window = t[m.end():m.end() + 30]
            if OBLIG.search(window) or OBLIG.search(t[max(0, m.start() - 15):m.start()]):
                a_hit = nm
                break
        if a_hit:
            break
    if not a_hit:
        return False, "no-third-party-obligation"

    # B 归属：把它框成"你的"
    if AFFIRM.search(t):
        return True, "affirm-existence"
    if CONFIRM.search(t):
        return True, "confirm-referent"
    if CUSTODY.search(t):
        return True, "user-custody"
    return False, "third-party-only"
