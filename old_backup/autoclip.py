#!/usr/bin/env python3
"""
autoclip.py - drop a long video in, get captioned vertical clips posted to YouTube.

  python autoclip.py watch                    leave running; drop videos into inbox/
  python autoclip.py process video.mp4        do one video right now
  python autoclip.py process video.mp4 -n 5 --post-now
  python autoclip.py status                   show the posting queue

What happens to each video:
  1. Whisper transcribes it
  2. Claude reads the transcript and picks the best standalone moments,
     and writes an honest hook-style title + description for each
  3. clipper.py cuts, trims, follows the speaker, and adds captions
  4. each clip is queued with a posting time, and uploaded when its time comes
"""
import argparse
import json
import os
import re
import shutil
import sys
import time
import uuid
from dataclasses import asdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
os.chdir(HERE)                      # token.json / queue.json live next to the scripts

import clipper                      # noqa: E402
import youtube_poster as yp         # noqa: E402

# =====================================================================
# SETTINGS - edit these
# =====================================================================
MODEL = os.environ.get("CLIPBOT_MODEL", "claude-sonnet-5-5")   # the Claude model that picks clips
CLIPS_PER_VIDEO = 3
MIN_LEN, MAX_LEN = 20, 58           # clip length in seconds (Shorts: keep under 60)
POST_SLOTS = ["12:00", "18:00"]     # daily posting times, your local time
PRIVACY = "private"                 # "private" until you pass Google's audit, then "public"
AUTO_APPROVE = True                 # True = fully automatic, False = you approve each clip
WHISPER_MODEL = "small"             # "base" is faster, "medium" is more accurate
LANG = None                         # e.g. "en" to force English (None = auto-detect)
LAYOUT = "face"                     # "face", "center", or "blur" (see clipper.py)
CHECK_EVERY = 60                    # seconds between folder / queue checks in watch mode
# =====================================================================

INBOX, CLIPS, DONE, FAILED, CACHE = (HERE / d for d in ("inbox", "clips", "done", "failed", "cache"))
VIDEO_EXT = {".mp4", ".mov", ".mkv", ".m4v", ".webm"}


def load_env():
    f = HERE / ".env"
    if f.exists():
        for line in f.read_text().splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


# ---------------- transcript ----------------
def get_words(video, duration):
    CACHE.mkdir(exist_ok=True)
    cache = CACHE / f"{video.stem}_{video.stat().st_size}.json"
    if cache.exists():
        return [clipper.Word(**w) for w in json.loads(cache.read_text())]
    clipper.init_ffmpeg()
    words = clipper.transcribe(video, WHISPER_MODEL, LANG, 0.0, duration)
    cache.write_text(json.dumps([asdict(w) for w in words]))
    return words


def format_transcript(words):
    lines, cur = [], []
    for w in words:
        cur.append(w)
        if (w.text[-1] in ".?!" and len(cur) >= 4) or len(cur) >= 30:
            lines.append(cur)
            cur = []
    if cur:
        lines.append(cur)
    return "\n".join(f"[{l[0].start:.1f}] " + " ".join(x.text for x in l) for l in lines)


# ---------------- Claude picks the clips ----------------
def call_claude(prompt, system="You are an expert short-form video editor. You reply with JSON only.",
                max_tokens=4000):
    try:
        import anthropic
    except ImportError:
        raise RuntimeError('Missing the anthropic library. Run: pip install anthropic')
    key = os.environ.get("ANTHROPIC_API_KEY")
    if not key:
        raise RuntimeError("No ANTHROPIC_API_KEY found (see setup steps).")
    client = anthropic.Anthropic(api_key=key)
    msg = client.messages.create(
        model=MODEL, max_tokens=max_tokens, system=system,
        messages=[{"role": "user", "content": prompt}])
    return "".join(b.text for b in msg.content if b.type == "text")


def parse_json_list(text):
    text = re.sub(r"^```(?:json)?|```$", "", text.strip(), flags=re.M).strip()
    i, j = text.find("["), text.rfind("]")
    if i < 0 or j < 0:
        raise ValueError("Claude's reply had no JSON list")
    return json.loads(text[i:j + 1])


def validate_clips(raw, duration, n):
    good = []
    for c in sorted(raw, key=lambda c: -float(c.get("score", 0) or 0)):
        try:
            start, end = float(c["start"]), float(c["end"])
        except (KeyError, TypeError, ValueError):
            continue
        start = max(0.0, start)
        end = min(duration, end, start + MAX_LEN)
        if end - start < MIN_LEN * 0.6:
            continue
        if any(start < g["end"] and end > g["start"] for g in good):
            continue                                   # overlaps a better clip
        title = " ".join(str(c.get("title", "")).split())[:95] or "Watch this"
        tags = [str(t).strip().lstrip("#") for t in (c.get("tags") or []) if str(t).strip()][:8]
        good.append({"start": start, "end": end, "title": title, "tags": tags,
                     "description": str(c.get("description", "")).strip(),
                     "score": c.get("score"), "reason": c.get("reason", "")})
        if len(good) >= n:
            break
    return sorted(good, key=lambda g: g["start"])


