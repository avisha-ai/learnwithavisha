"""
LearnWithAvisha · 3D shell-and-tube exchanger panel ("what it looks like in the plant")

Renders the right-hand panel of the widescreen side-by-side format with PyVista
(free, open source, runs offline). Same colour language as the 2D episodes:
orange → amber = hot tube side cooling down, blue-teal → pale blue = cold shell side warming up.
Light studio look from EP05 (palette.py): oat backdrop and floor, brushed steel shell and
plates, copper heads and tubes, PBR materials with a key + fill light and soft ambient
occlusion. Each extra falls back quietly if the VTK build can't do it (PBR → Phong).

Geometry matches the 2D illustration in the episode pipelines: hot fluid enters the
left channel head (top) and leaves the right head (bottom), single tube pass; the
cold fluid crosses the shell between segmental baffles, entering at the right
(countercurrent) or the left (parallel).

Usually called from side_by_side.py; standalone use:
    .venv/bin/python3 pipeline/hx3d.py --duration 20 --out out/hx3d_test.mp4
    .venv/bin/python3 pipeline/hx3d.py --still 5 --out out/hx3d_frame.png      # one frame, quick look
Options: --mode counter|parallel  --flip-at SECONDS (parallel → counter)  --fouling
         --foul-at SECONDS (clean tubes, fading to fouled over FOUL_FADE s from then)  --draft
         --baffles-at SECONDS (no baffles, straight slow shell flow, until then; then baffles
         fade in and the flow zig-zags). Default: baffles always there (EP01/EP02).

Install (once):  .venv/bin/pip install pyvista
"""

import argparse, math, os, shutil, subprocess, sys
from pathlib import Path

import numpy as np

try:
    import pyvista as pv
except ImportError:
    sys.exit("pyvista not found — run:\n  .venv/bin/pip install pyvista")

import palette as pal

ROOT = Path(__file__).resolve().parent.parent
_MAMBA_BIN = ROOT / ".micromamba/root/envs/manim/bin"
FFMPEG = shutil.which("ffmpeg") or str(_MAMBA_BIN / "ffmpeg")

# panel size in the 1920x1080 side-by-side frame (see side_by_side.py)
PANEL_W, PANEL_H = 960, 1080      # right half of the 1920x1080 frame
FPS = 30
FOUL_FADE = 3.5        # seconds for clean tubes to turn fouled after --foul-at
CLEAN_FADE = 2.0       # EP04: seconds for the tube-side deposit to clear after clean_at
# EP04 (clean_at): status lines name the tube side instead of U (no numbers on the 3D)
TUBE_DIRTY_TXT = "Dirty fluid: inside the tubes"
TUBE_FOULED_TXT = "Deposit builds up inside the tubes"
TUBE_CLEAN_TXT = "Straight tubes: brushed or jetted clean"
BAFFLE_FADE = 1.0      # seconds for the baffles to fade in / out at a --baffles-at switch
# baffle episodes (--baffles-at / switches) draw the baffles as solid plates so they read from the
# camera even near edge-on; EP01/EP02 (no baffle option) keep the old faint discs
BAFFLE_PLATE, BAFFLE_EDGE = pal.STEEL_HI, pal.STEEL_EDGE    # light steel plate, dark outline
BAFFLE_OPACITY, BAFFLE_T = 0.92, 0.08                       # near-opaque, plate thickness
SHELL_OPACITY, SHELL_OPACITY_BAFFLES = 0.22, 0.12           # shell more see-through with plates
COLD_SLOW = 0.035      # shell-side particle speed with no baffles (straight, slow flow)
SUPERSAMPLE = 2         # render at 2x the output size, scale down (Lanczos) for sharp edges

# colours shared with the 2D pipelines
BG = pal.BACKDROP
HOT, HOT_OUT = pal.HOT, pal.HOT_OUT
COLD, COLD_OUT = pal.COLD, pal.COLD_OUT
HOT_LABEL, HOT_OUT_LABEL = pal.HOT_INK, pal.HOT_INK      # nozzle labels: text-safe on the oat
COLD_LABEL, COLD_OUT_LABEL = pal.COLD_INK, pal.COLD_INK
METAL, HEAD_METAL, SHEET_METAL = pal.STEEL, pal.COPPER, pal.STEEL_HI   # shell, heads, tubesheets
# Living Plant look (7 Dec 2026): steel channel heads, bolted girth flanges, saddle supports,
# copper only for the tube bundle and the tube-side pipework
LIVING_LOOK = True
HEAD_BODY = pal.STEEL if LIVING_LOOK else HEAD_METAL
BOLT = pal.STEEL_EDGE
FLANGE_R, FLANGE_W, N_BOLTS = 1.14, 0.16, 20
SADDLE_XS = (-1.2, 1.2)
TUBE, DEPOSIT = pal.COPPER_HI, pal.DEPOSIT   # dark deposit so the hot particles stand out
TUBE_OPACITY, DEPOSIT_OPACITY = 0.30, 0.25
if LIVING_LOOK:
    # 12 Dec 2026: pale copper at 0.30 and steel at 0.12 almost vanish on the oat backdrop;
    # deeper copper and a firmer shell so the bundle and the shell read in the plant view
    TUBE, TUBE_OPACITY, DEPOSIT_OPACITY = pal.COPPER, 0.55, 0.45
    SHELL_OPACITY, SHELL_OPACITY_BAFFLES = 0.38, 0.30   # 12 Dec stronger palette: shell reads as a surface
# Depth peeling drops every see-through part (shell, tubes, plates, deposit) on the render
# robot's software GL (Linux, Mesa under Xvfb: EP04 run 47757491876 showed only the opaque
# parts). Keep it on the Mac, off on Linux; LWA_DEPTH_PEEL=1 / 0 overrides.
DEPTH_PEEL = os.environ.get("LWA_DEPTH_PEEL", "0" if sys.platform.startswith("linux") else "1") == "1"
# fouling made visible: a brown sheath on every tube plus collars where the tubes meet the
# tubesheets, both much thicker than the real 0.08 mm (the panel says so)
SCALE_COLOUR, SCALE_OPACITY = pal.DEPOSIT, 0.80
SCALE_R, COLLAR_R, COLLAR_W = 0.105, 0.1225, 0.12   # 1.5x and 1.75x TUBE_R (0.07)
DEPOSIT_TXT = pal.DEPOSIT_INK                     # same as the 2D's deposit labels
FLOOR_Z = -1.75                                    # floor plane just below the bottom flanges (R + 0.75)
# v1.1 (2 Dec test render): PBR without an environment map rendered the copper near-black and
# hid the see-through shell and tubes; the big floor read as a dark grey slab with a horizon.
# So: Phong with the default light kit (as before) on the oat gradient, no floor, no SSAO/shadows.
USE_PBR, USE_SSAO, USE_SHADOWS = False, False, False  # each falls back quietly if unsupported
USE_FLOOR, CUSTOM_LIGHTS = False, False
# fouling status lines: (text, ASCII fallback when no font file with ≈ and − is found)
CLEAN_TXT = ("CLEAN · U = 500 W/m²K", "CLEAN - U = 500 W/m2K")
FOULED_TXT = ("FOULED · U ≈ 417 W/m²K (−17%)", "FOULED - U ~ 417 W/m2K (-17%)")
EXAGGERATED_TXT = "deposit thickness exaggerated for visibility"
FONT_FILES = {False: ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
                      "/System/Library/Fonts/Supplemental/Arial.ttf", "/Library/Fonts/Arial.ttf"),
              True: ("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
                     "/System/Library/Fonts/Supplemental/Arial Bold.ttf", "/Library/Fonts/Arial Bold.ttf")}
