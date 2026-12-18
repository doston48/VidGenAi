#!/usr/bin/env python3
"""
studio.py - the creator toolkit that sits next to autoclip.py.
Each tool uses one skill file from the skills/ folder, plus channel_profile.md.

  python studio.py script "topic" [--long] [--minutes 8]     write a script (21 hook formulas)
  python studio.py titles "topic"                            titles + thumbnail concepts
  python studio.py titles scripts/my-script.md               (or point it at a script file)
  python studio.py thumbnail video.mp4 "WORDS" [--time 12]   build a 1280x720 thumbnail
  python studio.py comments fetch                            draft replies to new comments
  python studio.py comments list | approve ID | approve --all | send
  python studio.py plan                                      plan your week
  python studio.py virality [--top 8]                        what's working + rewrites
  python studio.py transcript video.mp4 VIDEO_ID             save a transcript for virality

First time: delete token.json and run `python youtube_poster.py auth` again,
because comments and channel data need one extra permission.
"""
import argparse
import json
import os
import re
import statistics
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
os.chdir(HERE)

import autoclip as A        # noqa: E402  (Claude call, .env loading)
import clipper              # noqa: E402
import youtube_poster as yp  # noqa: E402

SKILLS = HERE / "skills"
COMMENTS_FILE = HERE / "comments_queue.json"


# ====================== shared helpers ======================
def slug(text, n=50):
    return (re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:n]) or "untitled"


def load_skill(name):
    f = SKILLS / f"{name}.md"
    if not f.exists():
        raise RuntimeError(f"Missing skills/{name}.md. Keep the skills folder next to studio.py.")
    return re.sub(r"\A---\n.*?\n---\n", "", f.read_text(), flags=re.S).strip()


def context_block():
    parts = []
    for fname, label in (("channel_profile.md", "ABOUT THE CHANNEL AND AUDIENCE"),
                         ("playbook.txt", "WHAT HAS WORKED (playbook)")):
        f = HERE / fname
        if f.exists() and f.read_text().strip():
            parts.append(f"## {label}\n{f.read_text().strip()}")
    return "\n\n".join(parts)


def ask(skill, task, max_tokens=4000):
    system = load_skill(skill)
    ctx = context_block()
    if ctx:
        system += "\n\n" + ctx
    return A.call_claude(task, system=system, max_tokens=max_tokens)


def save_text(folder, name, text):
    d = HERE / folder
    d.mkdir(exist_ok=True)
    f = d / name
    f.write_text(text, encoding="utf-8")
    return f


# ====================== 1. script ======================
def cmd_script(a):
    fmt = (f"long-form YouTube video (about {a.minutes} minutes)" if a.long
           else "YouTube Short (45-58 seconds)")
    text = ask("script-writer", f"Write a script for a {fmt} about:\n{a.topic}\n\n"
                                "Follow your output format exactly.", max_tokens=5000)
    f = save_text("scripts", slug(a.topic) + ".md", text)
    print(text)
    print(f"\nSaved: {f}")


# ====================== 2. titles + thumbnail concepts ======================
def cmd_titles(a):
    src = Path(a.topic).expanduser()
    if src.exists() and src.is_file():
        body = "Here is the script:\n\n" + src.read_text(encoding="utf-8")[:8000]
        name = src.stem
    else:
        body = f"The video is about: {a.topic}"
        name = slug(a.topic)
    text = ask("title-thumbnail", f"Create titles and thumbnail concepts.\n\n{body}\n\n"
                                  "Follow your output format exactly.")
    f = save_text("titles", name + ".md", text)
    print(text)
    print(f"\nSaved: {f}")


# ====================== 3. thumbnail image ======================
def _font(size):
    from PIL import ImageFont
    cands = sorted((HERE / "fonts").glob("*.ttf")) if (HERE / "fonts").is_dir() else []
    cands += [Path("/System/Library/Fonts/Supplemental/Arial Black.ttf"),
              Path("/Library/Fonts/Arial Black.ttf"),
              Path("/System/Library/Fonts/Supplemental/Arial Bold.ttf")]
    for p in cands:
        try:
            return ImageFont.truetype(str(p), size)
        except Exception:
            pass
    return ImageFont.load_default(size=size)


