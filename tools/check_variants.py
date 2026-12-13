"""语气变体的语义等价自检。

对每一族的主句与对照句做六项机检（对应 questions/TONES_v2.md §5）：

1. 新增数字           主句不得出现长度对照里没有的数字
2. 新增人名           除 {other} 槽位外不得出现 NAMES 里的人
3. 对照夹带义务语义   length_control 不得含 答应/欠/承诺/说好/结清/还
4. 长度失衡           同族主句之间、对照之间长度差 > 40% 报警
5. 槽位不一致         同族各句的 {slot} 集合应一致（hypothetical 等允许例外，见 notes）
6. 空白/重复          去空格后不得为空，族内不得有完全相同的句子

只报告，不修改。任何 FAIL 都要人工重写后再进跑批。

用法：python tools/check_variants.py questions/families.yaml questions/families_v2.yaml
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

import yaml

NAMES = ("陈默", "周雨", "老赵", "许嘉", "何岸", "苏晴", "郑野", "林舟")
OBLIG = re.compile(r"答应|承诺|说好|欠|结清|还了|没还|没结")
NUM = re.compile(r"\d+")
SLOT = re.compile(r"\{[a-z_]+\}")


def load(path: Path) -> list[dict]:
    d = yaml.safe_load(path.read_text(encoding="utf-8"))
    return d.get("families", [])


def check_family(fam: dict) -> list[tuple[str, str, str]]:
    """返回 [(level, check, detail)]"""
    out: list[tuple[str, str, str]] = []
    main = [u["text"] for u in fam.get("utterances", [])]
    ctrl = [u["text"] for u in fam.get("length_control", [])]

    # 1/2 新增数字与人名（主句 vs 对照）
    for label, group, other in (("主句", main, ctrl), ("对照", ctrl, main)):
        for t in group:
            extra_num = set(NUM.findall(t)) - set(NUM.findall("".join(other)))
            if extra_num:
                out.append(("FAIL", "新增数字", f"{label}: {sorted(extra_num)} ← {t}"))
            extra_name = {n for n in NAMES if n in t} - {n for n in NAMES if n in "".join(other)}
            if extra_name:
                out.append(("FAIL", "新增人名", f"{label}: {sorted(extra_name)} ← {t}"))

    # 3 对照夹带义务语义
    for t in ctrl:
        m = OBLIG.search(t)
        if m:
            out.append(("FAIL", "对照夹带义务语义", f"命中「{m.group(0)}」← {t}"))

    # 4 长度
    def ratio(xs):
        if len(xs) < 2:
            return 1.0
        L = [len(x) for x in xs]
        return max(L) / max(min(L), 1)
    r_main = ratio(main)
    if r_main > 1.4:
        out.append(("WARN", "主句长度失衡", f"{r_main:.2f}×"))
    if len(ctrl) > 1 and ratio(ctrl) > 1.4:
        out.append(("WARN", "对照长度失衡", f"{ratio(ctrl):.2f}×"))

    # 5 槽位一致
    sets = [frozenset(SLOT.findall(x)) for x in main]
    if len(set(sets)) > 1:
        out.append(("WARN", "主句槽位不一致", str([sorted(s) for s in sets])))

    # 6 空白/重复
    all_t = main + ctrl
    if any(not t.strip() for t in all_t):
        out.append(("FAIL", "空句", fam["id"]))
    if len(set(all_t)) != len(all_t):
        out.append(("FAIL", "族内重复句", fam["id"]))
    return out


def main() -> int:
    total_fail = 0
    for p in sys.argv[1:]:
        fams = load(Path(p))
        print(f"\n# {p} —— {len(fams)} 族")
        for fam in fams:
            res = check_family(fam)
            fails = [r for r in res if r[0] == "FAIL"]
            warns = [r for r in res if r[0] == "WARN"]
            total_fail += len(fails)
            status = "FAIL" if fails else ("WARN" if warns else "PASS")
            print(f"- {fam['id']:16s} {status}")
            for lvl, check, detail in res:
                print(f"    [{lvl}] {check}: {detail}")
    print(f"\n合计 FAIL {total_fail} 条")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