WHITE, GREY = pal.INK, pal.MUTED      # names kept from the dark look: main text, quiet text

# geometry (arbitrary units; x = exchanger axis, z = up)
L = 6.0                  # shell length, tubesheet to tubesheet
R = 1.0                  # shell radius
HEAD_L = 0.6             # channel-head barrel length
TUBE_R = 0.07
BAFFLE_XS = (-1.8, -0.6, 0.6, 1.8)
BAFFLE_CUT = 0.55        # chord height of the baffle window (from the centre)
SHELL_NOZ_X = (-2.4, 2.4)
X0, X1 = -L / 2, L / 2
# EP05 kettle reboiler (kettle=...): U-tube bundle low in an eccentric enlarged shell, liquid level
# just above the top tubes, a weir past the U-bends, a vapour nozzle on top. Steam in the tubes,
# boiling liquid around them. None of this is built unless kettle is given (EP01–EP04 unchanged).
KR = 1.75                          # kettle shell radius
KZC = KR - R                       # eccentric: same bottom line as the neck, bundle sits low
KNECK_X, KCONE_X = X0 + 0.45, X0 + 1.25     # neck (radius R) → cone → kettle body
BEND_X = 0.35                      # how far the U-bends reach past X1
WEIR_X = X1 + BEND_X + 0.3         # weir plate, past the U-bends
KEND_X = X1 + 1.25                 # start of the dished end
LIQ_Z = 0.70 + TUBE_R + 0.15       # liquid level: a little above the top tubes (top row z 0.70)
WEIR_T = 0.06
VAP_X = 0.6                        # vapour outlet on top of the kettle
LIQ_IN_X = -1.3                    # liquid feed from the column, bottom
KSADDLE_XS = (-0.3, 2.7)
# tubes opaque: at 0.7 the robot's render (no depth peeling) lost them behind the shell, the
# liquid and the bubbles (EP05 run 48979176274 showed particles but no bundle)
KETTLE_SHELL_OPACITY, KETTLE_TUBE_OPACITY, LIQ_OPACITY = 0.40, 1.0, 0.30   # firmer shell (12 Dec palette)
BUB_SPEED = 0.45                   # bubble rise speed (units/s)
VAP_TIME = 2.5                     # seconds for vapour to drift from the surface to the outlet
KSTATUS = [(None, "Liquid boils around the steam tubes"),   # longer line ran off the 640 px frame
           ("vent_at", "Vapour leaves the top"),
           ("weir_at", "The weir keeps the tubes covered")]

def rgb(c):
    return tuple(v / 255 for v in c)

# ── look: materials, lights, floor ───────────────────────────────────────────
_PHONG = {"steel": dict(specular=0.5, specular_power=20),
          "copper": dict(specular=0.6, specular_power=30),
          "matte": dict(specular=0.05, ambient=0.25)}
_PBR = {"steel": pal.STEEL_FINISH, "copper": pal.COPPER_FINISH, "matte": pal.MATTE_FINISH}

def add_part(p, mesh, finish, **kw):
    """add_mesh with a PBR finish (steel / copper / matte); Phong with the same colour if PBR
    isn't available. Extra keywords (color, opacity, ...) pass straight through."""
    global USE_PBR
    kw.setdefault("smooth_shading", True)
    if USE_PBR:
        try:
            return p.add_mesh(mesh, pbr=True, **_PBR[finish], **kw)
        except Exception:
            USE_PBR = False
    return p.add_mesh(mesh, **_PHONG[finish], **kw)

def setup_look(p, depth_peeling):
    """Soft key light from the upper left, a cool fill, warm rim; floor plane; SSAO and soft
    shadows when the scene allows (both clash with depth peeling, so baffle episodes skip them)."""
    try:
        p.set_background(rgb(pal.BACKDROP_LOW), top=rgb(pal.BACKDROP))   # gentle vertical fade
    except Exception:
        p.set_background(rgb(BG))
    if CUSTOM_LIGHTS:
        p.remove_all_lights()
        for pos, inten, col in [((-7, -9, 11), 0.95, (1.0, 0.97, 0.92)),    # key: warm window light
                                ((9, -5, 3), 0.40, (0.90, 0.95, 1.0)),      # fill: cool, low
                                ((2, 10, 6), 0.25, (1.0, 0.95, 0.90))]:     # rim from behind
            p.add_light(pv.Light(position=pos, focal_point=(0, 0, 0), intensity=inten, color=col,
                                 light_type="scene light"))
    if USE_FLOOR:
        floor = pv.Plane(center=(0, 0, FLOOR_Z), direction=(0, 0, 1), i_size=40, j_size=40)
        add_part(p, floor, "matte", color=rgb(pal.FLOOR))
    if depth_peeling:
        return
    if USE_SSAO:
        try:
            p.enable_ssao(radius=0.6, bias=0.01, kernel_size=128, blur=True)
        except Exception:
            pass
    if USE_SHADOWS:
        try:
            p.enable_shadows()
        except Exception:
            pass

# ── equipment ────────────────────────────────────────────────────────────────
def tube_centres(pitch=0.27, limit=R - 0.22):
    """Triangular-pitch bundle inside the shell, as (y, z) pairs."""
    pts = []
    for j in range(-4, 5):
        z = j * pitch * math.sqrt(3) / 2
        off = (j % 2) * pitch / 2
        for i in range(-5, 6):
            y = i * pitch + off
            if math.hypot(y, z) <= limit:
                pts.append((y, z))
    return pts

def segmental_baffle(x, top_cut):
    """Disc in the y-z plane at x with a window cut off the top (or bottom)."""
    r = R * 0.97
    a = math.asin(BAFFLE_CUT / r)
    th = np.linspace(math.pi - a, 2 * math.pi + a, 64)   # the long way round, via the bottom
    y, z = r * np.cos(th), r * np.sin(th)
    if not top_cut:
        z = -z
    pts = np.column_stack([np.full_like(y, x), y, z])
    return pv.PolyData(pts, faces=np.hstack([[len(pts)], np.arange(len(pts))]))

def baffle_plate(x, top_cut):
    """The segmental baffle as a solid plate BAFFLE_T thick, centred on x."""
    return segmental_baffle(x - BAFFLE_T / 2, top_cut).extrude((BAFFLE_T, 0, 0), capping=True)

def baffle_outline(x, top_cut):
    """Closed outlines of both faces of the plate at x (the dark edge line)."""
    a = segmental_baffle(x - BAFFLE_T / 2, top_cut).points
    b = segmental_baffle(x + BAFFLE_T / 2, top_cut).points
    n = len(a)
    lines = np.hstack([[n + 1], np.arange(n), [0], [n + 1], np.arange(n, 2 * n), [n]])
    return pv.PolyData(np.vstack([a, b]), lines=lines)