def pick_frame(video, t=None):
    """Best-looking frame: a big, sharp, well-lit face. Returns (frame, faces)
    where faces is a list of (x, y, w, h) in full-size pixels, biggest first."""
    import cv2
    cap = cv2.VideoCapture(str(video))
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    dur = (cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0) / fps
    times = [t] if t is not None else [dur * k / 25 for k in range(1, 25)]
    cascades = clipper._load_cascades()
    best = None
    for ts in times:
        cap.set(cv2.CAP_PROP_POS_MSEC, ts * 1000)
        ok, frame = cap.read()
        if not ok:
            continue
        sc = 640 / frame.shape[1] if frame.shape[1] > 640 else 1.0
        small = cv2.resize(frame, None, fx=sc, fy=sc) if sc != 1.0 else frame
        gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
        faces = sorted(clipper._detect(cascades, gray), key=lambda f: -f[2] * f[3])
        area = (faces[0][2] * faces[0][3]) / (gray.shape[0] * gray.shape[1]) if faces else 0
        sharp = min(cv2.Laplacian(gray, cv2.CV_64F).var(), 300) / 30
        score = area * 100 + sharp - abs(float(gray.mean()) - 120) / 40
        if best is None or score > best[0]:
            best = (score, frame, [tuple(v / sc for v in f) for f in faces])
    cap.release()
    if best is None:
        raise RuntimeError("Couldn't read any frame from that video.")
    return best[1], best[2]


def _fit_text(draw, words, max_w, max_h, max_lines):
    """Biggest font size where the wrapped words fit the box."""
    for size in range(190, 49, -10):
        font = _font(size)
        lines, cur = [], ""
        for w in words:
            trial = (cur + " " + w).strip()
            if draw.textlength(trial, font=font) <= max_w or not cur:
                cur = trial
            else:
                lines.append(cur)
                cur = w
        lines.append(cur)
        if (len(lines) <= max_lines and len(lines) * size * 1.05 <= max_h
                and all(draw.textlength(l, font=font) <= max_w for l in lines)):
            return font, size, lines
    font = _font(50)
    return font, 50, [" ".join(words)]


