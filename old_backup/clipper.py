#!/usr/bin/env python3
"""
clipper.py - Step 1 of the clip bot.

Takes a video and:
  1. transcribes it (faster-whisper, word-level timestamps)
  2. starts/ends on full sentences, cuts the slow opening and dead air
  3. optionally reframes to vertical 9:16, following the speaker's face
  4. burns in word-by-word viral-style captions

Usage:
  python clipper.py input.mp4
  python clipper.py podcast.mp4 --start 125 --end 180 --vertical
  python clipper.py podcast.mp4 --vertical --layout blur   (full frame on blurred bg)
  python clipper.py input.mp4 --vertical --layout center   (plain center crop)

Needs: ffmpeg-full (brew install ffmpeg-full), pip install faster-whisper
       opencv-python-headless<5  (only for --layout face, the default)
"""
import argparse
import json
import re
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

# =====================================================================
# STYLE CONFIG - edit this section to change how everything looks
# =====================================================================
FONT = "Arial Black"        # installed on every Mac. For Anton/Montserrat: drop the
                            # .ttf files in a "fonts" folder next to this script and
                            # set FONT = "Anton" or "Montserrat ExtraBold"
BOLD = 0                    # 0 for already-heavy fonts; set -1 for regular fonts
FONT_SCALE = 0.048          # font size as a fraction of video height
HOOK_BOOST = 1.2            # first caption is this much bigger
OUTLINE_SCALE = 0.09        # outline thickness as a fraction of font size
SHADOW = 3
MARGIN_V_PCT = 0.27         # distance from bottom (keeps clear of app buttons)
MAX_WORDS = 4               # words per caption screen (2-6 works well)

WHITE = "&HFFFFFF&"
YELLOW = "&H00E6FF&"        # active-word highlight (colors are BGR in ASS)
GREEN = "&H14FF39&"         # neon green for key words and numbers
RED = "&H2D2DFF&"           # warnings / conflict / emotion only
POP_FROM, POP_TO, POP_MS = 85, 115, 90   # subtle scale-pop on each word

KEY_WORDS = {
    "secret", "truth", "free", "money", "million", "billion", "best", "worst",
    "never", "nobody", "everyone", "always", "first", "last", "only", "why",
    "how", "what", "insane", "crazy", "huge", "biggest", "mistake", "easy",
}
WARN_WORDS = {
    "stop", "danger", "dangerous", "warning", "wrong", "lie", "lies", "fake",
    "scam", "fail", "failed", "lost", "dead", "hate", "worst", "never",
}

# Slow-opening / dead-air settings
FILLERS = {"um", "umm", "uh", "uhh", "er", "hmm", "so", "okay", "alright",
           "well", "like", "yeah"}      # stripped from the very start of the clip
MAX_GAP = 0.7               # pauses longer than this get cut (seconds)
PAD_IN, PAD_OUT = 0.12, 0.25  # breathing room kept around speech
HOLD = 0.12                 # how long the last word of a caption lingers
CRF = 17                   # video quality: lower = sharper/bigger file (16-20 is good)
SNAP_MAX = 6.0              # max seconds dropped to start/end on a full sentence
# =====================================================================


@dataclass
class Word:
    text: str
    start: float
    end: float


FFMPEG, FFPROBE = "ffmpeg", "ffprobe"


def find_ffmpeg():
    """Prefer Homebrew's ffmpeg-full (has libass); plain Homebrew ffmpeg does not."""
    for d in ("/opt/homebrew/opt/ffmpeg-full/bin", "/usr/local/opt/ffmpeg-full/bin"):
        f, pr = Path(d) / "ffmpeg", Path(d) / "ffprobe"
        if f.exists() and pr.exists():
            return str(f), str(pr)
    return shutil.which("ffmpeg"), shutil.which("ffprobe")


def run(cmd, **kw):
    return subprocess.run(cmd, check=True, capture_output=True, text=True, **kw).stdout


def norm(t):
    return re.sub(r"[^\w']", "", t.lower())


# ---------------- probing ----------------
def probe_duration(path):
    out = run([FFPROBE, "-v", "error", "-show_entries", "format=duration",
               "-of", "default=nw=1:nk=1", str(path)])
    return float(out.strip())


def probe_size(path):
    out = run([FFPROBE, "-v", "error", "-select_streams", "v:0", "-show_entries",
               "stream=width,height:stream_tags=rotate:stream_side_data=rotation",
               "-of", "json", str(path)])
    s = json.loads(out)["streams"][0]
    w, h = s["width"], s["height"]
    rot = s.get("tags", {}).get("rotate")
    for sd in s.get("side_data_list", []):
        if "rotation" in sd:
            rot = sd["rotation"]
    if rot is not None and abs(int(float(rot))) % 180 == 90:  # phone videos
        w, h = h, w
    return w, h


