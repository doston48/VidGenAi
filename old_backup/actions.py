"""Who does what to whom, and where everyone moves. Targets are written who:verb@target."""
import re

NAMES = {"i": "me", "you": "me", "me": "me", "my": "me", "your": "me", "june": "june", "jane": "june", "cal": "neighbor",
         "the old man": "old", "the man": "old", "my neighbor": "neighbor", "your neighbor": "neighbor", "the neighbor": "neighbor"}
VERBS = {"flee": r"(?:ran|runs|run|backed|walked|walks|walk) away from", "follow": r"(?:follow|follows|followed)",
         "chase": r"(?:chase|chases|chased|ran after|runs after|run after)",
         "approach": r"(?:walk|walks|walked|run|runs|ran) (?:toward|towards|up to|to)|(?:approach|approaches|approached)",
         "grab": r"(?:grab|grabs|grabbed)", "point": r"(?:point|points|pointed) at"}
MOTION = ("flee", "follow", "chase", "approach")
WHO = "|".join(sorted(NAMES, key=len, reverse=True))

def read(words):
    """(actor, verb, target) only for 'SUBJECT VERB OBJECT'. A name merely appearing does nothing."""
    text = words.lower().replace("’", "'")
    text = re.sub(r'"[^"]*"', " ", text)                      # spoken lines are not stage directions
    for verb, pattern in VERBS.items():
        m = re.search(rf"\b({WHO})\s+(?:\w+ly\s+)?(?:{pattern})\s+({WHO})\b", text)
        if m and NAMES[m[1]] != NAMES[m[2]]:
            return NAMES[m[1]], verb, NAMES[m[2]]
    return None

def assign(cast, words):
    """cast = [[who, action, mood], ...]. A clear sentence overrides the line's actions."""
    text = re.sub(r'"[^"]*"', " ", words.lower())
    pair = re.search(rf"\b({WHO}) and ({WHO}) (?:both )?(ran|run|walked|walk)\b", text)
    if pair:                                  # "Cal and I ran": same pose, same direction
        pose = "run" if pair[3] in ("ran", "run") else "walk"
        old = {e[0]: e for e in cast}
        for who in (NAMES[pair[1]], NAMES[pair[2]]): old[who] = [who, pose, old.get(who, [0, 0, None])[2]]
        cast = list(old.values())
    if re.search(r"\blook(?:s|ed)? (?:back|behind)", text):
        return [[w, "runglance" if a == "run" else "glance", m] for w, a, m in cast]
    his = re.search(rf"\b({WHO}) (?:grab|grabs|grabbed) (his|her) shoulder", text)
    if his:
        other = [e[0] for e in cast if (e[0] == "june") == (his[2] == "her") and e[0] != NAMES[his[1]]]
        if other: words = f"{his[1]} grabbed {'june' if other[0] == 'june' else 'cal' if other[0] == 'neighbor' else 'the man'}"
    found = read(words)
    if not found:
        return cast
    actor, verb, target = found
    old = {e[0]: e for e in cast}
    out = [[actor, f"{verb}@{target}", old.get(actor, [0, 0, None])[2]],
           [target, "stand", old.get(target, [0, 0, None])[2] or ("shock" if verb in ("flee", "grab") else None)]]
    return out + [[w, "stand", e[2]] for w, e in old.items() if w not in (actor, target)]

def stage(cast, positions):
    """Returns (who, pose, mood, start_x, end_x, face) for each character; the actor is drawn last."""
    plan = {}
    for i, (who, act, mood) in enumerate(cast):
        x = [400, 880, 640][i % 3] if len(cast) > 1 else 640
        x = positions.get(who, x)
        face = 1 if x <= 640 else -1
        drift = {"walk": 150, "run": 250, "back": -90}.get(act, 0) * face
        plan[who] = [who, act, mood, x - drift / 2 if drift else x, x + drift / 2 if drift else x, face]
    group = [e for e in cast if e[1] in ("run", "walk", "runglance")]
    if len(group) > 1:                        # travelling together: one direction, side by side
        for i, e in enumerate(group):
            p = plan[e[0]]
            p[3], p[4], p[5] = 260 + i * 210, 650 + i * 210, 1
    for who, act, mood in cast:
        if act in ("pickup", "drop"): plan[who][5] = -1      # reach with the same hand that carries items
        if "@" not in act:
            continue
        verb, target = act.split("@")
        if target not in plan:
            continue
        a, t = plan[who], plan[target]
        side = -1 if a[3] <= t[3] else 1                     # which side of the target the actor is on
        if verb == "flee":                                   # starts close, ends far; target stays put
            tx = 640 - side * 330
            a[1], a[3], a[4], a[5] = "run", tx + side * 150, tx + side * 760, side
            t[3] = t[4] = tx; t[5] = side
        elif verb == "approach":
            tx = 640 - side * 240
            a[1], a[3], a[4], a[5] = "walk", tx + side * 520, tx + side * 180, -side
            t[3] = t[4] = tx; t[5] = side
        elif verb == "follow":                               # same pace, constant gap, leader ahead
            way = -side
            t[1], t[3], t[4], t[5] = "walk", 640 - way * 200, 640 + way * 430, way
            a[1], a[3], a[4], a[5] = "walk", t[3] - way * 260, t[4] - way * 260, way
        elif verb == "chase":                                # gap shrinks from 450 to 200
            way = -side
            t[1], t[2], t[3], t[4], t[5] = "run", t[2] or "panic", 640 - way * 50, 640 + way * 480, way
            a[1], a[2], a[3], a[4], a[5] = "chase", a[2] or "angry", t[3] - way * 450, t[4] - way * 200, way
        else:                                                # grab, point
            tx = 640 - side * 90
            x = tx + side * (168 if verb == "grab" else 340)
            a[1], a[3], a[4], a[5] = verb, (x + side * 90 if verb == "grab" else x), x, -side   # grabber steps in
            t[3] = t[4] = tx; t[5] = side
    for p in plan.values():
        p[3], p[4] = (min(1170, max(110, v)) for v in (p[3], p[4]))
    return sorted(plan.values(), key=lambda p: any(c[0] == p[0] and "@" in c[1] for c in cast))

