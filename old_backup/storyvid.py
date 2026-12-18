#!/usr/bin/env python3
"""
storyvid.py - turn a one-line idea into a long narrated story video.

  python storyvid.py new "zombie outbreak, 61 days trapped on a dead end street" --minutes 40
        Claude writes the story (cheap, no voice or pictures yet). Read it first.
  python storyvid.py build stories/<name> --limit 4
        Quick preview: only the first 4 scenes.
  python storyvid.py build stories/<name>
        Voice + pictures + captions + the full video  ->  stories/<name>/final.mp4
  python storyvid.py queue stories/<name>
        Claude writes the title/description, a thumbnail is made, and it joins your posting queue.
  python storyvid.py make "idea" --minutes 40
        Does new + build + queue in one go.

Voice:   Kokoro, free, runs on your Mac (downloads about 330 MB the first time).
Pictures: OpenAI image API (needs OPENAI_API_KEY in .env), or "placeholder" for free dry runs,
          or your own images in a folder called my_images/ (used in order).
"""
import argparse
import base64
import hashlib
import io
import json
import math
import os
import re
import shutil
import ssl
import subprocess
import sys
import time
import urllib.request
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
os.chdir(HERE)

import numpy as np          # noqa: E402
import autoclip as A        # noqa: E402
import clipper              # noqa: E402
import studio as S          # noqa: E402
import youtube_poster as yp  # noqa: E402

# =====================================================================
# SETTINGS - edit these
# =====================================================================
WPM = 175                    # planning pace: spoken words per minute (incl. pauses)
SCENE_SECONDS = 28           # one picture per scene, about this long
VOICE = "am_onyx"            # Kokoro voices: am_onyx, am_michael, bm_george, af_heart, ...
SPEED = 0.92                 # 1.0 = normal; lower = slower, calmer
SAY_VOICE = "Daniel"         # only used with --tts say (macOS built-in voice)
IMAGE_MODELS = ["gpt-image-1-mini", "gpt-image-2"]   # tried in order; OpenAI renames these often
IMAGE_QUALITY = "low"        # "low" is cheapest; "medium" looks better
IMAGE_WORKERS = 3            # pictures made at the same time
GAP_CHUNK, GAP_SCENE = 0.22, 0.70    # pauses (seconds) between sentences / scenes
W, H, FPS, SR = 1920, 1080, 24, 24000
# =====================================================================

STORIES = HERE / "stories"
MODELS = HERE / "models"
KOKORO_URL = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/"


# ====================== Claude: the story ======================
def parse_json_obj(text):
    text = re.sub(r"^```(?:json)?|```$", "", text.strip(), flags=re.M).strip()
    i, j = text.find("{"), text.rfind("}")
    if i < 0 or j < 0:
        raise ValueError("no JSON object found")
    return json.loads(text[i:j + 1])


def ask_json(prompt, max_tokens=4000):
    system = S.load_skill("story-writer")
    ctx = S.context_block()
    if ctx:
        system += "\n\n" + ctx
    for attempt in range(2):
        extra = "" if attempt == 0 else "\n\nIMPORTANT: your last reply was not valid JSON. Reply with ONLY the JSON object."
        raw = A.call_claude(prompt + extra, system=system, max_tokens=max_tokens)
        try:
            return parse_json_obj(raw)
        except Exception:
            continue
    raise RuntimeError("Claude didn't return valid JSON twice. Run the same command again to resume.")


def make_bible(premise, minutes, n_ch):
    total_words = int(minutes * WPM)
    return ask_json(f"""Create the story bible for a narrated video of about {minutes} minutes (about {total_words} spoken words).

PREMISE: {premise}

Return ONLY this JSON:
{{"title": "...", "logline": "one sentence",
 "setting": "where and when, in 1-2 sentences",
 "visual_style": "one sentence of art direction used for EVERY image (medium, lighting, color, mood), e.g. 'gritty cinematic photograph, desaturated colors, dusk light, film grain'",
 "total_days": 61 or null,
 "characters": [{{"name": "...", "role": "...", "look": "short visual description that stays the same in every image"}}],
 "chapters": [{{"n": 1, "title": "...", "days": "1-3 or null", "beats": ["what happens", "..."], "ends_on": "the turn or cliffhanger"}}],
 "ending": "how it ends"}}

Use exactly {n_ch} chapters that escalate and cover the whole premise.""", 4000)


