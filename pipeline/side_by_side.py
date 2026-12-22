"""
LearnWithAvisha · widescreen side-by-side: 2D episode on the left, 3D exchanger on the right

Takes a finished vertical episode (1080x1920, captions burned in, with audio) and builds a
1920x1080 version split into two equal halves with a thin partition between them:
  left  (960x1080)  "ON PAPER" — the 2D episode (576x1024) centred below a 56 px title band
  right (960x1080)  "IN THE PLANT" — the 3D shell-and-tube panel (hx3d.py, PyVista)
Audio and captions come from the 2D episode unchanged; the 3D panel is rendered to the
same length.

Run from the learnwithavisha folder, after the episode pipeline:
    .venv/bin/python3 pipeline/side_by_side.py out/lwa_s1e02_the_fouling_problem_captioned.mp4 --foul-at 17.7 --title-from 7.1
    .venv/bin/python3 pipeline/side_by_side.py out/lwa_s1e01_the_flip_captioned.mp4
    (episodes with wide_settings() in their pipeline supply the title time, flip/fouling time
     and label temperatures from their scene plan; flags given here override them)
    .venv/bin/python3 pipeline/side_by_side.py <video> --draft      # quick layout check

Output: out/<episode>_wide.mp4  (1920x1080, 30 fps, H.264 + AAC)
Everything here is free and offline: PyVista + ffmpeg.
"""

import argparse, re, subprocess, sys
from pathlib import Path

import hx3d

FRAME_W, FRAME_H = 1920, 1080
HALF_W = FRAME_W // 2               # two equal halves
LEFT_TOP = 56                       # band above the 2D for ON PAPER, clear of the 2D's own headings
LEFT_H = FRAME_H - LEFT_TOP         # 2D episode (1080x1920) scaled to 576x1024 below the band
LEFT_W = round(LEFT_H * 1080 / 1920 / 2) * 2
LEFT_X = (HALF_W - LEFT_W) // 2     # centred in the left half
LEFT_BG = "0x%02x%02x%02x" % hx3d.BG   # same oat as the 3D side and the 2D episode itself
RIGHT_X = HALF_W
RIGHT_W, RIGHT_H = hx3d.PANEL_W, hx3d.PANEL_H
assert (RIGHT_W, RIGHT_H) == (HALF_W, FRAME_H), "hx3d.PANEL_W/H must fill the right half"
DIVIDER_W, DIVIDER_COLOUR = 3, "0x%02X%02X%02X" % hx3d.pal.CARD_EDGE   # vertical partition centred on x = 960
TITLE_FADE = 0.5                            # ON PAPER fades in over this long (s)
TITLE_RAISE, TITLE_SCALE = 20, 0.9          # ON PAPER sits 20 px higher, 10% smaller than IN THE PLANT
PANEL_FADE = 0.0                            # 3D panel fade-in (s); 0 = visible from the first frame,
                                            # so a paused video / thumbnail shows both halves
POSTER_AT = 5.0                             # wide poster frame (s): both 2D and 3D on screen

