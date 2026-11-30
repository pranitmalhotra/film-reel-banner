#!/usr/bin/env python3
"""reel.py - turn a movie into a film-reel X/Twitter banner that advances daily.

Every banner shows K frames on a strip of 35mm-style film. Each day the reel
advances by K-1 frames, so yesterday's last frame is today's first.

Made for public-domain films, or films you have the rights to share. What you post
is your responsibility.

Requires: ffmpeg + ffprobe on PATH, Python 3.9+, Pillow, numpy.

Subcommands (run `reel.py <cmd> -h` for options):
  find     [FOLDER]         list video files (default ~/Downloads), newest first
  init     VIDEO REEL_DIR   probe the video, pick pacing from its aspect ratio, write reel.json
  build    REEL_DIR         analyze -> select -> extract -> render -> verify
  analyze / select / extract / render / verify   individual build stages
  next     REEL_DIR         JSON: which banner to post now (or why not)
  mark-posted REEL_DIR --day N   record a successful upload
  mark-failed REEL_DIR --day N --reason R   record a failed or unconfirmed upload
  status   REEL_DIR         progress summary
  b64      REEL_DIR --day N    base64 chunks of a banner (for JS upload fallback)

All output that a caller needs to parse is a single JSON object on stdout.
"""
from __future__ import annotations

import argparse
import base64
import datetime as dt
import json
import math
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

# Imaging libraries are only needed to build banners. The daily commands
# (next / mark-posted / status / b64) run on plain Python, so the reel folder
# works on any machine that can reach it.
try:
    import numpy as np
    from PIL import Image, ImageDraw, ImageFilter, ImageFont
    HAVE_IMAGING = True
except ImportError:  # pragma: no cover
    HAVE_IMAGING = False

BANNER_W, BANNER_H = 1500, 500
CONFIG = "reel.json"
STATE = "state.json"
LOG = "log.jsonl"
SCHEMA = 1


# ----------------------------------------------------------------- helpers

def die(msg: str, code: int = 1):
    print(json.dumps({"ok": False, "error": msg}))
    sys.exit(code)


def out(obj: dict):
    obj.setdefault("ok", True)
    print(json.dumps(obj, indent=2))


def need_imaging():
    if not HAVE_IMAGING:
        die("this step needs Pillow and numpy: pip install pillow numpy "
            "(add --break-system-packages on some Linux systems)")


def need_tools():
    need_imaging()
    for t in ("ffmpeg", "ffprobe"):
        if not shutil.which(t):
            die(f"{t} not found on PATH. Install ffmpeg (brew install ffmpeg / apt install ffmpeg / winget install ffmpeg).")


def load_json(p: Path, default=None):
    if not p.exists():
        if default is not None:
            return default
        die(f"missing {p}. Run `reel.py init` first.")
    return json.loads(p.read_text())


def save_json(p: Path, obj):
    tmp = p.with_suffix(p.suffix + ".tmp")
    tmp.write_text(json.dumps(obj, indent=2))
    tmp.replace(p)  # atomic: a crash never leaves half-written state


def tc(seconds: float) -> str:
    s = int(round(seconds))
    return f"{s // 3600:02d}:{s % 3600 // 60:02d}:{s % 60:02d}"


