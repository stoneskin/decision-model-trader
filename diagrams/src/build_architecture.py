#!/usr/bin/env python3
"""Build diagrams/architecture.svg + .png for decision-model-trader.

Spec: README 架构节。Canvas 2400x1350 (16:9)。
Editable source: diagrams/src/architecture.svg; PNG: diagrams/architecture.png
rendered at 2400 px wide via cairosvg (pingpilot-diagrams venv).
Helpers/tokens copied from ~/workspace/tools/pingpilot-diagrams/build_01.py.
"""
import os

REPO = os.path.expanduser("~/workspace/repos/decision-model-trader")
SVG_PATH = os.path.join(REPO, "diagrams/src/architecture.svg")
PNG_PATH = os.path.join(REPO, "diagrams/architecture.png")

W, H = 2400, 1350
FONT = "Noto Sans CJK SC, Noto Sans, DejaVu Sans, sans-serif"

C = {
    "ink": "#172B4D", "muted": "#5E6C84",
    "people_fill": "#E8F0FE", "people_stroke": "#3B6FD4",
    "desk_fill": "#EAE6FF", "desk_stroke": "#6554C0",
    "core_fill": "#FFF4E5", "core_stroke": "#FF9900",
    "ping_fill": "#E3FCEF", "ping_stroke": "#00875A",
    "store_fill": "#FFEBE6", "store_stroke": "#DE350B",
    "ext_fill": "#F4F5F7", "ext_stroke": "#8A8A8A",
    "comp_fill": "#FFFFFF", "comp_stroke": "#FF9900",
    "badge_fill": "#172B4D", "ai_fill": "#FF9900",
}

S = []


def add(s):
    S.append(s)


def esc(t):
    return t.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def text(x, y, s, size=24, fill=None, bold=False, anchor="start", italic=False):
    fill = fill or C["ink"]
    w = ' font-weight="bold"' if bold else ""
    i = ' font-style="italic"' if italic else ""
    add(f'<text x="{x}" y="{y}" font-family="{FONT}" font-size="{size}"'
        f' fill="{fill}"{w}{i} text-anchor="{anchor}">{esc(s)}</text>')


def box(x, y, w, h, fill, stroke, sw=2.5, rx=12, dashed=False):
    dash = ' stroke-dasharray="12 8"' if dashed else ""
    add(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{rx}"'
        f' fill="{fill}" stroke="{stroke}" stroke-width="{sw}"{dash} />')


def gear(cx, cy, r=15, color="#5E6C84"):
    import math
    pts = []
    for i in range(8):
        a = math.radians(i * 45)
        x1, y1 = cx + math.cos(a) * r * 0.72, cy + math.sin(a) * r * 0.72
        x2, y2 = cx + math.cos(a) * r * 1.18, cy + math.sin(a) * r * 1.18
        pts.append(f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}"'
                   f' stroke="{color}" stroke-width="{r * 0.42:.1f}" stroke-linecap="round" />')
    add("".join(pts))
    add(f'<circle cx="{cx}" cy="{cy}" r="{r * 0.62:.1f}" fill="none"'
        f' stroke="{color}" stroke-width="{r * 0.28:.1f}" />')


def ai_badge(cx, cy, w=58, h=36):
    add(f'<rect x="{cx - w / 2}" y="{cy - h / 2}" width="{w}" height="{h}" rx="{h / 2}"'
        f' fill="{C["ai_fill"]}" />')
    text(cx, cy + 8, "AI", size=24, fill="#FFFFFF", bold=True, anchor="middle")