def duration_of(video):
    ffprobe = str(Path(hx3d.FFMPEG).with_name("ffprobe"))
    r = subprocess.run([ffprobe, "-v", "error", "-show_entries", "format=duration",
                        "-of", "default=nw=1:nk=1", str(video)], capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit(f"  could not read the length of {video}:\n{r.stderr[-400:]}")
    return float(r.stdout.strip())

def compose(left, right, title, out, duration, title_from=0.0):
    """left: 2D episode, right: 3D panel, title: transparent ON PAPER png for the left half,
    shown from title_from (s) — after the 2D's own title scene, so the two never overlap."""
    panel_fade = f",fade=t=in:st=0:d={PANEL_FADE}:color={LEFT_BG}" if PANEL_FADE > 0 else ""
    vf = (f"color=c={LEFT_BG}:s={FRAME_W}x{FRAME_H}:r={hx3d.FPS}:d={duration:.3f}[bg];"
          f"[0:v]scale={LEFT_W}:{LEFT_H}:flags=lanczos,setsar=1[l];"
          f"[1:v]scale={RIGHT_W}:{RIGHT_H},setsar=1{panel_fade}[r];"
          f"[2:v]format=rgba,fade=t=in:st={title_from:.3f}:d={TITLE_FADE}:alpha=1[title];"
          f"[bg][l]overlay={LEFT_X}:{LEFT_TOP}[t1];"
          f"[t1][r]overlay={RIGHT_X}:0:shortest=1[t2];"
          f"[t2][title]overlay=0:0[t3];"     # on top of the 2D, same place as IN THE PLANT
          f"[t3]drawbox=x={HALF_W - DIVIDER_W // 2}:y=0:w={DIVIDER_W}:h={FRAME_H}"
          f":color={DIVIDER_COLOUR}:t=fill,format=yuv420p[v]")
    cmd = [hx3d.FFMPEG, "-y", "-loglevel", "error", "-i", str(left), "-i", str(right),
           "-loop", "1", "-t", f"{duration:.3f}", "-i", str(title),
           "-filter_complex", vf, "-map", "[v]", "-map", "0:a?",
           "-c:v", "libx264", "-crf", "20", "-preset", "medium",
           "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", str(out)]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit(f"  side-by-side failed:\n{r.stderr[-800:]}")
    return Path(out)

def make_wide(video, fouling=False, mode="counter", flip_at=None, draft=False, foul_at=None,
              title_from=0.0, temps=None, baffles_at=None, clean_at=None, kettle=None):
    """foul_at: 3D tubes start clean and fade to fouled from this time (s); implies fouling.
    title_from: when ON PAPER appears (the end of the 2D's title scene).
    temps: dict(hot_in, cold_in, outlets=[(t, hot out, cold out)]) for the 3D nozzle labels,
    taken from what the 2D shows (see outlet_timeline in the episode pipeline).
    baffles_at: 3D baffles shown / hidden over time (see hx3d.baffle_events); None = always there.
    clean_at: EP04, with foul_at: the tube-side deposit clears from this time (see hx3d.build)."""
    video = Path(video)
    dur = duration_of(video)
    stem = video.stem.removesuffix("_captioned").removesuffix("_master")
    panel = video.with_name(f"{stem}_3d{'_draft' if draft else ''}.mp4")
    out = video.with_name(f"{stem}_wide{'_draft' if draft else ''}.mp4")
    title = video.with_name(f"{stem}_on_paper_title.png")
    print(f"  3D panel for {video.name} ({dur:.1f}s)…")
    size = (RIGHT_W // 2, RIGHT_H // 2) if draft else (RIGHT_W, RIGHT_H)
    hx3d.render_video(panel, dur, size, 15 if draft else hx3d.FPS, fouling, mode, flip_at, foul_at,
                      temps, baffles_at=baffles_at, clean_at=clean_at, kettle=kettle)
    hx3d.render_title_png("ON PAPER", title, (HALF_W, FRAME_H), TITLE_RAISE, TITLE_SCALE)
    compose(video, panel, title, out, dur, title_from)
    print(f"  wide: {out}")
    wide_poster(out, min(POSTER_AT, dur / 2))
    return out

def wide_poster(wide, at):
    """Still frame of the wide video (both halves visible) for the site and shared links."""
    poster = Path(wide).with_name(f"{Path(wide).stem}_poster.jpg")
    r = subprocess.run([hx3d.FFMPEG, "-y", "-loglevel", "error", "-ss", f"{at:.2f}", "-i", str(wide),
                        "-frames:v", "1", "-q:v", "2", str(poster)], capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit(f"  wide poster failed:\n{r.stderr[-400:]}")
    print(f"  wide poster: {poster} (t={at:.1f}s)")
    return poster

def episode_settings(video):
    """make_wide() arguments from the episode pipeline whose EP_SLUG matches the video, if it
    has wide_settings() (title timing, flip/fouling time and label temperatures from its plan)."""
    stem = Path(video).stem.removesuffix("_captioned").removesuffix("_master")
    for src in sorted(Path(__file__).parent.glob("ep*_v2_pipeline.py")):
        if re.search(rf'^EP_SLUG\s*=\s*"{re.escape(stem)}"', src.read_text(), re.M):
            mod = __import__(src.stem)
            return mod.wide_settings if hasattr(mod, "wide_settings") else None
    return None

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("video", help="finished vertical episode (the _captioned.mp4)")
    ap.add_argument("--mode", choices=("counter", "parallel"), default="counter")
    ap.add_argument("--flip-at", type=float, help="3D starts parallel, flips to countercurrent at this time (s)")
    ap.add_argument("--fouling", action="store_true", help="show fouled (brown) tubes")
    ap.add_argument("--foul-at", type=float,
                    help="3D tubes clean until this time (s), then fade to fouled over hx3d.FOUL_FADE s")
    ap.add_argument("--title-from", type=float,
                    help="show ON PAPER from this time (s): the end of the 2D's title scene")
    ap.add_argument("--draft", action="store_true", help="half-size 3D at 15 fps — layout check")
    a = ap.parse_args()
    # the episode's own plan fills in what the command line leaves out
    settings = episode_settings(a.video)
    kw = settings(flip_at=a.flip_at) if settings else {}
    if a.foul_at is not None: kw["foul_at"] = a.foul_at
    if a.title_from is not None: kw["title_from"] = a.title_from
    if settings is None: kw.update(mode=a.mode, flip_at=a.flip_at)
    print(f"  settings: { {k: v for k, v in kw.items() if k != 'temps'} }"
          + (f" · labels {kw['temps']['outlets']}" if kw.get("temps") else ""))
    make_wide(a.video, fouling=a.fouling, draft=a.draft, **kw)

if __name__ == "__main__":
    main()
