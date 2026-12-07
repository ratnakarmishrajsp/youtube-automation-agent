---
name: long-video-autopilot
description: Make a full 40-50 minute faceless YouTube video from just a topic, then upload it. The agent researches and writes the script, makes the voice-over with the Gemini TTS API (no recording), edits an animated video with code (cards, points, numbers, quotes, your pictures, music), renders one MP4 and uploads it to your YouTube channel. Use when the user asks for a long YouTube video, explainer, documentary or "video bana ke upload karo".
---

# Long Video Autopilot

Topic in, finished YouTube video out. You (the agent) do every step; the user only answers the first questions and watches the result.

```
topic → research.md → video.json (script + visuals) → tts.py (voice) → render.py (edit) → final.mp4 → upload.py (YouTube)
```

Work inside one project folder per video, for example `videos/<topic-slug>/`. The scripts live in this skill's `scripts/` folder; run them with the path to that video's `video.json`.

## 0. One-time setup (check it, fix what is missing, ask the user only for the keys)

| Need | Check | If missing |
|---|---|---|
| Python 3.10+ | `python --version` | Ask the user to install it from python.org (tick "Add to PATH"). |
| ffmpeg | `ffmpeg -version` | Windows: `winget install Gyan.FFmpeg`, Mac: `brew install ffmpeg`. Open a new terminal afterwards. |
| Python packages | `python -c "import PIL, googleapiclient, google_auth_oauthlib"` | `pip install -r <skill>/requirements.txt` |
| Gemini API key | `GEMINI_API_KEY=` line in `.env` in the video folder (or in the environment) | The user makes one free at https://aistudio.google.com/apikey and pastes it. Never print the key back or commit `.env`. |
| YouTube access | `client_secret.json` in the video folder | Walk the user through "YouTube setup" below. Only needed for the upload step. |

### YouTube setup (once, about ten minutes)
1. https://console.cloud.google.com → create a project (any name).
2. "APIs & Services" → Library → enable **YouTube Data API v3**.
3. "OAuth consent screen" (Google Auth Platform) → External → fill the app name and your email → add your own Google account under **Test users**.
4. Credentials → Create credentials → **OAuth client ID** → type **Desktop app** → Download JSON → save it as `client_secret.json` in the video folder.
5. The first upload opens a browser: pick the account and the channel, allow access. `token.json` is saved next to it.

Good to know, tell the user once:
- While the app is in "Testing", Google asks you to sign in again after about a week. That is normal.
- New, unverified Google Cloud projects can have API uploads locked to **Private**. If that happens, open YouTube Studio and switch the video to Public by hand (or apply for the YouTube API audit).
- An upload costs 1,600 of the 10,000 free API units per day, so about six uploads a day.

## 1. Ask only this (one message, with defaults)
- Topic (required).
- Language of the voice: Hindi (default), English or another language Gemini TTS speaks.
- Length: default 40 minutes.
- Voice: default `Charon` (deep, calm). Others: `Kore`, `Puck`, `Fenrir`, `Aoede`, `Orus`, `Leda`, `Zephyr`.
- Upload: Private (default), or a date and time to go Public.
- Optional: their own pictures (put them in `images/`), a music file (`music.mp3`), a thumbnail.

If the user said "just do it", use the defaults and go.

## 2. Research (do not skip; this is what keeps the channel safe)
- Search the web for the topic. Collect facts, numbers, dates and names with their source links in `research.md`.
- Every number and claim in the script must come from `research.md`. If you are not sure, leave it out or say "about".
- YouTube can demonetize channels for "mass-produced" or repetitive videos. So: an original angle, a real story arc, examples, and a different visual every scene. Never pad with repetition.

## 3. Write `video.json`
Copy `video.example.json` from this skill and fill it in. Shape:

```json
{
  "title": "Internal name",
  "voice": "Charon",
  "music": "music.mp3",
  "musicVolume": 0.07,
  "theme": { "accent": "#facc15", "glow": "#3b82f6" },
  "youtube": { "title": "...", "description": "...", "tags": ["..."], "categoryId": "27", "language": "hi", "thumbnail": "thumbnail.jpg" },
  "chapters": [
    { "title": "Short chapter name", "scenes": [
      { "say": "What the voice says in this scene.", "visual": { "type": "title", "title": "...", "kicker": "..." } }
    ]}
  ]
}
```

