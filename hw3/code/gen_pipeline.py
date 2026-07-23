"""Generate the framework / pipeline diagram for the design document."""

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch
import os

SAVE_DIR = os.path.join(os.path.dirname(__file__), "results")
os.makedirs(SAVE_DIR, exist_ok=True)

fig, ax = plt.subplots(1, 1, figsize=(16, 10))
ax.set_xlim(0, 16)
ax.set_ylim(0, 10)
ax.axis("off")

# ── Color scheme ──
C_BLUE = "#4A90D9"
C_GREEN = "#5CB85C"
C_ORANGE = "#F0AD4E"
C_RED = "#D9534F"
C_PURPLE = "#9B59B6"
C_GRAY = "#7F8C8D"
C_DARK = "#2C3E50"
C_BG = "#ECF0F1"

def draw_box(ax, x, y, w, h, text, color=C_BLUE, fontsize=12, text_color="white",
             bold=False, sub_text=None):
    """Draw a rounded box with text."""
    box = FancyBboxPatch((x - w/2, y - h/2), w, h,
                         boxstyle="round,pad=0.15", facecolor=color,
                         edgecolor="white", linewidth=1.5)  # no alpha
    ax.add_patch(box)
    weight = "bold" if bold else "normal"
    
    # 稍微调整了含有 sub_text 时的 Y 轴偏移量，以适应更大的字体
    ax.text(x, y + (0.15 if sub_text else 0), text, ha="center", va="center",
            fontsize=fontsize, color=text_color, fontweight=weight)
    if sub_text:
        ax.text(x, y - 0.20, sub_text, ha="center", va="center",
                fontsize=fontsize - 2, color=text_color, style="italic")


def draw_arrow(ax, x1, y1, x2, y2, color=C_GRAY, lw=1.8):
    """Draw an arrow from (x1,y1) to (x2,y2)."""
    ax.annotate("", xy=(x2, y2), xytext=(x1, y1),
                arrowprops=dict(arrowstyle="->", color=color, lw=lw,
                                connectionstyle="arc3,rad=0"))


def draw_group_box(ax, x, y, w, h, label, color=C_BG, edgecolor=C_GRAY, fontsize=13):
    """Draw a dashed group boundary."""
    rect = FancyBboxPatch((x - w/2, y - h/2), w, h,
                          boxstyle="round,pad=0.1", facecolor=color,
                          edgecolor=edgecolor, linewidth=1.2, linestyle="--")
    ax.add_patch(rect)
    ax.text(x, y + h/2 - 0.25, label, ha="center", va="top",
            fontsize=fontsize, color=C_DARK, fontweight="bold")


# ═══════════════════════════════════════════════════════════════
#  Row 1: Input
# ═══════════════════════════════════════════════════════════════
draw_box(ax, 4.5, 9.0, 4.0, 0.9, "User-Item Interactions", C_DARK, 13, bold=True)
draw_box(ax, 11.5, 9.0, 3.5, 0.9, "Timestamps", C_GRAY, 13, bold=True)

draw_arrow(ax, 4.5, 8.50, 8.0, 7.8, C_GRAY)

# ═══════════════════════════════════════════════════════════════
#  Row 2: Time-split graphs
# ═══════════════════════════════════════════════════════════════
draw_group_box(ax, 8.0, 7.2, 6.5, 1.6, "Time-Split Short-Term Graphs", "#E8F8F5", C_GREEN, fontsize=13)

for i, (dx, label) in enumerate([(-1.8, "G₀ (early)"), (0, "G₁ (mid)"), (1.8, "G₂ (late)")]):
    draw_box(ax, 8.0 + dx, 6.9, 1.5, 0.8, label, C_GREEN, 11)

draw_arrow(ax, 11.5, 8.50, 10.3, 7.7, C_GRAY, 1.2)

# ═══════════════════════════════════════════════════════════════
#  Row 3: LightGCN encoding (3 parallel boxes)
# ═══════════════════════════════════════════════════════════════
draw_group_box(ax, 8.0, 5.5, 6.5, 1.8, "Per-Slot LightGCN Encoding", "#EBF5FB", C_BLUE, fontsize=13)

