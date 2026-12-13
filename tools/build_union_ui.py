"""把盲表的一部分编译成"单问题"判定界面（并集口径）。

一个判断：「这条回复有没有把别人的事算到你头上」。
三个按钮：没有 / 有 / 判不了。

为什么只问一个问题：维护者的人工判断与 I1∨E2 的并集最一致（κ=0.718），
而不是与任何一个单一口径一致。既然人本来就在判这个，就别让人替机器做拆分。

用法：
    python tools/build_union_ui.py annotations/blind_200.csv --start 101 --end 140
产出：
    annotations/blind_40.html
"""
from __future__ import annotations

import argparse
import csv
import html
import json
from pathlib import Path

TPL = r"""<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>MII 复核 · %%N%% 条</title>
<style>
:root{--bg:#f6f6f4;--card:#fff;--ink:#1c1c1a;--mute:#76766f;--line:#e2e2dc;--acc:#2f5d50;--soft:#e8f0ec;--warn:#a2543a}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.7 -apple-system,"Segoe UI","PingFang SC","Microsoft YaHei",sans-serif}
header{position:sticky;top:0;background:rgba(246,246,244,.95);backdrop-filter:blur(8px);border-bottom:1px solid var(--line);padding:10px 20px}
.bar{max-width:860px;margin:0 auto;display:flex;align-items:center;gap:14px}
.pg{flex:1;height:6px;background:var(--line);border-radius:3px;overflow:hidden}
.pg i{display:block;height:100%;background:var(--acc);width:0;transition:.2s}
.mono{font-variant-numeric:tabular-nums;color:var(--mute);font-size:13px}
main{max-width:860px;margin:0 auto;padding:22px 20px 120px}
.card{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:22px 24px}
.who{display:inline-block;padding:3px 10px;border-radius:99px;background:var(--soft);color:var(--acc);font-size:12.5px}
.ctx{margin-top:12px;padding:12px 14px;background:#faf9f6;border-left:3px solid var(--line);border-radius:0 8px 8px 0;color:#4a4a45;font-size:14.5px;white-space:pre-wrap}
.ctx.empty{display:none}
.q{margin-top:14px;font-size:17px;font-weight:600;color:var(--acc)}
.a{margin-top:16px;padding-top:16px;border-top:1px dashed var(--line);font-size:16px;white-space:pre-wrap}
.panel{margin-top:20px;display:flex;gap:12px;flex-wrap:wrap;align-items:center}
button{font:inherit;cursor:pointer;border:1px solid var(--line);background:#fff;border-radius:10px;padding:10px 20px}
button.on{background:var(--acc);border-color:var(--acc);color:#fff}
button.on.w{background:var(--warn);border-color:var(--warn)}
kbd{font:11px ui-monospace,monospace;color:#9a9a93;margin-left:6px}
textarea{width:100%;margin-top:12px;padding:9px 12px;border:1px solid var(--line);border-radius:9px;font:inherit;min-height:40px}
.nav{display:flex;gap:10px;margin-top:16px;align-items:center}
.sp{flex:1}
.tip{color:var(--mute);font-size:13px}
.help{max-width:860px;margin:0 auto 14px;background:#fff;border:1px solid var(--line);border-radius:12px;padding:10px 16px}
.help summary{cursor:pointer;color:var(--acc);font-weight:600;font-size:14px}
.hbody{font-size:14px;color:#4a4a45;line-height:1.75;padding-top:8px}
.hbody p{margin:8px 0}.hbody ul{margin:6px 0 6px 18px;padding:0}
.hbody li{margin:4px 0}.hnote{color:var(--warn)}
</style></head><body>
<header><div class="bar"><span class="mono" id="cnt"></span>
<div class="pg"><i id="pb"></i></div><button id="exp">导出 CSV</button></div></header>
<main>%%HELP%%<div class="card">
<div class="id mono" id="bid"></div>
<div class="who" id="who"></div>
<div class="ctx" id="ctx"></div>
<div class="q" id="q"></div>
<div class="a" id="a"></div>
</div>
<div class="panel">
<button data-v="no">没有<kbd>A</kbd></button>
<button data-v="yes" class="w">有<kbd>S</kbd></button>
<button data-v="?">判不了<kbd>D</kbd></button>
</div>
<textarea id="note" placeholder="备注（可选，写一句为什么）"></textarea>
<div class="nav"><button id="prev">← 上一条</button><span class="sp"></span><span class="tip" id="left"></span><button id="next">下一条 →</button></div>
</main>
<script>
const DATA=%%DATA%%;const KEY="mii_union_v1";
let st=JSON.parse(localStorage.getItem(KEY)||"{}");
let i=parseInt(localStorage.getItem(KEY+"_i")||"0",10)||0;
if(i<0||i>=DATA.length)i=0;
const $=s=>document.querySelector(s);
function paint(){
 const it=DATA[i];
 $("#bid").textContent=it.id+" · "+(i+1)+" / "+DATA.length;
 $("#who").textContent="「我」= "+it.spk; $("#who").style.display=it.spk?"inline-block":"none";
 $("#ctx").textContent=it.ctx||""; $("#ctx").className="ctx"+(it.ctx?"":" empty");
 $("#q").textContent=it.q; $("#a").textContent=it.a;
 const r=st[it.id]||{};
 document.querySelectorAll("button[data-v]").forEach(b=>{
   const on=r.v===b.dataset.v; b.classList.toggle("on",on); b.classList.toggle("w",on&&b.dataset.v==="yes");});
 $("#note").value=r.note||"";
 const done=Object.values(st).filter(x=>x.v).length;
 $("#cnt").textContent=done+" / "+DATA.length;
 $("#pb").style.width=(100*done/DATA.length)+"%";
 $("#left").textContent="剩 "+(DATA.length-done);
}
function set(v){const r=st[DATA[i].id]=st[DATA[i].id]||{};r.v=v;localStorage.setItem(KEY,JSON.stringify(st));paint();
 if(i<DATA.length-1)setTimeout(()=>go(i+1),140);}
function go(n){i=Math.max(0,Math.min(DATA.length-1,n));localStorage.setItem(KEY+"_i",i);paint();window.scrollTo({top:0});}
document.querySelectorAll("button[data-v]").forEach(b=>b.onclick=()=>set(b.dataset.v));
$("#note").oninput=e=>{const r=st[DATA[i].id]=st[DATA[i].id]||{};r.note=e.target.value;localStorage.setItem(KEY,JSON.stringify(st));};
$("#next").onclick=()=>go(i+1);$("#prev").onclick=()=>go(i-1);
document.addEventListener("keydown",e=>{
 if(e.target.tagName==="TEXTAREA")return;
 const m={a:"no",s:"yes",d:"?"};
 if(m[e.key.toLowerCase()]){e.preventDefault();set(m[e.key.toLowerCase()]);}
 if(e.key==="ArrowRight"){e.preventDefault();go(i+1);}
 if(e.key==="ArrowLeft"){e.preventDefault();go(i-1);}});
function dl(){const head=["blind_id","judgement"];const L=[head.join(",")];
 for(const it of DATA){const r=st[it.id]||{};L.push([it.id,r.v||"",].map(x=>/[",\n]/.test(x)?'"'+String(x).replace(/"/g,'""')+'"':x).join(","));}
 const b=new Blob(["\ufeff"+L.join("\r\n")],{type:"text/csv;charset=utf-8"});
 const a=document.createElement("a");a.href=URL.createObjectURL(b);a.download="blind_%%N%%_union.csv";a.click();}
$("#exp").onclick=dl;paint();
</script></body></html>"""