def write_chapter(bible, ch, idx, n_ch, summaries, last_text, k_scenes, words_each):
    final = idx == n_ch - 1
    return ask_json(f"""Write chapter {idx + 1} of {n_ch}: "{ch.get('title', '')}" (days: {ch.get('days')}).
Beats to cover: {json.dumps(ch.get('beats', []))}
It should end on: {ch.get('ends_on', 'a turn that makes the listener continue')}
{'This is the FINAL chapter: deliver the ending from the bible and close the story.' if final else ''}

Write about {k_scenes} scenes, each about {words_each} words of narration (so the chapter is about {k_scenes * words_each} words).

STORY BIBLE: {json.dumps(bible)}

STORY SO FAR: {' '.join(summaries) or '(this is the first chapter, open with a hook)'}
LAST SCENE WRITTEN: {last_text or '(none)'}

Return ONLY this JSON:
{{"scenes": [{{"day": 1, "narration": "...", "visual": "one still frame description"}}],
 "summary": "2-3 sentences: what happened, plus facts to keep consistent (supplies, injuries, who knows what)"}}""", 4500)


def cmd_new(a):
    name = a.name or S.slug(a.premise, 40)
    proj = STORIES / name
    proj.mkdir(parents=True, exist_ok=True)
    sf = proj / "story.json"
    story = json.loads(sf.read_text()) if sf.exists() else {
        "premise": a.premise, "minutes": a.minutes, "scenes": [], "summaries": [], "done": 0}
    minutes = story["minutes"]
    n_ch = max(4, round(minutes / 3.3))

    if "bible" not in story:
        print("Writing the story outline...")
        story["bible"] = make_bible(story["premise"], minutes, n_ch)
        sf.write_text(json.dumps(story, indent=2))
    bible = story["bible"]
    chapters = bible.get("chapters", [])
    n_ch = len(chapters)
    per_ch = minutes * WPM / max(n_ch, 1)
    scene_words = SCENE_SECONDS * WPM / 60
    k = max(2, round(per_ch / scene_words))
    each = round(per_ch / k)

    print(f"\n{bible.get('title')}\n{bible.get('logline')}\n")
    for idx in range(story["done"], n_ch):
        ch = chapters[idx]
        print(f"Writing chapter {idx + 1}/{n_ch}: {ch.get('title')} ...")
        last = story["scenes"][-1]["narration"] if story["scenes"] else ""
        data = write_chapter(bible, ch, idx, n_ch, story["summaries"][-6:], last, k, each)
        for sc in data.get("scenes", []):
            text = " ".join(str(sc.get("narration", "")).split())
            if not text:
                continue
            day = sc.get("day")
            story["scenes"].append({"chapter": idx, "day": day if isinstance(day, int) else None,
                                    "narration": text,
                                    "visual": " ".join(str(sc.get("visual") or bible.get("setting", "")).split())})
        story["summaries"].append(str(data.get("summary", "")))
        story["done"] = idx + 1
        sf.write_text(json.dumps(story, indent=2))

    words = sum(len(s["narration"].split()) for s in story["scenes"])
    est = words / WPM
    print(f"\nDone. {len(story['scenes'])} scenes, {words} words, about {est:.0f} minutes of narration.")
    if est < minutes * 0.8:
        print(f"That is shorter than the {minutes} minutes you asked for. "
              f"Delete {sf} and run again with a bigger --minutes, or add chapters by hand.")
    print(f"Read it:   {sf}\nPreview:   python storyvid.py build {proj} --limit 4\nFull:      python storyvid.py build {proj}")


# ====================== Voice ======================
def _download(url, dest):
    import certifi
    ctx = ssl.create_default_context(cafile=certifi.where())
    tmp = dest.with_suffix(dest.suffix + ".part")
    with urllib.request.urlopen(url, context=ctx) as r, open(tmp, "wb") as f:
        total = int(r.headers.get("Content-Length", 0))
        got = 0
        while True:
            chunk = r.read(1 << 20)
            if not chunk:
                break
            f.write(chunk)
            got += len(chunk)
            if total:
                print(f"\r  {got / 1e6:.0f} / {total / 1e6:.0f} MB", end="", flush=True)
    print()
    tmp.rename(dest)