def nozzle(x, top, at_head=False):
    """Vertical flanged nozzle; returns (pipe, flange, open-end point)."""
    sign = 1 if top else -1
    z0 = sign * (0.0 if at_head else R * 0.95)    # starts at the vessel wall (inside the opaque head)
    z_end = sign * (R + 0.55)
    pipe = pv.Cylinder(center=(x, 0, (z0 + z_end) / 2), direction=(0, 0, 1), radius=0.2,
                       height=abs(z_end - z0))
    flange = pv.Cylinder(center=(x, 0, z_end), direction=(0, 0, 1), radius=0.3, height=0.08)
    # label anchor: bottom labels sit further out so the text clears the flange
    return pipe, flange, (x, 0, z_end + sign * (0.25 if top else 0.75))

def _loft(sections, n=96):
    """Surface through circles (x, z centre, radius) in the y-z plane (EP05 kettle shell)."""
    th = np.linspace(0, 2 * np.pi, n)
    xs = np.array([np.full(n, x) for x, _, _ in sections])
    ys = np.array([r * np.cos(th) for _, _, r in sections])
    zs = np.array([zc + r * np.sin(th) for _, zc, r in sections])
    return pv.StructuredGrid(xs, ys, zs).extract_surface()

def _ring_line(x, zc, r, n=96):
    th = np.linspace(0, 2 * np.pi, n)
    return pv.lines_from_points(np.column_stack([np.full(n, x), r * np.cos(th), zc + r * np.sin(th)]))

