"""
LearnWithAvisha · instrument palette v1 (light studio look, from EP05)

One place for every colour the 2D frames and the 3D panel use. Warm oat backdrop with soft
light, brushed stainless steel, deep copper pipework, a spruce-teal accent, and flow colours
that keep the episodes' hot = warm / cold = cool language. All values are (R, G, B) 0-255.

Text colours marked "text-safe" pass WCAG AA (>= 4.5:1) on BACKDROP; see contrast_check.mjs.
"""

# ── backdrop and surfaces ────────────────────────────────────────────────────
BACKDROP     = (238, 230, 216)   # oat cream: the frame background (2D) and 3D backdrop top
BACKDROP_LOW = (226, 214, 196)   # slightly darker oat: 3D backdrop bottom / gradient end
FLOOR        = (214, 200, 178)   # stone floor plane under the 3D equipment
SHADOW       = (176, 160, 138)   # soft contact shadow under vessels (2D) and floor tint
CARD         = (248, 244, 236)   # info boxes, badges and chips (was the dark (30,34,50) box)
CARD_EDGE    = (205, 192, 172)   # thin outline of cards and the side-by-side divider
RULE         = (196, 186, 170)   # hairlines, the cutaway window frame

# ── metals ───────────────────────────────────────────────────────────────────
# 12 Dec 2026 (stronger palette): steel, copper and liquid darkened / saturated so every
# shape reads on the oat cream (>= 3:1) and every label passes 4.5:1; see contrast_check()
STEEL_HI     = (176, 184, 192)   # brushed stainless: highlight band
STEEL        = (118, 127, 137)   # brushed stainless: body (shell, plates, nozzles)
STEEL_LO     = (72, 79, 88)   # brushed stainless: shadow side
STEEL_EDGE   = (38, 42, 48)      # dark outline on steel parts (baffle edges, flange rims)
COPPER_HI    = (204, 112, 52)   # copper highlight line
COPPER       = (152, 66, 22)     # deep copper: pipes, tube bundle, channel heads
COPPER_LO    = (92, 38, 12)     # copper shadow side

# ── accent ───────────────────────────────────────────────────────────────────
TEAL         = (16, 92, 90)      # spruce teal: accent, italic heading word, main tag (text-safe)
TEAL_GLASS   = (58, 160, 150)    # level-glass liquid and small teal details (not for text)
HILITE       = (138, 84, 0)      # emphasis rings and "look here" text (was YELLOW) (text-safe)

# ── flows (particles, arrows, lanes) ─────────────────────────────────────────
HOT          = (208, 80, 28)     # hot side entering: warm orange
HOT_OUT      = (222, 120, 20)    # hot side leaving (cooled): light amber
COLD         = (12, 98, 168)    # cold side entering: cool blue-teal
COLD_OUT     = (28, 138, 196)   # cold side leaving (warmed): pale blue-teal
HOT_INK      = (146, 44, 6)     # hot labels and temperatures (text-safe)
COLD_INK     = (10, 70, 120)     # cold labels and temperatures (text-safe)
HOT_LANE     = (244, 200, 172)   # hot lane / tube bore fill in 2D (was the dark HOT_BG)
COLD_LANE    = (178, 212, 232)   # cold lane / shell space fill in 2D (was the dark COLD_BG)
FLOW_LINE    = (20, 104, 164)    # 2D shell-side path line

# ── fouling ──────────────────────────────────────────────────────────────────
DEPOSIT      = (118, 78, 44)     # deposit / scale on tubes (2D and 3D)
DEPOSIT_INK  = (112, 70, 36)     # deposit labels and the "fouled" status line (text-safe)
DIRTY        = (138, 96, 56)     # dirty fluid dots
ALLOY        = (190, 150, 62)    # costly alloy tubes, fills only
ALLOY_INK    = (128, 92, 16)     # costly alloy: text, badges and 2D tube fill (large-text safe)

# ── text ─────────────────────────────────────────────────────────────────────
INK          = (34, 31, 29)      # headings and body text (text-safe)
MUTED        = (84, 77, 70)     # captions, notes, panel titles (text-safe)

# ── equipment tags (rounded pills, white text) ───────────────────────────────
TAG_TEAL     = TEAL              # main equipment tag
TAG_COPPER   = (150, 78, 38)     # pipework / hot-side equipment tag
TAG_PLUM     = (134, 46, 96)     # instruments and special items tag
TAG_TEXT     = (255, 255, 255)   # (old) white text on solid pills; pills are pastel now, see pastel()
# Pastel pills (Mrinal prefers pastels, 2 Dec): soft tint fill + dark same-hue text.
TAG_TEAL_SOFT   = (212, 232, 226)  # pastel fill for TAG_TEAL
TAG_COPPER_SOFT = (244, 222, 206)  # pastel fill for TAG_COPPER
TAG_PLUM_SOFT   = (238, 216, 230)  # pastel fill for TAG_PLUM

# ── 3D material finishes (PyVista PBR; Phong fallback uses the same colours) ──
STEEL_FINISH  = dict(metallic=0.75, roughness=0.35)
COPPER_FINISH = dict(metallic=0.85, roughness=0.25)
MATTE_FINISH  = dict(metallic=0.0, roughness=0.8)     # deposit, floor


def hexcode(c):
    return "#%02X%02X%02X" % tuple(c)


def rgb01(c):
    return tuple(v / 255 for v in c)


def mix(a, b, k):
    """Blend colour a → b by k (0..1)."""
    return tuple(int(round(x + (y - x) * k)) for x, y in zip(a, b))


def pastel(c, k=0.80):
    """Pastel fill for a pill or badge: the colour blended most of the way to CARD."""
    return mix(c, CARD, k)


def pastel_ink(c, k=0.45):
    """Text on a pastel(c) pill: the same hue pulled towards INK so it stays readable."""
    return mix(c, INK, k)


def contrast(a, b=BACKDROP):
    """WCAG contrast ratio between two (R, G, B) colours."""
    def lum(c):
        v = [x / 255 for x in c]
        v = [x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4 for x in v]
        return 0.2126 * v[0] + 0.7152 * v[1] + 0.0722 * v[2]
    hi, lo = sorted((lum(a), lum(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)

SHAPES = ("STEEL", "STEEL_LO", "STEEL_EDGE", "COPPER", "COPPER_LO", "HOT", "COLD", "COLD_OUT",
          "FLOW_LINE", "DEPOSIT")
TEXTS = ("INK", "MUTED", "TEAL", "HILITE", "HOT_INK", "COLD_INK", "DEPOSIT_INK")

def contrast_check():
    """Key colours vs the oat backdrop: shapes >= 3:1, text >= 4.5:1. Returns the failures."""
    g = globals()
    bad = [(n, round(contrast(g[n]), 2)) for n in SHAPES if contrast(g[n]) < 3.0]
    bad += [(n, round(contrast(g[n]), 2)) for n in TEXTS if contrast(g[n]) < 4.5]
    return bad

if __name__ == "__main__":
    for n in SHAPES + TEXTS:
        print(f"{n:12s} {contrast(globals()[n]):5.2f}")
    print("FAIL", contrast_check()) if contrast_check() else print("contrast OK")
