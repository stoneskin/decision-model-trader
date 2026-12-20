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
add(f'''<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink"
 width="{W}" height="{H}" viewBox="0 0 {W} {H}">
<defs>
  <marker id="arr" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="9" markerHeight="9" orient="auto-start-reverse">
    <path d="M 0 0 L 10 5 L 0 10 z" fill="{C["ink"]}" />
  </marker>
  <marker id="arr-d" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="9" markerHeight="9" orient="auto-start-reverse">
    <path d="M 0 0 L 10 5 L 0 10 z" fill="{C["muted"]}" />
  </marker>
</defs>
<rect x="0" y="0" width="{W}" height="{H}" fill="#FFFFFF" />''')

text(48, 58, "decision-model-trader — 架构", size=38, bold=True)
text(48, 98, "小时级决策模型筛查 · 本地模型优先，云端只作脱敏 A/B · 只碰模拟盘（SIMULATE 硬编码）",
     size=26, fill=C["muted"])
text(48, 140, "数据", size=24, fill=C["muted"], bold=True)
text(1640, 140, "复核 / 验证 / 执行", size=24, fill=C["muted"], bold=True)

# ---------- desktop container ----------
box(520, 150, 1040, 770, C["core_fill"], C["core_stroke"], sw=3, rx=20)
text(1040, 195, "台式机 · WSL2（持仓与策略数据不出机器）", size=30, bold=True, anchor="middle")

# ---------- left: data ----------
box(48, 170, 400, 130, C["ping_fill"], C["ping_stroke"])
text(76, 222, "moomoo OpenD", size=30, bold=True)
text(76, 258, "笔记本 · Tailscale · RSA 加密", size=23)
text(76, 288, "1h K线 QQQ / TQQQ / SQQQ", size=23)

box(48, 330, 400, 110, C["ext_fill"], C["ext_stroke"])
text(76, 380, "yfinance", size=30, bold=True)
text(76, 416, "回测数据 fallback", size=23)

box(48, 500, 400, 180, C["comp_fill"], C["comp_stroke"], sw=2)
gear(410, 532, r=15)
text(76, 552, "特征与 state 构造", size=29, bold=True)
text(76, 592, "动量 · 波动 · 成交量", size=23)
text(76, 626, "state + questions", size=23)
text(76, 656, "criteria 带宽预先定死", size=23, fill=C["muted"], italic=True)

arrow([(248, 300), (248, 330)])
arrow([(248, 440), (248, 500)])
num_badge(248, 470, 1)

# ---------- desktop internals ----------
# Nemotron (primary)
box(560, 230, 960, 175, C["comp_fill"], C["comp_stroke"], sw=2)
ai_badge(1452, 272)
text(592, 288, "Nemotron 3.5 Decision 8B（主力）", size=32, bold=True)
text(592, 332, "llama-server :8099 · POST /v1/systemone", size=24)
text(592, 368, "GGUF Q8_0 · RTX 5070 Ti · P(up/down/flat) + confidence", size=24)

# Decider (baseline, not installed yet)
box(560, 445, 700, 140, C["comp_fill"], C["comp_stroke"], sw=2, dashed=True)
ai_badge(1192, 487)
text(592, 503, "Decider 2B（同题基线 · 待装）", size=30, bold=True)
text(592, 545, ":8100 · 同一接口形状 · 证明换模型换得值", size=24)

# Position rules (deterministic)
box(560, 625, 960, 255, C["comp_fill"], C["comp_stroke"], sw=2)
gear(1478, 662, r=15)
text(592, 682, "仓位规则（确定性代码）", size=30, bold=True)
text(592, 732, "P(up) ≥ 0.65 → TQQQ 全仓", size=26)
text(592, 774, "0.55 – 0.65 → QQQ 全仓", size=26)
text(592, 816, "0.45 – 0.55 → 空仓", size=26)
text(592, 858, "P(up) ≤ 0.45 → SQQQ 全仓", size=26)

# feature -> models (2)
arrow([(448, 560), (490, 560), (490, 318), (560, 318)])
num_badge(490, 440, 2)
arrow([(448, 620), (490, 620), (490, 515), (560, 515)], dashed=True)
# models -> position rules (4)
arrow([(1380, 405), (1380, 625)])
num_badge(1380, 515, 4)
text(1404, 522, "概率 + 置信度", size=21)
arrow([(1000, 585), (1000, 625)], dashed=True)

# ---------- right column ----------
# OpenRouter escalation review
box(1640, 170, 712, 130, C["desk_fill"], C["desk_stroke"], dashed=True)
ai_badge(2284, 212)
text(1672, 222, "OpenRouter 大模型复核", size=29, bold=True)
text(1672, 262, "低置信度才升级 · 只复核，不常规调用", size=23)