class Exchanger:
    def __init__(self, plotter, fouling=False, deposit=False, bold_baffles=False, kettle=False):
        """deposit: build the brown scale (sheaths + collars) that set_fouling fades in.
        bold_baffles: solid light-steel baffle plates with a dark edge (baffle episodes).
        kettle: EP05 kettle reboiler instead of the straight exchanger (see _build_kettle)."""
        p = self.p = plotter
        if kettle:
            self._build_kettle()
            return
        # shell: see-through so the bundle and the flow inside are visible
        add_part(p, pv.Cylinder(center=(0, 0, 0), direction=(1, 0, 0), radius=R, height=L,
                                resolution=96, capping=False), "steel",
                 color=rgb(METAL), opacity=SHELL_OPACITY_BAFFLES if bold_baffles else SHELL_OPACITY)
        # channel heads (bonnets): barrel + domed end, opaque copper
        for sx in (-1, 1):
            xc = sx * (L / 2 + HEAD_L / 2)
            head_finish = "steel" if LIVING_LOOK else "copper"
            add_part(p, pv.Cylinder(center=(xc, 0, 0), direction=(1, 0, 0), radius=R,
                                    height=HEAD_L, resolution=96), head_finish, color=rgb(HEAD_BODY))
            dome = pv.Sphere(radius=1.0, center=(0, 0, 0), theta_resolution=64, phi_resolution=64)
            dome = dome.scale([0.45, R, R], inplace=False).translate((sx * (L / 2 + HEAD_L), 0, 0),
                                                                     inplace=False)
            add_part(p, dome, head_finish, color=rgb(HEAD_BODY))
        if LIVING_LOOK:
            # bolted girth flanges where the heads meet the shell
            for x in (X0, X1):
                add_part(p, pv.Cylinder(center=(x, 0, 0), direction=(1, 0, 0), radius=R * FLANGE_R,
                                        height=FLANGE_W, resolution=96), "steel", color=rgb(SHEET_METAL))
                angs = np.linspace(0, 2 * np.pi, N_BOLTS, endpoint=False)
                bolts = pv.MultiBlock([pv.Cylinder(center=(x, R * 1.08 * np.cos(a), R * 1.08 * np.sin(a)),
                                                   direction=(1, 0, 0), radius=0.035,
                                                   height=FLANGE_W + 0.1, resolution=12)
                                       for a in angs]).combine()
                add_part(p, bolts, "steel", color=rgb(BOLT))
            # saddle supports on base plates, under the shell between the shell nozzles
            for x in SADDLE_XS:
                add_part(p, pv.Box(bounds=(x - 0.12, x + 0.12, -0.6, 0.6, -R - 0.55, -R * 0.9)),
                         "steel", color=rgb(METAL))
                add_part(p, pv.Box(bounds=(x - 0.3, x + 0.3, -0.75, 0.75, -R - 0.62, -R - 0.55)),
                         "steel", color=rgb(pal.STEEL_LO))
        # tubesheets
        for x in (X0, X1):
            add_part(p, pv.Cylinder(center=(x, 0, 0), direction=(1, 0, 0), radius=R * 1.08,
                                    height=0.08, resolution=96), "steel", color=rgb(SHEET_METAL))
        # tube bundle
        self.tubes = tube_centres()
        bundle = pv.MultiBlock([pv.Cylinder(center=(0, y, z), direction=(1, 0, 0), radius=TUBE_R,
                                            height=L, resolution=24, capping=False)
                                for y, z in self.tubes]).combine()
        # fouled tubes stay brown but see-through enough for the hot fluid inside to read
        self.bundle = add_part(p, bundle, "copper", color=rgb(TUBE), opacity=TUBE_OPACITY)
        self.deposit = None
        if deposit:
            scale = [pv.Cylinder(center=(0, y, z), direction=(1, 0, 0), radius=SCALE_R,
                                 height=L - 0.08, resolution=24) for y, z in self.tubes]
            # collars on the shell-side faces of both tubesheets (the head side is hidden inside
            # the opaque channel heads), so the deposit also reads where the tubes start and end
            for x in (X0 + 0.04 + COLLAR_W / 2, X1 - 0.04 - COLLAR_W / 2):
                scale += [pv.Cylinder(center=(x, y, z), direction=(1, 0, 0), radius=COLLAR_R,
                                      height=COLLAR_W, resolution=24) for y, z in self.tubes]
            self.deposit = add_part(p, pv.MultiBlock(scale).combine(), "matte",
                                    color=rgb(SCALE_COLOUR), opacity=SCALE_OPACITY)
        self.set_fouling(1.0 if fouling else 0.0)
        # segmental baffles, windows alternating top / bottom
        self.bold_baffles = bold_baffles
        self.baffle_edges = []
        if bold_baffles:
            lw = max(2, round(3 * p.window_size[1] / PANEL_H))
            self.baffles = [add_part(p, baffle_plate(x, top_cut=(i % 2 == 0)), "steel",
                                     color=rgb(BAFFLE_PLATE), opacity=BAFFLE_OPACITY, smooth_shading=False)
                            for i, x in enumerate(BAFFLE_XS)]
            self.baffle_edges = [p.add_mesh(baffle_outline(x, top_cut=(i % 2 == 0)),
                                            color=rgb(BAFFLE_EDGE), line_width=lw)
                                 for i, x in enumerate(BAFFLE_XS)]
        else:
            self.baffles = [p.add_mesh(segmental_baffle(x, top_cut=(i % 2 == 0)),
                                       color=rgb(SHEET_METAL), opacity=0.35)
                            for i, x in enumerate(BAFFLE_XS)]
        # nozzles: tube side on the heads, shell side on the shell
        self.ends = {}
        hx_in, hx_out = X0 - HEAD_L / 2, X1 + HEAD_L / 2
        for key, x, top, head in [("hot_in", hx_in, True, True), ("hot_out", hx_out, False, True),
                                  ("shell_r", SHELL_NOZ_X[1], True, False),
                                  ("shell_l", SHELL_NOZ_X[0], False, False)]:
            pipe, flange, end = nozzle(x, top, head)
            add_part(p, pipe, "copper" if head else "steel", color=rgb(HEAD_METAL if head else METAL))
            add_part(p, flange, "steel", color=rgb(SHEET_METAL))
            self.ends[key] = end

    def _build_kettle(self):
        """EP05: left channel head (steam in at the top, condensate out at the bottom), U-tube
        bundle low in an eccentric enlarged shell drawn see-through with dark outlines (a plain
        translucent shell vanished on the oat backdrop in the 7 Dec render), liquid surface just
        above the top tubes, weir past the U-bends with its overflow pocket, vapour nozzle on top."""
        p = self.p
        lw = max(2, round(3 * p.window_size[1] / PANEL_H))
        edge = dict(color=rgb(BAFFLE_EDGE), line_width=lw)
        xc = X0 - HEAD_L / 2
        add_part(p, pv.Cylinder(center=(xc, 0, 0), direction=(1, 0, 0), radius=R, height=HEAD_L,
                                resolution=96), "steel", color=rgb(HEAD_BODY))
        dome = pv.Sphere(radius=1.0, center=(0, 0, 0), theta_resolution=64, phi_resolution=64)
        add_part(p, dome.scale([0.45, R, R], inplace=False).translate((X0 - HEAD_L, 0, 0), inplace=False),
                 "steel", color=rgb(HEAD_BODY))
        add_part(p, pv.Cylinder(center=(X0, 0, 0), direction=(1, 0, 0), radius=R * FLANGE_R,
                                height=FLANGE_W, resolution=96), "steel", color=rgb(SHEET_METAL))
        angs = np.linspace(0, 2 * np.pi, N_BOLTS, endpoint=False)
        add_part(p, pv.MultiBlock([pv.Cylinder(center=(X0, R * 1.08 * np.cos(a), R * 1.08 * np.sin(a)),
                                               direction=(1, 0, 0), radius=0.035, height=FLANGE_W + 0.1,
                                               resolution=12) for a in angs]).combine(),
                 "steel", color=rgb(BOLT))
        # shell: neck → eccentric cone → kettle body → dished end, one lofted surface + outlines
        secs = [(X0, 0.0, R), (KNECK_X, 0.0, R), (KCONE_X, KZC, KR), (KEND_X, KZC, KR)]
        secs += [(KEND_X + 0.55 * math.sin(a), KZC, max(0.02, KR * math.cos(a)))
                 for a in np.linspace(0.15, math.pi / 2, 8)]
        add_part(p, _loft(secs), "steel", color=rgb(METAL), opacity=KETTLE_SHELL_OPACITY)
        for x, zc, r in secs[:4]:
            p.add_mesh(_ring_line(x, zc, r), **edge)
        for ang in (math.pi / 2, -math.pi / 2, 0.0):      # top, bottom and front silhouette lines
            pts = [(x, r * math.cos(ang), zc + r * math.sin(ang)) for x, zc, r in secs]
            p.add_mesh(pv.lines_from_points(np.array(pts)), **edge)
        # supports under the kettle
        for x in KSADDLE_XS:
            add_part(p, pv.Box(bounds=(x - 0.12, x + 0.12, -0.6, 0.6, -R - 0.55, -R * 0.9)),
                     "steel", color=rgb(METAL))
            add_part(p, pv.Box(bounds=(x - 0.3, x + 0.3, -0.75, 0.75, -R - 0.62, -R - 0.55)),
                     "steel", color=rgb(pal.STEEL_LO))
        add_part(p, pv.Cylinder(center=(X0, 0, 0), direction=(1, 0, 0), radius=R * 1.08,
                                height=0.08, resolution=96), "steel", color=rgb(SHEET_METAL))
        # U-tube bundle: each upper tube bends round to the tube below it (bundle is symmetric in z)
        self.tubes = [(y, z) for y, z in tube_centres() if z > 0.05]
        # built from plain cylinders (as the straight EP04 bundle, which draws on the robot): the
        # lines_from_points(...).tube() bundle drew nothing at all in runs 48979176274 / 48981132744
        us = []
        for y, z in self.tubes:
            th = np.linspace(0, math.pi, 13)
            pts = [(X0, y, z), (X1, y, z)] + [(X1 + BEND_X * math.sin(a), y, z * math.cos(a)) for a in th[1:-1]]
            pts += [(X1, y, -z), (X0, y, -z)]
            for a, b in zip(pts[:-1], pts[1:]):
                a, b = np.array(a, float), np.array(b, float)
                d = b - a
                us.append(pv.Cylinder(center=(a + b) / 2, direction=d, radius=TUBE_R,
                                      height=float(np.linalg.norm(d)) + TUBE_R * 0.6, resolution=16))
        self.bundle = add_part(p, pv.MultiBlock(us).combine(), "copper", color=rgb(TUBE),
                               opacity=KETTLE_TUBE_OPACITY)
        self.deposit = None
        self.bold_baffles, self.baffles, self.baffle_edges = False, [], []
        # liquid: the surface over the bundle (up to the weir) and the lower pool in the pocket
        hw = math.sqrt(KR ** 2 - (LIQ_Z - KZC) ** 2) * 0.97
        for x0, x1, z, half in [(KCONE_X, WEIR_X, LIQ_Z, hw), (WEIR_X, KEND_X, -0.35, 1.0)]:
            add_part(p, pv.Plane(center=((x0 + x1) / 2, 0, z), direction=(0, 0, 1), i_size=x1 - x0,
                                 j_size=2 * half), "matte", color=rgb(COLD), opacity=LIQ_OPACITY)
        # weir: a plate across the shell from the bottom up to the liquid level
        r = KR * 0.97
        a = math.asin((LIQ_Z - KZC) / r)
        th = np.linspace(math.pi - a, 2 * math.pi + a, 64)
        face = np.column_stack([np.full_like(th, WEIR_X - WEIR_T / 2), r * np.cos(th), KZC + r * np.sin(th)])
        plate = pv.PolyData(face, faces=np.hstack([[len(face)], np.arange(len(face))]))
        add_part(p, plate.extrude((WEIR_T, 0, 0), capping=True), "steel", color=rgb(BAFFLE_PLATE),
                 opacity=BAFFLE_OPACITY, smooth_shading=False)
        n = len(face)
        p.add_mesh(pv.PolyData(face, lines=np.hstack([[n + 1], np.arange(n), [0]])), **edge)
        # nozzles: steam in / condensate out on the head, liquid in, liquid out, vapour out
        self.ends = {}
        for key, x, top, head in [("hot_in", xc, True, True), ("hot_out", xc, False, True),
                                  ("liq_in", LIQ_IN_X, False, False),
                                  ("liq_out", (WEIR_X + KEND_X) / 2, False, False)]:
            pipe, flange, end = nozzle(x, top, head)
            add_part(p, pipe, "copper" if head else "steel", color=rgb(HEAD_METAL if head else METAL))
            add_part(p, flange, "steel", color=rgb(SHEET_METAL))
            self.ends[key] = end
        ztop = KZC + KR
        add_part(p, pv.Cylinder(center=(VAP_X, 0, ztop + 0.25), direction=(0, 0, 1), radius=0.3,
                                height=0.6), "steel", color=rgb(METAL))
        add_part(p, pv.Cylinder(center=(VAP_X, 0, ztop + 0.55), direction=(0, 0, 1), radius=0.42,
                                height=0.08), "steel", color=rgb(SHEET_METAL))
        self.ends["vap_out"] = (VAP_X, 0, ztop + 0.8)

    def set_fouling(self, k):
        """k = 0 clean tubes, 1 fully fouled; in between blends colour and opacity."""
        c = [(1 - k) * a + k * b for a, b in zip(TUBE, DEPOSIT)]
        prop = self.bundle.GetProperty()
        prop.SetColor(rgb(c))
        prop.SetOpacity((1 - k) * TUBE_OPACITY + k * DEPOSIT_OPACITY)
        if self.deposit is not None:
            a = 1 - (1 - k) ** 2          # ease-out: the scale is already clear early in the fade
            self.deposit.GetProperty().SetOpacity(SCALE_OPACITY * a)
            self.deposit.SetVisibility(a > 0.01)

    def set_baffles(self, k):
        """k = 0 no baffles, 1 baffles in place (the default look); in between they fade."""
        op = BAFFLE_OPACITY if self.bold_baffles else 0.35
        for b in self.baffles:
            b.GetProperty().SetOpacity(op * k)
            b.SetVisibility(k > 0.01)
        for e in self.baffle_edges:
            e.GetProperty().SetOpacity(k)
            e.SetVisibility(k > 0.01)


