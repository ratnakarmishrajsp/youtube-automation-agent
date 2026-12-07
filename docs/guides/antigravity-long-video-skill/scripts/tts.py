"""Turn video.json into voice-over with the Gemini TTS API (no recording needed).

Usage:  python scripts/tts.py video.json
Needs:  GEMINI_API_KEY in the environment, or in a .env file next to video.json.
Makes:  audio/chNN.wav (one file per chapter) and timing.json (start/end of every scene).

Only the Python standard library is used, so there is nothing to pip install.
One request per chapter keeps a 40-50 minute video inside the free daily limits.
"""
import base64, json, os, sys, time, urllib.error, urllib.request, wave

# Tried in order. If one is busy, retired or out of quota, the next one is used.
MODELS = [
    "gemini-3.8-flash-tts",
    "gemini-3.1-flash-tts-preview",
    "gemini-2.5-flash-preview-tts",
    "gemini-3.8-flash-lite-tts",
]
RATE = 24000          # Gemini TTS returns 24 kHz, 16-bit, mono PCM
MAX_CHARS = 4500      # longer chapters are split into parts so nothing gets cut off
GAP_S = 0.35          # short silence between parts of one chapter


def load_key(folder):
    key = os.environ.get("GEMINI_API_KEY")
    env = os.path.join(folder, ".env")
    if not key and os.path.exists(env):
        for line in open(env, encoding="utf-8"):
            if line.strip().startswith("GEMINI_API_KEY="):
                key = line.split("=", 1)[1].strip().strip('"').strip("'")
    if not key:
        sys.exit("GEMINI_API_KEY not found. Get one free at aistudio.google.com/apikey and put it in .env")
    return key


def speak(text, voice, key, model_list):
    body = json.dumps({
        "contents": [{"parts": [{"text": text}]}],
        "generationConfig": {
            "responseModalities": ["AUDIO"],
            "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": voice}}},
        },
    }).encode()
    last = None
    for model in model_list:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
        for attempt in range(4):
            req = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json", "x-goog-api-key": key})
            try:
                with urllib.request.urlopen(req, timeout=600) as r:
                    data = json.load(r)
                part = data["candidates"][0]["content"]["parts"][0]
                return base64.b64decode(part["inlineData"]["data"]), model
            except urllib.error.HTTPError as e:
                last = f"{model}: HTTP {e.code} {e.read()[:300]!r}"
                if e.code in (429, 500, 503):          # busy or quota: wait, then retry / next model
                    time.sleep(min(60, 8 * 2 ** attempt))
                    continue
                break                                   # 400/403/404: this model won't work, try the next
            except (KeyError, IndexError, urllib.error.URLError, TimeoutError) as e:
                last = f"{model}: {e}"
                time.sleep(5)
        print(f"  ! {last}")
    sys.exit(f"Every TTS model failed. Last error: {last}")


def split_parts(scenes):
    """Group scene texts into parts under MAX_CHARS, never splitting a scene."""
    parts, cur, size = [], [], 0
    for i, s in enumerate(scenes):
        n = len(s["say"])
        if cur and size + n > MAX_CHARS:
            parts.append(cur)
            cur, size = [], 0
        cur.append(i)
        size += n + 2
    if cur:
        parts.append(cur)
    return parts


def weight(text):
    return max(1, len("".join(text.split())))  # characters without spaces: works for Hindi and English


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    path = os.path.abspath(sys.argv[1])
    folder = os.path.dirname(path)
    video = json.load(open(path, encoding="utf-8"))
    key = load_key(folder)
    voice = video.get("voice", "Charon")
    models = [video["ttsModel"]] + MODELS if video.get("ttsModel") else MODELS
    os.makedirs(os.path.join(folder, "audio"), exist_ok=True)

    timing, t0 = [], 0.0
    for c, chapter in enumerate(video["chapters"], 1):
        out = os.path.join(folder, "audio", f"ch{c:02d}.wav")
        scenes = chapter["scenes"]
        pcm_all, scene_times = b"", []
        if os.path.exists(out) and not os.environ.get("TTS_REDO"):
            print(f"ch{c:02d}: already made, skipping (set TTS_REDO=1 to remake)")
            with wave.open(out) as w:
                pcm_all = w.readframes(w.getnframes())
            parts = [list(range(len(scenes)))]
            part_pcm = [pcm_all]
        else:
            parts = split_parts(scenes)
            part_pcm = []
            for p, idx in enumerate(parts, 1):
                text = "\n\n".join(scenes[i]["say"].strip() for i in idx)
                print(f"ch{c:02d} part {p}/{len(parts)}: {len(text)} chars ...", flush=True)
                pcm, model = speak(text, voice, key, models)
                print(f"   ok ({len(pcm) / 2 / RATE:.1f} s, {model})")
                part_pcm.append(pcm)
            gap = b"\x00\x00" * int(GAP_S * RATE)
            pcm_all = gap.join(part_pcm)
            with wave.open(out, "wb") as w:
                w.setnchannels(1); w.setsampwidth(2); w.setframerate(RATE)
                w.writeframes(pcm_all)

        # Scene times inside each part, split by how much text each scene has.
        local = 0.0
        for p, idx in enumerate(parts):
            dur = len(part_pcm[p]) / 2 / RATE
            total = sum(weight(scenes[i]["say"]) for i in idx)
            for i in idx:
                d = dur * weight(scenes[i]["say"]) / total
                scene_times.append((local, local + d))
                local += d
            if p < len(parts) - 1:
                local += GAP_S
        ch_dur = len(pcm_all) / 2 / RATE
        for i, (a, b) in enumerate(scene_times):
            timing.append({"chapter": c, "scene": i + 1, "start": round(t0 + a, 3), "end": round(t0 + b, 3)})
        timing[-1]["end"] = round(t0 + ch_dur, 3)
        t0 += ch_dur

    json.dump({"duration": round(t0, 3), "scenes": timing}, open(os.path.join(folder, "timing.json"), "w"), indent=1)
    print(f"\nDone: {t0 / 60:.1f} min of voice in audio/, scene times in timing.json")


if __name__ == "__main__":
    main()