def _strip_frontmatter(t):
    return re.sub(r"\A---\n.*?\n---\n", "", t, flags=re.S).strip()


def extra_context():
    """Editing rules, channel profile, and playbook, if those files exist."""
    parts = []
    for path, label in ((HERE / "skills" / "video-editor.md", "Editing rules to follow"),
                        (HERE / "channel_profile.md", "About the channel and audience"),
                        (HERE / "playbook.txt", "Style notes from the creator (follow these for titles/hooks)")):
        if path.exists() and path.read_text().strip():
            parts.append(f"{label}:\n{_strip_frontmatter(path.read_text())}")
    return ("\n" + "\n\n".join(parts) + "\n") if parts else ""


def pick_clips(words, duration, n):
    playbook = extra_context()
    prompt = f"""Below is a timestamped transcript of a {duration / 60:.0f}-minute video. Each line starts with its time in seconds.

Pick the {n} best moments to turn into standalone vertical short-form clips.

Rules:
- Each clip must be {MIN_LEN}-{MAX_LEN} seconds long and make sense with no other context.
- Start on the first strong line (the hook). Never start on intros, greetings, or throat-clearing.
- End on a complete thought. For "end", use the start time of the first line AFTER the last line you want included.
- Prefer surprising claims, strong opinions, stories with a payoff, specific numbers, funny or emotional moments, and useful tips.
- Clips must not overlap.
- Write an honest, curiosity-driven title (max 70 characters) that the clip really delivers on. No fake promises.
{playbook}
Return ONLY a JSON array, nothing else. Each item:
{{"start": 123.4, "end": 171.0, "title": "...", "description": "1-2 sentences", "tags": ["tag1", "tag2"], "score": 8, "reason": "why this works"}}

TRANSCRIPT:
{format_transcript(words)}"""
    return validate_clips(parse_json_list(call_claude(prompt)), duration, n)


# ---------------- scheduling + queue ----------------
def next_slots(n, queue, post_now=False):
    now = datetime.now(timezone.utc)
    taken = {datetime.fromisoformat(i["publish_at"]) for i in queue
             if i["status"] in ("pending", "approved")}
    out = [now] if post_now else []
    day = datetime.now().astimezone().date()
    for _ in range(90):
        for hhmm in sorted(POST_SLOTS):
            h, m = map(int, hhmm.split(":"))
            t = datetime(day.year, day.month, day.day, h, m).astimezone().astimezone(timezone.utc)
            if t > now + timedelta(minutes=10) and t not in taken:
                out.append(t)
                if len(out) >= n:
                    return out[:n]
        day += timedelta(days=1)
    return out[:n]


def queue_clip(path, c, publish_at, approve):
    desc = (c["description"] + "\n\n#Shorts").strip()
    item = {"id": uuid.uuid4().hex[:8], "file": str(path), "title": c["title"],
            "description": desc, "tags": c["tags"], "publish_at": publish_at.isoformat(),
            "privacy": PRIVACY, "synthetic": False,
            "status": "approved" if approve else "pending"}
    q = yp.load_queue()
    q.append(item)
    yp.save_queue(q)
    return item


# ---------------- one video ----------------
def process_video(video, n=CLIPS_PER_VIDEO, approve=AUTO_APPROVE, post_now=False):
    video = Path(video).expanduser().resolve()
    clipper.init_ffmpeg()
    duration = clipper.probe_duration(video)
    print(f"\n=== {video.name} ({duration / 60:.1f} min) ===")

    words = get_words(video, duration)
    if len(words) < 40:
        raise RuntimeError("Not enough speech in this video to find clips.")

    print("Asking Claude for the best moments...")
    clips = pick_clips(words, duration, n)
    if not clips:
        raise RuntimeError("Claude didn't return any usable clips.")
    for c in clips:
        print(f"  {c['start']:7.1f}s - {c['end']:7.1f}s  [{c['score']}]  {c['title']}")

    CLIPS.mkdir(exist_ok=True)
    slots = next_slots(len(clips), yp.load_queue(), post_now)
    made = 0
    for k, c in enumerate(clips):
        out = CLIPS / f"{video.stem}_{int(c['start'])}s.mp4"
        print(f"\nClip {k + 1}/{len(clips)}: {c['title']}")
        try:
            clipper.make_clip(video, out, c["start"], c["end"], words, vertical=True,
                              layout=LAYOUT, model=WHISPER_MODEL, lang=LANG)
        except Exception as e:                       # one bad clip shouldn't stop the rest
            print(f"  Skipping this clip: {e}")
            continue
        item = queue_clip(out, c, slots[made], approve)
        made += 1
        when = datetime.fromisoformat(item["publish_at"]).astimezone().strftime("%a %b %d, %I:%M %p")
        print(f"  Queued {item['id']} for {when} ({item['status']}, {PRIVACY})")
    if made == 0:
        raise RuntimeError("None of the clips could be rendered.")
    print(f"\nDone: {made} clip(s) queued from {video.name}")