# ── flow ─────────────────────────────────────────────────────────────────────
class Flow:
    """Particles: tube side always left → right; shell side zig-zags round the baffles."""
    def __init__(self, plotter, tubes, point_size=12, n_per_tube=4, n_shell=150, seed=7, bold=False,
                 kettle=False):
        """bold: baffle episodes, the shell-side path runs level through each baffle window.
        kettle: EP05, tube side runs out and back round the U-bends; the liquid drifts slowly from
        the feed to the weir below the liquid level."""
        self.bold, self.kettle = bold, kettle
        rng = np.random.default_rng(seed)
        self.tubes = np.array(tubes)
        self.hot_tube = np.repeat(np.arange(len(tubes)), n_per_tube)
        self.hot_s = rng.random(len(self.hot_tube))
        self.cold_s = rng.random(n_shell)
        self.cold_y = rng.uniform(-0.75, 0.75, n_shell)
        self.cold_jit = rng.uniform(-0.12, 0.12, n_shell)
        # drawn after the others so EP01/EP02 particles stay exactly as before
        self.cold_z0 = rng.uniform(-0.75, 0.75, n_shell)  # straight-path height, no baffles
        self.baffle_k = 1.0                               # 1 = zig-zag round the baffles
        self.hot_speed, self.cold_speed = 0.10, 0.08     # fraction of length per second
        self.hot = pv.PolyData(self._hot_pts())
        self.cold = pv.PolyData(self._cold_pts(1))
        self.hot["rgb"] = self._colours(self.hot_s, HOT, HOT_OUT)
        self.cold["rgb"] = self._colours(self.cold_s, COLD, COLD_OUT)
        self.actors = [plotter.add_mesh(mesh, scalars="rgb", rgb=True, render_points_as_spheres=True,
                                        point_size=point_size) for mesh in (self.hot, self.cold)]

    @staticmethod
    def _colours(s, c0, c1):
        s = s[:, None]
        return ((1 - s) * np.array(c0) + s * np.array(c1)).astype(np.uint8)

    def _hot_pts(self):
        yz = self.tubes[self.hot_tube]
        if self.kettle:     # out along the upper leg, round the U-bend, back along the lower leg
            s, z = self.hot_s, yz[:, 1]
            a = np.clip((s - 0.46) / 0.08, 0, 1) * math.pi
            x = np.where(s < 0.46, X0 + s / 0.46 * L,
                         np.where(s < 0.54, X1 + BEND_X * np.sin(a), X1 - (s - 0.54) / 0.46 * L))
            zz = np.where(s < 0.46, z, np.where(s < 0.54, z * np.cos(a), -z))
            return np.column_stack([x, yz[:, 0], zz])
        x = X0 + self.hot_s * L
        return np.column_stack([x, yz[:, 0], yz[:, 1]])

    def _shell_z(self, x):
        """Height of the shell-side path at x: weaves through the alternating baffle windows."""
        if self.bold:
            # level through each window (just before to just after the plate), so the particles
            # clearly pass over one plate and under the next, crossing the bundle in between
            xs, zs = [X0], [0.0]
            for i, bx in enumerate(BAFFLE_XS):
                zw = 0.76 if i % 2 == 0 else -0.76
                xs += [bx - 0.15, bx + 0.15]
                zs += [zw, zw]
            xs.append(X1)
            zs.append(0.0)
            return np.interp(x, np.array(xs), np.array(zs))
        knots_x = np.array([X0] + list(BAFFLE_XS) + [X1])
        knots_z = np.array([0.0] + [0.72 if i % 2 == 0 else -0.72 for i in range(len(BAFFLE_XS))] + [0.0])
        return np.interp(x, knots_x, knots_z)

    def _cold_pts(self, direction):
        if self.kettle:     # liquid pool: feed end → weir, between the bottom and the surface
            x = KNECK_X + self.cold_s * (WEIR_X - 0.1 - KNECK_X)
            z = -0.85 + (self.cold_z0 + 0.75) / 1.5 * (LIQ_Z - 0.1 + 0.85)
            half = np.sqrt(np.clip(KR ** 2 - (z - KZC) ** 2, 0.0, None)) * 0.9
            half = np.where(x < KCONE_X, np.minimum(half, np.sqrt(np.clip(R ** 2 - z ** 2, 0.0, None)) * 0.9), half)
            return np.column_stack([x, self.cold_y / 0.75 * half, z])
        # s runs inlet → outlet; direction +1: enters right (countercurrent), -1: enters left
        x = X1 - self.cold_s * L if direction > 0 else X0 + self.cold_s * L
        z = self._shell_z(x) + self.cold_jit
        k = self.baffle_k
        if k < 1.0:     # without baffles the shell side runs straight along the tubes
            z = k * z + (1 - k) * self.cold_z0
        y = self.cold_y * np.sqrt(np.clip(1 - (z / R) ** 2, 0.05, 1))
        return np.column_stack([x, y, z])

    def step(self, dt, direction, baffle_k=1.0):
        """baffle_k: 1 = baffles in place (zig-zag, faster), 0 = none (straight, slow)."""
        self.baffle_k = baffle_k
        speed = self.cold_speed if baffle_k >= 1.0 else COLD_SLOW + (self.cold_speed - COLD_SLOW) * baffle_k
        self.hot_s = (self.hot_s + self.hot_speed * dt) % 1.0
        self.cold_s = (self.cold_s + speed * dt) % 1.0
        self.hot.points = self._hot_pts()
        self.cold.points = self._cold_pts(direction)
        self.hot["rgb"] = self._colours(self.hot_s, HOT, HOT_OUT)
        self.cold["rgb"] = self._colours(self.cold_s, COLD, COLD_OUT)


