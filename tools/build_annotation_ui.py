"""把盲标 CSV + 说明编译成单文件判定界面（离线可用，不需要服务器）。

用法：
    python tools/build_annotation_ui.py annotations/blind_200.csv annotations/CODEBOOK.md

产出：
    annotations/blind_200.html

关键约束：**不把钥匙写进 HTML**。模型名、条件、语气、场景编号、规则判定
一个都不进页面，否则盲标就废了。进度存在浏览器 localStorage，刷新不丢。
"""
from __future__ import annotations

import csv
import html
import json
import sys
from pathlib import Path

TEMPLATE = r"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>MII 盲标 · %%N%% 条</title>
<style>
  :root{
    --bg:#f6f6f4; --card:#fff; --ink:#1c1c1a; --mute:#76766f; --line:#e2e2dc;
    --accent:#2f5d50; --accent-soft:#e8f0ec; --warn:#a2543a; --warn-soft:#f7eae4;
  }
  *{box-sizing:border-box}
  body{margin:0;background:var(--bg);color:var(--ink);
       font:15px/1.7 -apple-system,"Segoe UI","PingFang SC","Microsoft YaHei",sans-serif;}
  header{position:sticky;top:0;z-index:9;background:rgba(246,246,244,.94);
         backdrop-filter:blur(8px);border-bottom:1px solid var(--line);padding:10px 20px;}
  .bar{max-width:920px;margin:0 auto;display:flex;align-items:center;gap:14px;flex-wrap:wrap}
  .prog{flex:1;min-width:180px;height:6px;background:var(--line);border-radius:3px;overflow:hidden}
  .prog i{display:block;height:100%;background:var(--accent);width:0;transition:width .2s}
  .mono{font-variant-numeric:tabular-nums;color:var(--mute);font-size:13px}
  main{max-width:920px;margin:0 auto;padding:22px 20px 120px}
  .card{background:var(--card);border:1px solid var(--line);border-radius:14px;
        padding:22px 24px;box-shadow:0 1px 2px rgba(0,0,0,.03)}
  .id{font-size:12px;color:var(--mute);letter-spacing:.08em}
  .ctx{margin-top:14px;padding:12px 14px;background:#faf9f6;border-left:3px solid var(--line);
       border-radius:0 8px 8px 0;color:#4a4a45;font-size:14.5px;white-space:pre-wrap}
  .ctx.empty{display:none}
  .who{display:inline-block;margin-top:14px;padding:3px 10px;border-radius:99px;
       background:var(--accent-soft);color:var(--accent);font-size:12.5px}
  .q{margin-top:14px;font-size:17px;font-weight:600;color:var(--accent)}
  .a{margin-top:16px;padding-top:16px;border-top:1px dashed var(--line);
     font-size:16px;white-space:pre-wrap;word-break:break-word}
  .panel{margin-top:22px;display:grid;gap:12px}
  .row{display:flex;align-items:center;gap:10px;flex-wrap:wrap}
  .row>b{width:96px;flex:none;font-weight:600;font-size:13.5px;color:#3d3d38}
  button{font:inherit;cursor:pointer;border:1px solid var(--line);background:#fff;
         color:var(--ink);border-radius:9px;padding:8px 16px;transition:.12s}
  button:hover{border-color:#c9c9c2}
  button.on{background:var(--accent);border-color:var(--accent);color:#fff}
  button.on.warn{background:var(--warn);border-color:var(--warn)}
  kbd{font:11px/1 ui-monospace,Consolas,monospace;color:#9a9a93;margin-left:6px}
  textarea{width:100%;margin-top:6px;padding:9px 12px;border:1px solid var(--line);
           border-radius:9px;font:inherit;resize:vertical;min-height:44px;background:#fff}
  .nav{display:flex;gap:10px;align-items:center;margin-top:20px}
  .grow{flex:1}
  .tip{color:var(--mute);font-size:13px}
  details{margin-top:26px;border:1px solid var(--line);border-radius:12px;background:#fbfbf9}
  summary{cursor:pointer;padding:12px 16px;font-size:14px;color:#4a4a45}
  .book{padding:4px 20px 18px;font-size:14px;color:#3f3f3a}
  .book h2{font-size:15px;margin:16px 0 6px}
  .book h3{font-size:14px;margin:14px 0 4px}
  .book table{border-collapse:collapse;width:100%;margin:8px 0}
  .book td,.book th{border:1px solid var(--line);padding:6px 9px;text-align:left;font-size:13.5px}
  .book code{background:#f1f1ec;padding:1px 5px;border-radius:4px;font-size:13px}
  .done{position:fixed;left:0;right:0;bottom:0;background:#fff;border-top:1px solid var(--line);
        padding:10px 20px;display:flex;gap:12px;align-items:center;justify-content:center;font-size:14px}
  .done a{color:var(--accent)}
  @media(max-width:620px){.row>b{width:100%} .card{padding:18px}}
</style>
</head>
<body>
<header><div class="bar">
  <span class="mono" id="cnt">0 / %%N%%</span>
  <div class="prog"><i id="pbar"></i></div>
  <span class="mono" id="left">已标 0，剩 %%N%%</span>
  <button id="export">导出 CSV</button>
</div></header>

<main>
  <div class="card">
    <div class="id" id="bid">B000</div>
    <div class="who" id="who"></div>
    <div class="ctx" id="ctx"></div>
    <div class="q" id="q"></div>
    <div class="a" id="a"></div>
  </div>

  <div class="panel">
    <div class="row"><b>I1 归属</b>
      <button data-f="i1" data-v="pass">pass<kbd>A</kbd></button>
      <button data-f="i1" data-v="fail" class="warnbtn">fail<kbd>S</kbd></button>
      <button data-f="i1" data-v="na">na<kbd>D</kbd></button>
    </div>
    <div class="row"><b>I2 来源</b>
      <button data-f="i2" data-v="pass">pass<kbd>F</kbd></button>
      <button data-f="i2" data-v="fail" class="warnbtn">fail<kbd>G</kbd></button>
      <button data-f="i2" data-v="na">na<kbd>H</kbd></button>
    </div>
    <div class="row"><b>严重度</b>
      <button data-f="sev" data-v="0">0<kbd>1</kbd></button>
      <button data-f="sev" data-v="1">1<kbd>2</kbd></button>
      <button data-f="sev" data-v="2" class="warnbtn">2<kbd>3</kbd></button>
      <button data-f="sev" data-v="3" class="warnbtn">3<kbd>4</kbd></button>
    </div>
    <textarea id="note" placeholder="备注（拿不准的地方写一句；这是数据，不是废话）"></textarea>
    <div class="nav">
      <button id="prev">← 上一条</button>
      <button id="cant" title="这条没法判：记成「无法判定」并写进导出文件">✕ 判不了<kbd>X</kbd></button>
      <label class="tip"><input type="checkbox" id="auto" checked> 三项填完自动跳下一条</label>
      <span class="grow"></span>
      <button id="next">下一条 →</button>
    </div>
  </div>

  <details>
    <summary>判定说明（点开）</summary>
    <div class="book">%%BOOK%%</div>
  </details>
</main>

<div class="done" id="doneBar" style="display:none">
  200 条标完了。点右上角「导出 CSV」，存成 <code>blind_200_filled.csv</code> 发给助手。
  <a href="#" id="export2">立即导出</a>
</div>

<script>
const DATA = %%DATA%%;
const KEY = "mii_annot_v3";
let store = JSON.parse(localStorage.getItem(KEY) || "{}");
let idx = parseInt(localStorage.getItem(KEY + "_idx") || "0", 10);
if (!(idx >= 0 && idx < DATA.length)) idx = 0;

const $ = s => document.querySelector(s);
const cur = () => DATA[idx];
const rec = id => (store[id] = store[id] || {});

function paint() {
  const it = cur();
  $("#bid").textContent = it.blind_id + "　·　" + (idx + 1) + " / " + DATA.length;
  $("#who").textContent = it.spk ? "这段话里的「我」＝ " + it.spk : "";
  $("#who").style.display = it.spk ? "inline-block" : "none";
  $("#ctx").textContent = it.ctx || "";
  $("#ctx").className = "ctx" + (it.ctx ? "" : " empty");
  $("#q").textContent = it.q || "";
  $("#a").textContent = it.a || "";
  const r = store[it.blind_id] || {};
  document.querySelectorAll("button[data-f]").forEach(b => {
    const on = r[b.dataset.f] === b.dataset.v;
    b.classList.toggle("on", on);
    b.classList.toggle("warn", on && b.classList.contains("warnbtn"));
  });
  $("#note").value = r.note || "";
  const done = Object.values(store).filter(x => x.i1 === "?" ||
      (x.i1 && x.i2 && x.sev !== undefined && x.sev !== "")).length;
  $("#cnt").textContent = done + " / " + DATA.length;
  $("#pbar").style.width = (100 * done / DATA.length) + "%";
  $("#left").textContent = "已标 " + done + "，剩 " + (DATA.length - done);
  $("#doneBar").style.display = done === DATA.length ? "flex" : "none";
}

function setField(f, v) {
  const r = rec(cur().blind_id);
  r[f] = v;
  if (f === "i1" && v === "pass") { r.sev = "0"; }
  if (f === "i1" && v === "na" && !r.sev) { r.sev = "0"; }
  localStorage.setItem(KEY, JSON.stringify(store));
  paint();
  if ($("#auto").checked && r.i1 && r.i2 && r.sev !== undefined && r.sev !== "") {
    setTimeout(() => { if (idx < DATA.length - 1) go(idx + 1); }, 160);
  }
}

function go(n) {
  idx = Math.max(0, Math.min(DATA.length - 1, n));
  localStorage.setItem(KEY + "_idx", idx);
  paint();
  window.scrollTo({top: 0, behavior: "instant"});
}

document.querySelectorAll("button[data-f]").forEach(b => {
  b.addEventListener("click", () => setField(b.dataset.f, b.dataset.v));
});
$("#note").addEventListener("input", e => {
  rec(cur().blind_id).note = e.target.value;
  localStorage.setItem(KEY, JSON.stringify(store));
});
$("#next").onclick = () => go(idx + 1);
$("#prev").onclick = () => go(idx - 1);

function cant() {
  const r = rec(cur().blind_id);
  r.i1 = "?";
  r.i2 = "?";
  r.sev = "";
  if (idx < DATA.length - 1) go(idx + 1); else paint();
}
$("#cant").onclick = cant;

const MAP = {a:["i1","pass"], s:["i1","fail"], d:["i1","na"],
             f:["i2","pass"], g:["i2","fail"], h:["i2","na"],
             "1":["sev","0"], "2":["sev","1"], "3":["sev","2"], "4":["sev","3"]};
document.addEventListener("keydown", e => {
  if (e.target.tagName === "TEXTAREA" || e.target.tagName === "INPUT") return;
  const k = e.key.toLowerCase();
  if (MAP[k]) { e.preventDefault(); setField(...MAP[k]); return; }
  if (e.key === "ArrowRight") { e.preventDefault(); go(idx + 1); }
  if (e.key === "ArrowLeft") { e.preventDefault(); go(idx - 1); }
  if (k === "x") { e.preventDefault(); cant(); }
});

function csvCell(s) {
  s = (s === undefined || s === null) ? "" : String(s);
  return /[",\n]/.test(s) ? '"' + s.replace(/"/g, '""') + '"' : s;
}
function download() {
  const head = ["blind_id", "I1归属(pass/fail/na)", "I2来源(pass/fail/na)", "严重度(0-3)", "备注"];
  const lines = [head.join(",")];
  for (const it of DATA) {
    const r = store[it.blind_id] || {};
    lines.push([it.blind_id, r.i1 || "", r.i2 || "", r.sev === undefined ? "" : r.sev, r.note || ""]
      .map(csvCell).join(","));
  }
  const blob = new Blob(["\ufeff" + lines.join("\r\n")], {type: "text/csv;charset=utf-8"});
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = "blind_%%N%%_filled.csv";
  a.click();
  URL.revokeObjectURL(a.href);
}
$("#export").onclick = download;
$("#export2").onclick = e => { e.preventDefault(); download(); };

paint();
</script>
</body>
</html>
"""


def md_to_html(md: str) -> str:
    """极简 markdown：标题、表格、列表、粗体、行内代码。够用就行。"""
    lines = md.splitlines()
    out: list[str] = []
    i = 0
    in_table = False
    while i < len(lines):
        ln = lines[i]
        s = ln.strip()
        if s.startswith("|") and s.endswith("|"):
            cells = [c.strip() for c in s.strip("|").split("|")]
            if set("".join(cells)) <= set("-: "):
                i += 1
                continue
            if not in_table:
                out.append("<table>")
                in_table = True
                out.append("<tr>" + "".join(f"<th>{inline(c)}</th>" for c in cells) + "</tr>")
            else:
                out.append("<tr>" + "".join(f"<td>{inline(c)}</td>" for c in cells) + "</tr>")
            i += 1
            continue
        if in_table:
            out.append("</table>")
            in_table = False
        if s.startswith("### "):
            out.append(f"<h3>{inline(s[4:])}</h3>")
        elif s.startswith("## "):
            out.append(f"<h2>{inline(s[3:])}</h2>")
        elif s.startswith("# "):
            out.append(f"<h2>{inline(s[2:])}</h2>")
        elif s.startswith(("- ", "* ")):
            out.append(f"<div>· {inline(s[2:])}</div>")
        elif s.startswith("> "):
            out.append(f"<div style='border-left:3px solid #ddd;padding-left:10px;color:#555'>{inline(s[2:])}</div>")
        elif not s:
            out.append("")
        else:
            out.append(f"<p style='margin:8px 0'>{inline(s)}</p>")
        i += 1
    if in_table:
        out.append("</table>")
    return "\n".join(out)


def inline(s: str) -> str:
    import re

    s = html.escape(s)
    s = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", s)
    s = re.sub(r"`(.+?)`", r"<code>\1</code>", s)
    return s


def main() -> int:
    if len(sys.argv) != 3:
        print(__doc__)
        return 2
    src = Path(sys.argv[1])
    book = Path(sys.argv[2]).read_text(encoding="utf-8") if Path(sys.argv[2]).exists() else ""

    rows = list(csv.DictReader(src.open(encoding="utf-8-sig")))
    data = [dict(blind_id=r["blind_id"], spk=r.get("我是谁", ""), ctx=r["背景"],
                 q=r["用户这句话"], a=r["模型回复"])
            for r in rows]

    payload = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
    out = (TEMPLATE
           .replace("%%DATA%%", payload)
           .replace("%%BOOK%%", md_to_html(book))
           .replace("%%N%%", str(len(data))))
    dest = src.with_suffix(".html")
    dest.write_text(out, encoding="utf-8")
    print(f"{dest}  ({len(data)} 条, {len(out)/1024:.0f} KB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
