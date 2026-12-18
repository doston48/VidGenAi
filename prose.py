"""Plain English -> scene lines. Each sentence becomes a scene; the renderer reads objects, actions and feelings from the words."""
import re
import locales

PLACES = [("hall", r"elevator|hallway|corridor|lobby|front door|doorway|entrance|foyer|\\bstairs|staircase|stairwell|banister"), ("kitchen", r"kitchen|fridge|refrigerator|stove"),
          ("bedroom", r"bedroom|\bbed\b|closet|wardrobe|nightstand|pillow"), ("rooftop", r"rooftop|\broof\b"), ("river", r"river|\bdock\b"),
          ("woods", r"woods"), ("ruins", r"ruins|rubble"), ("street", r"street|sidewalk|\broad\b|streetlight")]
NEW = r"(?:arrived at|walked into|entered|stepped into|inside|went to|drove to|ran to|reached)(?: the| a)? ([a-z]{4,}(?: [a-z]{4,})?)"
NOT_PLACES = set("dark middle distance night moment silence morning corner front back door window light water other same first last end".split())
GENRES = [("scifi", r"spaceship|alien|robot|galaxy|planet|laser|android|space station"), ("fantasy", r"wizard|dragon|magic|spell|\belf\b|kingdom"),
          ("comedy", r"funny|joke|silly|prank|hilarious"), ("mystery", r"detective|murder|clue|suspect|investigat"), ("historical", r"medieval|knight|emperor|colony|\b1[0-9]{3}\b"),
          ("emotional", r"funeral|grandmother|goodbye|forgive|reunion"), ("horror", r"ghost|haunted|zombie|monster|demon|curse|blood")]
WHO = [("june", r"\b(?:june|jane)\b|\bshe\b|\bher\b"), ("neighbor", r"\bcal\b|neighbou?r"), ("old", r"old man|\bthe man\b"), ("shade", r"stranger|\bfigure\b|shadow|creature|monster|silhouette|intruder|\ba man\b"),
       ("me", r"\bi\b|\bmy\b|\bme\b|main character|narrator|protagonist|\bhe\b|\bwe\b|\bhis\b")]

def to_scenes(text):
    low_all = text.lower(); out, place, present = [], "bedroom", ["me"]
    g = next((n for n, pat in GENRES if re.search(pat, low_all)), None)
    if g: out.append(f"genre|{g}")
    for s in filter(None, (x.strip() for x in re.split(r"(?:(?<=[.!?])|(?<=[.!?][\"”]))\s+", text.strip()))):
        low = s.lower(); before = place
        kind = next((k for k in locales.KINDS if re.search(rf"\b{k}", low)), None)
        m = re.search(NEW, low)
        guess = m[1].split()[-1] if m and m[1].split()[-1] not in NOT_PLACES else None
        place = kind or next((p for p, pat in PLACES if re.search(pat, low)), None) or guess or place
        who = list(dict.fromkeys(w for w, pat in WHO if re.search(pat, low))) or present
        if "me" not in who and re.search(r"\bhe\b|\bi\b", low): who.insert(0, "me")
        present = list(dict.fromkeys(who + [p for p in present if p in ("me", "june")]))[:3]
        shot = "auto" if re.search(r"phone|message|\btext", low) else "wide" if place != before or not out else "close" if re.search(r"terrified|scream|cried|gasp|froze|shocked", low) else "auto"
        crowd = re.search(r"people [^.]*?(?:running|ran|fled|fleeing|screaming)|crowd|everyone [^.]*?(?:ran|running|fled)", low)
        if re.search(r"\boutside\b|looked out|looks out|out (?:of )?the window", low) or crowd:     # show what is outside, not the room
            there = 'ruins' if re.search(r'abandon|destroy|wreck|rubble|ruin|zombie|apocalyp', low) else 'street'
            out.append(f"{there}|{'crowd:run' if crowd else 'none'}|wide|{s}"); place = before; continue
        out.append(f"{place}|{','.join(f'{w}:stand' for w in present)}|{shot}|{s}")
    return "\n".join(out)