Planning rules:
- **Length:** Gemini TTS speaks Hindi at about 180 words a minute (measured with `Charon`; check after step 4 and adjust). 40 minutes ≈ 7,000 words.
- **Structure:** a hook in the first 30 seconds (the payoff or the big question, never "welcome to my channel"), then 8–12 chapters, a recap, and one line of call to action at the end.
- **Scenes:** one scene = 2–5 sentences = 15–40 seconds. A 40-minute video has about 80–120 scenes.
- **`say` (what TTS reads):** only the words to speak. No stage directions, no brackets, no emoji, no "[music]", no instructions like "say this slowly" (TTS reads them aloud). Hindi in Devanagari script sounds much better than Roman Hindi. Write numbers the way they are spoken ("पचास हज़ार", "fifty thousand").
- **`visual` (what the screen shows):** short text in Latin letters (English or Hinglish), because the renderer cannot draw Devanagari. Headings up to 8 words, points up to 10 words each. Types:
  - `title`: `title`, `kicker`. Use for chapter openers and big statements.
  - `points`: `heading`, `points` (2–5). Points appear one by one while the voice explains them.
  - `number`: `value`, `label`. Use for every important stat.
  - `quote`: `text`. Use for the key line of a chapter.
  - `image`: `src` (a file in `images/`), `caption`. Slow camera push. Only real files the user gave you or that you made.
- Never use the same visual type three times in a row. Change something on screen at least every 40 seconds.

## 4. Voice
```
python <skill>/scripts/tts.py videos/<slug>/video.json
```
- One request per chapter, so a 40-minute video fits in the free daily limits. If a model is busy or out of quota, the script waits and tries the next one.
- Makes `audio/chNN.wav` and `timing.json`. Already-made chapters are skipped, so a failed run can simply be run again.
- After chapter 1, check its length. If the whole video will be too short or too long, change the script now, not after rendering.
- To change one chapter: delete its `audio/chNN.wav` and run again.

## 5. Edit and render
```
python <skill>/scripts/render.py videos/<slug>/video.json --chapter 1
```
- First render only chapter 1 and look at a few frames (extract stills with ffmpeg). Fix text that is too long, show the user `chapter01.mp4`, and carry on unless they want changes. Then render everything:
```
python <skill>/scripts/render.py videos/<slug>/video.json
```
- Makes `final.mp4` (1920×1080, 30 fps, voice normalised to −14 LUFS, music under it). Measured on an ordinary laptop: 5 minutes of video rendered in under 3 minutes, so a 45-minute video takes roughly half an hour. Keep it plugged in and stop it from going to sleep.
- Check before uploading: the length matches `timing.json`, the sound plays all the way, and there are no empty or cut-off cards.

## 6. Thumbnail (optional)
Make `thumbnail.jpg` (1280×720, under 2 MB) with Pillow: 3–5 big words, high contrast, one focal element. Custom thumbnails need a phone-verified YouTube channel; if setting it fails, the upload still works.

## 7. Upload
```
python <skill>/scripts/upload.py videos/<slug>/video.json
python <skill>/scripts/upload.py videos/<slug>/video.json --publish-at "2026-12-20 19:30"
```
- Uses the `youtube` block of `video.json`. Chapters (0:00 …) are added to the description automatically from `timing.json`.
- Uploads as **Private** unless `--publish-at` is given (then it goes Public at that local time). It prints the channel name: make sure it is the right channel.
- Writes `uploaded.json` with the link. Give the user the link and say whether it is Private or scheduled.

## Rules
- Never invent facts, numbers or quotes. No research source, no claim.
- Never put API keys, `token.json` or `client_secret.json` into git or into chat.
- Ask before making anything Public right away; Private or scheduled is the safe default.
- If a step fails, read the error, fix the cause and re-run that step. The scripts skip work that is already done.