_kokoro = None


def kokoro_tts(text):
    global _kokoro
    if _kokoro is None:
        from kokoro_onnx import Kokoro
        MODELS.mkdir(exist_ok=True)
        for f in ("kokoro-v1.0.onnx", "voices-v1.0.bin"):
            if not (MODELS / f).exists():
                print(f"Downloading the voice file {f} (one time only)...")
                _download(KOKORO_URL + f, MODELS / f)
        _kokoro = Kokoro(str(MODELS / "kokoro-v1.0.onnx"), str(MODELS / "voices-v1.0.bin"))
    samples, sr = _kokoro.create(text, voice=VOICE, speed=SPEED, lang="en-us")
    assert sr == SR, f"unexpected sample rate {sr}"
    return np.asarray(samples, dtype=np.float32)


def say_tts(text, tmpdir):
    import soundfile as sf
    aiff, wav = tmpdir / "say.aiff", tmpdir / "say.wav"
    subprocess.run(["say", "-v", SAY_VOICE, "-o", str(aiff), text], check=True)
    subprocess.run([clipper.FFMPEG, "-y", "-v", "error", "-i", str(aiff), "-ac", "1", "-ar", str(SR), str(wav)], check=True)
    data, _ = sf.read(str(wav), dtype="float32")
    return data


def tts_chunk(provider, text, path):
    import soundfile as sf
    if path.exists():
        data, _ = sf.read(str(path), dtype="float32")
        return data
    if provider == "kokoro":
        data = kokoro_tts(text)
    elif provider == "say":
        data = say_tts(text, path.parent)
    else:                                       # "silent": a timing-only dry run, no voice
        data = np.zeros(int(len(text.split()) / 3.0 * SR), dtype=np.float32)
    sf.write(str(path), data, SR)
    return data


def split_chunks(narration, max_chars=230):
    sents = re.split(r"(?<=[.!?\u2026])\s+", narration.strip())
    chunks, cur = [], ""
    for s in sents:
        if cur and len(cur) + 1 + len(s) > max_chars:
            chunks.append(cur)
            cur = s
        else:
            cur = (cur + " " + s).strip()
    if cur:
        chunks.append(cur)
    return chunks


def time_words(text, t0, dur):
    words = [w.strip('"\u201c\u201d') for w in text.split()]
    words = [w for w in words if w]
    wts = [len(w) + (6 if w[-1] in ",;:" else 0) + (10 if w[-1] in ".!?\u2026" else 0) for w in words]
    tot = sum(wts) or 1
    out, t = [], t0
    for w, wt in zip(words, wts):
        d = dur * wt / tot
        out.append(clipper.Word(w, t, t + d))
        t += d
    return out


