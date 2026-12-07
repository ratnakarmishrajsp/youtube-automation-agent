"""Edit the whole video: animated cards and pictures timed to the voice, music under it, one MP4.

Usage:  python scripts/render.py video.json            (full video)
        python scripts/render.py video.json --chapter 1 (one chapter only, for a quick check)
Needs:  ffmpeg on PATH and Pillow (pip install pillow). Run scripts/tts.py first.
Makes:  build/ (one clip per scene) and final.mp4 (1920x1080, 30 fps, -14 LUFS).

Every scene is drawn by code, so there are no stock clips and no image costs. Scene types:
  title   {"type":"title", "title":"...", "kicker":"..."}
  points  {"type":"points", "heading":"...", "points":["...", "..."]}   (2 to 5 points, revealed one by one)
  number  {"type":"number", "value":"10 lakh", "label":"..."}
  quote   {"type":"quote", "text":"..."}
  image   {"type":"image", "src":"images/01.jpg", "caption":"..."}     (your own picture, slow camera push)
On-screen text must be in Latin letters (English or Hinglish): Pillow cannot shape Devanagari.
"""
import json, os, shutil, subprocess, sys, wave
from PIL import Image, ImageDraw, ImageFilter, ImageFont

W, H, FPS = 1920, 1080, 30
FADE = 0.3

THEME = {
    "bg_top": "#0b1020", "bg_bottom": "#151d36", "glow": "#3b82f6",
    "text": "#f5f7fb", "muted": "#9aa6c3", "accent": "#facc15", "card": "#1d2745",
}
FONT_PATHS = {
    True: ["C:/Windows/Fonts/segoeuib.ttf", "C:/Windows/Fonts/arialbd.ttf",
           "/System/Library/Fonts/Supplemental/Arial Bold.ttf", "/Library/Fonts/Arial Bold.ttf",
           "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"],
    False: ["C:/Windows/Fonts/segoeui.ttf", "C:/Windows/Fonts/arial.ttf",
            "/System/Library/Fonts/Supplemental/Arial.ttf", "/Library/Fonts/Arial.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"],
}


