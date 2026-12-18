"""Horizontal or vertical output, short colored captions, and the on-screen clock/counter."""
import re
from PIL import ImageDraw, ImageFilter

STRONG = ["never", "don't", "knock", "name", "dead", "behind", "blood", "teeth", "gone", "coming", "bitten", "answers", "creaks", "whispers"]

def key_word(chunk):
    """At most one highlighted word per caption, and most captions only if it is a strong one."""
    clean = [w.strip('".,?!').lower() for w in chunk]
    for strong in STRONG:
        for i, w in enumerate(clean):
            if w.startswith(strong): return i
    return None

S = 1.0                                  # 1.5 when exporting Full HD

def hd(im):
    from PIL import Image
    return im.resize((int(im.width * S), int(im.height * S)), Image.LANCZOS).filter(ImageFilter.UnsharpMask(1.4, 60, 2))

def size(vertical): return (720, 1280) if vertical else (1280, 720)

def reframe(im, xs):
    """Vertical: crop around the people (xs = their positions) and fill the rest with a blurred copy."""
    crop = 1280 if xs is None else min(1000, max(520, (max(xs) - min(xs) + 340) if xs else 640))
    mid = 640 if not xs or xs is None else (max(xs) + min(xs)) / 2
    left = int(min(max(mid - crop / 2, 0), 1280 - crop))
    front = im.crop((left, 0, left + int(crop), 720))
    front = front.resize((720, int(720 * 720 / crop)))
    back = im.crop((438, 0, 842, 720)).resize((180, 320)).filter(ImageFilter.GaussianBlur(5)).resize((720, 1280)).point(lambda v: v // 2)
    back.paste(front, (0, (1280 - front.height) // 2 - 40))
    return back

def chunks_of(words):
    out, cur = [], []
    for w in words.split():
        cur.append(w)
        if len(cur) == 3 or w.rstrip('"')[-1:] in ".?!,":      # break where the voice pauses
            out.append(cur); cur = []
    return out + ([cur] if cur else [])

def caption(im, words, progress, font, vertical, y=None):
    chunks = chunks_of(words)
    if not chunks or progress < 0 or progress >= 1.15: return
    # each chunk gets time in proportion to how long it takes to say, plus its pause
    weight = [sum(len(w) + 1 for w in c) + (6 if c[-1].rstrip('"')[-1:] in ".?!" else 0) for c in chunks]
    total, run = sum(weight), 0
    for chunk, share in zip(chunks, weight):
        run += share
        if progress * total <= run: break
    d = ImageDraw.Draw(im); w, h = im.size
    f = font.font_variant(size=int((60 if vertical else 52) * S))
    text = " ".join(chunk).upper()
    while f.getlength(text) > w - 50 * S: f = f.font_variant(size=f.size - 3)
    x = (w - f.getlength(text)) / 2
    hot = key_word(chunk)
    for i, word in enumerate(chunk):
        d.text((x, y * S if y else (h - (230 if vertical else 36) * S)), word.upper(), font=f, anchor="lm",
               fill=(255, 48, 56) if i == hot else "white", stroke_width=int(7 * S), stroke_fill="black")
        x += f.getlength(word.upper() + " ")

class Counter:
    """'@HE ARRIVES IN 0:20' counts down in real time, then becomes a knock counter. Other text just shows."""
    def __init__(self): self.title, self.left, self.text, self.age, self.knocks = "", None, "", 9, 0
    def set(self, value):
        m = re.match(r"(.*?\bIN)\s+(\d+):(\d\d)$", value)
        k = re.match(r"KNOCKS (\d+)/", value)
        self.left = int(m[2]) * 60 + int(m[3]) if m else None
        self.title, self.text, self.age = (m[1] if m else ""), ("" if value == "OFF" else value), 0
        if k: self.knocks = int(k[1])
    def tick(self, dt, knocked):
        self.age += dt
        if self.left is not None:
            self.left -= dt
            if self.left <= 0: self.left, self.text, self.knocks, self.age = None, "KNOCKS 0/3", 0, 0
        if knocked and self.text.startswith("KNOCKS"):
            self.knocks = min(3, self.knocks + knocked); self.age = 0
        if self.left is not None:
            self.age += 0 if int(self.left + dt) == int(self.left) else -self.age if self.left < 10 else 0
            s = int(self.left + 0.99); return f"{self.title} {s // 60}:{s % 60:02d}"
        return f"KNOCKS {self.knocks}/3" if self.text.startswith("KNOCKS") else self.text

def hud(im, label, font, vertical, age=9):
    if not label: return
    d = ImageDraw.Draw(im); f = font.font_variant(size=int(44 * S)); y = int((120 if vertical else 24) * S)
    flash = age < 0.5 or (" IN 0:0" in label and age % 1 < 0.25)       # pulses in the last seconds
    d.rounded_rectangle([24 * S, y, 60 * S + f.getlength(label), y + 70 * S], 10, fill=(190, 14, 28) if flash else (10, 4, 8), outline=(255, 50, 60), width=4)
    d.text((42 * S, y + 35 * S), label, font=f, anchor="lm", fill="white" if flash else (255, 80, 80))

def lift(im):
    """Widescreen: raise the picture so captions sit in a clean bar under the characters."""
    out = im.crop((0, 70, 1280, 790)); out.paste((6, 3, 8), (0, 648, 1280, 720))
    return out

def choice_tall(art, bg, a, b, t, font):
    im = bg.crop((437, 0, 842, 720)).resize((720, 1280)).point(lambda v: v // 2)
    people = art.crop((0, 0, 900, 720)).resize((720, 576)); im.paste(people, (0, 704))
    d = ImageDraw.Draw(im)
    for i, (y, text) in enumerate(((250, a), (470, b))):
        hot = text.startswith("*") or (i == 0 and not b.startswith("*"))
        title, _, small = text.lstrip("*").partition("~")
        d.rounded_rectangle([40, y, 680, y + 180], 16, fill=(130, 8, 22) if hot else (16, 12, 18), outline=(255, 70, 76) if hot else (110, 100, 110), width=6)
        for words, size_, dy in ((title.upper(), 60, 70), (small, 34, 135)):
            f = font.font_variant(size=size_)
            while f.getlength(words) > 600: f = f.font_variant(size=f.size - 2)
            d.text((360, y + dy), words, font=f, anchor="mm", fill="white")
    return im

def caption_timed(im, timeline, t, font, vertical, y=None):
    """Subtitles that follow the narrator: each short phrase appears when its first word is spoken."""
    chunks, cur = [], []
    for w in timeline:
        cur.append(w)
        if len(cur) == 3 or w[0].rstrip('"')[-1:] in ".?!,": chunks.append(cur); cur = []
    if cur: chunks.append(cur)
    for i, c in enumerate(chunks):
        end = chunks[i + 1][0][1] if i + 1 < len(chunks) else c[-1][2] + 0.4
        if c[0][1] <= t < min(end, c[-1][2] + 0.45): return caption(im, " ".join(w[0] for w in c), 0.01, font, vertical, y)
