"""Layered sound made with numpy. Put sounds/<name>.wav (16-bit mono, 24 kHz) to use your own file."""
import re, wave
from pathlib import Path
import numpy as np

SR = 24000
rng = np.random.default_rng(4)
T = lambda s: np.arange(int(s * SR)) / SR
def noise(s, smooth): return np.convolve(rng.standard_normal(int(s * SR)), np.ones(smooth) / smooth, "same")
def tone(f, s): return np.sin(2 * np.pi * f * T(s))

def thud(f=90, s=0.3, d=18): t = T(s); return (np.sin(2 * np.pi * f * t) + 0.6 * noise(s, 12)) * np.exp(-d * t)
def knock(): return 0.7 * thud(140, 0.25, 28)
def step(): return 0.35 * thud(70, 0.2, 30)
def creak():
    t = T(1.8); f = 260 + 90 * np.sin(2.1 * t) + 60 * t
    return 0.12 * np.sign(np.sin(2 * np.pi * np.cumsum(f) / SR)) * (0.5 + 0.5 * np.sin(2 * np.pi * 23 * t)) * np.sin(np.pi * t / 1.8)
def scratch(): t = T(1.4); return 0.25 * (noise(1.4, 2) - noise(1.4, 8)) * np.maximum(0, np.sin(2 * np.pi * 3 * t))
def static(): return 0.12 * rng.standard_normal(int(0.9 * SR)) * (0.6 + 0.4 * np.sign(tone(11, 0.9)))
def whisper(): t = T(1.5); return 0.35 * (noise(1.5, 3) - noise(1.5, 14)) * np.abs(np.sin(2 * np.pi * 2.3 * t)) * np.sin(np.pi * t / 1.5)
def breath(): t = T(2.2); return 0.5 * noise(2.2, 10) * np.maximum(0, np.sin(2 * np.pi * 0.9 * t)) ** 2
def thunder(): t = T(2.5); return 2.2 * noise(2.5, 90) * np.exp(-1.4 * t)
def sting():
    t = T(1.6); a = sum(tone(f, 1.6) for f in (110, 117, 233, 466, 494)) * 0.09
    return (a + 0.4 * noise(1.6, 4) * np.exp(-14 * t)) * np.exp(-2.2 * t)
def heartbeat():
    a = np.zeros(int(2.4 * SR))
    for at in (0, 0.28, 1.1, 1.38):
        b = thud(55, 0.25, 22) * 0.6; i = int(at * SR); a[i:i + len(b)] += b
    return a

def buzz(): t = T(0.7); return 0.3 * np.sign(np.sin(2 * np.pi * 140 * t)) * (np.sin(2 * np.pi * 9 * t) > 0)
def ring(): t = T(1.2); return 0.25 * (np.sin(2 * np.pi * 880 * t) + np.sin(2 * np.pi * 660 * t)) * (np.sin(2 * np.pi * 6 * t) > 0) * np.exp(-0.6 * t)

SOUNDS = dict(buzz=buzz, ring=ring, knock=knock, step=step, creak=creak, scratch=scratch, static=static, whisper=whisper, breath=breath,
              thunder=thunder, sting=sting, heartbeat=heartbeat)
CUES = {"knock": r"\bknock", "creak": r"creak|door (?:slowly )?open", "step": r"footsteps?|upstairs|walking",
        "scratch": r"scratch", "static": r"\bradio", "whisper": r"whisper", "breath": r"breath", "thunder": r"thunder",
        "heartbeat": r"terrified|heart|froze|frozen", "sting": r"suddenly|appeared|standing there|behind (?:you|me)|was gone|your own"}
CUES = {**{"buzz": r"buzz|vibrat", "ring": r"\brang\b|ringing|ringtone|phone rings?"}, **CUES}
COUNT = {"once": 1, "twice": 2, "two": 2, "three": 3, "four": 4}

def clip(name):
    f = Path("sounds") / f"{name}.wav"
    if f.exists():
        with wave.open(str(f)) as w: return np.frombuffer(w.readframes(w.getnframes()), np.int16) / 32768
    return SOUNDS[name]()

