"""Vertical clip editor: turns a horizontal stream segment into a 1080x1920 short.

Two layouts:
  * full  - single 9:16 crop centred on the action
  * split - facecam on top, gameplay below (stacked)

Adds word-by-word animated captions (from a Whisper-style words.json), an on-screen
hook, an optional end call-to-action and an optional brand overlay, then encodes with
FFmpeg (libx264 + AAC, faststart) ready for Shorts / Reels / TikTok.

Usage:
  python tools/vertical_editor.py clips.json                 # build every clip
  python tools/vertical_editor.py clips.json clip_a clip_b   # build some clips
  python tools/vertical_editor.py clips.json --src raw --out output/clips

clips.json maps a clip name to its spec (see clips.example.json):
  a, b        start / end in seconds inside the source video
  mode        "full" or "split"
  hook        on-screen title (use \\n for a line break)
  cx          (full) x centre of the crop
  cam         (split) facecam crop [x, y, w, h]
  game_cx     (split) x centre of the gameplay crop; game_y / game_h optional
  words       optional {start_time: replacement} fixes for the transcript ("" drops a word)
  fix         optional {WORD: replacement} applied to captions (e.g. censoring)
  cta, overlay, nocaps, mute, src, full_h  optional
Source files are looked up as <src>/<name>.mp4 and <src>/<name>.words.json.
"""
import argparse
import json
import subprocess
import sys
from pathlib import Path