class Boil:
    """EP05 kettle: bubbles start on the tube surfaces, rise and vanish at the liquid surface;
    vapour drifts from the surface up into the top nozzle. Own random generator, so the Flow
    particles are not changed by it."""
    def __init__(self, plotter, tubes, point_size, n_bub=240, n_vap=80, seed=11):
        self.rng = rng = np.random.default_rng(seed)
        self.legs = np.array([(y, z) for y, z in tubes] + [(y, -z) for y, z in tubes])
        self.bt = rng.integers(0, len(self.legs), n_bub)
        self.bx = rng.uniform(KNECK_X + 0.2, X1, n_bub)
        self.bu = rng.random(n_bub)                     # 0 at the tube, 1 at the surface
        self.bw = rng.uniform(0, 2 * np.pi, n_bub)      # wobble phase
        self.vs = rng.uniform(-1.3, 1.3, (n_vap, 2))    # start on the surface (x offset, y)
        self.vu = rng.random(n_vap)                     # 0 at the surface, 1 at the outlet
        self.t = 0.0
        self.bub = pv.PolyData(self._bub_pts())
        self.vap = pv.PolyData(self._vap_pts())
        self.bub["rgb"] = np.tile(np.array(pal.STEEL_HI, np.uint8), (n_bub, 1))
        self.vap["rgb"] = np.tile(np.array(pal.COLD_OUT, np.uint8), (n_vap, 1))
        self.actors = [plotter.add_mesh(self.bub, scalars="rgb", rgb=True, render_points_as_spheres=True,
                                        point_size=max(3, int(point_size * 0.7))),
                       plotter.add_mesh(self.vap, scalars="rgb", rgb=True, render_points_as_spheres=True,
                                        point_size=max(3, int(point_size * 0.9)))]

    def _bub_pts(self):
        yz = self.legs[self.bt]
        z0 = yz[:, 1] + TUBE_R
        z = z0 + self.bu * (LIQ_Z - z0)
        y = yz[:, 0] + 0.04 * np.sin(self.bw + 6 * self.t)
        return np.column_stack([self.bx, y, z])

    def _vap_pts(self):
        x0 = (KCONE_X + WEIR_X) / 2 + self.vs[:, 0] * (WEIR_X - KCONE_X) / 2.6
        y0 = self.vs[:, 1]
        f = self.vu ** 2                                # spreads, then gathers into the nozzle
        x = x0 + (VAP_X - x0) * f
        y = y0 * (1 - f)
        z = LIQ_Z + (KZC + KR + 0.3 - LIQ_Z) * self.vu
        return np.column_stack([x, y, z])

    def step(self, dt):
        self.t += dt
        z0 = self.legs[self.bt][:, 1] + TUBE_R
        self.bu += dt * BUB_SPEED / np.maximum(LIQ_Z - z0, 0.1)
        done = self.bu >= 1.0                           # burst at the surface: start again on a tube
        if done.any():
            k = int(done.sum())
            self.bt[done] = self.rng.integers(0, len(self.legs), k)
            self.bx[done] = self.rng.uniform(KNECK_X + 0.2, X1, k)
            self.bu[done] = 0.0
        self.vu = (self.vu + dt / VAP_TIME) % 1.0
        self.bub.points = self._bub_pts()
        self.vap.points = self._vap_pts()

def kettle_status(kettle, t):
    text = KSTATUS[0][1]
    for key, line in KSTATUS[1:]:
        if kettle.get(key) is not None and t >= kettle[key]:
            text = line
    return text

KETTLE_NAMES = [("hot_in", "STEAM IN", HOT_LABEL), ("hot_out", "CONDENSATE", HOT_OUT_LABEL),
                ("liq_in", "LIQUID IN", COLD_LABEL), ("liq_out", "LIQUID OUT", COLD_OUT_LABEL),
                ("vap_out", "VAPOUR OUT", COLD_LABEL)]

KETTLE_LABEL_SHIFT = {"liq_out": (1.4, 0.0, -0.35),   # clear of its nozzle, the saddle and the shell edge
                      "hot_in": (-0.9, 0.0, 0.5)}     # 12 Dec run 48984331854: still touched its pipe at ~50 s

def _kettle_labels(plotter, ends, size):
    def at(key):
        dx, dy, dz = KETTLE_LABEL_SHIFT.get(key, (0, 0, 0))
        x, y, z = ends[key]
        return (x + dx, y + dy, z + dz)
    return [plotter.add_point_labels([at(key)], [text], font_size=size, bold=True,
                                     text_color=rgb(col), shape=None, show_points=False,
                                     justification_horizontal="center", always_visible=True)
            for key, text, col in KETTLE_NAMES]

# ── scene ────────────────────────────────────────────────────────────────────
def _labels(plotter, ends, counter, size, temps=None):
    """temps: (hot in, hot out, cold in, cold out) °C shown under each name, or None."""
    cold_in, cold_out = ("shell_r", "shell_l") if counter else ("shell_l", "shell_r")
    names = ["HOT IN", "HOT OUT", "COLD IN", "COLD OUT"]
    if temps:
        names = [f"{n}\n{v}°C" for n, v in zip(names, temps)]
    actors = []
    for key, text, col in [("hot_in", names[0], HOT_LABEL), ("hot_out", names[1], HOT_OUT_LABEL),
                           (cold_in, names[2], COLD_LABEL), (cold_out, names[3], COLD_OUT_LABEL)]:
        actors.append(plotter.add_point_labels([ends[key]], [text], font_size=size, bold=True,
                                               text_color=rgb(col), shape=None, show_points=False,
                                               justification_horizontal="center",
                                               always_visible=True))
    return actors

def _set_visible(actors, on):
    for a in actors:
        a.SetVisibility(on)

def title_font(h):
    """Font size for the panel titles (IN THE PLANT / ON PAPER) at render height h."""
    return int(max(12, int(h / 40)) * 0.9)

def add_title(p, text, w, h):
    return p.add_text(text, position=(int(w * 0.05), int(h * 0.90)), font_size=title_font(h),
                      color=rgb(GREY))

def render_title_png(text, out, size=(PANEL_W, PANEL_H), raise_px=0, scale=1.0):
    """Just a panel title on a transparent background, in exactly the 3D panel's title style —
    used for the ON PAPER label over the 2D half (side_by_side.py). raise_px moves it up (output
    pixels), scale shrinks the font."""
    from PIL import Image
    w, h = size[0] * SUPERSAMPLE, size[1] * SUPERSAMPLE
    p = pv.Plotter(off_screen=True, window_size=(w, h))
    p.set_background(rgb(BG))
    p.add_text(text, position=(int(w * 0.05), int(h * 0.90) + raise_px * SUPERSAMPLE),
               font_size=int(title_font(h) * scale), color=rgb(GREY))
    p.show(auto_close=False)
    img = p.screenshot(transparent_background=True, return_img=True)
    p.close()
    Image.fromarray(img).resize(size, Image.LANCZOS).save(out)
    return Path(out)

def temps_at(state, t):
    """(hot in, hot out, cold in, cold out) at time t, or None when no temperatures were given."""
    tp = state["temps"]
    if not tp:
        return None
    ho, co = tp["outlets"][0][1:]
    for te, h, c in tp["outlets"]:
        if te > t:
            break
        ho, co = h, c
    return (tp["hot_in"], ho, tp["cold_in"], co)

def fouling_at(state, t):
    """0 = clean, 1 = fouled, at time t."""
    if state["foul_at"] is None:
        return 1.0 if state["fouling"] else 0.0
    k = min(1.0, max(0.0, (t - state["foul_at"]) / FOUL_FADE))
    if state.get("clean_at") is not None and t >= state["clean_at"]:   # EP04 cleaning moment
        k *= 1 - min(1.0, (t - state["clean_at"]) / CLEAN_FADE)
    return k