def run(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode:
        sys.exit(f"ffmpeg failed:\n{' '.join(cmd)}\n{r.stderr[-2000:]}")


def font(size, bold=True):
    custom = THEME.get("font_bold" if bold else "font")
    for p in ([custom] if custom else []) + FONT_PATHS[bold]:
        if p and os.path.exists(p):
            return ImageFont.truetype(p, size)
    return ImageFont.load_default(size)


def wrap(draw, text, size, max_w, max_lines, bold=True, min_size=36):
    """Largest font size (down to min_size) at which the text fits in max_lines lines."""
    while True:
        f = font(size, bold)
        lines, cur = [], ""
        for word in text.split():
            test = (cur + " " + word).strip()
            if draw.textlength(test, font=f) <= max_w or not cur:
                cur = test
            else:
                lines.append(cur)
                cur = word
        lines.append(cur)
        if len(lines) <= max_lines or size <= min_size:
            return f, lines
        size -= 4


def hex_rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


_BASE = None


def background():
    global _BASE
    if _BASE is None:
        top, bot = hex_rgb(THEME["bg_top"]), hex_rgb(THEME["bg_bottom"])
        img = Image.new("RGB", (W, H))
        d = ImageDraw.Draw(img)
        for y in range(H):
            k = y / H
            d.line([(0, y), (W, y)], fill=tuple(int(top[i] + (bot[i] - top[i]) * k) for i in range(3)))
        glow = Image.new("RGB", (W, H), (0, 0, 0))
        ImageDraw.Draw(glow).ellipse([W * 0.55, -H * 0.35, W * 1.25, H * 0.65], fill=hex_rgb(THEME["glow"]))
        glow = glow.filter(ImageFilter.GaussianBlur(220))
        _BASE = Image.blend(img, Image.composite(glow, img, glow.convert("L")), 0.35)
    return _BASE.copy()


def frame_chrome(img, chapter_no, chapter_title, progress):
    d = ImageDraw.Draw(img)
    label = f"CHAPTER {chapter_no}  ·  {chapter_title.upper()}"
    d.text((110, 70), label, font=font(30), fill=THEME["muted"])
    d.rounded_rectangle([110, H - 60, W - 110, H - 52], 4, fill=THEME["card"])
    d.rounded_rectangle([110, H - 60, 110 + int((W - 220) * progress), H - 52], 4, fill=THEME["accent"])
    return img


def centered(d, lines, f, y, fill, gap=1.18):
    for line in lines:
        d.text(((W - d.textlength(line, font=f)) / 2, y), line, font=f, fill=fill)
        y += int(f.size * gap)
    return y


def cover_image(src):
    im = Image.open(src).convert("RGB")
    scale = max(W / im.width, H / im.height)
    im = im.resize((int(im.width * scale) + 1, int(im.height * scale) + 1), Image.LANCZOS)
    x, y = (im.width - W) // 2, (im.height - H) // 2
    return im.crop((x, y, x + W, y + H))


def states_for(vis, chrome):
    """A scene is a few still 'states'; each new state fades in. Returns [(image, share_of_scene)]."""
    kind = vis.get("type", "title")
    base = chrome(background())
    d0 = ImageDraw.Draw(base)

    if kind == "points":
        pts = vis.get("points", [])[:5]
        head = base.copy()
        d = ImageDraw.Draw(head)
        f, lines = wrap(d, vis.get("heading", ""), 76, W - 220, 2)
        y = 170
        for line in lines:
            d.text((110, y), line, font=f, fill=THEME["text"])
            y += int(f.size * 1.15)
        y += 40
        states, cur = [(base, 0.03), (head, 0.0)], head
        row_h = min(150, (H - 140 - y) // max(1, len(pts)))
        for i, p in enumerate(pts):
            cur = cur.copy()
            d = ImageDraw.Draw(cur)
            top = y + i * row_h
            d.rounded_rectangle([110, top, W - 110, top + row_h - 24], 22, fill=THEME["card"])
            d.ellipse([140, top + (row_h - 24) / 2 - 14, 168, top + (row_h - 24) / 2 + 14], fill=THEME["accent"])
            pf, pl = wrap(d, p, 48, W - 420, 2, bold=False, min_size=30)
            ty = top + (row_h - 24 - len(pl) * pf.size * 1.15) / 2
            for line in pl:
                d.text((200, ty), line, font=pf, fill=THEME["text"])
                ty += pf.size * 1.15
            states.append((cur, 0.0))
        # reveal the heading at once, then the points evenly over the first 80 % of the scene
        n = len(states) - 1
        times = [0.0, 0.03] + [0.03 + 0.77 * (i + 1) / max(1, n - 1) for i in range(n - 1)]
        return [(im, t) for (im, _), t in zip(states, times)]

    full = base.copy()
    d = ImageDraw.Draw(full)
    if kind == "number":
        f, lines = wrap(d, vis.get("value", ""), 220, W - 220, 1, min_size=90)
        y = centered(d, lines, f, 300, THEME["accent"])
        lf, ll = wrap(d, vis.get("label", ""), 60, W - 320, 2, bold=False)
        centered(d, ll, lf, y + 30, THEME["text"])
    elif kind == "quote":
        d.text((150, 150), "\u201c", font=font(260), fill=THEME["accent"])
        f, lines = wrap(d, vis.get("text", ""), 84, W - 360, 4)
        centered(d, lines, f, (H - len(lines) * f.size * 1.18) / 2, THEME["text"])
    elif kind == "image" and vis.get("src") and os.path.exists(vis["src"]):
        full = cover_image(vis["src"])
        if vis.get("caption"):
            d = ImageDraw.Draw(full, "RGBA")
            f, lines = wrap(d, vis["caption"], 54, W - 360, 2)
            box_h = int(len(lines) * f.size * 1.2) + 50
            d.rounded_rectangle([150, H - 120 - box_h, W - 150, H - 120], 24, fill=(10, 14, 28, 215))
            centered(d, lines, f, H - 120 - box_h + 25, THEME["text"], 1.2)
        return [(full, 0.0)]
    else:  # title, or an image whose file is missing
        if kind == "image":
            print(f"   ! image not found: {vis.get('src')} (drawing a title card instead)")
        kf = font(36)
        kicker = vis.get("kicker", "").upper()
        f, lines = wrap(d, vis.get("title", vis.get("caption", "")), 110, W - 300, 3)
        y = (H - len(lines) * f.size * 1.15) / 2 - 30
        if kicker:
            d.text(((W - d.textlength(kicker, font=kf)) / 2, y - 80), kicker, font=kf, fill=THEME["accent"])
        centered(d, lines, f, y, THEME["text"], 1.15)
    return [(base, 0.0), (full, 0.03)]


def scene_clip(out_mp4, states, dur, push, tmp):
    """Fade between the still states, add a slow camera push, write exactly round(dur*FPS) frames."""
    frames = max(1, round(dur * FPS))
    dur = frames / FPS
    starts = [min(t * dur, max(0.0, dur - FADE - 0.05)) for _, t in states]
    inputs, chain = [], ""
    for k, (im, _) in enumerate(states):
        png = f"{tmp}_{k}.png"
        im.save(png)
        end = starts[k + 1] + FADE if k + 1 < len(states) else dur
        inputs += ["-loop", "1", "-framerate", str(FPS), "-t", f"{max(end - starts[k], 0.1) + 0.2:.3f}", "-i", png]
    last = "[0:v]"
    for k in range(1, len(states)):
        off = max(0.0, starts[k] - starts[0])
        chain += f"{last}[{k}:v]xfade=transition=fade:duration={FADE}:offset={off:.3f}[x{k}];"
        last = f"[x{k}]"
    zoom = f"scale=w='2*trunc({W // 2}*(1+{push}*t/{dur:.3f}))':h=-2:eval=frame,crop={W}:{H},setsar=1,format=yuv420p"
    chain += f"{last}{zoom}[v]"
    run(["ffmpeg", "-y", "-v", "error", *inputs, "-filter_complex", chain, "-map", "[v]", "-r", str(FPS),
         "-frames:v", str(frames), "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", out_mp4])


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    path = os.path.abspath(sys.argv[1])
    folder = os.path.dirname(path)
    os.chdir(folder)
    video = json.load(open(path, encoding="utf-8"))
    THEME.update(video.get("theme", {}))
    timing = json.load(open("timing.json", encoding="utf-8"))
    only = int(sys.argv[sys.argv.index("--chapter") + 1]) if "--chapter" in sys.argv else None
    if not shutil.which("ffmpeg"):
        sys.exit("ffmpeg not found. Install it (Windows: winget install Gyan.FFmpeg) and open a new terminal.")
    os.makedirs("build", exist_ok=True)

    total = timing["duration"]
    clips, wavs = [], []
    for row in timing["scenes"]:
        c, s = row["chapter"], row["scene"]
        if only and c != only:
            continue
        chapter = video["chapters"][c - 1]
        vis = chapter["scenes"][s - 1].get("visual", {"type": "title", "title": chapter["title"]})
        # frame-exact cut points, so the picture never drifts away from the voice over 50 minutes
        dur = (round(row["end"] * FPS) - round(row["start"] * FPS)) / FPS
        out = f"build/c{c:02d}_s{s:03d}.mp4"
        chrome = lambda im, c=c, t=chapter["title"], p=row["end"] / total: frame_chrome(im, c, t, p)
        push = 0.08 if vis.get("type") == "image" else 0.035
        print(f"ch{c:02d} scene {s:03d}  {dur:6.1f} s  {vis.get('type', 'title')}", flush=True)
        scene_clip(out, states_for(vis, chrome), dur, push, f"build/c{c:02d}_s{s:03d}")
        clips.append(out)
    for c in range(1, len(video["chapters"]) + 1):
        if not only or c == only:
            wavs.append(f"audio/ch{c:02d}.wav")

    with open("build/clips.txt", "w") as f:
        f.writelines(f"file '{os.path.basename(p)}'\n" for p in clips)
    run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", "build/clips.txt", "-c", "copy", "build/picture.mp4"])
    with open("build/voice.txt", "w") as f:
        f.writelines(f"file '../{p}'\n" for p in wavs)
    run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", "build/voice.txt", "-c", "copy", "build/voice.wav"])
    with wave.open("build/voice.wav") as w:
        length = w.getnframes() / w.getframerate()

    music = video.get("music")
    out = video.get("output", "final.mp4" if not only else f"chapter{only:02d}.mp4")
    if music and os.path.exists(music):
        vol = video.get("musicVolume", 0.07)
        mix = (f"[1:a]aresample=48000,aformat=channel_layouts=stereo[vo];"
               f"[2:a]aresample=48000,aformat=channel_layouts=stereo,volume={vol},"
               f"afade=t=out:st={max(0, length - 4):.2f}:d=4[mu];"
               f"[vo][mu]amix=inputs=2:duration=first:normalize=0,loudnorm=I=-14:TP=-1.5:LRA=11[a]")
        audio_in = ["-i", "build/voice.wav", "-stream_loop", "-1", "-i", music]
    else:
        mix = "[1:a]aresample=48000,loudnorm=I=-14:TP=-1.5:LRA=11[a]"
        audio_in = ["-i", "build/voice.wav"]
    run(["ffmpeg", "-y", "-v", "error", "-i", "build/picture.mp4", *audio_in, "-filter_complex", mix,
         "-map", "0:v", "-map", "[a]", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
         "-t", f"{length:.3f}", "-movflags", "+faststart", out])
    print(f"\nDone: {out} ({length / 60:.1f} min). Watch it before you upload.")


if __name__ == "__main__":
    main()
