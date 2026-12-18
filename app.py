#!/usr/bin/env python3
"""Local web page for the stickman bot. Run: python app.py"""
import json, os, subprocess, sys, threading, time, urllib.parse, urllib.request, webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

os.chdir(Path(__file__).resolve().parent)
status = {"text": "Ready.", "busy": False}
import re
import prose
import story_engine
_skill = Path("skills/story-writer.md")
if _skill.exists() and "STORY STYLE" not in _skill.read_text():
    _skill.write_text(_skill.read_text() + "\n" + story_engine.STYLE + "\n")

def check(text):
    rows = [r.split("|") for r in text.splitlines() if r.count("|") >= 2]
    if not rows: return ""
    start = " ".join(r[-1] for r in rows[:3]).lower()
    notes = []
    if not any(w in start for w in ("night", "morning", "day", "week", "month", "year", "o'clock", "summer", "winter", "when i")):
        notes.append("the opening does not say when this happens")
    if len(rows) < 10: notes.append("it is too short for a setup, middle and ending")
    return "Story check: " + "; ".join(notes) + "." if notes else ""

PAGE = """<!doctype html><meta charset=utf-8><title>Stickman Bot</title>
<body style="font:18px system-ui;max-width:640px;margin:40px auto;padding:0 16px;background:#10162e;color:#eee">
<h1>Stickman Bot</h1><p>Type a story idea.</p>
<textarea id=p rows=6 style="width:100%;font:inherit"></textarea>
<p><select id=o><option value="">Horizontal (YouTube)</option><option value=1>Vertical (Shorts, Reels, TikTok)</option></select> <select id=q><option value="">Preview (720p, fast)</option><option value=1>Full HD (1080p)</option></select> <select id=vc><option value="">Narrator voice</option><option value=1>No voice (I will add mine)</option></select>
<select id=n><option value=8>Short (about 1 minute)</option><option value=20>Longer (a few minutes)</option></select>
<button id=b style="font:inherit" onclick="fetch('/make',{method:'POST',body:new URLSearchParams({p:p.value,n:n.value,o:o.value,q:q.value,vc:vc.value})})">Make video</button> <button style="font:inherit" onclick="fetch('/make',{method:'POST',body:new URLSearchParams({p:p.value,n:n.value,o:o.value,q:q.value,vc:vc.value,v:1})})">Preview 4 scenes</button></p>
<p><button style="font:inherit" onclick="navigator.clipboard.writeText(CHAT+p.value);this.textContent='Copied! Paste it into a chat'">Copy story prompt for chat</button></p>
<p id=s></p><script>const CHAT=__CHAT__;setInterval(async()=>{let j=await(await fetch('/status')).json();s.textContent=j.text;b.disabled=j.busy},1000)</script>"""

def write_story(idea, n):
    if "|" in idea:                      # a ready-made story pasted in
        return idea
    if len(re.findall(r"[.!?](?:\s|$)", idea)) >= 2:   # normal English sentences: the renderer reads objects, actions and feelings from them
        status["text"] = "Reading your description..."
        return prose.to_scenes(idea)
    return story_engine.generate(idea, long=n > 8, say=lambda m: status.update(text=m))

def make(idea, n, preview=False, tall=False, hd=False, novoice=False):
    try:
        status["text"] = "Writing the story..."
        Path("videos").mkdir(exist_ok=True)
        name = f"videos/{time.strftime('%m%d-%H%M%S')}"
        story = write_story(idea, n)
        Path(name + ".txt").write_text(story)
        note = check(story)
        status["text"] = "Making the video (first time downloads the voice)..."
        p = subprocess.Popen([sys.executable, "-u", "stickman.py", name + ".txt"] + (["--preview"] if preview else []) + (["--vertical"] if tall else []) + (["--hd"] if hd else []) + (["--no-voice"] if novoice else []), text=True,
                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        last = ""
        for line in p.stdout:
            last = line.strip(); status["text"] = last; print(last)
        if p.wait():
            raise RuntimeError(last)
        Path("stickman_video.mp4").replace(name + ".mp4")
        status["text"] = f"Done! Saved in clipbot/{name}.mp4 {note}"
        subprocess.run(["open", name + ".mp4"])
    except Exception as e:
        status["text"] = f"Problem: {e}"
        if "11434" in str(e) or "refused" in str(e):
            status["text"] = "Open the Ollama app first, then try again."
    finally:
        status["busy"] = False

class Page(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def reply(self, text, kind="text/html"):
        self.send_response(200); self.send_header("Content-Type", kind + "; charset=utf-8"); self.end_headers()
        self.wfile.write(text.encode())
    def do_GET(self):
        if self.path == "/status": self.reply(json.dumps(status), "application/json")
        else: self.reply(PAGE.replace("__CHAT__", json.dumps(story_engine.CHAT_PROMPT)))
    def do_POST(self):
        if self.headers.get("Host") not in ("localhost:8765", "127.0.0.1:8765"):
            return self.send_error(403)
        q = urllib.parse.parse_qs(self.rfile.read(int(self.headers["Content-Length"])).decode())
        if q.get("p") and not status["busy"]:
            status["busy"] = True
            threading.Thread(target=make, args=(q["p"][0], int(q["n"][0]), "v" in q, "o" in q, "q" in q, "vc" in q), daemon=True).start()
        self.reply("ok")

server = ThreadingHTTPServer(("127.0.0.1", 8765), Page)
webbrowser.open("http://localhost:8765")
print("Stickman Bot is running. Keep this window open.")
server.serve_forever()