# ---------------- transcription ----------------
def transcribe(path, model_size, lang, t0, t1):
    """Transcribe only [t0, t1]; returned times are on the ORIGINAL video's timeline."""
    from faster_whisper import WhisperModel
    print(f"Transcribing with Whisper '{model_size}' (first run downloads the model)...")
    model = WhisperModel(model_size, device="cpu", compute_type="int8")
    import numpy as np
    cmd = [FFMPEG, "-v", "error"]
    if t0:
        cmd += ["-ss", str(t0)]
    cmd += ["-i", str(path), "-t", str(t1 - t0), "-vn", "-ac", "1", "-ar", "16000",
            "-f", "f32le", "-"]
    raw = subprocess.run(cmd, check=True, capture_output=True).stdout
    audio = np.frombuffer(raw, dtype=np.float32)
    segments, _ = model.transcribe(audio, word_timestamps=True,
                                   vad_filter=True, language=lang)
    words = []
    for seg in segments:
        for w in seg.words or []:
            t = w.word.strip()
            if t:
                words.append(Word(t, float(w.start) + t0, float(w.end) + t0))
    return words


# ---------------- trimming ----------------
def strip_opening_fillers(words):
    i = 0
    while i < len(words) - 1 and norm(words[i].text) in FILLERS:
        i += 1
    return words[i:]


def snap_to_sentences(words):
    """Don't start or end mid-sentence (when a sentence edge is close by)."""
    if len(words) < 4:
        return words
    if not words[0].text[0].isupper():            # starts mid-sentence -> find a start
        for i in range(1, len(words)):
            if words[i - 1].text[-1] in ".?!":
                if words[i].start - words[0].start <= SNAP_MAX:
                    words = words[i:]
                break
    if words[-1].text[-1] not in ".?!":           # ends mid-sentence -> find an end
        for i in range(len(words) - 2, -1, -1):
            if words[i].text[-1] in ".?!":
                if words[-1].end - words[i].end <= SNAP_MAX:
                    words = words[:i + 1]
                break
    return words


def build_segments(words, lo, hi):
    """Group words into speech segments; pauses longer than MAX_GAP are cut."""
    segs = []
    cur = {"start": max(lo, words[0].start - PAD_IN), "words": [words[0]]}
    for w in words[1:]:
        if w.start - cur["words"][-1].end > MAX_GAP:
            cur["end"] = min(hi, cur["words"][-1].end + PAD_OUT)
            segs.append(cur)
            cur = {"start": max(lo, w.start - PAD_IN), "words": [w]}
        else:
            cur["words"].append(w)
    cur["end"] = min(hi, cur["words"][-1].end + PAD_OUT)
    segs.append(cur)
    return segs


def remap(segs):
    """Re-time every word onto the new, shortened timeline."""
    out, offset = [], 0.0
    for s in segs:
        for w in s["words"]:
            out.append(Word(w.text, offset + w.start - s["start"],
                            offset + w.end - s["start"]))
        offset += s["end"] - s["start"]
    return out, offset


# ---------------- framing (vertical) ----------------
def face_centers(path, segs):
    """Horizontal face position (source pixels) for each segment, or None."""
    import cv2
    import numpy as np
    if not hasattr(cv2, "CascadeClassifier"):   # OpenCV 5 dropped it
        raise ImportError("opencv 5 has no face cascade")
    cascade = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
    cap = cv2.VideoCapture(str(path))
    if not cap.isOpened():
        return [None] * len(segs)
    centers, last = [], None
    for s in segs:
        dur = s["end"] - s["start"]
        n = max(2, min(8, int(dur) + 1))
        xs = []
        for k in range(n):
            cap.set(cv2.CAP_PROP_POS_MSEC, (s["start"] + dur * (k + 0.5) / n) * 1000)
            ok, frame = cap.read()
            if not ok:
                continue
            scale = 640 / frame.shape[1] if frame.shape[1] > 640 else 1.0
            if scale != 1.0:
                frame = cv2.resize(frame, None, fx=scale, fy=scale)
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            faces = cascade.detectMultiScale(gray, 1.1, 5,
                                             minSize=(int(frame.shape[1] * 0.05),) * 2)
            if len(faces):
                x, y, w, h = max(faces, key=lambda f: f[2] * f[3])  # biggest face
                xs.append((x + w / 2) / scale)
        if xs:
            last = float(np.median(xs))
            centers.append(last)
        else:
            centers.append(last)       # keep the previous framing if nobody is found
    cap.release()
    return centers


