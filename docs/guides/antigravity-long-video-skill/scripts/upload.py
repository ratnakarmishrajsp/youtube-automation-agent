"""Upload final.mp4 to YouTube with the title, description and chapters from video.json.

Usage:  python scripts/upload.py video.json                 (uploads as Private: you check it, then publish)
        python scripts/upload.py video.json --publish-at "2026-12-20 19:30"   (Private now, goes Public then; your local time)
Needs:  pip install google-api-python-client google-auth-oauthlib
        client_secret.json next to video.json (Google Cloud, YouTube Data API v3, OAuth client "Desktop app").
The first run opens a browser once to sign in to your channel; the key is saved in token.json.
"""
import datetime, json, os, sys

SCOPES = ["https://www.googleapis.com/auth/youtube.upload"]


def credentials(folder):
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from google_auth_oauthlib.flow import InstalledAppFlow

    token = os.path.join(folder, "token.json")
    creds = Credentials.from_authorized_user_file(token, SCOPES) if os.path.exists(token) else None
    if creds and creds.expired and creds.refresh_token:
        try:
            creds.refresh(Request())
        except Exception:
            creds = None
    if not creds or not creds.valid:
        secret = os.path.join(folder, "client_secret.json")
        if not os.path.exists(secret):
            sys.exit("client_secret.json not found next to video.json. See the setup steps in SKILL.md.")
        creds = InstalledAppFlow.from_client_secrets_file(secret, SCOPES).run_local_server(port=0)
    with open(token, "w") as f:
        f.write(creds.to_json())
    return creds


def chapters_text(video, timing):
    """YouTube chapters: 0:00 first, at least 3 chapters, each 10 s or longer."""
    starts = {}
    for row in timing["scenes"]:
        starts.setdefault(row["chapter"], row["start"])
    lines = []
    for c, ch in enumerate(video["chapters"], 1):
        if c > 1 and c not in starts:
            continue
        s = int(starts[c]) if c > 1 else 0
        stamp = f"{s // 3600}:{s % 3600 // 60:02d}:{s % 60:02d}" if timing["duration"] >= 3600 else f"{s // 60}:{s % 60:02d}"
        lines.append(f"{stamp} {ch['title']}")
    return "\n".join(lines) if len(lines) >= 3 else ""


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    path = os.path.abspath(sys.argv[1])
    folder = os.path.dirname(path)
    video = json.load(open(path, encoding="utf-8"))
    yt = video.get("youtube", {})
    file = os.path.join(folder, video.get("output", "final.mp4"))
    if not os.path.exists(file):
        sys.exit(f"{file} not found. Run scripts/render.py first.")

    description = yt.get("description", "")
    timing_path = os.path.join(folder, "timing.json")
    if os.path.exists(timing_path) and yt.get("chapters", True):
        chap = chapters_text(video, json.load(open(timing_path, encoding="utf-8")))
        if chap:
            description = f"{description}\n\nChapters:\n{chap}".strip()

    status = {"privacyStatus": "private", "selfDeclaredMadeForKids": False}
    if "--publish-at" in sys.argv:
        local = datetime.datetime.strptime(sys.argv[sys.argv.index("--publish-at") + 1], "%Y-%m-%d %H:%M")
        when = local.astimezone(datetime.timezone.utc)
        if when < datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(minutes=15):
            sys.exit("--publish-at must be at least 15 minutes in the future")
        status["publishAt"] = when.strftime("%Y-%m-%dT%H:%M:%S.000Z")
    if yt.get("aiDisclosure") is not None:
        status["containsSyntheticMedia"] = bool(yt["aiDisclosure"])

    body = {
        "snippet": {
            "title": yt.get("title", video.get("title", "My video"))[:100],
            "description": description[:5000],
            "tags": yt.get("tags", [])[:15],
            "categoryId": str(yt.get("categoryId", "27")),
            "defaultLanguage": yt.get("language", "hi"),
            "defaultAudioLanguage": yt.get("language", "hi"),
        },
        "status": status,
    }

    from googleapiclient.discovery import build
    from googleapiclient.http import MediaFileUpload

    youtube = build("youtube", "v3", credentials=credentials(folder))
    channel = youtube.channels().list(part="snippet", mine=True).execute().get("items", [])
    if channel:
        print(f"Uploading to channel: {channel[0]['snippet']['title']}")
    media = MediaFileUpload(file, chunksize=16 * 1024 * 1024, resumable=True, mimetype="video/mp4")
    request = youtube.videos().insert(part="snippet,status", body=body, media_body=media)
    response = None
    while response is None:
        progress, response = request.next_chunk(num_retries=5)
        if progress:
            print(f"  {int(progress.progress() * 100)} %", flush=True)
    vid = response["id"]
    print(f"\nUploaded: https://youtu.be/{vid}  (status: {response['status']['privacyStatus']})")

    thumb = yt.get("thumbnail")
    if thumb and os.path.exists(os.path.join(folder, thumb)):
        youtube.thumbnails().set(videoId=vid, media_body=MediaFileUpload(os.path.join(folder, thumb))).execute()
        print("Thumbnail set.")
    if status.get("publishAt"):
        print(f"It goes Public at {status['publishAt']} (UTC).")
    else:
        print("It is Private. Check it in YouTube Studio, then set it to Public.")
    json.dump({"videoId": vid, "url": f"https://youtu.be/{vid}"}, open(os.path.join(folder, "uploaded.json"), "w"))


if __name__ == "__main__":
    main()
