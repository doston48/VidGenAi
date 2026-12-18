#!/usr/bin/env python3
"""
YouTube Shorts poster with a simple approval queue.

Commands:
  auth                      One-time Google login (opens a browser)
  add FILE "Title" [opts]   Put a clip in the queue (status: pending)
  list                      Show the queue
  approve ID | --all        Approve clips so the bot may post them
  run                       Post every approved clip whose time has come

Run `run` from cron / Task Scheduler every 15 min for automatic posting.
"""
import argparse
import json
import sys
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from googleapiclient.http import MediaFileUpload

SCOPES = ["https://www.googleapis.com/auth/youtube.upload",
          "https://www.googleapis.com/auth/youtube.force-ssl"]   # comments + channel data
CLIENT_SECRETS = Path("client_secret.json")
TOKEN_FILE = Path("token.json")
QUEUE_FILE = Path("queue.json")


# ---------- auth ----------
def get_service():
    creds = None
    if TOKEN_FILE.exists():
        creds = Credentials.from_authorized_user_file(str(TOKEN_FILE), SCOPES)
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            if not CLIENT_SECRETS.exists():
                sys.exit("Missing client_secret.json (see setup steps).")
            flow = InstalledAppFlow.from_client_secrets_file(str(CLIENT_SECRETS), SCOPES)
            creds = flow.run_local_server(port=0)
        TOKEN_FILE.write_text(creds.to_json())
    return build("youtube", "v3", credentials=creds)


# ---------- queue ----------
def load_queue():
    return json.loads(QUEUE_FILE.read_text()) if QUEUE_FILE.exists() else []


def save_queue(q):
    QUEUE_FILE.write_text(json.dumps(q, indent=2))


def parse_time(s):
    """'2026-12-06 18:30' (your local time) -> aware UTC datetime."""
    return datetime.strptime(s, "%Y-%m-%d %H:%M").astimezone(timezone.utc)


# ---------- upload ----------
def upload(youtube, item):
    body = {
        "snippet": {
            "title": item["title"][:100],
            "description": item["description"],
            "tags": item["tags"],
            "categoryId": item.get("category", "22"),  # 22 = People & Blogs, 24 = Entertainment
        },
        "status": {
            "privacyStatus": item["privacy"],
            "selfDeclaredMadeForKids": False,
            # Set true if the clip has AI voice/visuals that look real
            "containsSyntheticMedia": item["synthetic"],
        },
    }
    media = MediaFileUpload(item["file"], chunksize=-1, resumable=True, mimetype="video/*")
    request = youtube.videos().insert(part="snippet,status", body=body, media_body=media)

    response, retries = None, 0
    while response is None:
        try:
            _, response = request.next_chunk()
        except HttpError as e:
            if e.resp.status in (500, 502, 503, 504) and retries < 5:
                retries += 1
                time.sleep(2 ** retries)
            else:
                raise
    video_id = response["id"]
    thumb = item.get("thumbnail")
    if thumb and Path(thumb).exists():
        try:
            youtube.thumbnails().set(videoId=video_id, media_body=MediaFileUpload(thumb)).execute()
        except HttpError as e:
            print(f"  (Couldn't set the thumbnail: {str(e)[:100]}. Custom thumbnails need a verified channel.)")
    return video_id


# ---------- commands ----------
def cmd_auth(_):
    get_service()
    print("Authorized. token.json saved.")


def cmd_add(a):
    if not Path(a.file).exists():
        sys.exit(f"File not found: {a.file}")
    desc = a.description
    if "#shorts" not in (a.title + desc).lower():
        desc = (desc + "\n\n#Shorts").strip()
    item = {
        "id": uuid.uuid4().hex[:8],
        "file": a.file,
        "title": a.title,
        "description": desc,
        "tags": [t.strip() for t in a.tags.split(",") if t.strip()],
        "publish_at": (parse_time(a.at) if a.at else datetime.now(timezone.utc)).isoformat(),
        "privacy": a.privacy,
        "synthetic": a.synthetic,
        "status": "pending",
    }
    q = load_queue()
    q.append(item)
    save_queue(q)
    print(f"Queued {item['id']} (pending approval).")


def cmd_list(_):
    for i in load_queue():
        print(f"{i['id']}  {i['status']:<9} {i['publish_at'][:16]}  {i['privacy']:<8} {i['title']}")


def cmd_approve(a):
    q = load_queue()
    n = 0
    for i in q:
        if i["status"] == "pending" and (a.all or i["id"] == a.id):
            i["status"] = "approved"
            n += 1
    save_queue(q)
    print(f"Approved {n} clip(s).")


def cmd_run(_):
    q = load_queue()
    now = datetime.now(timezone.utc)
    due = [i for i in q
           if i["status"] == "approved" and datetime.fromisoformat(i["publish_at"]) <= now]
    if not due:
        print("Nothing due.")
        return
    youtube = get_service()
    for item in due:
        try:
            print(f"Uploading {item['id']}: {item['title']}")
            item["video_id"] = upload(youtube, item)
            item["status"] = "posted"
            print(f"  Posted: https://youtube.com/shorts/{item['video_id']}")
        except HttpError as e:
            msg = str(e)
            if "quotaExceeded" in msg or "uploadLimitExceeded" in msg:
                print("  Daily upload limit hit; it stays queued and will retry later.")
                save_queue(q)
                break          # item stays "approved" so it is retried automatically
            item["status"] = "failed"
            item["error"] = msg
            print(f"  Failed: {e}")
        save_queue(q)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)

    sub.add_parser("auth").set_defaults(fn=cmd_auth)

    add = sub.add_parser("add")
    add.add_argument("file")
    add.add_argument("title")
    add.add_argument("--description", default="")
    add.add_argument("--tags", default="")
    add.add_argument("--at", help='Local time, e.g. "2026-12-06 18:30" (default: now)')
    add.add_argument("--privacy", choices=["private", "unlisted", "public"], default="private")
    add.add_argument("--synthetic", action="store_true", help="Mark as AI-generated/altered content")
    add.set_defaults(fn=cmd_add)

    sub.add_parser("list").set_defaults(fn=cmd_list)

    ap = sub.add_parser("approve")
    ap.add_argument("id", nargs="?")
    ap.add_argument("--all", action="store_true")
    ap.set_defaults(fn=cmd_approve)

    sub.add_parser("run").set_defaults(fn=cmd_run)

    a = p.parse_args()
    a.fn(a)


if __name__ == "__main__":
    main()
