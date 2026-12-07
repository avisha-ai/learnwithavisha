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
STEEL_HI     = (232, 234, 235)   # brushed stainless: highlight band
STEEL        = (178, 183, 188)   # brushed stainless: body (shell, plates, nozzles)
STEEL_LO     = (108, 114, 121)   # brushed stainless: shadow side
STEEL_EDGE   = (84, 89, 96)      # dark outline on steel parts (baffle edges, flange rims)
COPPER_HI    = (226, 160, 116)   # copper highlight line
COPPER       = (163, 88, 48)     # deep copper: pipes, tube bundle, channel heads
COPPER_LO    = (104, 52, 28)     # copper shadow side

# ── accent ───────────────────────────────────────────────────────────────────
TEAL         = (16, 92, 90)      # spruce teal: accent, italic heading word, main tag (text-safe)
TEAL_GLASS   = (58, 160, 150)    # level-glass liquid and small teal details (not for text)
HILITE       = (138, 84, 0)      # emphasis rings and "look here" text (was YELLOW) (text-safe)

# ── flows (particles, arrows, lanes) ─────────────────────────────────────────
HOT          = (208, 80, 28)     # hot side entering: warm orange
HOT_OUT      = (240, 158, 70)    # hot side leaving (cooled): light amber
COLD         = (30, 112, 160)    # cold side entering: cool blue-teal
COLD_OUT     = (104, 176, 204)   # cold side leaving (warmed): pale blue-teal
HOT_INK      = (160, 56, 14)     # hot labels and temperatures (text-safe)
COLD_INK     = (20, 88, 132)     # cold labels and temperatures (text-safe)
HOT_LANE     = (246, 216, 196)   # hot lane / tube bore fill in 2D (was the dark HOT_BG)
COLD_LANE    = (208, 228, 234)   # cold lane / shell space fill in 2D (was the dark COLD_BG)
FLOW_LINE    = (52, 132, 176)    # 2D shell-side path line

# ── fouling ──────────────────────────────────────────────────────────────────
DEPOSIT      = (118, 78, 44)     # deposit / scale on tubes (2D and 3D)
DEPOSIT_INK  = (112, 70, 36)     # deposit labels and the "fouled" status line (text-safe)
DIRTY        = (138, 96, 56)     # dirty fluid dots
ALLOY        = (190, 150, 62)    # costly alloy tubes, fills only
ALLOY_INK    = (128, 92, 16)     # costly alloy: text, badges and 2D tube fill (large-text safe)

# ── text ─────────────────────────────────────────────────────────────────────
INK          = (34, 31, 29)      # headings and body text (text-safe)
MUTED        = (104, 97, 90)     # captions, notes, panel titles (text-safe)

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