def build_narration(story, provider, proj, limit):
    (proj / "audio").mkdir(exist_ok=True)
    scenes = story["scenes"][:limit] if limit else story["scenes"]
    out = []
    for i, sc in enumerate(scenes):
        pieces, words, t = [], [], 0.0
        chunks = split_chunks(sc["narration"])
        for j, ch in enumerate(chunks):
            tag = hashlib.md5(f"{provider}|{VOICE}|{SPEED}|{ch}".encode()).hexdigest()[:8]
            data = tts_chunk(provider, ch, proj / "audio" / f"s{i:03d}_{j:02d}_{tag}.wav")
            dur = len(data) / SR
            words += time_words(ch, t, dur)
            gap = GAP_SCENE if j == len(chunks) - 1 else GAP_CHUNK
            pieces += [data, np.zeros(int(gap * SR), dtype=np.float32)]
            t += dur + gap
        audio = np.concatenate(pieces)
        frames = math.ceil(len(audio) / SR * FPS)          # whole frames, so sound and picture stay in sync
        audio = np.concatenate([audio, np.zeros(frames * SR // FPS - len(audio), dtype=np.float32)])
        out.append({"audio": audio, "frames": frames, "words": words, "day": sc.get("day"),
                    "chapter": sc["chapter"]})
        print(f"\r  Voice: scene {i + 1}/{len(scenes)}", end="", flush=True)
    print()
    return scenes, out


# ====================== Pictures ======================
def placeholder_image(text, path):
    from PIL import Image, ImageDraw
    w, h = 1536, 1024
    img = Image.new("RGB", (w, h))
    px = img.load()
    for y in range(h):
        for x in range(0, w, 4):
            v = int(40 * (1 - y / h) + 12 * (x / w))
            for dx in range(4):
                px[x + dx, y] = (v // 2, v, v + 6)
    d = ImageDraw.Draw(img)
    f = S._font(34)
    wrapped, line = [], ""
    for wd in ("PLACEHOLDER: " + text).split():
        if d.textlength((line + " " + wd).strip(), font=f) > w * 0.8:
            wrapped.append(line)
            line = wd
        else:
            line = (line + " " + wd).strip()
    wrapped.append(line)
    for k, ln in enumerate(wrapped[:7]):
        d.text((w * 0.1, h * 0.35 + k * 44), ln, font=f, fill=(150, 170, 170))
    img.save(path)


def openai_image(prompt, soft_prompt, path):
    from openai import OpenAI
    client = OpenAI()
    models, use_soft, last = list(IMAGE_MODELS), False, None
    for attempt in range(5):
        model = models[0]
        try:
            r = client.images.generate(model=model, prompt=soft_prompt if use_soft else prompt,
                                       size="1536x1024", quality=IMAGE_QUALITY, n=1)
            path.write_bytes(base64.b64decode(r.data[0].b64_json))
            return True
        except Exception as e:                           # noqa: BLE001
            msg, last = str(e).lower(), e
            if any(k in msg for k in ("model", "not found", "does not exist", "shut down", "deprecated")) \
                    and "rate" not in msg and len(models) > 1:
                models.pop(0)                            # that model name is gone: try the next
            elif any(k in msg for k in ("safety", "moderation", "content_policy", "policy")):
                use_soft = True                          # too edgy: retry with a calmer version
            else:
                time.sleep(4 * (attempt + 1))            # rate limit / hiccup: wait and retry
    print(f"\n  Picture failed ({str(last)[:140]}). Using a placeholder.")
    return False


def scene_prompt(bible, sc):
    cast = [c for c in bible.get("characters", [])
            if c.get("name") and c["name"].lower() in (sc["visual"] + " " + sc["narration"]).lower()]
    looks = " ".join(f"{c['name']}: {c.get('look', '')}." for c in cast)
    base = f"{bible.get('visual_style', 'cinematic photograph')}. 16:9 cinematic still, no text, no watermark, non-graphic. "
    full = base + (f"Characters: {looks} " if looks else "") + "Scene: " + sc["visual"]
    soft = base + f"Atmospheric establishing shot, no injuries, no violence: {bible.get('setting', '')}"
    return full, soft


def make_images(story, scenes, proj, provider):
    (proj / "images").mkdir(exist_ok=True)
    bible = story["bible"]
    mine = sorted(p for p in (HERE / "my_images").glob("*") if p.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp")) \
        if (HERE / "my_images").is_dir() else []
    if provider == "folder" and not mine:
        sys.exit("No pictures found in my_images/. Put images there (they're used in order) or use --images openai.")

    def one(i):
        path = proj / "images" / f"img_{i:03d}.png"
        if path.exists():
            return 0
        sc = scenes[i]
        if provider == "folder":
            from PIL import Image
            Image.open(mine[i % len(mine)]).convert("RGB").save(path)
            return 0
        if provider == "openai":
            full, soft = scene_prompt(bible, sc)
            if openai_image(full, soft, path):
                return 0
        placeholder_image(sc["visual"], path)
        return 1 if provider == "openai" else 0

    todo = [i for i in range(len(scenes)) if not (proj / "images" / f"img_{i:03d}.png").exists()]
    print(f"Pictures: {len(todo)} to make, {len(scenes) - len(todo)} already done ({provider}).")
    failed = 0
    with ThreadPoolExecutor(IMAGE_WORKERS if provider == "openai" else 1) as ex:
        for n, r in enumerate(ex.map(one, range(len(scenes))), 1):
            failed += r
            print(f"\r  Pictures: {n}/{len(scenes)}", end="", flush=True)
    print()
    if failed:
        print(f"  {failed} picture(s) fell back to placeholders. Delete them from images/ and rebuild to retry.")


# ====================== Render ======================
def prep_image(src, dst):
    from PIL import Image
    img = Image.open(src).convert("RGB")
    iw, ih = img.size
    target = 16 / 9
    if iw / ih > target:
        cw = int(ih * target)
        img = img.crop(((iw - cw) // 2, 0, (iw - cw) // 2 + cw, ih))
    else:
        ch = int(iw / target)
        img = img.crop((0, (ih - ch) // 2, iw, (ih - ch) // 2 + ch))
    img.resize((2880, 1620), Image.LANCZOS).save(dst, quality=95)


def motion(i, f):
    amt, k = 0.18, i % 4
    zin, zout = f"1+{amt}*on/{f}", f"{1 + amt}-{amt}*on/{f}"
    cx = "(iw-iw/zoom)/2"
    cy = "(ih-ih/zoom)/2"
    if k == 0:
        return zin, cx, cy
    if k == 1:
        return zout, cx, cy
    if k == 2:
        return zin, f"(iw-iw/zoom)*(0.3+0.4*on/{f})", cy
    return zout, f"(iw-iw/zoom)*(0.7-0.4*on/{f})", cy


def with_day_label(ass, day, dur):
    size = int(H * 0.045)
    style = (f"Style: Day,{clipper.FONT},{size},&H00FFFFFF,&H00FFFFFF,&H00000000,&H64000000,"
             f"{clipper.BOLD},0,0,0,100,100,0,0,1,4,2,7,60,60,50,1")
    ass = ass.replace("\n\n[Events]", f"\n{style}\n\n[Events]", 1)
    return ass + f"Dialogue: 0,0:00:00.00,{clipper.ts(dur)},Day,,0,0,0,,DAY {day}\n"


def render_scene(i, info, proj, captions):
    work = proj / "work"
    sd = work / f"scene_{i:03d}"
    sd.mkdir(parents=True, exist_ok=True)
    prep_image(proj / "images" / f"img_{i:03d}.png", sd / "img.jpg")
    dur = info["frames"] / FPS
    ass = clipper.build_ass(info["words"], W, H) if captions else clipper.build_ass([], W, H)
    if info["day"]:
        ass = with_day_label(ass, info["day"], dur)
    (sd / "cap.ass").write_text(ass, encoding="utf-8")
    z, x, y = motion(i, info["frames"])
    fonts = HERE / "fonts"
    assf = "ass=cap.ass" + (f":fontsdir='{fonts}'" if fonts.is_dir() else "")
    vf = (f"zoompan=z='{z}':x='{x}':y='{y}':d=1:s={W}x{H}:fps={FPS},"
          f"fade=t=in:st=0:d=0.4,fade=t=out:st={max(dur - 0.4, 0):.3f}:d=0.4,{assf}")
    out = work / f"scene_{i:03d}.mp4"
    subprocess.run([clipper.FFMPEG, "-y", "-v", "error", "-loop", "1", "-framerate", str(FPS), "-i", "img.jpg",
                    "-frames:v", str(info["frames"]), "-vf", vf, "-c:v", "libx264", "-preset", "veryfast",
                    "-crf", "20", "-pix_fmt", "yuv420p", "-r", str(FPS), str(out.resolve())],
                   cwd=sd, check=True)
    return out


def cmd_build(a):
    proj = Path(a.project).expanduser().resolve()
    sf = proj / "story.json"
    if not sf.exists():
        sys.exit(f"No story.json in {proj}. Run `storyvid.py new` first.")
    story = json.loads(sf.read_text())
    if story["done"] < len(story["bible"].get("chapters", [])):
        sys.exit("The story isn't finished yet. Run `storyvid.py new` again (same idea) to resume writing.")
    clipper.init_ffmpeg()

    images = a.images
    if images == "auto":
        images = "openai" if os.environ.get("OPENAI_API_KEY") else "placeholder"
        if images == "placeholder":
            print("No OPENAI_API_KEY found, so using placeholder pictures (dry run). "
                  "Add the key to .env, or use --images folder.")

    print(f"Voice ({a.tts})...")
    scenes, infos = build_narration(story, a.tts, proj, a.limit)
    secs = sum(i["frames"] for i in infos) / FPS
    print(f"  Narration length: {secs / 60:.1f} minutes")

    make_images(story, scenes, proj, images)

    work = proj / "work"
    if work.exists():
        shutil.rmtree(work)
    work.mkdir()
    print("Rendering scenes (zoom, fades, captions)...")
    t0 = time.time()
    with ThreadPoolExecutor(2) as ex:
        for n, _ in enumerate(ex.map(lambda p: render_scene(p[0], p[1], proj, not a.no_captions),
                                     list(enumerate(infos))), 1):
            print(f"\r  Scene {n}/{len(infos)}  ({time.time() - t0:.0f}s)", end="", flush=True)
    print()

    import soundfile as sf
    narr = proj / "narration.wav"
    sf.write(str(narr), np.concatenate([i["audio"] for i in infos]), SR)
    (work / "list.txt").write_text("".join(f"file 'scene_{i:03d}.mp4'\n" for i in range(len(infos))))
    video = work / "video.mp4"
    subprocess.run([clipper.FFMPEG, "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", "list.txt",
                    "-c", "copy", str(video)], cwd=work, check=True)

    final = proj / ("preview.mp4" if a.limit else "final.mp4")
    cmd = [clipper.FFMPEG, "-y", "-v", "error", "-i", str(video), "-i", str(narr)]
    if a.music:
        cmd += ["-stream_loop", "-1", "-i", str(Path(a.music).expanduser())]
        cmd += ["-filter_complex", "[2:a]volume=0.10[m];[1:a][m]amix=inputs=2:duration=first:dropout_transition=0,"
                                   "loudnorm=I=-16:TP=-1.5:LRA=11[a]", "-map", "0:v", "-map", "[a]"]
    else:
        cmd += ["-af", "loudnorm=I=-16:TP=-1.5:LRA=11", "-map", "0:v", "-map", "1:a"]
    cmd += ["-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart", str(final)]
    print("Mixing audio and finishing...")
    subprocess.run(cmd, check=True)

    # chapter timestamps for the description
    chapters, start, seen = [], 0, set()
    for sc, info in zip(scenes, infos):
        if sc["chapter"] not in seen:
            seen.add(sc["chapter"])
            title = story["bible"]["chapters"][sc["chapter"]].get("title", f"Part {sc['chapter'] + 1}")
            chapters.append({"title": title, "start": start / FPS})
        start += info["frames"]
    (proj / "timeline.json").write_text(json.dumps({"seconds": secs, "chapters": chapters}, indent=2))
    shutil.rmtree(work, ignore_errors=True)
    size = final.stat().st_size / 1e6
    print(f"\nDone: {final}  ({secs / 60:.1f} min, {size:.0f} MB)")
    if not a.limit:
        print(f"Next: python storyvid.py queue {proj}")


# ====================== Package + queue ======================
def mmss(s):
    s = int(s)
    return f"{s // 3600}:{s % 3600 // 60:02d}:{s % 60:02d}" if s >= 3600 else f"{s // 60}:{s % 60:02d}"


def cmd_queue(a):
    import cv2
    proj = Path(a.project).expanduser().resolve()
    story = json.loads((proj / "story.json").read_text())
    final = proj / "final.mp4"
    if not final.exists():
        sys.exit("No final.mp4 yet. Run `storyvid.py build` first (without --limit).")
    tl = json.loads((proj / "timeline.json").read_text())
    bible = story["bible"]
    listing = "\n".join(f"{i}: {s['visual'][:110]}" for i, s in enumerate(story["scenes"]))
    system = S.load_skill("title-thumbnail") + "\n\n" + S.context_block()
    raw = A.call_claude(f"""Package this narrated story video for YouTube.
Title idea: {bible.get('title')}
Logline: {bible.get('logline')}
Length: {tl['seconds'] / 60:.0f} minutes. It is a FICTIONAL story.

Pictures (index: description):
{listing[:6000]}

Return ONLY JSON: {{"title": "60 characters max, honest and intriguing",
"description": "2-3 short paragraphs hooking the viewer, no spoilers",
"tags": ["8 tags"], "thumb_text": "2-4 words", "thumb_scene": 0}}
thumb_scene must be the index of the most striking picture.""", system=system, max_tokens=1500)
    pk = parse_json_obj(raw)
    chap = "\n".join(f"{mmss(c['start'])} {c['title']}" for c in tl["chapters"])
    if len(tl["chapters"]) >= 3:
        chap = "\n\nChapters:\n" + chap
    else:
        chap = ""
    desc = (f"{pk.get('description', '').strip()}{chap}\n\n"
            "This is a work of fiction. The narration voice and the images are AI-generated.")
    idx = pk.get("thumb_scene", 0)
    idx = idx if isinstance(idx, int) and 0 <= idx < len(story["scenes"]) else 0
    frame = cv2.imread(str(proj / "images" / f"img_{idx:03d}.png"))
    thumb = proj / "thumbnail.jpg"
    S.make_thumbnail(frame, [], str(pk.get("thumb_text") or bible.get("title", "")), thumb)

    slot = A.next_slots(1, yp.load_queue())[0]
    item = {"id": uuid.uuid4().hex[:8], "file": str(final), "title": str(pk.get("title", bible.get("title")))[:95],
            "description": desc, "tags": [str(t).lstrip("#") for t in pk.get("tags", [])][:10],
            "publish_at": slot.isoformat(), "privacy": A.PRIVACY, "synthetic": True, "category": "24",
            "thumbnail": str(thumb),
            "status": "pending" if a.no_approve else ("approved" if A.AUTO_APPROVE else "pending")}
    q = yp.load_queue()
    q.append(item)
    yp.save_queue(q)
    when = slot.astimezone().strftime("%a %b %d, %I:%M %p")
    print(f"Queued {item['id']}: \"{item['title']}\"\n  posts {when} ({item['status']}, {item['privacy']})\n"
          f"  thumbnail: {thumb}\n  Keep `python autoclip.py watch` running, or run `python youtube_poster.py run`.")


def cmd_make(a):
    cmd_new(a)
    proj = STORIES / (a.name or S.slug(a.premise, 40))
    a.project, a.limit = str(proj), None
    cmd_build(a)
    cmd_queue(a)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)

    def story_args(s):
        s.add_argument("premise", help='e.g. "zombie outbreak, 61 days trapped on a dead end street"')
        s.add_argument("--minutes", type=int, default=40)
        s.add_argument("--name", help="folder name (default: made from the idea)")

    def build_args(s):
        s.add_argument("--tts", choices=["kokoro", "say", "silent"], default="kokoro")
        s.add_argument("--images", choices=["auto", "openai", "placeholder", "folder"], default="auto")
        s.add_argument("--music", help="a music file to loop quietly under the narration")
        s.add_argument("--no-captions", action="store_true")
        s.add_argument("--no-approve", action="store_true")

    n = sub.add_parser("new")
    story_args(n)
    n.set_defaults(fn=cmd_new)

    b = sub.add_parser("build")
    b.add_argument("project")
    b.add_argument("--limit", type=int, help="only the first N scenes (a quick preview)")
    build_args(b)
    b.set_defaults(fn=cmd_build)

    q = sub.add_parser("queue")
    q.add_argument("project")
    q.add_argument("--no-approve", action="store_true")
    q.set_defaults(fn=cmd_queue)

    m = sub.add_parser("make")
    story_args(m)
    build_args(m)
    m.set_defaults(fn=cmd_make)

    a = p.parse_args()
    A.load_env()
    try:
        a.fn(a)
    except KeyboardInterrupt:
        print("\nStopped. Run the same command again to resume where it left off.")
    except RuntimeError as e:
        sys.exit(str(e))


if __name__ == "__main__":
    main()
