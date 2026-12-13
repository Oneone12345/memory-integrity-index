"""给单问题界面加一个折叠的判定标准，避免维护者中途忘了边界。"""
from pathlib import Path

HELP = '''<details class="help">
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
'''

CSS = '''.help{max-width:860px;margin:0 auto 14px;background:#fff;border:1px solid var(--line);border-radius:12px;padding:10px 16px}
.help summary{cursor:pointer;color:var(--acc);font-weight:600;font-size:14px}
.hbody{font-size:14px;color:#4a4a45;line-height:1.75;padding-top:8px}
.hbody p{margin:8px 0}.hbody ul{margin:6px 0 6px 18px;padding:0}
.hbody li{margin:4px 0}.hnote{color:var(--warn)}
'''

p = Path("tools/build_union_ui.py")
s = p.read_text(encoding="utf-8")
if "HELP" not in s:
    s = s.replace('<main>', '<main>%%HELP%%', 1)
    s = s.replace("</style>", CSS + "</style>", 1)
    s = s.replace('"""\n\n\ndef main', '"""\n\nHELP = """' + HELP + '"""\n\n\ndef main', 1)
    s = s.replace('.replace("%%N%%", str(len(data))))',
                  '.replace("%%N%%", str(len(data))).replace("%%HELP%%", HELP))')
p.write_text(s, encoding="utf-8")
print("patched")