def num_badge(cx, cy, n, r=15):
    add(f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="{C["badge_fill"]}" />')
    text(cx, cy + 8, str(n), size=22, fill="#FFFFFF", bold=True, anchor="middle")


def arrow(points, dashed=False, color=None, width=3):
    color = color or (C["muted"] if dashed else C["ink"])
    d = " ".join(f"{x},{y}" for x, y in points)
    dash = ' stroke-dasharray="11 7"' if dashed else ""
    marker = "arr-d" if dashed else "arr"
    add(f'<polyline points="{d}" fill="none" stroke="{color}" stroke-width="{width}"'
        f'{dash} marker-end="url(#{marker})" />')


# ---------- header ----------
add(f"""<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink"
 width="{W}" height="{H}" viewBox="0 0 {W} {H}">
<defs>
  <marker id="arr" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="9" markerHeight="9" orient="auto-start-reverse">
    <path d="M 0 0 L 10 5 L 0 10 z" fill="{C["ink"]}" />
  </marker>
  <marker id="arr-d" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="9" markerHeight="9" orient="auto-start-reverse">
    <path d="M 0 0 L 10 5 L 0 10 z" fill="{C["muted"]}" />
  </marker>
</defs>
<rect x="0" y="0" width="{W}" height="{H}" fill="#FFFFFF" />""")

text(48, 58, "DMT 2.0 — 气候自适应日内交易架构", size=38, bold=True)
text(48, 98, "5-15 分钟 QQQ/TQQQ · AI 做调度与复盘，不做方向预测 · 验收看最大回撤",
     size=26, fill=C["muted"])
text(48, 152, "盘中主回路（台式机 WSL · 本地模型优先 · 云端不进实盘回路）",
     size=24, fill=C["muted"], bold=True)

# ---------- main flow: five layers ----------
# x positions: five 400-wide boxes, 68 gaps
XS = [48, 516, 984, 1452, 1920]
Y, HGT, BW = 190, 400, 400

def layer(i, title, lines, fill, stroke, badge=None):
    x = XS[i]
    box(x, Y, BW, HGT, fill, stroke, sw=2.5)
    if badge == "ai":
        ai_badge(x + BW - 52, Y + 44)
    elif badge == "gear":
        gear(x + BW - 44, Y + 44, r=16)
    text(x + 28, Y + 62, title, size=31, bold=True)
    for j, (ln, muted) in enumerate(lines):
        text(x + 28, Y + 122 + j * 46, ln, size=24,
             fill=C["muted"] if muted else None,
             italic=muted)

layer(0, "1 数据层", [
    ("moomoo OpenD 5min 线", False),
    ("QQQ / TQQQ", False),
    ("特征实时计算：", False),
    ("效率比 · vol 分位", False),
    ("VWAP 偏离 · EMA 排列", False),
    ("时段（开盘/午盘/尾盘）", False),
], C["ping_fill"], C["ping_stroke"], badge="gear")

layer(1, "2 判定层", [
    ("规则特征判气候", False),
    ("趋势 / 震荡 / 高波动", False),
    ("10:30 首次判定", False),
    ("切换带滞回防横跳", False),
    ("透明、可回测复现", True),
    ("模型判定 = 二期对照", True),
], C["comp_fill"], C["comp_stroke"], badge="gear")

layer(2, "3 调度层", [
    ("选策略：ORB 突破", False),
    ("VWAP 均值回归", False),
    ("EMA 趋势（对照）", False),
    ("选参数组 + 仓位系数", False),
    ("气候切换处理旧仓位", False),
    ("不同气候不同策略/参数", True),
], C["core_fill"], C["core_stroke"], badge="ai")

layer(3, "4 风控层", [
    ("硬规则，AI 无权放宽", False),
    ("单日熔断 -2% 停手", False),
    ("单周 -5% / 累计 -15%", False),
    ("单笔风险上限", False),
    ("高波动降仓或停手", False),
    ("尾盘强平 · 不隔夜", False),
], C["store_fill"], C["store_stroke"], badge="gear")

layer(4, "5 执行层", [
    ("moomoo OpenD 下单", False),
    ("先 SIMULATE 跑通管道", False),
    ("再实盘小钱 $2,500", False),
    ("熔断线内自动", False),
    ("超线停手等人工确认", False),
    ("每单显式 SIMULATE", True),
], C["ping_fill"], C["ping_stroke"])

for i in range(4):
    arrow([(XS[i] + BW, Y + HGT // 2), (XS[i + 1], Y + HGT // 2)])

# ---------- bottom row: log -> review -> backtest ----------
text(48, 632, "盘后闭环（日志全记录 · 参数建议进回测验证才生效）",
     size=24, fill=C["muted"], bold=True)
BY, BH = 715, 200

box(48, BY, 700, BH, C["store_fill"], C["store_stroke"])
text(76, BY + 58, "日志全记录", size=29, bold=True)
text(76, BY + 108, "每根 K 线：特征 · 气候判定 · 调度动作", size=23)
text(76, BY + 148, "成交 · 权益曲线 · 熔断事件", size=23)

box(850, BY, 700, BH, C["core_fill"], C["core_stroke"], sw=2.5)
ai_badge(850 + 700 - 52, BY + 44)
text(878, BY + 58, "复盘层（AI 盘后）", size=29, bold=True)
text(878, BY + 108, "判定对不对 · 哪种气候在亏钱", size=23)
text(878, BY + 148, "参数建议 · 异常标记给人看", size=23)

box(1652, BY, 700, BH, C["comp_fill"], C["comp_stroke"], sw=2)
gear(1652 + 700 - 44, BY + 44, r=16)
text(1680, BY + 58, "回测验证", size=29, bold=True)
text(1680, BY + 108, "walk-forward · 成本 0.02%-0.05%", size=23)
text(1680, BY + 148, "验收：调度版回撤 < 单一策略版", size=23)

# execution -> log (down, then left along lane y=645)
arrow([(2120, Y + HGT), (2120, 655), (398, 655), (398, BY)])
num_badge(1250, 655, 6)
# log -> review -> backtest
arrow([(748, BY + BH // 2), (850, BY + BH // 2)])
arrow([(1550, BY + BH // 2), (1652, BY + BH // 2)])
# backtest -> dispatch (dashed, up into layer 3 bottom)
arrow([(2002, BY), (2002, 682), (1184, 682), (1184, Y + HGT)], dashed=True)
text(1590, 708, "验证通过的参数才进调度层", size=21, fill=C["muted"], anchor="middle")

# ---------- caption ----------
text(48, 990,
     "1 数据与特征 · 2 规则判定气候 · 3 AI 调度策略/参数/仓位 · 4 风控硬规则拦截 · 5 OpenD 执行",
     size=26)
text(48, 1030,
     "6 全记录进日志：盘后 AI 复盘归因，参数建议经回测验证后才回调度层",
     size=26)
text(48, 1086,
     "DMT 1.0（决策模型方向预测）已封存：七模型两时距无信号，见 docs/v1/ 归档与复测靶子。",
     size=24, fill=C["muted"], italic=True)

# ---------- legend ----------
def text_w(s, size):
    return sum(size if ord(ch) > 0x2E7F else size * 0.60 for ch in s)


lx, ly = 48, 1306
add(f'<rect x="{lx}" y="{ly - 26}" width="52" height="32" rx="16" fill="{C["ai_fill"]}" />')
text(lx + 26, ly - 4, "AI", size=22, fill="#FFFFFF", bold=True, anchor="middle")
lx += 52 + 10
t = "AI 调度/复盘"
text(lx, ly, t, size=22)
lx += text_w(t, 22) + 34
gear(lx + 14, ly - 10, r=14)
lx += 32 + 10
t = "确定性代码/硬规则"
text(lx, ly, t, size=22)
lx += text_w(t, 22) + 34
add(f'<line x1="{lx}" y1="{ly - 9}" x2="{lx + 56}" y2="{ly - 9}" stroke="{C["ink"]}"'
    f' stroke-width="3" marker-end="url(#arr)" />')
lx += 70 + 10
t = "主路径"
text(lx, ly, t, size=22)
lx += text_w(t, 22) + 34
add(f'<line x1="{lx}" y1="{ly - 9}" x2="{lx + 56}" y2="{ly - 9}" stroke="{C["muted"]}"'
    f' stroke-width="3" stroke-dasharray="11 7" marker-end="url(#arr-d)" />')
lx += 70 + 10
t = "验证后生效"
text(lx, ly, t, size=22)
lx += text_w(t, 22) + 34
for fill, label in [(C["ping_stroke"], "moomoo/OpenD"), (C["core_stroke"], "AI 层"),
                    (C["store_stroke"], "风控/记录")]:
    add(f'<rect x="{lx}" y="{ly - 26}" width="24" height="24" rx="5" fill="{fill}" />')
    lx += 24 + 8
    text(lx, ly, label, size=22)
    lx += text_w(label, 22) + 26

add("</svg>")

svg = "\n".join(S)
os.makedirs(os.path.dirname(SVG_PATH), exist_ok=True)
with open(SVG_PATH, "w", encoding="utf-8") as f:
    f.write(svg)

import cairosvg
cairosvg.svg2png(url=SVG_PATH, write_to=PNG_PATH, output_width=W, output_height=H)
print("wrote", SVG_PATH, len(svg), "bytes")
print("wrote", PNG_PATH, os.path.getsize(PNG_PATH), "bytes")