# ---------- plain-English understanding: emotions, opening things, backing away ----------
NAMES.update({"the stranger": "shade", "a stranger": "shade", "the figure": "shade", "a figure": "shade", "the shadow": "shade", "the creature": "shade", "the monster": "shade", "the intruder": "shade", "the main character": "me", "the narrator": "me", "the protagonist": "me", "we": "me", "cal": "neighbor"})
EMO = {"terrified": r"terrified|petrified|horrified|scream\w*", "fear": r"scared|afraid|frightened|fear\w*", "worried": r"worried|anxious|uneasy|concerned",
       "nervous": r"nervous|trembl\w+|shaking|shook|shiver\w*", "confused": r"confused|puzzled|baffled|bewildered", "shock": r"shocked|stunned|froze|frozen|speechless",
       "surprised": r"surprised|gasped|startled", "crying": r"crying|cried|sobb\w+|wept|tears", "sad": r"\bsad\b|heartbroken|sighed|frowned|grief|gloomy",
       "angry": r"angry|furious|glared|yelled|shouted|snapped|\bmad\b", "happy": r"happy|relieved|delighted|glad|cheerful", "smiling": r"smil\w+|grinn\w+|smirk\w*",
       "laughing": r"laugh\w+|giggl\w+", "suspicious": r"suspicious\w*|squint\w*|doubt\w*|eyed", "exhausted": r"exhausted|tired|drained|yawn\w*|weary"}
SUBJECT = rf"\b({WHO}|he|she|they|i)\b"

def understand(words, cast):
    """'June looks terrified and starts backing away' -> june gets a terrified face and the 'back' action."""
    text = re.sub(r'"[^"]*"', " ", words.lower()); cast = [list(e) for e in cast]
    global WHO, SUBJECT
    WHO = "|".join(sorted(NAMES, key=len, reverse=True)); SUBJECT = rf"\b({WHO}|he|she|they|i)\b"      # include names added after import
    clauses = re.split(r"[.;!?,]| and | but | then ", text)
    prev = None if any(re.search(SUBJECT, c) for c in clauses) else (cast[0][0] if cast else "me")
    for clause in clauses:
        m = re.search(SUBJECT, clause)
        if m:
            w = m[1]
            who = ("june" if w == "she" else next((e[0] for e in cast if e[0] != "june"), "me") if w in ("he", "they") else "me" if w == "i" else NAMES.get(w, prev))
        else: who = prev
        if who is None: continue
        prev = who
        entry = next((e for e in cast if e[0] == who), None)
        wants = None
        if re.search(r"\b(?:backing|backs|backed|stepp\w+|steps?) (?:away|back|off)\b", clause): wants = "back"
        elif re.search(r"\b(?:pick(?:s|ed)? up|answer\w*|holds?|held|checks?|checked|looked at) (?:the |his |her |my )?(?:phone|it)\b", clause) and re.search(r"phone", text): wants = "phone"
        elif re.search(r"\bopen(?:s|ed|ing)?\b", clause) and not re.search(r"\b(?:elevator|doors? opened|eyes)\b", clause): wants = "reach"
        mood = next((k for k, p in EMO.items() if re.search(p, clause)), None)
        if not (wants or mood): continue
        if not entry: entry = [who, "stand", None]; cast.append(entry)
        if wants and entry[1] in ("stand", "phone", "look"): entry[1] = wants
        if mood and not entry[2]: entry[2] = mood
    return cast

STRONG = r"blood|scream|dead|death|zombie|bitten|terrified|knock|corpse|behind you|chased|ran\b|trapped|monster"
MILD = r"dark|silence|cold|creak|whisper|never|alone|watching|strange|missing|empty|shadow|afraid|scared|gone|unknown"
SAD = r"funeral|grief|goodbye|lost|sorry|died|tears|lonely|miss(?:ed|ing)?\b"
def tone(words, cast):
    """No default smiles: a face matches the moment. Dark or sad moments also cancel any smile."""
    t = words.lower(); strong, mild, sad = re.search(STRONG, t), re.search(MILD, t), re.search(SAD, t)
    for e in cast:
        if e[2] in ("happy", "smiling", "laughing") and (strong or mild or sad) and not re.search(r"relief|joke|funny", t): e[2] = None
        if not e[2]: e[2] = "fear" if strong else "nervous" if mild else "sad" if sad else "serious" if re.search(r"\?|\bbut\b|\bthen\b|suddenly", t) else "neutral"
    return cast
