"""Generate slide_specs JSON for the 5-layer architecture diagram."""
import json
from pathlib import Path

_DIR = Path(__file__).resolve().parent

W = 12_192_000
H = 6_858_000

# ── Color palette (estimated from image) ──────────────────
DARK_BG   = "2E2438"
BAND_BG   = "E5D0EE"
GROUP_HDR = "C9A2D8"
ITEM_FILL = "C9A2D8"
ARROW_CLR = "D4A8C4"
WHITE     = "FFFFFF"
DARK_TXT  = "2E2438"

shapes = []

def node(name, x, y, cx, cy, fill, text="", preset="RECTANGLE",
         text_color=None, line_color=None, dash_style=None, font_size=None):
    s = {"shape_type": "node", "name": name, "preset": preset,
         "x": int(x), "y": int(y), "cx": int(cx), "cy": int(cy), "fill": fill}
    if text: s["text"] = text
    if text_color: s["text_color"] = text_color
    if line_color: s["line_color"] = line_color
    if dash_style: s["dash_style"] = dash_style
    if font_size: s["font_size"] = font_size
    shapes.append(s)

# ─── Sidebars ─────────────────────────────────────────────
SB_W = 420_000
node("left_sidebar",  0,      0, SB_W, H, DARK_BG, "生成\n链路", "RECTANGLE", WHITE, font_size=18)
node("right_sidebar", W-SB_W, 0, SB_W, H, DARK_BG, "交付\n约束", "RECTANGLE", WHITE, font_size=18)

# ─── Layout constants ─────────────────────────────────────
LBL_W     = 380_000
LBL_X     = SB_W + 10_000
CONTENT_X = SB_W + LBL_W + 20_000          # 820,000
CONTENT_R = W - SB_W - 10_000              # 11,762,000
CONTENT_W = CONTENT_R - CONTENT_X           # 10,942,000
GH        = 340_000                         # group header height
IPAD      = 60_000                          # pad after header

# ─── Band definitions (label, y, h) ──────────────────────
bands = [
    ("上下\n文层",    50_000,   1_100_000),
    ("能力/\n服务层", 1_280_000, 1_200_000),
    ("核心对\n象层",  2_610_000, 1_080_000),
    ("输入/\n来源层", 3_820_000,   940_000),
    ("输出/\n承载层", 4_890_000,   940_000),
]

for i, (lbl, by, bh) in enumerate(bands):
    fill = BAND_BG if i < 4 else WHITE
    lc   = None    if i < 4 else "7B5E99"
    ds   = None    if i < 4 else "dash"
    node(f"band_{i+1}", SB_W+5_000, by, W-2*SB_W-10_000, bh, fill, line_color=lc, dash_style=ds)
    node(f"lbl_{i+1}",  LBL_X, by+20_000, LBL_W, bh-40_000, fill, lbl, "RECTANGLE", DARK_TXT, font_size=11)

def by(i): return bands[i][1]
def bh(i): return bands[i][2]

# ─── Row 1 — 上下文层 ────────────────────────────────────
r1y = by(0)
g1x, g1w = CONTENT_X, int(CONTENT_W * 0.42)
g2x, g2w = CONTENT_X + int(CONTENT_W * 0.52), int(CONTENT_W * 0.48)
node("r1_g1", g1x, r1y+25_000, g1w, GH, GROUP_HDR, "输入场景", "ROUNDED_RECTANGLE", DARK_TXT, font_size=14)
node("r1_g2", g2x, r1y+25_000, g2w, GH, GROUP_HDR, "交付目标", "ROUNDED_RECTANGLE", DARK_TXT, font_size=14)

iy = r1y + GH + IPAD + 30_000
ih = bh(0) - GH - IPAD - 120_000
iw1, igap1 = int(g1w*0.46), int(g1w*0.08)
for j, t in enumerate(["需求输入", "提纲确认"]):
    node(f"r1_{t}", g1x + j*(iw1+igap1), iy, iw1, ih, ITEM_FILL, t, "ROUNDED_RECTANGLE", DARK_TXT, font_size=12)
iw2, igap2 = int(g2w*0.42), int(g2w*0.10)
for j, t in enumerate(["品牌一致", "可交付PPT"]):
    node(f"r1_{t}", g2x + int(g2w*0.03) + j*(iw2+igap2), iy, iw2, ih, ITEM_FILL, t, "ROUNDED_RECTANGLE", DARK_TXT, font_size=12)