def cues(words, extra=""):
    """Sounds this line calls for, as (name, how_many). '!knock*3' in the 5th field overrides."""
    forced = [e.strip()[1:].partition("*") for e in extra.split(",") if e.strip().startswith("!")]
    if forced: return [(n, int(c or 1)) for n, _, c in forced if n in SOUNDS]
    text, out = words.lower(), []
    for name, pattern in CUES.items():
        if name == "knock" and re.search(r"(third|next) knock", text): continue      # talking about it, not hearing it
        if re.search(pattern, text):
            m = re.search(r"\b(once|twice|two|three|four)\b", text)
            out.append((name, COUNT[m[1]] if name == "knock" and m else 5 if name == "step" else 1))
    return out[:2]                       # never a wall of noise

def events(found):
    a = []
    for name, count in found:
        gap = 0.6 if name == "knock" else 0.42
        for i in range(count):
            level = (0.35 + 0.65 * (i + 1) / count) if name == "step" else 1.0   # footsteps come closer
            a.append((name, clip(name) * level, gap if i < count - 1 else len(clip(name)) / SR))
    return a

def length(voice, found, pause):
    """Scene length: narration, then (after silence for a scare) the effects."""
    hush = 0.7 if any(n == "sting" for n, _ in found) else 0.15
    return max(0.2 + len(voice) / SR + pause, 0.2 + len(voice) / SR + hush + sum(g for _, _, g in events(found)) + 0.3)

def knock_times(voice, found):
    at = 0.2 + len(voice) / SR + (0.7 if any(n == "sting" for n, _ in found) else 0.15); out = []
    for name, _, gap in events(found):
        if name == "knock": out.append(at)
        at += gap
    return out