def slugify(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-") or "reel"


def font(size: int):
    for name in ("DejaVuSansMono-Bold.ttf", "DejaVuSansMono.ttf", "Menlo.ttc",
                 "Consolas.ttf", "Courier New Bold.ttf", "cour.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    try:
        return ImageFont.load_default(size=size)  # Pillow >= 10.1
    except TypeError:
        return ImageFont.load_default()


def run(cmd: list[str], **kw) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, capture_output=True, text=True, **kw)


# ----------------------------------------------------------------- init

def probe(video: Path) -> dict:
    r = run(["ffprobe", "-v", "error", "-select_streams", "v:0",
             "-show_entries", "stream=width,height,r_frame_rate,sample_aspect_ratio:format=duration",
             "-of", "json", str(video)])
    if r.returncode != 0:
        die(f"ffprobe could not read the video: {r.stderr.strip()[:400]}")
    j = json.loads(r.stdout)
    st = j["streams"][0]
    num, den = st.get("r_frame_rate", "24/1").split("/")
    sar = st.get("sample_aspect_ratio", "1:1")
    try:
        sn, sd = (int(x) for x in sar.split(":"))
        sar_f = sn / sd if sn and sd else 1.0
    except ValueError:
        sar_f = 1.0
    return {"width": int(st["width"]), "height": int(st["height"]),
            "fps": float(num) / float(den or 1), "sar": sar_f,
            "duration": float(j["format"]["duration"])}


def detect_crop(video: Path, duration: float) -> dict | None:
    """Find letterbox/pillarbox bars by sampling cropdetect across the film."""
    crops = []
    for frac in (0.15, 0.3, 0.45, 0.6, 0.75):
        r = run(["ffmpeg", "-hide_banner", "-ss", f"{duration * frac:.2f}", "-i", str(video),
                 "-t", "4", "-vf", "cropdetect=limit=24:round=2:reset=0", "-an", "-f", "null", "-"])
        m = re.findall(r"crop=(\d+):(\d+):(\d+):(\d+)", r.stderr)
        if m:
            crops.append(tuple(int(v) for v in m[-1]))
    if not crops:
        return None
    # Largest box wins: a dark scene can make cropdetect over-crop, never under-crop.
    w = max(c[0] for c in crops)
    h = max(c[1] for c in crops)
    x = min(c[2] for c in crops)
    y = min(c[3] for c in crops)
    return {"w": w, "h": h, "x": x, "y": y}


def cmd_init(a):
    need_tools()
    video = Path(a.video).expanduser().resolve()
    if not video.exists():
        die(f"video not found: {video}")
    reel = Path(a.reel_dir).expanduser().resolve()
    reel.mkdir(parents=True, exist_ok=True)
    if (reel / CONFIG).exists() and not a.force:
        die(f"{reel / CONFIG} already exists. Pass --force to re-initialise (this resets progress).")

    info = probe(video)
    crop = None if a.no_crop else detect_crop(video, info["duration"])
    if crop and crop["w"] >= info["width"] - 4 and crop["h"] >= info["height"] - 4:
        crop = None
    cw = crop["w"] if crop else info["width"]
    ch = crop["h"] if crop else info["height"]
    aspect = cw * info["sar"] / ch

    start = a.skip_start
    end = info["duration"] - a.skip_end
    if end - start < 60:
        die("less than 60s of film left after --skip-start/--skip-end")

    # Pacing is automatic. The overrides exist for people running the script by hand.
    k = a.frames_per_banner or auto_k(aspect)
    if not 2 <= k <= 8:
        die("--frames-per-banner must be between 2 and 8")
    days = a.days or auto_days(end - start, k)
    if days < 2:
        die("--days must be at least 2")
    # The last day is an epilogue (final frame + THE END), so frames cover days-1 windows.
    total_frames = (days - 1) * (k - 1) + 1
    if total_frames > (end - start) / 0.75:
        die(f"{days} days x {k - 1} new frames/day = {total_frames} frames, more than the film can "
            f"supply distinctly. Use fewer --days or fewer --frames-per-banner.")

    cfg = {
        "schema": SCHEMA,
        "title": a.title or video.stem,
        "video": str(video),
        "video_info": info,
        "crop": crop,
        "aspect": round(aspect, 4),
        "frames_per_banner": k,
        "days": days,
        "total_frames": total_frames,
        "skip_start": start,
        "skip_end": a.skip_end,
        "label": not a.no_label,
        "look": a.look,
        "edge_text": a.edge_text or slugify(a.title or video.stem).upper().replace("-", " "),
        "created": dt.datetime.now().isoformat(timespec="seconds"),
    }
    save_json(reel / CONFIG, cfg)
    save_json(reel / STATE, {"schema": SCHEMA, "last_posted_day": 0, "last_posted_at": None})
    # Ship the tool with the data: a scheduled run on another machine or session
    # can always run `python3 <reel>/reel.py next <reel>` without the skill installed.
    shutil.copy2(Path(__file__).resolve(), reel / "reel.py")
    out({"reel_dir": str(reel), "title": cfg["title"], "duration": tc(info["duration"]),
         "aspect": cfg["aspect"], "letterbox_crop": crop, "frames_per_banner": k,
         "days": days, "total_frames": total_frames, "look": a.look,
         "seconds_between_frames": round((end - start) / total_frames, 1),
         "last_day_if_posted_daily_from_today":
             (dt.date.today() + dt.timedelta(days=days - 1)).isoformat(),
         "summary": f"{cfg['aspect']:.2f}:1 film -> {k} frames per banner, {days} days, "
                    f"a new still every ~{round((end - start) / total_frames)}s of film"})


# ----------------------------------------------------------------- find

VIDEO_EXTS = {".mp4", ".mkv", ".mov", ".m4v", ".avi", ".webm", ".ts", ".m2ts", ".wmv", ".mpg", ".mpeg"}


def cmd_find(a):
    """List video files in a folder (default ~/Downloads), newest first."""
    need_tools()
    root = Path(a.folder).expanduser()
    if not root.is_dir():
        die(f"folder not found: {root}")
    found = []
    base_depth = len(root.parts)
    for dirpath, dirnames, filenames in os.walk(root):
        if len(Path(dirpath).parts) - base_depth >= a.depth:
            dirnames[:] = []
        dirnames[:] = [d for d in dirnames if not d.startswith(".")]
        for name in filenames:
            p = Path(dirpath) / name
            if p.suffix.lower() not in VIDEO_EXTS or name.startswith("."):
                continue
            try:
                st = p.stat()
            except OSError:
                continue
            if st.st_size >= a.min_mb * 1024 * 1024:
                found.append((st.st_mtime, st.st_size, p))
    found.sort(reverse=True)
    items = []
    for mtime, size, p in found[: a.limit]:
        try:
            info = probe(p)
        except SystemExit:  # unreadable or partial file: skip it, keep listing
            continue
        items.append({"path": str(p), "name": p.name, "size_gb": round(size / 1e9, 2),
                      "duration": tc(info["duration"]),
                      "resolution": f"{info['width']}x{info['height']}",
                      "modified": dt.datetime.fromtimestamp(mtime).isoformat(timespec="minutes"),
                      "maybe_still_downloading": (time.time() - mtime) < 120})
    out({"folder": str(root), "videos": items,
         "note": "" if items else f"no video files over {a.min_mb} MB in {root}"})


# ----------------------------------------------------------------- analyze

THUMB_W, THUMB_H = 64, 36


def sample_video(video: Path, crop: dict | None, keyframes_only: bool, fps: float | None):
    """Decode tiny grayscale thumbnails + timestamps in a single ffmpeg pass."""
    vf = []
    if crop:
        vf.append(f"crop={crop['w']}:{crop['h']}:{crop['x']}:{crop['y']}")
    if fps:
        vf.append(f"fps={fps}")
    vf += [f"scale={THUMB_W}:{THUMB_H}:flags=area", "format=gray", "showinfo"]
    cmd = ["ffmpeg", "-hide_banner", "-nostats"]
    if keyframes_only:
        cmd += ["-skip_frame", "nokey"]
    cmd += ["-i", str(video), "-an", "-sn", "-vf", ",".join(vf)]
    # passthrough timing: without it ffmpeg duplicates frames to a constant rate and
    # the thumbnails no longer line up with the showinfo timestamps.
    p = subprocess.run(cmd + ["-fps_mode", "passthrough", "-f", "rawvideo", "-"], capture_output=True)
    if p.returncode != 0 and b"fps_mode" in p.stderr:  # ffmpeg < 5.1
        p = subprocess.run(cmd + ["-vsync", "0", "-f", "rawvideo", "-"], capture_output=True)
    if p.returncode != 0:
        die("ffmpeg failed while analysing: " + p.stderr.decode(errors="ignore")[-400:])
    times = [float(m) for m in re.findall(rb"pts_time:\s*([0-9.]+)", p.stderr)]
    n = len(p.stdout) // (THUMB_W * THUMB_H)
    frames = np.frombuffer(p.stdout[: n * THUMB_W * THUMB_H], dtype=np.uint8).reshape(n, THUMB_H, THUMB_W)
    n = min(n, len(times))
    return np.array(times[:n]), frames[:n].astype(np.float32)


def cmd_analyze(a):
    need_tools()
    reel = Path(a.reel_dir).resolve()
    cfg = load_json(reel / CONFIG)
    video = Path(cfg["video"])
    if not video.exists():
        die(f"video moved or deleted: {video}. Update 'video' in reel.json.")
    dur = cfg["video_info"]["duration"]

    times, frames = sample_video(video, cfg["crop"], keyframes_only=True, fps=None)
    mode = "keyframes"
    # Sparse keyframes (some web encodes use 10s GOPs) give too coarse a timeline.
    if len(times) < dur / 3:
        times, frames = sample_video(video, cfg["crop"], keyframes_only=False, fps=1.0)
        mode = "1fps"
    if len(times) < 10:
        die("could not sample enough frames from the video")

    luma = frames.mean(axis=(1, 2))
    contrast = frames.std(axis=(1, 2))
    # Edge energy as a cheap sharpness proxy (blurry/transition frames score low).
    gx = np.abs(np.diff(frames, axis=2)).mean(axis=(1, 2))
    gy = np.abs(np.diff(frames, axis=1)).mean(axis=(1, 2))
    sharp = gx + gy

    # Cut score: mean abs pixel diff + histogram distance to the previous sample.
    diff = np.zeros(len(frames))
    diff[1:] = np.abs(frames[1:] - frames[:-1]).mean(axis=(1, 2)) / 255.0
    hist = np.stack([np.histogram(f, bins=16, range=(0, 255))[0] for f in frames]).astype(np.float32)
    hist /= hist.sum(axis=1, keepdims=True)
    hd = np.zeros(len(frames))
    hd[1:] = 0.5 * np.abs(hist[1:] - hist[:-1]).sum(axis=1)
    score = 0.5 * diff + 0.5 * hd
    thr = max(0.12, float(np.median(score) + 3 * np.std(score[score < np.percentile(score, 90)])))
    cuts = [0] + [i for i in range(1, len(score)) if score[i] > thr]

    samples = [{"t": round(float(times[i]), 3), "luma": round(float(luma[i]), 1),
                "contrast": round(float(contrast[i]), 1), "sharp": round(float(sharp[i]), 2)}
               for i in range(len(times))]
    shots = []
    for j, s in enumerate(cuts):
        e = cuts[j + 1] if j + 1 < len(cuts) else len(times)
        shots.append({"start": float(times[s]), "end": float(times[e]) if e < len(times) else dur,
                      "first": s, "last": e - 1})
    save_json(reel / "analysis.json", {"mode": mode, "threshold": thr, "samples": samples, "shots": shots})
    out({"mode": mode, "samples": len(samples), "shots": len(shots), "cut_threshold": round(thr, 3)})


# ----------------------------------------------------------------- select

def cmd_select(a):
    need_imaging()
    reel = Path(a.reel_dir).resolve()
    cfg = load_json(reel / CONFIG)
    an = load_json(reel / "analysis.json")
    samples, shots = an["samples"], an["shots"]
    F = cfg["total_frames"]
    t0 = cfg["skip_start"]
    t1 = cfg["video_info"]["duration"] - cfg["skip_end"]
    seg = (t1 - t0) / F

    shot_of = {}
    for si, sh in enumerate(shots):
        for i in range(sh["first"], sh["last"] + 1):
            shot_of[i] = si

    picks, used_shots = [], set()
    for f in range(F):
        a0, a1 = t0 + f * seg, t0 + (f + 1) * seg
        cands = [i for i, s in enumerate(samples) if a0 <= s["t"] < a1]
        if not cands:  # segment shorter than sample spacing: nearest sample
            mid = (a0 + a1) / 2
            cands = [min(range(len(samples)), key=lambda i: abs(samples[i]["t"] - mid))]
        best, best_score = None, -1e9
        for i in cands:
            s = samples[i]
            sh = shots[shot_of.get(i, 0)]
            # How much of this shot falls inside the segment: long, held shots are the
            # "important" moments; one-second inserts rarely read well as a still.
            overlap = max(0.0, min(sh["end"], a1) - max(sh["start"], a0)) / seg
            shot_len = sh["end"] - sh["start"]
            centred = 1 - abs(((s["t"] - sh["start"]) / max(shot_len, 1e-6)) - 0.5) * 2
            dark = 1.0 if s["luma"] < 22 else 0.0       # fades, night-black frames
            flat = 1.0 if s["contrast"] < 8 else 0.0     # title cards, solid colour
            sc = (2.0 * overlap + 0.6 * centred + 0.02 * min(s["sharp"], 40)
                  - 3.0 * dark - 1.5 * flat
                  - (0.8 if shot_of.get(i) in used_shots else 0.0))
            if sc > best_score:
                best, best_score = i, sc
        used_shots.add(shot_of.get(best))
        picks.append({"index": f + 1, "t": samples[best]["t"], "luma": samples[best]["luma"],
                      "shot": shot_of.get(best)})

    # Guarantee strictly increasing timestamps (a frame must never go backwards).
    for j in range(1, len(picks)):
        if picks[j]["t"] <= picks[j - 1]["t"]:
            picks[j]["t"] = round(picks[j - 1]["t"] + 0.5, 3)
    save_json(reel / "selection.json", {"frames": picks})
    dark = sum(1 for p in picks if p["luma"] < 22)
    out({"frames": len(picks), "distinct_shots": len({p['shot'] for p in picks}),
         "dark_frames": dark, "avg_gap_s": round(seg, 1)})


# ----------------------------------------------------------------- extract

def frame_box(cfg) -> tuple[int, int]:
    lay = layout(cfg)
    return lay["cell_w"], lay["frame_h"]


def cmd_extract(a):
    need_tools()
    reel = Path(a.reel_dir).resolve()
    cfg = load_json(reel / CONFIG)
    sel = load_json(reel / "selection.json")
    video = Path(cfg["video"])
    fdir = reel / "frames"
    fdir.mkdir(exist_ok=True)
    w, h = frame_box(cfg)
    # Extract at 2x the display size so the renderer downsamples (sharper result).
    vf = []
    if cfg["crop"]:
        c = cfg["crop"]
        vf.append(f"crop={c['w']}:{c['h']}:{c['x']}:{c['y']}")
    vf.append(f"scale={w * 2}:{h * 2}:flags=lanczos,setsar=1")
    done = failed = 0
    for p in sel["frames"]:
        dst = fdir / f"{p['index']:05d}.jpg"
        if dst.exists() and not a.force:
            done += 1
            continue
        r = run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-ss", f"{p['t']:.3f}",
                 "-i", str(video), "-frames:v", "1", "-vf", ",".join(vf), "-q:v", "2", str(dst)])
        if r.returncode != 0 or not dst.exists():
            # Seeking past the last decodable frame: step back and retry once.
            r = run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-ss", f"{max(0, p['t'] - 2):.3f}",
                     "-i", str(video), "-frames:v", "1", "-vf", ",".join(vf), "-q:v", "2", str(dst)])
        if dst.exists():
            done += 1
        else:
            failed += 1
    if failed:
        die(f"{failed} frames failed to extract; check the video file")
    out({"frames_dir": str(fdir), "frames": done})


