"""Story writing (plan -> chapters with memory -> edit) kept separate from scene direction."""
import json, urllib.request

STYLE = """STORY STYLE:
- Open on the viewer's situation, place and premise in two short sentences, with some dry humor.
- Second person ("you") unless another voice clearly fits better. Plain, specific, human.
- Time moves forward in labelled chapters (days, hours, weeks) that suit THIS premise.
- Each chapter: a problem, a decision, a consequence, which causes the next problem.
- Numbers and objects only when they affect a choice (food, money, distance, deadline).
- 2 or 3 threads tied to the central premise. Clues planted early pay off at the end.
- The ending resolves the goal. No forced twist.
- Narration is spoken: short punchy sentences, a hook in the first line, a comma, colon or ellipsis right before each reveal, and each section ends on something that makes people need the next."""

def plan_prompt(idea, chapters):
    return (f"{STYLE}\nIdea: {idea}\nPlan an original story. Reply as JSON: "
            '{"premise":"","goal":"","mystery_answer":"","characters":["name: who, what they want"],'
            '"facts":{"starting supplies, places, injuries":""},'
            f'"chapters":[{{"time":"","problem":"","decision":"","consequence":"","clue":""}}]}} with {chapters} chapters.')

def chapter_prompt(plan, facts, so_far, ch):
    return (f"{STYLE}\nPLAN: {json.dumps(plan)}\nFACTS RIGHT NOW (never contradict): {json.dumps(facts)}\n"
            f"STORY SO FAR ENDS: {so_far[-1500:]}\nWrite only this chapter, 150 to 250 words, starting with its time: "
            f'{json.dumps(ch)}\nReply as JSON: {{"text":"","facts":{{the updated facts}}}}')

def edit_prompt(story):
    return (f"{STYLE}\nYou are a harsh editor. Check: clear premise, logical progression, different chapters, "
            "consequences, consistent details, open questions, earned ending. Reply as JSON: "
            '{"fixes":[{"chapter":1,"problem":""}]} listing only real weaknesses.\n'
            + "\n".join(f"CHAPTER {i + 1}: {c}" for i, c in enumerate(story)))

DIRECT = """Turn this finished story into scenes without changing its words, one to three sentences each.
place: ANY location word that fits the story (hospital, school, office, basement, garage, forest, spaceship, lighthouse...) or street bedroom hall woods kitchen rooftop ruins river. Optional first line: genre|horror (or comedy, scifi, fantasy, mystery, historical, emotional, adventure, survival). Move to a new place whenever the story does. who: me june old neighbor (never invent others).
Items go after the action, like neighbor:stand+bandage or me:walk+flashlight, and stay until -flashlight.
Items: bandage flashlight bottle key radio.
When one person acts on another, name the target: old:flee@june, me:follow@june, june:chase@old,
me:approach@june, june:grab@me. The target is written as stand.
Shot "detail" is a close-up of objects; use it when the words list supplies. Optional 5th field sets props:
kitchen|none|detail|words|bottle*2,beans. Props: beans bottle wrapper backpack flashlight radio key blood glass empty.
Emotions go last, like june:grab~angry. Emotions: calm angry fear panic sad shock. Action grab works with shot ots. action: stand walk run sit point phone scared back look reach kneel.
More places: ruins river. shot: wide medium close ots pov. Use who:action "none" for scenery-only
shots and "crowd:run" for fleeing people. Show what the words describe. At one real dilemma add:
choice|TITLE~short line|TITLE~short line|narration
The action must match the words. Never use the | mark in narration."""

def ollama(prompt):
    body = json.dumps({"model": "llama3.2", "prompt": prompt, "stream": False, "format": "json",
                       "options": {"num_ctx": 8192}}).encode()
    with urllib.request.urlopen("http://localhost:11434/api/generate", body, timeout=900) as r:
        return json.loads(json.load(r)["response"])

def generate(idea, long=False, say=print, ask=ollama):
    say("Planning chapters...")
    plan = ask(plan_prompt(idea, 7 if long else 4))
    facts, story = plan.get("facts", {}), []
    for i, ch in enumerate(plan["chapters"]):
        say(f"Writing chapter {i + 1}...")
        out = ask(chapter_prompt(plan, facts, " ".join(story), ch))
        story.append(out["text"]); facts = out.get("facts") or facts
    say("Editing...")
    for fix in ask(edit_prompt(story)).get("fixes", [])[:3]:
        i = int(fix.get("chapter", 0)) - 1
        if 0 <= i < len(story):
            story[i] = ask(f"{STYLE}\nPLAN: {json.dumps(plan)}\nBEFORE: {story[i - 1] if i else ''}\nAFTER: "
                           f"{story[i + 1] if i + 1 < len(story) else ''}\nFix this problem: {fix.get('problem')}\n"
                           f'Chapter: {story[i]}\nReply as JSON: {{"text":""}}')["text"]
    lines = []
    for i, chapter in enumerate(story):
        say(f"Directing chapter {i + 1}...")
        for s in ask(f'{DIRECT}\nReply as JSON: {{"scenes":[{{"place":"","who":"me","action":"","shot":"","narration":""}}]}}\n{chapter}')["scenes"]:
            words = " ".join(str(s["narration"]).replace("|", " ").split())
            lines.append(f"{s.get('place', 'room')}|{s.get('who', 'me')}:{s.get('action', 'stand')}|{s.get('shot', 'auto')}|{words}")
    return "\n".join(lines)

HORROR = """HORROR SHAPE: disturbing first sentence; a reason to care; small wrong details; each scene worse than the
last with quiet ones between; a short rule that matters, with a cost for breaking it; a twist that changes
earlier scenes; a cliffhanger. Don't show the threat early. Name sounds when they happen (three knocks,
a door creaks open, footsteps upstairs, static on the radio, a whisper).
Extra lines allowed: rule|The rule text|narration   and   black|narration"""

CHAT_PROMPT = f"""{STYLE}
The video maker reads the narration itself, so describe real things in plain words: name furniture and objects
(closet, mirror, elevator, car, note), say where marks are (a bloody handprint on the window), say how people feel
(June looks terrified) and what they do (she starts backing away, he opens the closet).
{HORROR}
Work in this order and show each step:
1. PLAN: premise, goal, mystery answer, characters and wants, chapters (time, problem, decision, consequence, clue).
2. WRITE the full story as prose, with a short facts list after each chapter (supplies, injuries, objects).
3. EDIT as a harsh critic, then rewrite the weak chapters.
4. DIRECT: put the scenes in one code block, one per line: place|who:action|shot|narration
{DIRECT}

Story idea: """