# ─── Row 2 — 能力/服务层 ─────────────────────────────────
r2y = by(1)
g_names = ["Learn", "Generate", "QA / Edit"]
g_items = [
    ["样式提取","结构抽取","规则沉淀"],
    ["内容编排","版式映射","图形装配"],
    ["质量门禁","XML精修","局部重生成"],
]
gw   = int(CONTENT_W * 0.305)
ggap = int(CONTENT_W * 0.0425)
for gi, gn in enumerate(g_names):
    gx = CONTENT_X + gi*(gw+ggap)
    node(f"r2_g{gi+1}", gx, r2y+25_000, gw, GH, GROUP_HDR, gn, "ROUNDED_RECTANGLE", DARK_TXT, font_size=14)
    iy2 = r2y + GH + IPAD + 30_000
    ih2 = bh(1) - GH - IPAD - 120_000
    itw  = int(gw * 0.29)
    itgap = int(gw * 0.065)
    for ji, it in enumerate(g_items[gi]):
        node(f"r2_{it}", gx + ji*(itw+itgap), iy2, itw, ih2, ITEM_FILL, it, "ROUNDED_RECTANGLE", DARK_TXT, font_size=10)

# ─── Row 3 — 核心对象层 ──────────────────────────────────
r3y = by(2)
g31w = int(CONTENT_W * 0.48)
g32x = CONTENT_X + int(CONTENT_W * 0.52)
g32w = int(CONTENT_W * 0.48)
node("r3_g1", CONTENT_X, r3y+25_000, g31w, GH, GROUP_HDR, "知识与母版", "ROUNDED_RECTANGLE", DARK_TXT, font_size=14)
node("r3_g2", g32x, r3y+25_000, g32w, GH, GROUP_HDR, "运行时对象", "ROUNDED_RECTANGLE", DARK_TXT, font_size=14)

iy3 = r3y + GH + IPAD + 30_000
ih3 = bh(2) - GH - IPAD - 120_000
itw3, itgap3 = int(g31w*0.29), int(g31w*0.065)
for j, t in enumerate(["Knowledge Base", "Skill Library", "Master Library"]):
    node(f"r3_{t.replace(' ','_')}", CONTENT_X + j*(itw3+itgap3), iy3, itw3, ih3, ITEM_FILL, t, "ROUNDED_RECTANGLE", DARK_TXT, font_size=10)
itw3b, itgap3b = int(g32w*0.29), int(g32w*0.065)
for j, t in enumerate(["Loader Registry", "BuildContext", "QA Evidence"]):
    node(f"r3_{t.replace(' ','_')}", g32x + j*(itw3b+itgap3b), iy3, itw3b, ih3, ITEM_FILL, t, "ROUNDED_RECTANGLE", DARK_TXT, font_size=10)

# ─── Row 4 — 输入/来源层 ─────────────────────────────────
r4y = by(3)
node("r4_hdr", CONTENT_X, r4y+25_000, int(CONTENT_W*0.26), 260_000, BAND_BG, "结构化输入", "RECTANGLE", DARK_TXT, font_size=12)
iy4 = r4y + 330_000
ih4 = bh(3) - 400_000
itw4, itgap4 = int(CONTENT_W*0.29), int(CONTENT_W*0.065)
for j, t in enumerate(["Config YAML", "Master PPTX", "Spec / Loader Spec"]):
    sn = f"r4_{t.replace(' ','_').replace('/','_')}"
    node(sn, CONTENT_X + j*(itw4+itgap4), iy4, itw4, ih4, ITEM_FILL, t, "ROUNDED_RECTANGLE", DARK_TXT, font_size=12)

# ─── Row 5 — 输出/承载层 (dashed) ────────────────────────
r5y = by(4)
node("r5_hdr", CONTENT_X, r5y+25_000, int(CONTENT_W*0.26), 260_000, WHITE, "交付产物", "RECTANGLE", DARK_TXT, font_size=12)
iy5 = r5y + 330_000
ih5 = bh(4) - 400_000
itw5, itgap5 = int(CONTENT_W*0.29), int(CONTENT_W*0.065)
for j, t in enumerate(["PPTX产物", "验证报告", "回归矩阵"]):
    node(f"r5_{t}", CONTENT_X + j*(itw5+itgap5), iy5, itw5, ih5, ITEM_FILL, t, "ROUNDED_RECTANGLE", DARK_TXT, font_size=12)

# ─── Vertical arrows between bands ───────────────────────
arrow_x = CONTENT_X + int(CONTENT_W * 0.46)
arrow_w = 360_000
arrow_defs = [
    ("达成", "UP_ARROW"),
    ("支撑", "UP_DOWN_ARROW"),
    ("驱动", "DOWN_ARROW"),
    ("输出", "DOWN_ARROW"),
]
for i, (txt, preset) in enumerate(arrow_defs):
    b_bottom = bands[i][1] + bands[i][2]
    b_top    = bands[i+1][1]
    ay = b_bottom - 80_000
    ah = (b_top - b_bottom) + 160_000
    node(f"arrow_{i+1}", arrow_x, ay, arrow_w, ah, ARROW_CLR, txt, preset, DARK_TXT, font_size=9)

# ─── Write JSON ──────────────────────────────────────────
spec = {
    "slide_width": W,
    "slide_height": H,
    "background_color": WHITE,
    "slides": [{"shapes": shapes}],
}
out_path = _DIR / "slide_specs.json"
with open(out_path, "w") as f:
    json.dump(spec, f, ensure_ascii=False, indent=2)

print(f"Generated {len(shapes)} shapes → {out_path}")