ASS_HEADER = """[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Cap,Impact,92,&H00FFFFFF,&H0000FFFF,&H00000000,&H80000000,0,0,0,0,100,100,1,0,1,7,2,5,60,60,0,1
Style: Cta,Arial Black,58,&H00FFFFFF,&H00FFFFFF,&H00F0469B,&H00F0469B,1,0,0,0,100,100,0,0,3,20,0,5,70,70,0,1
Style: Hook,Arial Black,60,&H00000000,&H00000000,&H00FFFFFF,&H00FFFFFF,1,0,0,0,100,100,0,0,3,18,0,8,70,70,90,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""


def ffmpeg_exe() -> str:
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return "ffmpeg"


def ts(t: float) -> str:
    t = max(t, 0)
    return f"{int(t // 3600)}:{int(t % 3600 // 60):02d}:{t % 60:05.2f}"


def caption_chunks(words: list[dict], c: dict) -> list[list[dict]]:
    """Groups transcript words into chunks of up to 3 words, breaking on punctuation."""
    fixes = {float(k): v for k, v in (c.get("words") or {}).items()}
    words = [dict(w, w=fixes.get(w["s"], w["w"])) for w in words if c["a"] - 0.2 <= w["s"] < c["b"]]
    words = [w for w in words if w["w"]]
    chunks, cur = [], []
    for w in words:
        cur.append(w)
        if len(cur) == 3 or w["w"].endswith((".", "?", "!", ",")):
            chunks.append(cur)
            cur = []
    if cur:
        chunks.append(cur)
    return chunks


def write_ass(name: str, c: dict, cap_y: int, src: Path, work: Path) -> Path:
    words = [] if c.get("nocaps") else json.loads((src / f"{name}.words.json").read_text(encoding="utf8"))
    chunks = caption_chunks(words, c)
    dur = c["b"] - c["a"]
    nl = "\\N"
    ev = [f"Dialogue: 1,{ts(0)},{ts(dur)},Hook,,0,0,0,,{c['hook'].replace(chr(10), nl)}"]
    if c.get("cta"):
        ev.append(f"Dialogue: 2,{ts(dur - 2.6)},{ts(dur)},Cta,,0,0,0,,{{\\pos(540,1500)}}{c['cta'].replace(chr(10), nl)}")
    for i, ch in enumerate(chunks):
        s = ch[0]["s"] - c["a"]
        e = (chunks[i + 1][0]["s"] if i + 1 < len(chunks) else ch[-1]["e"] + 0.4) - c["a"]
        e = min(e, ch[-1]["e"] - c["a"] + 0.6)
        txt = " ".join(w["w"] for w in ch).upper().replace(" '", "'")
        for k, v in (c.get("fix") or {}).items():
            txt = txt.replace(k.upper(), v.upper())
        ev.append(f"Dialogue: 0,{ts(s)},{ts(e)},Cap,,0,0,0,,"
                  f"{{\\pos(540,{cap_y})\\fscx110\\fscy110\\t(0,90,\\fscx100\\fscy100)}}{txt}")
    path = work / f"{name}.ass"
    path.write_text(ASS_HEADER + "\n".join(ev) + "\n", encoding="utf8")
    return path


def filter_graph(c: dict) -> tuple[str, int, int]:
    """Returns (ffmpeg filter graph, caption y position, top panel height)."""
    if c["mode"] == "full":
        fh = c.get("full_h", 1080)
        fw = round(fh * 9 / 16 / 2) * 2
        vf = f"[0:v]crop={fw}:{fh}:{c['cx'] - fw // 2}:0,scale=1080:1920,setsar=1[v]"
        return vf, 1380, 300
    cx, cy, cw, ch = c["cam"]
    top_h = round(1080 * ch / cw / 2) * 2
    bot_h = 1920 - top_h
    gy = c.get("game_y", 0)
    gh = c.get("game_h", 1080 - gy)
    gw = round(gh * 1080 / bot_h / 2) * 2
    gx = max(0, min(1920 - gw, c["game_cx"] - gw // 2))
    vf = (f"[0:v]split[a][b];[a]crop={cw}:{ch}:{cx}:{cy},scale=1080:{top_h}[t];"
          f"[b]crop={gw}:{gh}:{gx}:{gy},scale=1080:{bot_h}[g];[t][g]vstack,setsar=1[v]")
    return vf, top_h + 40, top_h


def build(name: str, c: dict, src: Path, out: Path, overlay: Path | None) -> Path:
    out.mkdir(parents=True, exist_ok=True)
    dur = c["b"] - c["a"]
    vf, cap_y, top_h = filter_graph(c)
    ass = write_ass(name, c, cap_y, src, out)
    inputs = ["-ss", str(c["a"]), "-t", f"{dur:.2f}", "-i", str(src / f"{c.get('src', name)}.mp4")]
    if c.get("overlay"):
        if not overlay:
            sys.exit(f"{name}: needs --overlay <png>")
        inputs += ["-i", str(overlay)]
        vf = vf.replace("[v]", "[v0]") + f";[1:v]scale=560:-1[o];[v0][o]overlay=W-w-24:{top_h}-h-24[v]"
    # ffmpeg's ass filter needs forward slashes and an escaped drive colon on Windows
    ass_arg = ass.resolve().as_posix().replace(":", "\\:")
    vf += f";[v]ass='{ass_arg}'[out]"
    dest = out / f"{name}.mp4"
    cmd = [ffmpeg_exe(), "-y", "-loglevel", "error", *inputs, "-filter_complex", vf,
           "-map", "[out]", "-map", "0:a", "-r", "30", "-c:v", "libx264", "-preset", "medium", "-crf", "19",
           "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart"]
    if c.get("mute"):
        cmd += ["-af", "volume=0"]
    subprocess.run([*cmd, str(dest)], check=True)
    print(f"OK {dest} ({dur:.1f}s)")
    return dest


def main(argv=None):
    p = argparse.ArgumentParser(description="Build vertical shorts from stream segments.")
    p.add_argument("spec", type=Path, help="JSON file with clip specs")
    p.add_argument("clips", nargs="*", help="clip names to build (default: all)")
    p.add_argument("--src", type=Path, default=Path("raw"), help="folder with <name>.mp4 and <name>.words.json")
    p.add_argument("--out", type=Path, default=Path("output/clips"), help="output folder")
    p.add_argument("--overlay", type=Path, help="PNG overlay for clips with overlay: true")
    a = p.parse_args(argv)
    specs = json.loads(a.spec.read_text(encoding="utf8"))
    for name in a.clips or specs:
        build(name, specs[name], a.src, a.out, a.overlay)


if __name__ == "__main__":
    main()