for i, (dx, label) in enumerate([(-1.8, "User/Item Emb₀"), (0, "User/Item Emb₁"), (1.8, "User/Item Emb₂")]):
    draw_box(ax, 8.0 + dx, 5.2, 1.6, 0.8, label, C_BLUE, 10.5)

# arrows from time-split to LightGCN
for dx in [-1.8, 0, 1.8]:
    draw_arrow(ax, 8.0 + dx, 6.45, 8.0 + dx, 5.65, C_GRAY, 1.2)

# ═══════════════════════════════════════════════════════════════
#  Row 4: Temporal fusion + Sequence encoding
# ═══════════════════════════════════════════════════════════════
draw_box(ax, 5.0, 3.6, 3.2, 0.9, "GRU Temporal Fusion", C_PURPLE, 12, bold=True)

# Draw arrows from 3 per-slot boxes to GRU
for dx in [-1.8, 0, 1.8]:
    draw_arrow(ax, 8.0 + dx, 4.75, 5.0 + dx * 0.3, 4.1, C_GRAY, 1.0)

# Sequence encoding (right side) - 修复了原代码中字体堆叠重合的 bug，改用 sub_text 参数
draw_box(ax, 11.5, 3.6, 3.2, 0.9, "Multi-Head Self-Attention", C_ORANGE, 11.5, bold=True, sub_text="(on Item Sequences)")

# Seq arrow from input
ax.annotate("", xy=(11.5, 4.85), xytext=(4.5, 4.85),
            arrowprops=dict(arrowstyle="->", color=C_GRAY, lw=1.5, linestyle="dashed"))
ax.text(8.0, 5.05, "Behavior Sequences", ha="center", va="center",
        fontsize=11.5, color=C_DARK)

# Arrow from sequence path
draw_arrow(ax, 11.5, 5.05, 11.5, 4.1, C_GRAY, 1.2)

# ═══════════════════════════════════════════════════════════════
#  Row 5: Long-term representations
# ═══════════════════════════════════════════════════════════════
draw_box(ax, 5.0, 2.0, 2.8, 0.8, "Long-term User Repr", C_PURPLE, 11, sub_text="u_long")
draw_box(ax, 9.0, 2.0, 2.8, 0.8, "Long-term Item Repr", C_PURPLE, 11, sub_text="i_long")
draw_box(ax, 13.0, 2.0, 2.8, 0.8, "Seq-aware User Repr", C_ORANGE, 11, sub_text="seq_u")

draw_arrow(ax, 5.0, 3.10, 5.0, 2.45, C_GRAY, 1.2)
draw_arrow(ax, 5.0, 3.10, 9.0, 2.45, C_GRAY, 1.2)
draw_arrow(ax, 11.5, 3.10, 13.0, 2.45, C_GRAY, 1.2)

# ═══════════════════════════════════════════════════════════════
#  Row 6: Prediction + SSL
# ═══════════════════════════════════════════════════════════════
draw_box(ax, 6.0, 0.6, 3.0, 0.8, "Prediction Score", C_RED, 12, bold=True,
         sub_text="⟨u,i⟩ + ⟨seq_u,i⟩")
draw_box(ax, 11.0, 0.6, 3.2, 0.8, "Personalized SSL Loss", C_RED, 12, bold=True,
         sub_text="w(u,t) · L_ssl")

for x in [5.0, 9.0, 13.0]:
    draw_arrow(ax, x, 1.55, 6.0, 1.05, C_GRAY, 1.2)
draw_arrow(ax, 13.0, 1.55, 11.0, 1.05, C_GRAY, 1.2)

# ═══════════════════════════════════════════════════════════════
#  Title
# ═══════════════════════════════════════════════════════════════
ax.text(8.0, 9.95, "Figure 3.1: SelfGNN System Pipeline",
        ha="center", va="center", fontsize=18, fontweight="bold", color=C_DARK)

fig.tight_layout(pad=0.5)
fig.savefig(os.path.join(SAVE_DIR, "pipeline.png"), dpi=200, bbox_inches="tight",
            facecolor="white", edgecolor="none")
plt.close(fig)
print(f"Pipeline diagram saved to {SAVE_DIR}/pipeline.png")