def mix(path, voice, secs, place, acts, found, tension, impact=False, left=None):
    n = int(secs * SR); t = np.arange(n) / SR
    bed = (0.012 + 0.025 * tension) * (np.sin(2 * np.pi * 48 * t) + np.sin(2 * np.pi * 50.5 * t))       # drone builds
    if place in ("street", "ruins", "rooftop", "river"): bed += noise(secs, 5)[:n] * 0.03             # rain
    if place in ("woods", "rooftop"): bed += noise(secs, 200)[:n] * 0.22                              # wind
    else: bed += noise(secs, 60)[:n] * 0.025                                                          # room tone
    bed *= np.minimum(1, np.minimum(t / 0.25, (secs - t) / 0.25))
    start = int(0.2 * SR); end = min(n, start + len(voice))
    if any(name == "sting" for name, _ in found): bed[end:min(n, end + int(0.7 * SR))] *= 0.05        # silence first
    out = bed.copy()
    def add(sound, at, gain):
        i = int(at * SR)
        if 0 <= i < n: out[i:i + len(sound)] += sound[:n - i] * gain
    if impact: add(thud(48, 1.2, 4), 0, 0.9); add(sting(), 0, 0.5)       # rule card slam
    if left is not None:                                    # clock ticks; boom when it reaches zero
        for k in range(1, int(min(secs, left)) + 1): add(thud(900, 0.06, 90), k - (left % 1 and 1 - left % 1), 0.12 if left - k > 5 else 0.25)
        if left <= secs: add(thud(45, 1.5, 3), left, 0.6)
    voice = voice * (0.8 / max(0.05, np.abs(voice).max()))
    pace = 0.28 if "run" in acts else 0.52 if "walk" in acts else 0
    if pace:
        for at in np.arange(0.2, secs - 0.3, pace): add(step(), at, 0.45)
    at = end / SR + (0.7 if any(name == "sting" for name, _ in found) else 0.15)
    for name, sound, gap in events(found):
        add(sound, at, 0.55); at += gap
    out[start:end] = out[start:end] * 0.55 + voice[:end - start]                                      # duck under voice
    with wave.open(path, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes((np.tanh(out) * 32767).astype(np.int16).tobytes())

def radio_voice(voice):
    v = voice - np.convolve(voice, np.ones(12) / 12, "same")
    return np.concatenate([static()[: SR // 2], np.clip(v * 3.5, -0.4, 0.4) + 0.02 * rng.standard_normal(len(v))])

def speak(words, tts):
    """On radio lines the quoted part comes through static, distorted."""
    parts = re.split(r'"([^"]+)"', words)
    if "radio" not in words.lower() or len(parts) < 3: return tts(words)
    return np.concatenate([radio_voice(tts(p)) if i % 2 else tts(p) for i, p in enumerate(parts) if re.search(r"\w", p)])

# ---------- narrator: phrase-by-phrase delivery with real pauses, and the timing that drives the subtitles ----------
SLOW = re.compile(r"knock|never|behind|dark|whisper|alone|dead|blood|creak|name|coming|gone|silence|cold|watching|breath", re.I)
PAUSE = {".": .22, "?": .3, "!": .18, ",": .06, ";": .15, ":": .2, "—": .3, "…": .4}
EXCITE = re.compile(r"suddenly|finally|escaped|burst|won\b|run\b|ran\b|found", re.I)
REVEAL = re.compile(r"^(then|but|suddenly|except|until|and then|behind|that was when)\b", re.I)
RULE_WORDS = "one two three four five six seven eight nine ten".split()

def _trim(a, thr=0.012, keep=int(0.03 * SR)):
    idx = np.where(np.abs(a) > thr)[0]
    return a[max(0, idx[0] - keep): idx[-1] + keep] if len(idx) else a

def _join(parts):
    """parts = [(audio, [(word, start, end)])] -> one audio and one timeline."""
    out, tl, at = [], [], 0.0
    for a, t in parts:
        tl += [(w, s + at, e + at) for w, s, e in t]; out.append(a); at += len(a) / SR
    return (np.concatenate(out) if out else np.zeros(0)), tl

def narrate(words, tts, tension=0.0, slow=0.0):
    """One calm voice. Slower for creepy lines and short punchy ones, a pause before each reveal, pauses that follow the punctuation."""
    phrases = [p for p in re.split(r"(?<=[.?!,;:—…])\s+", words.strip()) if p.strip()]
    parts = []
    for i, p in enumerate(phrases):
        n_words = len(p.split())
        hot = p.rstrip().endswith('!') or bool(EXCITE.search(p)); eerie = bool(SLOW.search(p))
        speed = 1.2 + (0.09 if hot else 0) - (0.1 if eerie else 0) - 0.05 * tension - slow - (0.02 if n_words <= 3 else 0) + 0.03 * np.sin(i * 2.1)
        a = _trim(np.asarray(tts(p, min(1.3, max(0.95, speed))), dtype=np.float32))
        a = a * (1.18 if hot else 0.8 if eerie else 1.0) * (1.1 if n_words <= 3 or (i and REVEAL.match(p)) else 1.0)     # louder when excited, hushed when eerie
        end = p.rstrip('"')[-1]
        pause = 0 if i == len(phrases) - 1 else PAUSE.get(end, 0.1) + (0.28 if i + 1 < len(phrases) and REVEAL.match(phrases[i + 1]) else 0)
        tokens = p.split(); weight = sum(len(w) for w in tokens) or 1; at = 0.0; tl = []
        for w in tokens:
            d = len(a) / SR * len(w) / weight; tl.append((w, at, at + d)); at += d
        parts.append((np.concatenate([a, np.zeros(int(pause * SR), np.float32)]), tl))
    return _join(parts)

def speak(words, tts, tension=0.0, slow=0.0):
    """Returns (voice, timeline). Radio quotes come through static and distortion."""
    parts = re.split(r'"([^"]+)"', words)
    if "radio" not in words.lower() or len(parts) < 3: return narrate(words, tts, tension, slow)
    out = []
    for i, p in enumerate(parts):
        if not re.search(r"\w", p): continue
        if i % 2:
            a = radio_voice(np.asarray(tts(p, 0.9), dtype=np.float32)); toks = p.split(); w_ = sum(len(x) for x in toks) or 1; at = 0.5
            span = len(a) / SR - 0.5; tl = []
            for x in toks: tl.append((x, at, at + span * len(x) / w_)); at += span * len(x) / w_
            out.append((np.concatenate([a, np.zeros(int(0.15 * SR), np.float32)]), tl))
        else: out.append(narrate(p, tts, tension, slow))
    return _join(out)
