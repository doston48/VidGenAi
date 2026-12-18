"""Story props: read them from narration (or a 5th field), remember them per place, draw them."""
import re
from PIL import ImageDraw

INK = (8, 4, 8)
NUM = {"a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "last": 1}
WORDS = {"beans": r"(?:cans? of )?beans", "bottle": r"(?:water bottles?|bottles?(?: of water)?)", "wrapper": r"(?:food )?wrappers?",
         "backpack": r"backpacks?", "flashlight": r"flashlights?", "radio": r"radios?", "key": r"keys?",
         "blood": r"blood(?: stains?)?", "glass": r"broken glass", "empty": r"empty (?:cans?|containers?)", "candle": r"candles?"}

def update(stock, words, extra="", held=()):
    text = re.sub(r'"[^"]*"', " ", words.lower())
    for name, pattern in WORDS.items():
        m = re.search(rf"(?:\b(no|a|an|one|two|three|four|last)\s+)?(?:\w+ of )?\b{pattern}\b", text)
        if m and m[1] == "no": stock.pop(name, None)
        elif m and name not in held: stock[name] = NUM.get(m[1], stock.get(name, 1))
    for item in filter(None, (e.strip() for e in extra.split(","))):
        name, _, n = item.lstrip("-").partition("*")
        if name not in WORDS: raise ValueError(f"unknown prop '{name}'")
        if item.startswith("-"): stock.pop(name, None)
        else: stock[name] = int(n or 1)
    return dict(stock)

def one(d, name, x, y):
    box = lambda b, c, r=6: d.rounded_rectangle(b, r, fill=c, outline=INK, width=3)
    if name in ("beans", "empty"):
        box([x - 17, y - 44, x + 17, y], (150, 150, 160))
        if name == "beans":
            box([x - 17, y - 34, x + 17, y - 10], (176, 52, 40), 2)
            for a, b in ((-8, -24), (4, -19), (7, -28)): d.ellipse([x + a - 4, y + b - 3, x + a + 4, y + b + 3], fill=(236, 170, 90))
        else: d.ellipse([x - 15, y - 48, x + 15, y - 38], fill=(40, 30, 36), outline=INK, width=3)
    elif name == "bottle":
        box([x - 13, y - 62, x + 13, y], (96, 150, 190), 9); box([x - 7, y - 74, x + 7, y - 60], (220, 220, 230), 2)
        box([x - 13, y - 36, x + 13, y - 18], (230, 230, 236), 1)
    elif name == "candle":
        box([x - 9, y - 50, x + 9, y], (230, 224, 200), 3); d.polygon([(x, y - 78), (x + 9, y - 56), (x - 9, y - 56)], fill=(255, 190, 70), outline=INK)
    elif name == "wrapper": d.polygon([(x - 30, y - 4), (x - 18, y - 20), (x, y - 10), (x + 26, y - 18), (x + 18, y), (x - 10, y - 2)], fill=(190, 130, 50), outline=INK)
    elif name == "backpack":
        box([x - 30, y - 68, x + 30, y], (92, 40, 40), 20); box([x - 20, y - 32, x + 20, y - 6], (66, 28, 32), 8); d.arc([x - 14, y - 82, x + 14, y - 54], 180, 360, fill=INK, width=6)
    elif name == "flashlight": box([x - 32, y - 18, x + 16, y], (74, 74, 90)); box([x + 14, y - 24, x + 32, y + 4], (190, 190, 200), 3)
    elif name == "radio":
        box([x - 28, y - 42, x + 28, y], (64, 86, 66)); d.ellipse([x - 20, y - 32, x + 2, y - 10], fill=INK); box([x + 8, y - 32, x + 20, y - 24], (255, 150, 60), 1); d.line([(x + 18, y - 42), (x + 34, y - 80)], fill=INK, width=5)
    elif name == "key": d.ellipse([x - 24, y - 18, x - 4, y + 2], outline=(235, 184, 60), width=7); d.line([(x - 6, y - 8), (x + 28, y - 8), (x + 28, y + 4)], fill=(235, 184, 60), width=7)
    elif name == "blood":
        for a, b, r in ((0, 0, 20), (26, 4, 8), (-30, 2, 6), (40, -6, 4)): d.ellipse([x + a - r, y + b - r // 2, x + a + r, y + b + r // 2], fill=(120, 6, 18))
    else:
        for a in (-24, 0, 22): d.polygon([(x + a - 12, y), (x + a, y - 18), (x + a + 9, y - 2)], fill=(170, 200, 215), outline=INK)

def draw(im, stock, cx):
    """A table (or crate outside) with the supplies on it; spills and glass go on the floor."""
    if not stock: return
    d = ImageDraw.Draw(im)
    top = [n for n in stock if n not in ("blood", "glass") and stock[n] != "floor" for _ in range(min(stock[n], 4))]
    if top:
        w = max(180, len(top) * 62 + 30)
        for x in (cx - w // 2 + 16, cx + w // 2 - 30): d.rectangle([x, 540, x + 14, 612], fill=(66, 40, 34), outline=INK, width=3)
        d.rounded_rectangle([cx - w // 2, 530, cx + w // 2, 550], 5, fill=(112, 68, 48), outline=INK, width=4)
        for i, name in enumerate(top): one(d, name, cx - (len(top) - 1) * 31 + i * 62, 530)
    for i, name in enumerate(n for n in stock if n in ("blood", "glass") or stock[n] == "floor"): one(d, name, cx - 60 + i * 130, 622)

def handled(words, who_names):
    """'I picked up the flashlight' -> (character, 'pickup', 'flashlight')."""
    text = re.sub(r'"[^"]*"', " ", words.lower())
    who = "|".join(sorted(who_names, key=len, reverse=True))
    m = re.search(rf"\b({who}) (pick(?:s|ed)? up|drop(?:s|ped)?) (?:the |a |my |your )?(flashlight|radio|bottle|key|beans)\b", text)
    return (who_names[m[1]], "drop" if m[2].startswith("drop") else "pickup", m[3]) if m else None

def clutter(im, place):
    """Trash only, same spot every visit, so it never changes the story's supply counts."""
    if place != "ruins": return          # only wrecked places get debris; rooms stay tidy
    d = ImageDraw.Draw(im); r = __import__("random").Random(place)
    for _ in range(16 if place == "ruins" else 7):
        x = r.choice((r.randrange(30, 330), r.randrange(950, 1250)))
        one(d, r.choice(("wrapper", "wrapper", "empty", "glass")), x, r.randrange(575, 640))
    if place in ("ruins", "hall"):
        one(d, "backpack", 1180, 600)
        d.polygon([(60, 590), (170, 555), (185, 572), (78, 610)], fill=(82, 48, 40), outline=INK)   # broken plank

def destination(im, words):
    d = ImageDraw.Draw(im); text = words.lower()
    if re.search(r"(?:toward|towards|to|for) the (?:\w+ )?door", text):
        d.rectangle([1130, 330, 1240, 600], fill=(100, 58, 44), outline=INK, width=6); d.ellipse([1145, 462, 1163, 480], fill=(255, 190, 80))
    elif re.search(r"(?:toward|towards|to|for) the (?:\w+ )?boat", text):
        d.polygon([(1060, 540), (1275, 540), (1240, 600), (1095, 600)], fill=(150, 150, 162), outline=INK)
        d.rectangle([1130, 490, 1200, 540], fill=(120, 40, 44), outline=INK, width=4)