# ---------------- watch mode ----------------
def safe_move(f, folder):
    folder.mkdir(exist_ok=True)
    dest = folder / f.name
    if dest.exists():
        dest = folder / f"{f.stem}_{int(time.time())}{f.suffix}"
    shutil.move(str(f), str(dest))


def scan_inbox(sizes, n, approve):
    INBOX.mkdir(exist_ok=True)
    for f in sorted(INBOX.iterdir()):
        if f.suffix.lower() not in VIDEO_EXT or f.name.startswith("."):
            continue
        size = f.stat().st_size
        if sizes.get(f) != size:                     # still being copied in; check next round
            sizes[f] = size
            continue
        sizes.pop(f, None)
        try:
            process_video(f, n, approve)
            safe_move(f, DONE)
        except Exception as e:
            print(f"\nFailed on {f.name}: {e}\n  Moved to failed/ (drag it back into inbox/ to retry).")
            safe_move(f, FAILED)


def post_due():
    now = datetime.now(timezone.utc)
    due = [i for i in yp.load_queue()
           if i["status"] == "approved" and datetime.fromisoformat(i["publish_at"]) <= now]
    if not due:
        return
    try:
        yp.cmd_run(None)
    except Exception as e:
        msg = str(e)
        if "invalid_grant" in msg or "expired" in msg.lower():
            print("\nYour Google login expired. Stop this (Ctrl+C), then run:\n"
                  "  rm token.json && python youtube_poster.py auth")
        else:
            print(f"\nPosting problem: {msg}")


def check_ready():
    load_env()
    if not os.environ.get("ANTHROPIC_API_KEY"):
        sys.exit("No ANTHROPIC_API_KEY found. Put it in a file named .env next to this script:\n"
                 "  ANTHROPIC_API_KEY=sk-ant-...")
    try:
        import anthropic  # noqa: F401
    except ImportError:
        sys.exit("Run: pip install anthropic")
    if not Path("token.json").exists():
        sys.exit("Not logged in to YouTube yet. Run: python youtube_poster.py auth")
    try:
        clipper.init_ffmpeg()
    except RuntimeError as e:
        sys.exit(str(e))


def watch(n, approve):
    check_ready()
    for d in (INBOX, CLIPS, DONE, FAILED):
        d.mkdir(exist_ok=True)
    print(f"Watching {INBOX}\n"
          f"Drop a video in there. Clips post at {', '.join(POST_SLOTS)} "
          f"({PRIVACY}, {'automatic' if approve else 'needs your approval'}).\n"
          "Leave this window open. Press Ctrl+C to stop.\n")
    sizes = {}
    while True:
        try:
            scan_inbox(sizes, n, approve)
            post_due()
        except KeyboardInterrupt:
            raise
        except Exception as e:
            print(f"Problem (will keep going): {e}")
        time.sleep(CHECK_EVERY)


def main():
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    w = sub.add_parser("watch")
    w.add_argument("-n", type=int, default=CLIPS_PER_VIDEO, help="clips per video")
    w.add_argument("--no-approve", action="store_true", help="hold clips until you approve them")
    pr = sub.add_parser("process")
    pr.add_argument("video")
    pr.add_argument("-n", type=int, default=CLIPS_PER_VIDEO)
    pr.add_argument("--no-approve", action="store_true")
    pr.add_argument("--post-now", action="store_true", help="first clip posts right away")
    sub.add_parser("status")
    a = p.parse_args()

    if a.cmd == "status":
        yp.cmd_list(None)
        return
    check_ready()
    approve = AUTO_APPROVE and not a.no_approve
    try:
        if a.cmd == "watch":
            watch(a.n, approve)
        else:
            process_video(a.video, a.n, approve, a.post_now)
    except KeyboardInterrupt:
        print("\nStopped.")
    except RuntimeError as e:
        sys.exit(str(e))


if __name__ == "__main__":
    main()