# ----------------------------------------------------------------- render

FILM = (22, 19, 17)          # film base, warm near-black
PERF = (226, 220, 205)       # backlit sprocket holes
EDGE = (214, 160, 52)        # amber edge-code text
BG_TOP, BG_BOT = (14, 13, 12), (6, 6, 6)


# Strip proportions follow 35mm still film: a 24 mm frame on a 35 mm wide strip.
BAND = 5.5 / 24        # sprocket band on each side, relative to the frame height
PERF_W, PERF_H = 1.981, 2.794   # sprocket hole, mm
PERF_PITCH = 4.75      # hole to hole along the film, mm
PERF_INSET = 2.01      # film edge to hole, mm (frame numbers are printed here)
PERF_RADIUS = 0.51
SUPERSAMPLE = 4        # holes are drawn large and scaled down for clean corners
GAP = 14               # space between frames
MAX_STRIP = BANNER_H * 0.72   # keep clear of X/Twitter's top/bottom crop and the avatar
MIN_FRAME_H = 175      # smaller frames turn to mush on a phone
TARGET_GAP_S = 20      # aim for one still per ~20 s of film
MIN_DAYS, MAX_DAYS = 7, 120
VERSION = "1.3.0"

# The "film" look is simulated: grain, halation, gate weave and density flicker are
# drawn by this script, not scanned from a print. "clean" shows the frames as they are.
LOOKS = ("film", "clean")
GRAIN_SIGMA = 9.0      # target grain strength (0-255 scale) in the mid-tones
LOOK_HELP = ("film: simulated grain, halation, gate weave and flicker (default); "
             "clean: frames as they are")