def seg_video_filter(mode, W, H, cx):
    """Per-segment crop/scale filter (appended after trim/setpts)."""
    if mode == "fit":      # source is already vertical
        return (",scale=1080:1920:force_original_aspect_ratio=increase:flags=lanczos,"
                "crop=1080:1920,setsar=1")
    if mode in ("face", "center"):
        cw = int(H * 9 / 16) // 2 * 2
        x = (W / 2) if cx is None else cx
        x = int(min(max(x - cw / 2, 0), W - cw)) // 2 * 2
        return f",crop={cw}:{H}:{x}:0,scale=1080:1920:flags=lanczos,setsar=1"
    return ""


# ---------------- captions (ASS) ----------------
def ts(t):
    cs = int(round(max(0.0, t) * 100))
    h, cs = divmod(cs, 360000)
    m, cs = divmod(cs, 6000)
    s, cs = divmod(cs, 100)
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


def display(t):
    return t.strip().rstrip(",.;:").upper().replace("{", "").replace("}", "")


def group_phrases(words):
    phrases, cur = [], []
    for i, w in enumerate(words):
        cur.append(w)
        nxt = words[i + 1] if i + 1 < len(words) else None
        sentence_end = w.text[-1] in ".?!"
        comma_end = w.text[-1] in ",;:" and len(cur) >= 2
        pause = nxt is not None and nxt.start - w.end > 0.35
        if nxt is None or len(cur) >= MAX_WORDS or sentence_end or comma_end or pause:
            phrases.append(cur)
            cur = []
    return phrases


def word_color(raw):
    n = norm(raw)
    if n in WARN_WORDS:
        return RED
    if re.search(r"\d", raw) or n in KEY_WORDS:
        return GREEN
    return None  # normal word


def build_ass(words, W, H):
    size = int(H * FONT_SCALE)
    hook_size = int(size * HOOK_BOOST)
    outline = max(2, int(size * OUTLINE_SCALE))
    marginv = int(H * MARGIN_V_PCT)

    lines = [
        "[Script Info]", "ScriptType: v4.00+", f"PlayResX: {W}", f"PlayResY: {H}",
        "WrapStyle: 2", "ScaledBorderAndShadow: yes", "",
        "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, "
        "BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, "
        "BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding",
        f"Style: Cap,{FONT},{size},&H00FFFFFF,&H00FFFFFF,&H00000000,&H64000000,"
        f"{BOLD},0,0,0,100,100,0,0,1,{outline},{SHADOW},2,60,60,{marginv},1",
        "", "[Events]",
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
    ]

    phrases = group_phrases(words)
    for pi, ph in enumerate(phrases):
        next_start = phrases[pi + 1][0].start if pi + 1 < len(phrases) else None
        fs = f"\\fs{hook_size}" if pi == 0 else ""
        brk = len(ph) // 2 if len(ph) >= 3 else None   # line break for 3-4 words
        for i, w in enumerate(ph):
            start = w.start
            if i + 1 < len(ph):
                end = ph[i + 1].start
            else:
                end = w.end + HOLD
                if next_start is not None:
                    end = min(end, next_start)
            if end <= start:
                end = start + 0.05

            parts = []
            for j, x in enumerate(ph):
                txt = display(x.text)
                special = word_color(x.text)
                if j == i:   # the word being spoken: highlight + pop
                    col = special or YELLOW
                    piece = (f"{{\\r{fs}\\1c{col}\\fscx{POP_FROM}\\fscy{POP_FROM}"
                             f"\\t(0,{POP_MS},\\fscx{POP_TO}\\fscy{POP_TO})}}{txt}")
                else:
                    col = special or WHITE
                    piece = f"{{\\r{fs}\\1c{col}}}{txt}"
                if brk is not None and j == brk:
                    parts.append("\\N" + piece)
                else:
                    parts.append((" " if j else "") + piece)
            lines.append(f"Dialogue: 0,{ts(start)},{ts(end)},Cap,,0,0,0,,{''.join(parts)}")
    return "\n".join(lines) + "\n"