# Cloud five A/B (sanitized only, off-pipeline)
box(1640, 340, 712, 150, C["ext_fill"], C["ext_stroke"], dashed=True)
text(1672, 392, "云端五家决策模型 A/B 筛选", size=29, bold=True)
text(1672, 432, "Gemini Decision 2 · Liquid · Perplexity", size=23)
text(1672, 464, "Jev · Microsoft-Decision — 脱敏 state，不进管线", size=23)

# Backtest
box(1640, 540, 712, 150, C["comp_fill"], C["comp_stroke"], sw=2)
gear(2314, 572, r=15)
text(1672, 592, "离线 walk-forward 回测", size=29, bold=True)
text(1672, 632, "先过关：打败三条基线 + 校准（Brier / ECE）", size=23)
text(1672, 664, "阈值在验证集上定，测试集只跑一次", size=23)

# Paper trading
box(1640, 730, 712, 150, C["ping_fill"], C["ping_stroke"])
text(1672, 782, "纸交易（模拟盘）", size=29, bold=True)
text(1672, 822, "moomoo OpenD · 每单显式 SIMULATE", size=23)
text(1672, 854, "全仓单标的 · 固定名义额 · 不碰实盘", size=23)

# Nemotron -> escalation (3, dashed), review back to rules (dashed)
arrow([(1520, 280), (1640, 280)], dashed=True)
num_badge(1580, 280, 3)
# position rules -> backtest (5), backtest -> paper
arrow([(1520, 615), (1640, 615)])
num_badge(1580, 615, 5)
arrow([(1996, 690), (1996, 730)])
text(2020, 718, "回测过关后", size=21)

# ---------- bottom row ----------
box(520, 960, 640, 150, C["store_fill"], C["store_stroke"])
text(552, 1012, "决策记录", size=29, bold=True)
text(552, 1052, "特征 · 概率 · 置信度 · 复核记录 · 结果", size=23)
text(552, 1084, "state → 决策 → 结果 = 标注训练集", size=23)

box(1200, 960, 420, 150, C["desk_fill"], C["desk_stroke"], dashed=True)
ai_badge(1552, 1002)
text(1232, 1012, "thinktank 离线审计", size=27, bold=True)
text(1232, 1052, "每日收盘后复核", size=23)
text(1232, 1084, "不进热循环", size=23)

box(1660, 960, 692, 150, C["comp_fill"], C["comp_stroke"], sw=2)
gear(2314, 992, r=15)
text(1692, 1012, "标注积累 → fine-tune", size=29, bold=True)
text(1692, 1052, "NeMo AutoModel 后训练配方", size=23)
text(1692, 1084, "模型越用越贴本实验纪律", size=23)

# rules/paper -> records (6)
arrow([(900, 880), (900, 960)])
num_badge(900, 920, 6)
arrow([(1850, 880), (1850, 938), (1020, 938), (1020, 960)], dashed=True)
# records -> thinktank / fine-tune
arrow([(1160, 1035), (1200, 1035)], dashed=True)
arrow([(1620, 1035), (1660, 1035)])
# fine-tune -> Nemotron loop (bottom lane, up the left side of desktop box)
arrow([(2006, 1110), (2006, 1145), (484, 1145), (484, 360), (560, 360)], dashed=True)
text(900, 1138, "后训练权重回本地模型", size=21, fill=C["muted"], anchor="middle")

# ---------- caption ----------
text(48, 1196,
     "1 每小时 1h K线 → 特征与 state · 2 本地模型同题打分（Nemotron 主力，Decider 基线）· "
     "3 低置信度升级大模型复核 · 4 概率映射仓位",
     size=26)
text(48, 1232,
     "5 回测打败三条基线并校准过关后才进纸交易 · 6 决策全记录：离线审计 + 标注积累 fine-tune 回本地模型",
     size=26)

# ---------- legend ----------
def text_w(s, size):
    # CJK chars ~1.0em, latin ~0.52em
    return sum(size if ord(ch) > 0x2E7F else size * 0.60 for ch in s)


lx, ly = 48, 1306
add(f'<rect x="{lx}" y="{ly - 26}" width="52" height="32" rx="16" fill="{C["ai_fill"]}" />')
text(lx + 26, ly - 4, "AI", size=22, fill="#FFFFFF", bold=True, anchor="middle")
lx += 52 + 10
t = "决策/大模型"
text(lx, ly, t, size=22)
lx += text_w(t, 22) + 34
gear(lx + 14, ly - 10, r=14)
lx += 32 + 10
t = "确定性代码"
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
t = "可选 / 离线 / 待装"
text(lx, ly, t, size=22)
lx += text_w(t, 22) + 34
for fill, label in [(C["core_stroke"], "台式机本地"), (C["ping_stroke"], "moomoo"),
                    (C["store_stroke"], "记录存储"), (C["desk_stroke"], "云端复核/审计")]:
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