def fit(aspect: float, k: int) -> dict:
    """Geometry of k frames of the given aspect ratio on the 1500x500 banner."""
    sliver = 64
    cell_w = (BANNER_W - 2 * sliver - (k + 1) * GAP) / k
    frame_h = cell_w / aspect
    max_h = MAX_STRIP / (1 + 2 * BAND)
    if frame_h > max_h:  # tall frames (4:3 and squarer): cap height, widen the slivers
        frame_h = max_h
        cell_w = frame_h * aspect
        sliver = (BANNER_W - k * cell_w - (k + 1) * GAP) / 2
    band = max(30, round(frame_h * BAND))
    cell_w, frame_h = int(round(cell_w)), int(round(frame_h))
    strip_h = frame_h + 2 * band
    return {"k": k, "gap": GAP, "sliver": sliver, "cell_w": cell_w, "frame_h": frame_h,
            "band": band, "strip_h": strip_h, "strip_y": (BANNER_H - strip_h) // 2}


def auto_k(aspect: float) -> int:
    """Most frames per banner that still keep each frame readable.
    Scope (2.39:1) -> 3, 16:9 -> 4, 4:3 -> 5."""
    for k in (5, 4, 3):
        if fit(aspect, k)["frame_h"] >= MIN_FRAME_H:
            return k
    return 3


def auto_days(span_s: float, k: int) -> int:
    """Days needed for one still per TARGET_GAP_S, kept within a watchable run."""
    frames = span_s / TARGET_GAP_S
    days = math.ceil(max(frames - 1, 1) / (k - 1)) + 1  # +1: epilogue day
    return max(MIN_DAYS, min(MAX_DAYS, days))


def layout(cfg) -> dict:
    return fit(cfg["aspect"], cfg["frames_per_banner"])


def leader_cell(w, h, text, sub=""):
    im = Image.new("RGB", (w, h), (38, 36, 33))
    d = ImageDraw.Draw(im)
    cx, cy, r = w // 2, h // 2, int(min(w, h) * 0.36)
    d.ellipse([cx - r, cy - r, cx + r, cy + r], outline=(150, 145, 135), width=3)
    d.line([cx, cy - r - 8, cx, cy + r + 8], fill=(120, 116, 108), width=2)
    d.line([cx - r - 8, cy, cx + r + 8, cy], fill=(120, 116, 108), width=2)
    f = font(int(h * 0.22))
    tb = d.textbbox((0, 0), text, font=f)
    d.text((cx - (tb[2] - tb[0]) / 2, cy - (tb[3] - tb[1]) / 2 - tb[1]), text, font=f, fill=(235, 230, 220))
    if sub:
        fs = font(max(10, int(h * 0.08)))
        sb = d.textbbox((0, 0), sub, font=fs)
        d.text((cx - (sb[2] - sb[0]) / 2, h - (sb[3] - sb[1]) - 8), sub, font=fs, fill=(170, 165, 155))
    return im


def end_cell(w, h, text=True):
    im = Image.new("RGB", (w, h), (8, 8, 8))
    if not text:
        return im
    d = ImageDraw.Draw(im)
    f = font(int(h * 0.16))
    t = "THE END"
    tb = d.textbbox((0, 0), t, font=f)
    d.text(((w - (tb[2] - tb[0])) / 2, (h - (tb[3] - tb[1])) / 2 - tb[1]), t, font=f, fill=(225, 220, 210))
    return im


def load_frame(fdir: Path, idx: int, w: int, h: int, total: int):
    if idx < 1:
        return leader_cell(w, h, "START" if idx == 0 else str(min(9, -idx + 1)), "")
    if idx > total:
        return end_cell(w, h, text=(idx == total + 1))
    im = Image.open(fdir / f"{idx:05d}.jpg").convert("RGB")
    if im.size != (w, h):
        im = im.resize((w, h), Image.LANCZOS)
    return im


def grain_layer(rng, h: int, w: int, clump: float):
    """Unit-variance noise, blurred slightly so it clumps like grain."""
    n = rng.normal(0, 1, (h, w)).astype(np.float32)
    n = np.asarray(Image.fromarray(((n * 40) + 128).clip(0, 255).astype(np.uint8))
                   .filter(ImageFilter.GaussianBlur(clump))).astype(np.float32) - 128
    return n / (n.std() or 1)


def print_tone(a):
    """Gentle print-film response for colour frames: more contrast, warmer highlights,
    deeper and slightly cool shadows."""
    x = a / 255
    x = x + 0.55 * (x * x * (3 - 2 * x) - x)
    lum = x.mean(axis=2, keepdims=True)
    x = (x + lum ** 2 * np.array((0.035, 0.008, -0.04), np.float32)
         + (1 - lum) ** 3 * np.array((-0.012, 0.004, 0.016), np.float32))
    return np.clip(x * 255, 0, 255).astype(np.float32)


def draw_perforations(img, sy: int, strip_h: int, mm: float):
    """Two rows of sprocket holes running continuously along the film."""
    S = SUPERSAMPLE
    mask = Image.new("L", (BANNER_W * S, strip_h * S), 0)
    d = ImageDraw.Draw(mask)
    pitch, pw, ph, inset = (v * mm for v in (PERF_PITCH, PERF_W, PERF_H, PERF_INSET))
    for i in range(int(BANNER_W / pitch) + 2):
        px = i * pitch + 4
        for py in (inset, strip_h - inset - ph):
            d.rounded_rectangle([px * S, py * S, (px + pw) * S, (py + ph) * S],
                                radius=PERF_RADIUS * mm * S, fill=255)
    img.paste(PERF, (0, sy, BANNER_W, sy + strip_h),
              mask.resize((BANNER_W, strip_h), Image.LANCZOS))


def film_cell(im, idx: int):
    """Simulated 35mm print texture for one frame. Returns (image, (dx, dy) weave).

    Seeded by the frame index, not the day, so the overlap frame looks identical on
    both days it appears. Grain is topped up only to GRAIN_SIGMA, so a source that is
    already grainy (an old film scan) gets little or none added."""
    rng = np.random.default_rng(1000 + idx)
    a = np.asarray(im).astype(np.float32)
    h, w = a.shape[:2]
    mono = float(np.abs(a - a.mean(axis=2, keepdims=True)).mean()) < 4
    if not mono:
        a = print_tone(a)
    lum = a.mean(axis=2)

    # density flicker: each frame printed a touch lighter or darker
    a *= 1 + float(np.clip(rng.normal(0, 0.025), -0.05, 0.05))

    # halation: light scattered back through the base around bright highlights.
    # Colour stock glows red-orange; black-and-white glows neutral.
    hi = np.clip((lum - 200) / 55, 0, 1)
    if hi.any():
        glow = Image.fromarray((hi * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(max(2, h / 45)))
        glow = np.asarray(glow).astype(np.float32)[..., None] / 255
        tint = np.array((1.0, 1.0, 1.0) if mono else (1.0, 0.35, 0.12), np.float32)
        a += glow * tint * 38

    # grain: luminance-weighted (strongest in the mid-tones), slightly clumped so it
    # survives X/Twitter's JPEG re-encode instead of smearing away like per-pixel noise
    hp = lum - np.asarray(Image.fromarray(lum.clip(0, 255).astype(np.uint8))
                          .filter(ImageFilter.GaussianBlur(1.5))).astype(np.float32)
    existing = 1.4826 * float(np.median(np.abs(hp)))
    add = math.sqrt(max(GRAIN_SIGMA ** 2 - existing ** 2, 0.0))
    if add > 0.5:
        l = np.clip(lum / 255, 0, 1)
        a += (add * (0.35 + 2.6 * l * (1 - l)))[..., None] * grain_layer(rng, h, w, 0.6)[..., None]
        if not mono:
            # colour stock has grain in each dye layer, blue the coarsest; scaled with
            # `add` so an already-grainy source isn't piled on
            for c, strength in enumerate((4.0, 3.5, 6.0)):
                l = np.clip(a[..., c] / 255, 0, 1)
                a[..., c] += (strength * add / GRAIN_SIGMA * (0.35 + 2.6 * l * (1 - l))
                              * grain_layer(rng, h, w, 0.8))

    # gate weave: the frame sits a pixel or so off true in the gate
    dx, dy = (int(v) for v in np.clip(np.round(rng.normal(0, 0.8, 2)), -2, 2))
    return Image.fromarray(np.clip(a, 0, 255).astype(np.uint8)), (dx, dy)


def window(day: int, k: int) -> list[int]:
    """Frame indices (1-based) fully visible on a given day."""
    first = 1 + (day - 1) * (k - 1)
    return list(range(first, first + k))


def total_days(cfg) -> int:
    # +1: the epilogue day shows the final frame followed by THE END.
    return math.ceil((cfg["total_frames"] - 1) / (cfg["frames_per_banner"] - 1)) + 1


def render_banner(cfg, sel, fdir: Path, day: int) -> Image.Image:
    L = layout(cfg)
    k, gap, cw, fh = L["k"], L["gap"], L["cell_w"], L["frame_h"]
    total = cfg["total_frames"]
    D = total_days(cfg)

    # background: vertical gradient
    bg = np.linspace(0, 1, BANNER_H)[:, None, None]
    arr = (np.array(BG_TOP) * (1 - bg) + np.array(BG_BOT) * bg) * np.ones((BANNER_H, BANNER_W, 3))
    img = Image.fromarray(arr.astype(np.uint8))
    d = ImageDraw.Draw(img)

    sy = L["strip_y"]
    d.rectangle([0, sy, BANNER_W, sy + L["strip_h"]], fill=FILM)

    pitch = cw + gap
    x_first = L["sliver"] + gap  # left edge of the first fully visible frame
    idxs = window(day, k)
    cells = [idxs[0] - 1] + idxs + [idxs[-1] + 1]  # slivers either side
    fy = sy + L["band"]
    mm = fh / 24
    draw_perforations(img, sy, L["strip_h"], mm)
    ef = font(max(10, round(1.55 * mm)))
    title = cfg["edge_text"][:30]
    room = cw * 0.72     # from the title's start to just short of the next frame number
    if d.textlength(title, font=ef) > room:
        words = title.split()
        while len(words) > 1 and d.textlength(" ".join(words), font=ef) > room:
            words.pop()
        title = " ".join(words)
        while title and d.textlength(title, font=ef) > room:
            title = title[:-1]
    film = cfg.get("look", "film") == "film"

    for n, idx in enumerate(cells):
        x = int(round(x_first + (n - 1) * pitch))
        if x + cw < 0 or x > BANNER_W:
            continue
        cell = load_frame(fdir, idx, cw, fh, total)
        dx = dy = 0
        if film:
            cell, (dx, dy) = film_cell(cell, idx)
        # subtle rounded corners like a projector gate
        mask = Image.new("L", (cw, fh), 0)
        ImageDraw.Draw(mask).rounded_rectangle([0, 0, cw - 1, fh - 1], radius=max(3, fh // 40), fill=255)
        img.paste(cell, (x + dx, fy + dy), mask)

        # still-film edge print in the outer margins: frame number and title above,
        # frame number and its half-frame mark below
        if 1 <= idx <= total:
            top, bot = sy + 1, sy + L["strip_h"] - ef.size - 2
            d.text((x + cw * 0.08, top), f"{idx}", font=ef, fill=EDGE)
            d.text((x + cw * 0.30, top), title, font=ef, fill=EDGE)
            d.text((x + cw * 0.08, bot), f"\u25B8 {idx}", font=ef, fill=EDGE)
            d.text((x + cw * 0.58, bot), f"\u25B8 {idx}A", font=ef, fill=EDGE)

    # label above the strip, top-right (bottom-left is covered by the avatar on X/Twitter)
    if cfg.get("label", True):
        f1 = font(22)
        label = f"DAY {day:03d} / {D:03d}"
        lb = d.textbbox((0, 0), label, font=f1)
        lx = BANNER_W - (lb[2] - lb[0]) - 48
        ly = max(14, sy - (lb[3] - lb[1]) - 26)
        d.text((lx, ly), label, font=f1, fill=(205, 200, 190))

    # gentle vignette; the film look adds a faint grain to the base and surround too
    arr = np.asarray(img).astype(np.float32)
    yy, xx = np.mgrid[0:BANNER_H, 0:BANNER_W]
    v = 1 - 0.22 * (((xx - BANNER_W / 2) / (BANNER_W / 2)) ** 2 + ((yy - BANNER_H / 2) / (BANNER_H / 1.2)) ** 2)
    arr *= np.clip(v, 0.7, 1)[..., None]
    if film:
        rng = np.random.default_rng(day)
        arr += rng.normal(0, 2.5, arr.shape[:2])[..., None]
    return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8))


def save_banner(img: Image.Image, dst: Path, max_kb: int):
    q = 90
    while True:
        img.save(dst, "JPEG", quality=q, optimize=True, progressive=True, subsampling=0 if q >= 85 else 2)
        if dst.stat().st_size <= max_kb * 1024 or q <= 55:
            return q
        q -= 5


def cmd_render(a):
    need_imaging()
    reel = Path(a.reel_dir).resolve()
    cfg = load_json(reel / CONFIG)
    sel = load_json(reel / "selection.json")
    fdir = reel / "frames"
    bdir = reel / "banners"
    bdir.mkdir(exist_ok=True)
    force = a.force
    look = getattr(a, "look", None)
    if look and look != cfg.get("look", "film"):
        # switching looks keeps progress; every banner is redrawn so the run stays consistent
        cfg["look"] = look
        save_json(reel / CONFIG, cfg)
        force = True
    D = total_days(cfg)
    days = range(1, D + 1) if not a.day else [a.day]
    for day in days:
        dst = bdir / f"day-{day:04d}.jpg"
        if dst.exists() and not force and not a.day:
            continue
        save_banner(render_banner(cfg, sel, fdir, day), dst, a.max_kb)
    make_preview(reel, cfg)
    out({"banners_dir": str(bdir), "days": D, "preview": str(reel / "preview.jpg"),
         "look": cfg.get("look", "film")})


def make_preview(reel: Path, cfg, n: int | None = None):
    """Days 1-2 and the last two days stacked: continuity at the start, and a check
    that the end is the film's ending and not credits or a studio logo."""
    D = total_days(cfg)
    days = sorted({d for d in (1, 2, D - 1, D) if 1 <= d <= D})
    w, h = 1000, 333
    sheet = Image.new("RGB", (w, h * len(days) + 10 * (len(days) - 1)), (255, 255, 255))
    for i, d in enumerate(days):
        with Image.open(reel / "banners" / f"day-{d:04d}.jpg") as im:
            sheet.paste(im.resize((w, h), Image.LANCZOS), (0, i * (h + 10)))
    sheet.save(reel / "preview.jpg", quality=85)


# ----------------------------------------------------------------- verify

def cmd_verify(a):
    need_imaging()
    reel = Path(a.reel_dir).resolve()
    cfg = load_json(reel / CONFIG)
    sel = load_json(reel / "selection.json")
    problems = []
    F, k = cfg["total_frames"], cfg["frames_per_banner"]
    D = total_days(cfg)
    ts = [p["t"] for p in sel["frames"]]
    if len(ts) != F:
        problems.append(f"selection has {len(ts)} frames, expected {F}")
    if any(b <= a_ for a_, b in zip(ts, ts[1:])):
        problems.append("frame timestamps are not strictly increasing")
    missing = [i for i in range(1, F + 1) if not (reel / "frames" / f"{i:05d}.jpg").exists()]
    if missing:
        problems.append(f"{len(missing)} frame files missing (first: {missing[0]})")
    sizes = []
    for day in range(1, D + 1):
        p = reel / "banners" / f"day-{day:04d}.jpg"
        if not p.exists():
            problems.append(f"banner missing: {p.name}")
            continue
        with Image.open(p) as im:
            if im.size != (BANNER_W, BANNER_H):
                problems.append(f"{p.name} is {im.size}, expected {BANNER_W}x{BANNER_H}")
        sizes.append(p.stat().st_size)
        if p.stat().st_size > 2 * 1024 * 1024:
            problems.append(f"{p.name} is over X/Twitter's 2 MB header limit")
    # continuity: last frame of day d must be first frame of day d+1
    for day in range(1, D):
        if window(day, k)[-1] != window(day + 1, k)[0]:
            problems.append(f"continuity broken between day {day} and {day + 1}")
            break
    if window(D, k)[0] != F:
        problems.append("the epilogue day does not start on the final frame")
    out({"ok": not problems, "problems": problems, "days": D, "frames": F,
         "max_banner_kb": round(max(sizes) / 1024) if sizes else None})


# ----------------------------------------------------------------- build

def cmd_build(a):
    for fn in (cmd_analyze, cmd_select, cmd_extract):
        print(f"# {fn.__name__[4:]}", file=sys.stderr)
        fn(a)
    print("# render", file=sys.stderr)
    a.day = None
    cmd_render(a)
    print("# verify", file=sys.stderr)
    cmd_verify(a)


# ----------------------------------------------------------------- daily

def today(tz_offset_min: int | None):
    now = dt.datetime.now(dt.timezone.utc)
    if tz_offset_min is not None:
        now = now + dt.timedelta(minutes=tz_offset_min)
    else:
        now = now.astimezone()
    return now.date().isoformat()


STALL_DAYS = 2       # warn when no banner has gone up for this many days
STALL_FAILURES = 2   # ... or when the same day has failed this many times


def health(st: dict, tz_offset_min: int | None) -> dict:
    """Is the reel stalling? Scheduled runs report into a log nobody reads, so a
    signed-out browser could otherwise go unnoticed for weeks."""
    days_since = None
    if st.get("last_posted_date"):
        days_since = (dt.date.fromisoformat(today(tz_offset_min))
                      - dt.date.fromisoformat(st["last_posted_date"])).days
    f = st.get("failures") or {}
    warnings = []
    if f.get("count", 0) >= STALL_FAILURES:
        warnings.append(f"Day {f['day']} has failed {f['count']} times since {f['first_at'][:10]}"
                        f" (last reason: {f.get('reason') or 'not given'}).")
    if days_since is not None and days_since >= STALL_DAYS:
        warnings.append(f"No new banner for {days_since} days; X/Twitter still shows day {st['last_posted_day']}.")
    return {"days_since_last_post": days_since, "failed_attempts": f.get("count", 0),
            "warning": " ".join(warnings) or None}


def cmd_next(a):
    reel = Path(a.reel_dir).resolve()
    cfg = load_json(reel / CONFIG)
    st = load_json(reel / STATE)
    D = total_days(cfg)
    day = st["last_posted_day"] + 1
    if st["last_posted_day"] >= D:
        return out({"action": "finished", "days": D,
                    "message": "The whole film has played. Offer to start a new reel."})
    if st.get("last_posted_date") == today(a.tz_offset) and not a.allow_same_day:
        return out({"action": "skip", "reason": "already posted today",
                    "last_posted_day": st["last_posted_day"]})
    p = reel / "banners" / f"day-{day:04d}.jpg"
    if not p.exists():
        die(f"banner for day {day} is missing ({p}). Run `reel.py render {reel}`.")
    out({"action": "post", "day": day, "days": D, "banner": str(p),
         "bytes": p.stat().st_size, "frames": window(day, cfg["frames_per_banner"]),
         "title": cfg["title"], **health(st, a.tz_offset)})


def cmd_mark_posted(a):
    reel = Path(a.reel_dir).resolve()
    st = load_json(reel / STATE)
    expected = st["last_posted_day"] + 1
    if a.day != expected and not a.force:
        die(f"expected day {expected}, got {a.day}. Pass --force only if you are repairing state.")
    now = dt.datetime.now().astimezone()
    st.update({"last_posted_day": a.day, "last_posted_at": now.isoformat(timespec="seconds"),
               "last_posted_date": today(a.tz_offset)})
    st.pop("failures", None)
    save_json(reel / STATE, st)
    with open(reel / LOG, "a") as fh:
        fh.write(json.dumps({"day": a.day, "at": st["last_posted_at"], "note": a.note or ""}) + "\n")
    out({"last_posted_day": a.day})


def cmd_mark_failed(a):
    """Record a run that could not post or could not confirm the post. The day stays
    unposted; repeated failures turn into a warning from `next` and `status`."""
    reel = Path(a.reel_dir).resolve()
    st = load_json(reel / STATE)
    expected = st["last_posted_day"] + 1
    if a.day != expected:
        die(f"expected day {expected}, got {a.day}")
    now = dt.datetime.now().astimezone().isoformat(timespec="seconds")
    f = st.get("failures") or {}
    if f.get("day") != a.day:
        f = {"day": a.day, "count": 0, "first_at": now}
    f.update({"count": f["count"] + 1, "last_at": now, "reason": a.reason})
    st["failures"] = f
    save_json(reel / STATE, st)
    with open(reel / LOG, "a") as fh:
        fh.write(json.dumps({"day": a.day, "at": now, "failed": True, "reason": a.reason}) + "\n")
    out({"day": a.day, **health(st, a.tz_offset)})


def cmd_status(a):
    reel = Path(a.reel_dir).resolve()
    cfg = load_json(reel / CONFIG)
    st = load_json(reel / STATE)
    D = total_days(cfg)
    built = len(list((reel / "banners").glob("day-*.jpg"))) if (reel / "banners").exists() else 0
    out({"title": cfg["title"], "days": D, "banners_built": built,
         "last_posted_day": st["last_posted_day"], "last_posted_at": st.get("last_posted_at"),
         "remaining_days": D - st["last_posted_day"],
         "percent_played": round(100 * st["last_posted_day"] / D, 1),
         **health(st, getattr(a, "tz_offset", None))})


def cmd_b64(a):
    """Emit a banner as base64 chunks, for browsers that cannot upload a file path.

    X/Twitter's Content-Security-Policy blocks the page from fetching images from other
    origins, so the bytes have to travel inside the JavaScript calls themselves.
    Every byte costs context, hence the small re-encoded transport copy.
    """
    import io
    reel = Path(a.reel_dir).resolve()
    src = reel / "banners" / f"day-{a.day:04d}.jpg"
    if not src.exists():
        die(f"missing {src}")
    data = src.read_bytes()
    if len(data) > a.max_kb * 1024:
        need_imaging()
        im = Image.open(src).convert("RGB")
        for q in range(85, 40, -5):
            buf = io.BytesIO()
            im.save(buf, "JPEG", quality=q, optimize=True, progressive=True)
            data = buf.getvalue()
            if len(data) <= a.max_kb * 1024:
                break
    b = base64.b64encode(data).decode()
    chunks = [b[i:i + a.chunk] for i in range(0, len(b), a.chunk)]
    if a.chunk_index is not None:  # one chunk per call keeps each tool result small
        if not 0 <= a.chunk_index < len(chunks):
            die(f"chunk index out of range (0..{len(chunks) - 1})")
        return out({"day": a.day, "bytes": len(data), "n_chunks": len(chunks),
                    "index": a.chunk_index, "chunk": chunks[a.chunk_index]})
    out({"day": a.day, "bytes": len(data), "n_chunks": len(chunks), "chunks": chunks,
         "filename": f"day-{a.day:04d}.jpg"})


# ----------------------------------------------------------------- cli

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--version", action="version", version=f"reel.py {VERSION}")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("init")
    p.add_argument("video")
    p.add_argument("reel_dir")
    p.add_argument("--title")
    p.add_argument("--days", type=int, help="override: how many daily banners (default: automatic)")
    p.add_argument("--frames-per-banner", type=int,
                   help="override: frames per banner (default: automatic from the film's aspect ratio)")
    p.add_argument("--skip-start", type=float, default=0.0, help="seconds to skip (studio logos)")
    p.add_argument("--skip-end", type=float, default=0.0, help="seconds to skip (end credits)")
    p.add_argument("--edge-text", help="text printed along the film edge (default: title)")
    p.add_argument("--no-crop", action="store_true", help="keep letterbox bars")
    p.add_argument("--no-label", action="store_true", help="hide the DAY n / N label")
    p.add_argument("--look", choices=LOOKS, default="film", help=LOOK_HELP)
    p.add_argument("--force", action="store_true")
    p.set_defaults(fn=cmd_init)

    for name, fn in (("analyze", cmd_analyze), ("select", cmd_select), ("extract", cmd_extract),
                     ("render", cmd_render), ("verify", cmd_verify), ("build", cmd_build),
                     ("status", cmd_status)):
        p = sub.add_parser(name)
        p.add_argument("reel_dir")
        if name in ("extract", "render", "build"):
            p.add_argument("--force", action="store_true", help="redo existing files")
        if name in ("render", "build"):
            p.add_argument("--max-kb", type=int, default=110,
                           help="JPEG size cap; small banners upload cheaply and X/Twitter re-encodes anyway")
        if name == "render":
            p.add_argument("--day", type=int, help="render just this day (overwrites it)")
            p.add_argument("--look", choices=LOOKS,
                           help=LOOK_HELP + "; changing it redraws every banner and keeps progress")
        p.set_defaults(fn=fn)

    p = sub.add_parser("find", help="list video files in a folder (default ~/Downloads)")
    p.add_argument("folder", nargs="?", default="~/Downloads")
    p.add_argument("--min-mb", type=int, default=50)
    p.add_argument("--depth", type=int, default=2, help="how many folder levels to search")
    p.add_argument("--limit", type=int, default=15)
    p.set_defaults(fn=cmd_find)

    p = sub.add_parser("next")
    p.add_argument("reel_dir")
    p.add_argument("--allow-same-day", action="store_true")
    p.add_argument("--tz-offset", type=int, help="minutes from UTC for 'today' (default: system tz)")
    p.set_defaults(fn=cmd_next)

    p = sub.add_parser("mark-posted")
    p.add_argument("reel_dir")
    p.add_argument("--day", type=int, required=True)
    p.add_argument("--note")
    p.add_argument("--force", action="store_true")
    p.add_argument("--tz-offset", type=int)
    p.set_defaults(fn=cmd_mark_posted)

    p = sub.add_parser("mark-failed", help="record a run that couldn't post or confirm the post")
    p.add_argument("reel_dir")
    p.add_argument("--day", type=int, required=True)
    p.add_argument("--reason", required=True, help="short: signed-out, upload-failed, unverified, ...")
    p.add_argument("--tz-offset", type=int)
    p.set_defaults(fn=cmd_mark_failed)

    p = sub.add_parser("b64")
    p.add_argument("reel_dir")
    p.add_argument("--day", type=int, required=True)
    p.add_argument("--chunk", type=int, default=50000, help="characters per chunk")
    p.add_argument("--chunk-index", type=int, help="print only this chunk")
    p.add_argument("--max-kb", type=int, default=110, help="re-encode above this size")
    p.set_defaults(fn=cmd_b64)

    a = ap.parse_args()
    a.fn(a)


if __name__ == "__main__":
    main()