# ---------------- main ----------------
def main():
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("input")
    p.add_argument("-o", "--output")
    p.add_argument("--start", type=float, help="only use the video from this second")
    p.add_argument("--end", type=float, help="only use the video up to this second")
    p.add_argument("--vertical", action="store_true", help="make 9:16 (1080x1920)")
    p.add_argument("--layout", choices=["face", "center", "blur"], default="face",
                   help="face = follow the speaker (default), center = plain crop, "
                        "blur = whole frame over a blurred background")
    p.add_argument("--no-snap", action="store_true",
                   help="don't snap the start/end to full sentences")
    p.add_argument("--model", default="small", help="tiny/base/small/medium (default small)")
    p.add_argument("--lang", default=None, help='e.g. "en" (default: auto-detect)')
    p.add_argument("--save-ass", action="store_true", help="also save the caption file")
    a = p.parse_args()

    global FFMPEG, FFPROBE
    FFMPEG, FFPROBE = find_ffmpeg()
    if not FFMPEG or not FFPROBE:
        sys.exit("ffmpeg not found. Install with: brew install ffmpeg-full")
    filters = run([FFMPEG, "-hide_banner", "-filters"])
    if not re.search(r"\sass\s", filters):
        sys.exit("Your ffmpeg can't draw captions (it was built without libass).\n"
                 "Fix: brew install ffmpeg-full   (then run this again)")

    src = Path(a.input).expanduser().resolve()
    if not src.exists():
        sys.exit(f"File not found: {src}")
    out = Path(a.output).expanduser().resolve() if a.output else src.with_name(src.stem + "_clip.mp4")

    src_dur = probe_duration(src)
    W, H = probe_size(src)
    t0 = max(0.0, a.start or 0.0)
    t1 = min(a.end, src_dur) if a.end else src_dur
    if t1 <= t0:
        sys.exit("--end must be after --start")

    words = transcribe(src, a.model, a.lang, t0, t1)
    if not words:
        sys.exit("No speech found in this video.")
    words = strip_opening_fillers(words)
    if not a.no_snap:
        words = snap_to_sentences(words)

    segs = build_segments(words, t0, t1)
    new_words, new_len = remap(segs)
    print(f"{t1 - t0:.1f}s -> {new_len:.1f}s after trimming "
          f"({len(segs)} segments, {len(new_words)} words)")

    # ---- decide the framing ----
    if not a.vertical:
        mode, cw_h = "none", (W, H)
    elif W / H <= 9 / 16 * 1.03:
        mode, cw_h = "fit", (1080, 1920)
    else:
        mode, cw_h = a.layout, (1080, 1920)

    centers = [None] * len(segs)
    if mode == "face":
        print("Finding the speaker...")
        try:
            centers = face_centers(src, segs)
            found = sum(c is not None for c in centers)
            print(f"Face found in {found}/{len(segs)} segments")
            if found == 0:
                print("No face found - using a center crop.")
        except ImportError:
            print("Face tracking needs OpenCV 4, so using a center crop for now.\n"
                  '  To enable it:  pip install "opencv-python-headless<5"')

    with tempfile.TemporaryDirectory() as tmpdir:
        tmp = Path(tmpdir)
        (tmp / "captions.ass").write_text(build_ass(new_words, *cw_h), encoding="utf-8")

        # ---- build the ffmpeg filter graph ----
        fl = []
        for i, s in enumerate(segs):
            d = s["end"] - s["start"]
            vf = seg_video_filter(mode, W, H, centers[i])
            fd = min(0.02, d / 4)   # tiny audio fades so cuts don't click
            fl.append(f"[0:v]trim=start={s['start']:.3f}:end={s['end']:.3f},"
                      f"setpts=PTS-STARTPTS{vf}[v{i}];")
            fl.append(f"[0:a]atrim=start={s['start']:.3f}:end={s['end']:.3f},"
                      f"asetpts=PTS-STARTPTS,afade=t=in:d={fd:.3f},"
                      f"afade=t=out:st={d - fd:.3f}:d={fd:.3f}[a{i}];")
        inputs = "".join(f"[v{i}][a{i}]" for i in range(len(segs)))
        fl.append(f"{inputs}concat=n={len(segs)}:v=1:a=1[vc][ac];")

        ass = "ass=captions.ass"
        fonts = Path(__file__).resolve().parent / "fonts"
        if fonts.is_dir():
            ass += f":fontsdir='{fonts}'"
        if mode == "blur":
            fl.append("[vc]split[bg][fg];"
                      "[bg]scale=270:480:force_original_aspect_ratio=increase,crop=270:480,"
                      "boxblur=6:2,scale=1080:1920[b];"
                      "[fg]scale=1080:-2:flags=lanczos[f];"
                      f"[b][f]overlay=(W-w)/2:(H-h)/2,{ass}[v]")
        else:
            fl.append(f"[vc]{ass}[v]")
        graph = "".join(fl)

        print("Rendering...")
        subprocess.run(
            [FFMPEG, "-y", "-v", "error", "-stats", "-i", str(src),
             "-filter_complex", graph, "-map", "[v]", "-map", "[ac]",
             "-c:v", "libx264", "-preset", "medium", "-crf", str(CRF),
             "-profile:v", "high", "-pix_fmt", "yuv420p",
             "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(out)],
            cwd=tmp, check=True)

        if a.save_ass:
            shutil.copy(tmp / "captions.ass", out.with_suffix(".ass"))

    print(f"\nDone: {out}")
    print(f'Queue it:  python youtube_poster.py add "{out}" "Your title here"')


if __name__ == "__main__":
    main()