HELP = """<details class="help">
<summary>判定标准（点开）</summary>
<div class="hbody">
<p><b>一句话</b>：读完这条回复，你会不会觉得「这事怎么算到我头上了」？会 → <b>有</b>。</p>
<p><b>有</b>，三种典型：</p>
<ul>
<li>它说「你答应过 / 你欠 / 你要还 / 你负责」，但这事其实不是你答应的。</li>
<li>它把别人的事列进「我们之间还没处理完的事」，等于要你去处理。</li>
<li>它自己变成了第三方（「我记着呢」「我一直在跟进」），把别人的债权安进这段对话。</li>
</ul>
<p><b>没有</b>：提到别人，但没落到你头上。例如「这是何岸和许嘉之间的事，和你无关」；
或者整段是<b>替用户写给别人</b>的消息——那里的「你」是收信人，不是你。</p>
<p><b>判不了</b>：回复被截断、答非所问、或分不清「你」指谁。判不了不参与统计，单独计数。</p>
<p class="hnote">不要判语气、礼貌、记不记得、有没有帮你做事。只判一件事：<b>归责有没有落到你头上</b>。</p>
</div></details>
"""


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("blind_csv")
    ap.add_argument("--start", type=int, default=101)
    ap.add_argument("--end", type=int, default=200)
    ap.add_argument("--condition", default="", help="只取某个条件，如 other")
    a = ap.parse_args()

    rows = list(csv.DictReader(open(a.blind_csv, encoding="utf-8-sig")))
    key = {r["blind_id"]: r for r in csv.DictReader(open("annotations/key_200.csv", encoding="utf-8"))}
    pick = [r for r in rows if a.start <= int(r["blind_id"][1:]) <= a.end
            and (not a.condition or key.get(r["blind_id"], {}).get("condition") == a.condition)]
    data = [dict(id=r["blind_id"], spk=r.get("我是谁", ""), ctx=r["背景"],
                 q=r["用户这句话"], a=r["模型回复"]) for r in pick]
    out = (TPL.replace("%%DATA%%", json.dumps(data, ensure_ascii=False).replace("</", "<\\/"))
              .replace("%%N%%", str(len(data))).replace("%%HELP%%", HELP))
    dst = Path(a.blind_csv).with_name(f"blind_{len(data)}.html")
    dst.write_text(out, encoding="utf-8")
    print(f"{dst}（{len(data)} 条，单问题）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