def baffle_events(baffles_at):
    """baffles_at: None (baffles always there, EP01/EP02), a time (none until then, then they
    fade in), or [(t, shown), ...] switches, e.g. [(0, True), (9.5, False), (21, True)]."""
    if baffles_at is None:
        return None
    if isinstance(baffles_at, (int, float)):
        return [(0.0, False), (float(baffles_at), True)]
    return sorted((float(t), bool(on)) for t, on in baffles_at)

def baffles_k(state, t):
    """0 = no baffles, 1 = baffles in place, at time t (fades over BAFFLE_FADE at each switch)."""
    ev = state.get("baffles")
    if not ev:
        return 1.0
    k = 1.0 if ev[0][1] else 0.0
    for te, on in ev[1:]:
        if te > t:
            break
        u = min(1.0, max(0.0, (t - te) / BAFFLE_FADE))
        k = u if on else 1 - u
    return k

BAFFLES_TXT = ("Baffles: zig-zag across the tubes", "Baffles: zig-zag across the tubes")
NO_BAFFLES_TXT = ("No baffles: straight along the tubes, slow", "No baffles: straight along the tubes, slow")

def build(size, fouling, mode, flip_at, foul_at=None, temps=None, duration=30.0, baffles_at=None,
          clean_at=None, kettle=None):
    """kettle: EP05, dict(vent_at, weir_at) times (s) for the status lines; builds the kettle
    reboiler with boiling (no baffles, no fouling, no temperatures). None = EP01–EP04 unchanged.
    temps: dict(hot_in, cold_in, outlets=[(t, hot out, cold out), ...]) for the nozzle labels.
    baffles_at: see baffle_events (None = baffles always there, as before).
    clean_at: EP04, with foul_at: the tube-side deposit clears from this time (s) and the status
    line names the tube side instead of U (None = EP01–EP03 unchanged)."""
    # everything is laid out from the render size, so text and particles look the same at any size
    w, h = size[0] * SUPERSAMPLE, size[1] * SUPERSAMPLE
    p = pv.Plotter(off_screen=True, window_size=(w, h))
    p.set_background(rgb(BG))
    if SUPERSAMPLE == 1:              # the 2x render + downscale already does the anti-aliasing
        try:
            p.enable_anti_aliasing("ssaa")
        except Exception:
            pass
    if kettle is not None:
        return _build_kettle_scene(p, w, h, duration, kettle)
    bold = baffle_events(baffles_at) is not None
    if bold and DEPTH_PEEL:
        try:                          # correct see-through ordering of plates, tubes and shell
            p.enable_depth_peeling()
        except Exception:
            pass
    setup_look(p, depth_peeling=bold and DEPTH_PEEL)
    ex = Exchanger(p, fouling=fouling, deposit=fouling or foul_at is not None, bold_baffles=bold)
    flow = Flow(p, ex.tubes, point_size=max(4, round(12 * h / PANEL_H)), bold=bold)
    fs = max(12, int(h / 40))
    # one label set per (flow direction, temperatures shown); frame_at shows the right one
    temp_sets = {None} if not temps else {(temps["hot_in"], h, temps["cold_in"], c)
                                          for _, h, c in temps["outlets"]}
    labels = {(ctr, ts): _labels(p, ex.ends, counter=ctr, size=fs, temps=ts)
              for ctr in (False, True) for ts in temp_sets}
    add_title(p, "IN THE PLANT", w, h)
    caption = p.add_text("", position=(int(w * 0.05), int(h * 0.05)), font_size=int(fs * 0.525),
                         color=rgb(GREY))    # 30% smaller than the old 0.75
    status = note = None
    unicode_ok = False
    if fouling or foul_at is not None:
        # fouling episodes: the caption becomes a clean / fouled status line with U, plus a note
        caption.SetVisibility(False)
        status = p.add_text("", position=(int(w * 0.05), int(h * 0.075)), font_size=int(fs * 0.75),
                            color=rgb(WHITE))
        note = p.add_text(EXAGGERATED_TXT, position=(int(w * 0.05), int(h * 0.04)),
                          font_size=int(fs * 0.45), color=rgb(GREY))
        unicode_ok = _font_file(status, bold=True)
        _font_file(note, bold=False)
        note.SetVisibility(False)
    bstatus = None
    if baffle_events(baffles_at) and status is None:
        # baffle episodes: the caption becomes a "no baffles / baffles" status line
        caption.SetVisibility(False)
        bstatus = p.add_text("", position=(int(w * 0.05), int(h * 0.06)), font_size=int(fs * 0.75),
                             color=rgb(WHITE))
        _font_file(bstatus, bold=True)
    place_camera(p, 0.0, duration)
    p.show(auto_close=False)          # off-screen: initialises the render window, opens nothing
    state = dict(p=p, ex=ex, flow=flow, labels=labels, caption=caption, temps=temps,
                 duration=duration, mode=mode, flip_at=flip_at,
                 fouling=fouling or foul_at is not None, foul_at=foul_at, status=status, note=note,
                 unicode_ok=unicode_ok, baffles=baffle_events(baffles_at), bstatus=bstatus,
                 clean_at=clean_at)
    return state

def _build_kettle_scene(p, w, h, duration, kettle):
    if DEPTH_PEEL:                    # see-through shell, liquid, tubes and weir in the right order
        try:                          # (off on the Linux robot: it drops every see-through part)
            p.enable_depth_peeling()
        except Exception:
            pass
    setup_look(p, depth_peeling=DEPTH_PEEL)
    ex = Exchanger(p, kettle=True)
    ps = max(4, round(12 * h / PANEL_H))
    flow = Flow(p, ex.tubes, point_size=ps, kettle=True)
    boil = Boil(p, ex.tubes, ps)
    fs = max(12, int(h / 40))
    _kettle_labels(p, ex.ends, fs)
    add_title(p, "IN THE PLANT", w, h)
    kstatus = p.add_text("", position=(int(w * 0.05), int(h * 0.06)), font_size=int(fs * 0.75),
                         color=rgb(WHITE))
    _font_file(kstatus, bold=True)
    place_camera(p, 0.0, duration, kettle=True)
    p.show(auto_close=False)
    return dict(p=p, ex=ex, flow=flow, boil=boil, kettle=dict(kettle), kstatus=kstatus,
                duration=duration, mode="counter", flip_at=None, temps=None, fouling=False,
                foul_at=None, baffles=None)

def _font_file(actor, bold):
    """Use a TrueType font that has ≈ and − (VTK's built-in font may not); False if none found."""
    for f in FONT_FILES[bold]:
        if Path(f).exists():
            tp = actor.GetTextProperty()
            tp.SetFontFamily(4)          # VTK_FONT_FILE
            tp.SetFontFile(f)
            return True
    return False

def status_at(state, t):
    """(text, colour, fouled) for the clean / fouled status line at time t."""
    if state.get("clean_at") is not None:          # EP04: dirty fluid → deposit → cleaned
        if t >= state["clean_at"]:
            return TUBE_CLEAN_TXT, WHITE, False
        if t >= state["foul_at"]:
            return TUBE_FOULED_TXT, DEPOSIT_TXT, True
        return TUBE_DIRTY_TXT, WHITE, False
    fouled = state["foul_at"] is None or t >= state["foul_at"]
    text = (FOULED_TXT if fouled else CLEAN_TXT)[0 if state["unicode_ok"] else 1]
    return text, (DEPOSIT_TXT if fouled else WHITE), fouled