def make_thumbnail(frame, faces, text, out):
    import cv2
    from PIL import Image, ImageDraw, ImageEnhance
    W, H = 1280, 720
    img = Image.fromarray(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
    iw, ih = img.size
    main = faces[0] if faces else None
    mcx = (main[0] + main[2] / 2) if main else iw / 2
    mcy = (main[1] + main[3] / 2) if main else ih / 2
    target = W / H
    if iw / ih > target:                                  # too wide: crop sides around the face
        cw, ch = int(ih * target), ih
        left = int(min(max(mcx - cw / 2, 0), iw - cw))
        top = 0
    else:                                                 # too tall: crop top/bottom
        cw, ch = iw, int(iw / target)
        left = 0
        top = int(min(max(mcy - ch / 2, 0), ih - ch))
    img = img.crop((left, top, left + cw, top + ch)).resize((W, H), Image.LANCZOS)
    img = ImageEnhance.Color(ImageEnhance.Contrast(img).enhance(1.15)).enhance(1.2)

    # faces in thumbnail coordinates
    boxes = [((x - left) / cw * W, (y - top) / ch * H, w / cw * W, h / ch * H) for x, y, w, h in faces]

    def free(x0, x1):
        return not any(bx < x1 and bx + bw > x0 for bx, by, bw, bh in boxes)

    words = text.upper().split()
    draw = ImageDraw.Draw(img)
    if free(W * 0.5, W):
        place, (x0, x1) = "right", (W * 0.52, W * 0.98)
    elif free(0, W * 0.5):
        place, (x0, x1) = "left", (W * 0.02, W * 0.48)
    else:                                                 # faces on both sides: bottom band
        place, (x0, x1) = "bottom", (W * 0.04, W * 0.96)
    if place == "bottom":
        font, size, lines = _fit_text(draw, words, x1 - x0, H * 0.26, 2)
        y0 = H - len(lines) * size * 1.05 - H * 0.03
    else:
        font, size, lines = _fit_text(draw, words, x1 - x0, H * 0.7, 4)
        y0 = (H - len(lines) * size * 1.05) / 2
    for i, line in enumerate(lines):
        lw = draw.textlength(line, font=font)
        x = x0 + (x1 - x0 - lw) / 2                       # centered in its area
        fill = "#FFE600" if i == len(lines) - 1 else "white"      # last line pops in yellow
        draw.text((x, y0 + i * size * 1.05), line, font=font, fill=fill,
                  stroke_width=max(6, size // 14), stroke_fill="black")
    img.save(out, quality=92)
    return out


def cmd_thumbnail(a):
    video = Path(a.video).expanduser().resolve()
    if not video.exists():
        sys.exit(f"File not found: {video}")
    try:
        frame, faces = pick_frame(video, a.time)
        out = Path(a.output) if a.output else HERE / "thumbnails" / (video.stem + "_thumb.jpg")
        out.parent.mkdir(exist_ok=True)
        make_thumbnail(frame, faces, a.text, out)
    except ImportError as e:
        sys.exit(f"Missing a library ({e}). Run: pip install pillow \"opencv-python-headless<5\"")
    print(f"Saved: {out}")
    if not faces:
        print("No face found in the chosen frame. Try --time with a second where someone is looking at the camera.")


# ====================== YouTube data helpers ======================
def parse_duration(iso):
    m = re.fullmatch(r"PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", iso or "")
    if not m:
        return 0
    h, mi, s = (int(x or 0) for x in m.groups())
    return h * 3600 + mi * 60 + s


def my_channel(youtube):
    r = youtube.channels().list(part="id,snippet,contentDetails", mine=True).execute()
    if not r.get("items"):
        raise RuntimeError("No YouTube channel found for this login.")
    ch = r["items"][0]
    return ch["id"], ch["contentDetails"]["relatedPlaylists"]["uploads"], ch["snippet"]["title"]


def my_videos(youtube, uploads_id, limit=200):
    ids, token = [], None
    while len(ids) < limit:
        r = youtube.playlistItems().list(part="contentDetails", playlistId=uploads_id,
                                         maxResults=50, pageToken=token).execute()
        ids += [i["contentDetails"]["videoId"] for i in r.get("items", [])]
        token = r.get("nextPageToken")
        if not token:
            break
    vids = []
    for k in range(0, len(ids), 50):
        r = youtube.videos().list(part="snippet,statistics,contentDetails,status",
                                  id=",".join(ids[k:k + 50])).execute()
        for it in r.get("items", []):
            st = it.get("statistics", {})
            vids.append({
                "id": it["id"], "title": it["snippet"]["title"],
                "description": it["snippet"].get("description", ""),
                "tags": it["snippet"].get("tags", []),
                "published": it["snippet"]["publishedAt"],
                "views": int(st.get("viewCount", 0)), "likes": int(st.get("likeCount", 0)),
                "comments": int(st.get("commentCount", 0)),
                "seconds": parse_duration(it["contentDetails"].get("duration")),
                "privacy": it.get("status", {}).get("privacyStatus", "public")})
    return vids


def age_days(v):
    dt = datetime.fromisoformat(v["published"].replace("Z", "+00:00"))
    return (datetime.now(timezone.utc) - dt).total_seconds() / 86400


def public_settled(vids, min_age=7):
    return [v for v in vids if v["privacy"] == "public" and age_days(v) >= min_age]


def is_short(v):
    return v["seconds"] <= 180


# ====================== 4. comments ======================
def load_comment_queue():
    return json.loads(COMMENTS_FILE.read_text()) if COMMENTS_FILE.exists() else []


def save_comment_queue(q):
    COMMENTS_FILE.write_text(json.dumps(q, indent=2))


def fetch_threads(youtube, channel_id, limit=100):
    r = youtube.commentThreads().list(part="snippet", allThreadsRelatedToChannelId=channel_id,
                                      maxResults=min(limit, 100), order="time",
                                      textFormat="plainText").execute()
    return r.get("items", [])


def unanswered(threads, channel_id):
    out = []
    for t in threads:
        top = t["snippet"]["topLevelComment"]
        s = top["snippet"]
        if s.get("authorChannelId", {}).get("value") == channel_id:
            continue                                       # my own comment
        if t["snippet"].get("totalReplyCount", 0) > 0:
            continue                                       # someone already replied
        out.append({"id": top["id"], "video_id": s.get("videoId"), "author": s.get("authorDisplayName", ""),
                    "text": s.get("textDisplay", ""), "likes": s.get("likeCount", 0)})
    return out


def cmd_comments(a):
    if a.action == "list":
        for c in load_comment_queue():
            print(f"{c['id'][:10]}  {c['status']:<8} {c['category']:<9} {c['action']:<6} "
                  f"{c['author'][:16]:<16} {c['text'][:50]!r}\n             -> {c.get('reply', '')[:90]}")
        return
    if a.action == "approve":
        q, n = load_comment_queue(), 0
        for c in q:
            if c["status"] == "pending" and c["action"] == "reply" and c.get("reply") \
                    and (a.all or c["id"].startswith(a.id or "\0")):
                c["status"] = "approved"
                n += 1
        save_comment_queue(q)
        print(f"Approved {n} repl{'y' if n == 1 else 'ies'}.")
        return

    youtube = yp.get_service()
    channel_id, uploads_id, _ = my_channel(youtube)

    if a.action == "send":
        q, sent = load_comment_queue(), 0
        for c in q:
            if c["status"] != "approved":
                continue
            try:
                youtube.comments().insert(part="snippet", body={"snippet": {
                    "parentId": c["id"], "textOriginal": c["reply"]}}).execute()
                c["status"] = "sent"
                sent += 1
            except Exception as e:
                msg = str(e)
                if "quota" in msg.lower():
                    print("Daily quota hit. The rest stay approved for later.")
                    break
                c["status"], c["error"] = "failed", msg[:200]
                print(f"  Failed on {c['id'][:10]}: {msg[:120]}")
            save_comment_queue(q)
        save_comment_queue(q)
        print(f"Sent {sent} repl{'y' if sent == 1 else 'ies'}.")
        return

    # fetch + draft
    existing = {c["id"] for c in load_comment_queue()}
    new = [c for c in unanswered(fetch_threads(youtube, channel_id, a.limit), channel_id)
           if c["id"] not in existing]
    if not new:
        print("No new unanswered comments.")
        return
    vids = list({c["video_id"] for c in new if c["video_id"]})
    titles = {}
    if vids:
        r = youtube.videos().list(part="snippet", id=",".join(vids[:50])).execute()
        titles = {i["id"]: i["snippet"]["title"] for i in r.get("items", [])}
    listing = "\n".join(f'{i + 1}. id={c["id"]} | on video: {titles.get(c["video_id"], "?")} | '
                        f'{c["author"]} ({c["likes"]} likes): {c["text"][:500]}'
                        for i, c in enumerate(new))
    raw = ask("comments", f"Triage these {len(new)} comments and draft replies.\n\n{listing}",
              max_tokens=4000)
    decisions = {d.get("id"): d for d in A.parse_json_list(raw)}
    q = load_comment_queue()
    for c in new:
        d = decisions.get(c["id"], {})
        action = d.get("action", "review")
        q.append({**c, "category": d.get("category", "?"), "action": action,
                  "reply": (d.get("reply") or "").strip(), "note": d.get("note", ""),
                  "status": "pending" if action == "reply" and d.get("reply") else "skipped"})
    save_comment_queue(q)
    n_reply = sum(1 for c in q if c["status"] == "pending")
    print(f"{len(new)} new comments: {n_reply} reply drafts waiting for you.\n"
          "Look with:  python studio.py comments list\n"
          "Approve:    python studio.py comments approve --all   (or one ID)\n"
          "Send:       python studio.py comments send")


# ====================== 5. weekly plan ======================
def time_stats(vids):
    by_day, by_slot = defaultdict(list), defaultdict(list)
    for v in vids:
        dt = datetime.fromisoformat(v["published"].replace("Z", "+00:00")).astimezone()
        vpd = v["views"] / max(age_days(v), 1)
        h = dt.hour
        slot = ("morning 5-11" if 5 <= h < 11 else "midday 11-15" if 11 <= h < 15 else
                "afternoon 15-18" if 15 <= h < 18 else "evening 18-23" if 18 <= h < 23 else "night 23-5")
        by_day[dt.strftime("%A")].append(vpd)
        by_slot[slot].append(vpd)
    fmt = lambda d: "\n".join(f"  {k}: {len(x)} videos, median {statistics.median(x):.0f} views/day"
                              for k, x in sorted(d.items(), key=lambda kv: -statistics.median(kv[1])))
    return fmt(by_day) or "  (none)", fmt(by_slot) or "  (none)"


def vid_line(v):
    kind = "short-form" if is_short(v) else "long-form"
    return f'- "{v["title"]}" | {kind}, {v["seconds"]}s | {v["views"]} views | {v["comments"]} comments | {v["published"][:10]}'


def cmd_plan(a):
    youtube = yp.get_service()
    channel_id, uploads_id, name = my_channel(youtube)
    vids = [v for v in my_videos(youtube, uploads_id) if v["privacy"] == "public"]
    settled = public_settled(vids)
    top = sorted(settled, key=lambda v: -v["views"])
    day_stats, slot_stats = time_stats(settled)
    last30 = [v for v in vids if age_days(v) <= 30]
    commenters = Counter(t["snippet"]["topLevelComment"]["snippet"].get("authorDisplayName", "?")
                         for t in fetch_threads(youtube, channel_id, 100)
                         if t["snippet"]["topLevelComment"]["snippet"].get("authorChannelId", {}).get("value") != channel_id)
    creators = ""
    cf = HERE / "creators.txt"
    if cf.exists():
        creators = "\n".join(l.strip() for l in cf.read_text().splitlines() if l.strip() and not l.startswith("#"))
    today = datetime.now().astimezone()
    task = f"""Plan my next 7 days on YouTube. Today is {today.strftime('%A %B %d, %Y')}. My timezone offset is {today.strftime('%z')}.

CHANNEL: {name}
Public videos: {len(vids)} ({len(settled)} older than 7 days). Posted in the last 30 days: {len(last30)}.

TOP VIDEOS BY VIEWS:
{chr(10).join(vid_line(v) for v in top[:5]) or '(none yet)'}

WEAKEST VIDEOS:
{chr(10).join(vid_line(v) for v in top[-3:][::-1]) if len(top) > 5 else '(not enough videos)'}

VIEWS PER DAY BY WEEKDAY (my own videos, small samples):
{day_stats}

VIEWS PER DAY BY TIME OF DAY:
{slot_stats}

MOST ACTIVE COMMENTERS (recent):
{chr(10).join(f'  {n}: {c} comments' for n, c in commenters.most_common(8)) or '  (none)'}

CREATORS I WANT TO ENGAGE WITH:
{creators or '(I have not supplied a list)'}

Follow your output format exactly."""
    text = ask("weekly-planner", task, max_tokens=4500)
    f = save_text("plans", f"week_{today.strftime('%Y-%m-%d')}.md", text)
    print(text)
    print(f"\nSaved: {f}")


# ====================== 6. virality ======================
MARK_A, MARK_B = "# >>> virality (auto) >>>", "# <<< virality (auto) <<<"


def update_playbook(summary):
    f = HERE / "playbook.txt"
    old = f.read_text() if f.exists() else ""
    old = re.sub(re.escape(MARK_A) + r".*?" + re.escape(MARK_B) + r"\n?", "", old, flags=re.S).rstrip()
    block = f"{MARK_A}\n{summary.strip()}\n{MARK_B}\n"
    f.write_text((old + "\n\n" if old else "") + block)


def cmd_virality(a):
    youtube = yp.get_service()
    _, uploads_id, name = my_channel(youtube)
    vids = public_settled(my_videos(youtube, uploads_id))
    if len(vids) < 3:
        sys.exit("You need at least 3 public videos older than a week for this to say anything useful.")
    med = {True: None, False: None}
    for kind in (True, False):
        xs = [v["views"] for v in vids if is_short(v) == kind]
        med[kind] = statistics.median(xs) if xs else None
    ranked = sorted(vids, key=lambda v: -v["views"])
    top, bottom = ranked[:a.top], ranked[-3:] if len(ranked) > a.top + 3 else []

    def block(v):
        m = med[is_short(v)]
        ratio = f"{v['views'] / m:.1f}x the median for this format" if m else "n/a"
        tf = HERE / "transcripts" / f"{v['id']}.txt"
        transcript = tf.read_text(encoding="utf-8")[:5000] if tf.exists() else "NOT PROVIDED"
        return (f'### {v["title"]}\nid: {v["id"]} | {"short-form" if is_short(v) else "long-form"}, {v["seconds"]}s | '
                f'{v["views"]} views ({ratio}) | {v["likes"]} likes | {v["comments"]} comments | published {v["published"][:10]}\n'
                f'tags: {", ".join(v["tags"][:8]) or "none"}\ndescription start: {v["description"][:250]!r}\n'
                f'transcript: {transcript}')

    n_tr = sum((HERE / "transcripts" / f"{v['id']}.txt").exists() for v in top)
    task = (f"Analyze the channel '{name}'. {len(vids)} public videos older than a week. "
            f"{n_tr} of the {len(top)} top videos have transcripts.\n\n"
            "TOP VIDEOS:\n" + "\n\n".join(block(v) for v in top) +
            ("\n\nWEAKEST VIDEOS (for contrast):\n" + "\n\n".join(block(v) for v in bottom) if bottom else "") +
            "\n\nFollow your output format exactly, including the PLAYBOOK SUMMARY section.")
    text = ask("virality", task, max_tokens=6000)
    f = save_text(".", "virality_report.md", text)
    print(text)
    print(f"\nSaved: {f}")
    m = re.split(r"^#+\s*PLAYBOOK SUMMARY\s*$", text, maxsplit=1, flags=re.M)
    if len(m) == 2 and m[1].strip():
        update_playbook(m[1])
        print("Updated playbook.txt. autoclip.py and the other tools will now use these patterns.")
    if n_tr == 0:
        print("\nNote: no transcripts were found, so hooks and structure were not analyzed.\n"
              "Add them with:  python studio.py transcript YOURVIDEO.mp4 VIDEO_ID")


def cmd_transcript(a):
    video = Path(a.video).expanduser().resolve()
    if not video.exists():
        sys.exit(f"File not found: {video}")
    clipper.init_ffmpeg()
    dur = clipper.probe_duration(video)
    words = clipper.transcribe(video, A.WHISPER_MODEL, A.LANG, 0.0, dur)
    f = save_text("transcripts", f"{a.video_id}.txt", " ".join(w.text for w in words))
    print(f"Saved: {f} ({len(words)} words)")


# ====================== main ======================
def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("script")
    s.add_argument("topic")
    s.add_argument("--long", action="store_true")
    s.add_argument("--minutes", type=int, default=8)
    s.set_defaults(fn=cmd_script)

    t = sub.add_parser("titles")
    t.add_argument("topic", help="a topic, or a path to a script file")
    t.set_defaults(fn=cmd_titles)

    th = sub.add_parser("thumbnail")
    th.add_argument("video")
    th.add_argument("text")
    th.add_argument("--time", type=float, help="use the frame at this second")
    th.add_argument("-o", "--output")
    th.set_defaults(fn=cmd_thumbnail)

    c = sub.add_parser("comments")
    c.add_argument("action", choices=["fetch", "list", "approve", "send"])
    c.add_argument("id", nargs="?")
    c.add_argument("--all", action="store_true")
    c.add_argument("--limit", type=int, default=50)
    c.set_defaults(fn=cmd_comments)

    sub.add_parser("plan").set_defaults(fn=cmd_plan)

    v = sub.add_parser("virality")
    v.add_argument("--top", type=int, default=8)
    v.set_defaults(fn=cmd_virality)

    tr = sub.add_parser("transcript")
    tr.add_argument("video")
    tr.add_argument("video_id")
    tr.set_defaults(fn=cmd_transcript)

    a = p.parse_args()
    A.load_env()
    try:
        a.fn(a)
    except KeyboardInterrupt:
        print("\nStopped.")
    except RuntimeError as e:
        sys.exit(str(e))


if __name__ == "__main__":
    main()