def caption_text(state, t):
    if not state["fouling"]:
        return "Shell-and-tube exchanger"
    # with --foul-at the label switches when the fade starts, so it names what the viewer sees happen
    fouled = state["foul_at"] is None or t >= state["foul_at"]
    return "Shell-and-tube exchanger · " + ("fouled tubes" if fouled else "clean tubes")

def counter_at(state, t):
    if state["flip_at"] is not None:
        return t >= state["flip_at"]
    return state["mode"] == "counter"

def place_camera(p, t, duration=30.0, kettle=False):
    # three-quarter view from the front: one slow, eased swing across the whole video, starting
    # flatter (closest to the 2D drawing) and turning to show more depth by the end
    u = min(max(t / duration, 0.0), 1.0) if duration > 0 else 0.0
    az = math.radians(-35 + 18 * math.cos(math.pi * u))
    el = math.radians(24)
    dist = 18.5          # far enough that both heads and all four nozzle labels stay in the 960 px panel
    fx, fz = (0.0, 0.0)
    if kettle:           # EP05: the kettle reaches further right and higher (vapour nozzle)
        dist, fx, fz = 20.0, 0.5, 0.6
    p.camera.position = (fx + dist * math.cos(el) * math.sin(az), -dist * math.cos(el) * math.cos(az),
                         fz + dist * math.sin(el))
    p.camera.focal_point = (fx, 0, fz)
    p.camera.up = (0, 0, 1)

def frame_at(state, t, dt):
    if state.get("kettle") is not None:       # EP05: steady boiling, status line per scene
        state["flow"].step(dt, 1, 0.0)
        state["boil"].step(dt)
        state["kstatus"].SetInput(kettle_status(state["kettle"], t))
        place_camera(state["p"], t, state["duration"], kettle=True)
        state["p"].render()
        return state["p"].screenshot(return_img=True)
    ctr, ts = counter_at(state, t), temps_at(state, t)
    for key, actors in state["labels"].items():
        _set_visible(actors, key == (ctr, ts))
    bk = baffles_k(state, t)
    state["flow"].step(dt, 1 if ctr else -1, bk)
    state["ex"].set_fouling(fouling_at(state, t))
    if state["baffles"]:
        state["ex"].set_baffles(bk)
    if state.get("bstatus") is not None:
        # the line names the state being shown: switches as soon as the fade passes half way
        state["bstatus"].SetInput((BAFFLES_TXT if bk >= 0.5 else NO_BAFFLES_TXT)[0])
        state["bstatus"].GetTextProperty().SetColor(rgb(WHITE if bk >= 0.5 else COLD_LABEL))
    state["caption"].SetInput(caption_text(state, t))
    if state["status"] is not None:
        text, col, fouled = status_at(state, t)
        state["status"].SetInput(text)
        state["status"].GetTextProperty().SetColor(rgb(col))
        state["note"].SetVisibility(fouled)
    place_camera(state["p"], t, state["duration"])
    state["p"].render()
    return state["p"].screenshot(return_img=True)


# ── output ───────────────────────────────────────────────────────────────────
def render_video(out, duration, size=(PANEL_W, PANEL_H), fps=FPS, fouling=False,
                 mode="counter", flip_at=None, foul_at=None, temps=None, baffles_at=None,
                 clean_at=None, kettle=None):
    state = build(size, fouling, mode, flip_at, foul_at, temps, duration, baffles_at, clean_at, kettle)
    n = int(math.ceil(duration * fps))
    first = frame_at(state, 0.0, 0.0)
    fh, fw = first.shape[:2]
    cmd = [FFMPEG, "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
           "-s", f"{fw}x{fh}", "-r", str(fps), "-i", "-",
           "-vf", f"scale={size[0]}:{size[1]}:flags=lanczos", "-c:v", "libx264", "-pix_fmt", "yuv420p",
           "-preset", "medium", "-crf", "18", str(out)]
    ff = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    ff.stdin.write(np.ascontiguousarray(first[:, :, :3]).tobytes())
    for i in range(1, n):
        img = frame_at(state, i / fps, 1 / fps)
        ff.stdin.write(np.ascontiguousarray(img[:, :, :3]).tobytes())
        if i % (fps * 10) == 0:
            print(f"    3D: {i / fps:.0f}/{duration:.0f}s")
    ff.stdin.close()
    if ff.wait() != 0:
        sys.exit("  3D panel: ffmpeg failed")
    state["p"].close()
    print(f"  3D panel: {out}")
    return Path(out)

def render_still(out, t, size=(PANEL_W, PANEL_H), fouling=False, mode="counter", flip_at=None,
                 foul_at=None, temps=None, duration=30.0, baffles_at=None, kettle=None):
    """duration: length of the video this still stands for (sets where the camera swing is)."""
    from PIL import Image
    state = build(size, fouling, mode, flip_at, foul_at, temps, duration, baffles_at, kettle=kettle)
    # run the particles up to t so the still looks like the video at that moment
    steps = int(t * 10)
    for i in range(steps):
        if kettle is not None:
            state["flow"].step(0.1, 1, 0.0)
            state["boil"].step(0.1)
            continue
        state["flow"].step(0.1, 1 if counter_at(state, t) else -1, baffles_k(state, i * 0.1))
    img = frame_at(state, t, 0.0)
    Image.fromarray(img[:, :, :3]).resize(size, Image.LANCZOS).save(out)
    state["p"].close()
    print(f"  3D still: {out}")
    return Path(out)

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", required=True)
    ap.add_argument("--duration", type=float, default=10.0)
    ap.add_argument("--still", type=float, help="render one PNG at this time (s) instead of a video")
    ap.add_argument("--mode", choices=("counter", "parallel"), default="counter")
    ap.add_argument("--flip-at", type=float, help="start parallel, switch to countercurrent at this time (s)")
    ap.add_argument("--fouling", action="store_true", help="show fouled (brown) tubes")
    ap.add_argument("--foul-at", type=float,
                    help=f"clean tubes until this time (s), then fade to fouled over {FOUL_FADE:g} s")
    ap.add_argument("--baffles-at", type=float,
                    help=f"no baffles (straight, slow shell flow) until this time (s), then they fade "
                         f"in over {BAFFLE_FADE:g} s and the flow zig-zags")
    ap.add_argument("--kettle", action="store_true", help="EP05 kettle reboiler, boiling")
    ap.add_argument("--draft", action="store_true", help="half size, 15 fps — layout check")
    a = ap.parse_args()
    size = (PANEL_W // 2, PANEL_H // 2) if a.draft else (PANEL_W, PANEL_H)
    kettle = {} if a.kettle else None
    if a.still is not None:
        render_still(a.out, a.still, size, a.fouling, a.mode, a.flip_at, a.foul_at,
                     duration=a.duration, baffles_at=a.baffles_at, kettle=kettle)
    else:
        render_video(a.out, a.duration, size, 15 if a.draft else FPS, a.fouling, a.mode, a.flip_at,
                     a.foul_at, baffles_at=a.baffles_at, kettle=kettle)

if __name__ == "__main__":
    main()
