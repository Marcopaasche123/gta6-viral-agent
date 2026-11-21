"""Detector de picos de reacción: encuentra en un VOD largo (stream) los momentos donde
el streamer EXPLOTA (grita, se ríe, se asusta) para cortar clips que enganchan desde el
primer segundo.

Cómo funciona:
  1. Baja SOLO el audio del VOD + los subtítulos automáticos (yt-dlp).
  2. Mide el volumen cada 0.5 s y lo compara con el nivel normal de los 60 s de alrededor
     (así un grito destaca aunque el stream sea ruidoso).
  3. Suma señales de los subtítulos: palabras de reacción (yo, bro, what, nah, oh my god...),
     risas y velocidad del habla.
  4. Claude revisa los mejores candidatos con su transcripción y decide: corte exacto
     (15-35 s, empezando cerca del pico), hook en pantalla y título.
Salida: data/peaks/<id>.json y output/peaks_<id>.html (con los segundos para Ssemble).
"""
import html
import json
import logging
import re
import subprocess
from pathlib import Path

import numpy as np

from .config import DATA, OUTPUT
from .media import ffmpeg_exe

log = logging.getLogger(__name__)
WORK = DATA / "peaks"
WIN = 0.5  # segundos por ventana de volumen
SR = 8000

REACTION_WORDS = [
    "yo", "bro", "what", "nah", "no way", "oh my god", "omg", "bruh", "chat", "wait", "hold on",
    "let's go", "lets go", "hell", "damn", "crazy", "insane", "what the", "why", "help", "run",
    "stop", "oh no", "no no", "yeah", "ayo", "scream", "laugh",
]
_WORD_RE = re.compile(r"|".join(r"\b" + re.escape(w) + r"\b" for w in sorted(REACTION_WORDS, key=len, reverse=True)))


def _fmt(t: float) -> str:
    t = int(max(t, 0))
    return f"{t // 3600}:{t % 3600 // 60:02d}:{t % 60:02d}"


def fetch(url: str, start: float | None = None, end: float | None = None) -> dict:
    """Descarga audio + subtítulos automáticos en inglés. Devuelve info del video."""
    import yt_dlp
    WORK.mkdir(parents=True, exist_ok=True)
    with yt_dlp.YoutubeDL({"quiet": True, "no_warnings": True}) as ydl:
        info = ydl.extract_info(url, download=False)
    vid = info["id"]
    tag = f"{vid}_{int(start or 0)}_{int(end or 0)}"
    audio = next(iter(WORK.glob(f"{tag}.audio.*")), None)
    subs = WORK / f"{vid}.en.json3"
    opts = {
        "quiet": True, "no_warnings": True, "ffmpeg_location": ffmpeg_exe(),
        "format": "ba[abr<=96]/ba/worstaudio",
        "outtmpl": {"default": str(WORK / f"{tag}.audio.%(ext)s"), "subtitle": str(WORK / f"{vid}.%(ext)s")},
        "writeautomaticsub": True, "writesubtitles": True, "subtitleslangs": ["en", "en-orig"],
        "subtitlesformat": "json3",
    }
    if start is not None or end is not None:
        from yt_dlp.utils import download_range_func
        opts["download_ranges"] = download_range_func(None, [(start or 0, end or info.get("duration") or 10 ** 6)])
    if audio is not None:
        opts["skip_download"] = True
    if subs.exists():
        opts.pop("writeautomaticsub"); opts.pop("writesubtitles")
    if audio is None or not subs.exists():
        log.info("Descargando %s de '%s' (%s)...", "audio + subtítulos" if audio is None else "subtítulos",
                 info.get("title"), _fmt(info.get("duration") or 0))
        with yt_dlp.YoutubeDL(opts) as ydl:
            ydl.download([url])
    audio = next(iter(WORK.glob(f"{tag}.audio.*")), None)
    if subs.exists() is False:
        alt = next(iter(WORK.glob(f"{vid}.en*.json3")), None)
        subs = alt if alt else None
    if audio is None:
        raise RuntimeError("No pude bajar el audio del VOD")
    return {"id": vid, "title": info.get("title", ""), "duration": info.get("duration") or 0,
            "url": f"https://www.youtube.com/watch?v={vid}", "audio": audio, "subs": subs,
            "offset": float(start or 0)}


def loudness(audio: Path) -> np.ndarray:
    """dBFS cada WIN segundos, leyendo el audio en streaming (sirve para VODs de 12 h)."""
    n = int(SR * WIN)
    proc = subprocess.Popen([ffmpeg_exe(), "-nostdin", "-loglevel", "error", "-i", str(audio),
                             # banda de voz: quita graves (explosiones, música) y agudos
                             "-vn", "-af", "highpass=f=250,lowpass=f=3500",
                             "-ac", "1", "-ar", str(SR), "-f", "s16le", "-"], stdout=subprocess.PIPE)
    out, buf = [], b""
    while True:
        chunk = proc.stdout.read(n * 2 * 600)
        if not chunk:
            break
        buf += chunk
        k = len(buf) // (n * 2)
        if k:
            x = np.frombuffer(buf[: k * n * 2], np.int16).astype(np.float32).reshape(k, n) / 32768.0
            out.append(20 * np.log10(np.sqrt((x ** 2).mean(axis=1)) + 1e-6))
            buf = buf[k * n * 2:]
    proc.wait()
    return np.concatenate(out) if out else np.zeros(0)


def load_subs(path: Path | None, offset: float = 0.0) -> list[tuple[float, str]]:
    if not path or not Path(path).exists():
        return []
    ev = json.loads(Path(path).read_text(encoding="utf-8")).get("events", [])
    lines = []
    for e in ev:
        if "segs" not in e:
            continue
        txt = "".join(s.get("utf8", "") for s in e["segs"]).replace("\n", " ").strip()
        if txt:
            lines.append((e.get("tStartMs", 0) / 1000 - offset, txt))
    return lines


def whisper_windows(audio: Path, times: list[float], before: float = 35, after: float = 15,
                    model_size: str = "base") -> list[tuple[float, str]]:
    """Si el VOD no tiene subtítulos: transcribe con Whisper SOLO los trozos alrededor de cada pico."""
    try:
        from faster_whisper import WhisperModel
    except ImportError:
        log.warning("Sin subtítulos y sin faster-whisper: Claude elegirá sin transcripción")
        return []
    model = WhisperModel(model_size, device="cpu", compute_type="int8")
    lines = []
    for k, t in enumerate(times, 1):
        a = max(t - before, 0)
        raw = subprocess.run([ffmpeg_exe(), "-nostdin", "-loglevel", "error", "-ss", f"{a:.1f}", "-t",
                              f"{before + after:.1f}", "-i", str(audio), "-vn", "-ac", "1", "-ar", "16000",
                              "-f", "s16le", "-"], capture_output=True).stdout
        if not raw:
            continue
        x = np.frombuffer(raw, np.int16).astype(np.float32) / 32768.0
        segs, _ = model.transcribe(x, language="en", vad_filter=False)
        lines += [(a + s.start, s.text.strip()) for s in segs if s.text.strip()]
        if k % 10 == 0:
            log.info("Whisper: %d/%d picos transcritos", k, len(times))
    return sorted(set(lines))


def text_between(subs, a: float, b: float) -> str:
    return " ".join(t for s, t in subs if a <= s < b)


def candidates(db: np.ndarray, subs, top: int = 40, min_gap: float = 45.0) -> list[dict]:
    """Puntúa cada ventana y devuelve los picos más fuertes separados entre sí."""
    if len(db) < 10:
        return []
    from numpy.lib.stride_tricks import sliding_window_view
    half = int(30 / WIN)
    pad = np.pad(db, half, mode="edge")
    base = np.median(sliding_window_view(pad, 2 * half + 1), axis=1)[: len(db)]
    spread = np.median(np.abs(db - base)) + 1e-3
    burst = sliding_window_view(np.pad(db - base, (1, 1), mode="edge"), 3).max(axis=1)   # pico de 1.5 s
    sustain = np.convolve(db - base, np.ones(6) / 6, mode="same")                       # 3 s seguidos
    loud = (0.6 * burst + 0.4 * sustain) / spread
    loud[db < -45] = 0  # silencio/menús

    # señales de texto (por segundo)
    secs = len(db) * WIN
    kw = np.zeros(int(secs) + 1)
    wps = np.zeros(int(secs) + 1)
    for s, t in subs:
        i = int(s)
        if 0 <= i < len(kw):
            low = t.lower()
            kw[i] += len(_WORD_RE.findall(low)) + 2 * low.count("[laughter]") + (2 if t.isupper() and len(t) > 3 else 0)
            wps[i] += len(t.split())
    kw = np.convolve(kw, np.ones(8), mode="same")       # ventana 8 s
    wps = np.convolve(wps, np.ones(8) / 8, mode="same")
    wps_z = (wps - wps.mean()) / (wps.std() + 1e-6)

    idx = np.arange(len(db))
    sec = np.minimum((idx * WIN).astype(int), len(kw) - 1)
    score = loud + 0.35 * np.minimum(kw[sec], 8) + 0.4 * np.clip(wps_z[sec], 0, 3)

    picks, taken = [], []
    for i in np.argsort(score)[::-1]:
        t = i * WIN
        if any(abs(t - u) < min_gap for u in taken):
            continue
        taken.append(t)
        picks.append({"t": round(t, 1), "score": round(float(score[i]), 2), "loud_z": round(float(loud[i]), 2),
                      "kw": int(kw[sec[i]]),
                      "contexto": text_between(subs, t - 35, t - 3)[-700:],
                      "en_el_pico": text_between(subs, t - 3, t + 12)[:500]})
        if len(picks) >= top:
            break
    return picks


SYSTEM = """Eres el editor jefe de Leonida Clips. Cortas clips verticales de streamers jugando GTA 6
para campañas que pagan por vistas. Lección aprendida: los clips 'bonitos' pero sin gancho NO
funcionan. El clip debe empezar EN o JUSTO ANTES de la reacción más fuerte (grito, risa, susto,
'NAH', 'YO'), cortar todo el relleno y durar 15-35 s. Si la reacción necesita contexto, usa un
cold open: el hook de texto plantea la pregunta y el contexto mínimo va después. Respeta las
reglas de la campaña (el streamer es el foco, nunca dejarlo mal, sin hate). Responde SOLO JSON."""


LESSONS = """LO QUE HA FUNCIONADO EN NUESTRA CUENTA (datos reales, prioriza esto):
- Mejores: reconocer en directo una escena del tráiler/momento icónico ("knew EXACTLY what this scene was"),
  un fail con arrepentimiento inmediato (probar algo y lamentarlo al segundo), echarse atrás de una misión
  por miedo, peligro inesperado (caimán). El mejor engagement: el streamer se cree un crack y falla al instante
  (Curry -> double rim).
- Peores: reacciones tibias sin payoff claro, momentos que necesitan mucho contexto.
- Lo que rompe: momentos de HISTORIA (final del juego, muertes de personajes, traiciones, giros, créditos),
  primeras veces (primer atraco, primera persecución de 5 estrellas), rage/gritos, sustos, y la pregunta
  implícita "¿qué ha pasado?" resuelta en <25 s. Prefiere un payoff visible en los últimos 3 s (loop).

"""


def frame_at(src: str, t: float) -> bytes | None:
    """Un fotograma (480 px) del VOD en el segundo t, sin descargar el vídeo."""
    try:
        out = subprocess.run([ffmpeg_exe(), "-nostdin", "-loglevel", "error", "-ss", f"{t:.1f}", "-i", src,
                              "-frames:v", "1", "-vf", "scale=480:-2", "-f", "image2", "-c:v", "mjpeg", "-"],
                             capture_output=True, timeout=90).stdout
        return out or None
    except Exception:
        return None


def gameplay_filter(url: str, clips: list[dict], claude) -> list[dict]:
    """Mira un fotograma de cada clip y descarta los que no son partida de GTA 6 (dormido, IRL, menús)."""
    import yt_dlp
    from .llm import image_block
    try:
        with yt_dlp.YoutubeDL({"quiet": True, "no_warnings": True,
                               "format": "bv*[height<=480]/b[height<=480]/worst"}) as ydl:
            src = ydl.extract_info(url, download=False)["url"]
    except Exception as e:
        log.warning("Sin fotogramas (%s): no filtro por gameplay", e)
        return clips
    content, ids = [], []
    for i, c in enumerate(clips):
        img = frame_at(src, c["t"])
        if img:
            content += [{"type": "text", "text": f"Clip {i}:"}, image_block(img)]
            ids.append(i)
    if not ids:
        return clips
    content.append({"type": "text", "text": "Para cada clip: ¿se ve una partida de GTA 6 en pantalla (aunque sea "
                    "con la cámara del streamer)? Devuelve JSON {\"gameplay\": [ids que SÍ], \"no\": {id: "
                    "\"qué se ve\"}}"})
    out = claude.json("Revisas fotogramas de streams. Responde SOLO JSON.", content, max_tokens=800)
    ok = {int(x) for x in out.get("gameplay", [])}
    for i, why in (out.get("no") or {}).items():
        log.info("Descartado clip %s (no es gameplay): %s", i, why)
    return [c for i, c in enumerate(clips) if i in ok or i not in ids]


def rank_with_claude(meta: dict, picks: list[dict], claude, rules: str = "", n: int = 12,
                     streamer: str = "Kai Cenat") -> list[dict]:
    view = [{"id": i, "t": _fmt(p["t"]), "t_s": p["t"], "fuerza": p["score"], "contexto": p["contexto"],
             "en_el_pico": p["en_el_pico"]} for i, p in enumerate(picks)]
    prompt = (f"VOD: {meta['title']}\n" + (f"REGLAS DE LA CAMPAÑA:\n{rules[:3000]}\n\n" if rules else "")
              + LESSONS
              + "Candidatos detectados por picos de volumen/reacción (t_s = segundo del pico en el VOD; "
                "los subtítulos automáticos pueden tener errores):\n"
              + json.dumps(view, ensure_ascii=False, indent=1)
              + f"\n\nElige los {n} mejores para clips (descarta falsos positivos: música, cinemáticas sin "
                "reacción, menús, momentos que dejen mal al streamer). Devuelve JSON: {\"clips\": [{\"id\": n, "
                "\"inicio_s\": segundo de inicio del clip (normalmente t_s-4 a t_s-1; antes si hace falta un "
                "poco de setup, nunca más de 20 s antes), \"fin_s\": segundo final (clip de 15-35 s), "
                "\"tipo\": \"susto|risa|shock|rage|wholesome|caos\", \"hook_pantalla\": \"texto corto en inglés "
                f"para los primeros 2 s, con tensión (ej. '{streamer.split()[0]} was NOT ready 💀')\", \"titulo\": "
                f"\"título del post en inglés con '{streamer}'\", \"por_que\": \"1 frase\", \"nota\": 1-10}}] "
                "ordenados por nota}")
    out = claude.json(SYSTEM, prompt, max_tokens=4000)
    res = []
    for c in out.get("clips", []):
        try:
            p = picks[int(c["id"])]
        except (KeyError, ValueError, IndexError):
            continue
        res.append({**p, **{k: v for k, v in c.items() if k != "id"}})
    return res


def detect(url: str, cfg: dict, claude=None, start=None, end=None, top: int = 40, n: int = 12,
           rules_id: str | None = None, streamer: str = "Kai Cenat") -> dict:
    meta = fetch(url, start, end)
    log.info("Midiendo volumen...")
    db = loudness(meta["audio"])
    subs = load_subs(meta["subs"], meta["offset"])
    log.info("Audio: %s analizado, %d líneas de subtítulos", _fmt(len(db) * WIN), len(subs))
    picks = candidates(db, subs, top=top)
    if not subs and picks:
        log.info("El VOD no tiene subtítulos: transcribiendo %d picos con Whisper...", len(picks))
        subs = whisper_windows(meta["audio"], [p["t"] for p in picks])
        for p in picks:
            t = p["t"]
            p["contexto"] = text_between(subs, t - 35, t - 3)[-700:]
            p["en_el_pico"] = text_between(subs, t - 3, t + 12)[:500]
            p["kw"] = len(_WORD_RE.findall(p["en_el_pico"].lower()))
            p["score"] = round(p["score"] + 0.35 * min(p["kw"], 8), 2)
        picks.sort(key=lambda p: p["score"], reverse=True)
    off = meta["offset"]
    for p in picks:
        p["t"] = round(p["t"] + off, 1)
    rules = ""
    if rules_id:
        rf = DATA / "campaigns" / "rules" / f"{rules_id}.txt"
        rules = rf.read_text(encoding="utf-8") if rf.exists() else ""
    clips = rank_with_claude(meta, picks, claude, rules, n + 6, streamer) if claude and picks else []
    if clips:
        clips = gameplay_filter(url, clips, claude)[:n]
    result = {"video": {k: (str(v) if isinstance(v, Path) else v) for k, v in meta.items()},
              "candidatos": picks, "clips": clips}
    WORK.mkdir(parents=True, exist_ok=True)
    (WORK / f"{meta['id']}.json").write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    return result


def build_page(result: dict, out_dir: Path = OUTPUT) -> Path:
    v = result["video"]
    e = html.escape
    rows = []
    items = result["clips"] or [{**p, "inicio_s": max(p["t"] - 3, 0), "fin_s": p["t"] + 25} for p in result["candidatos"]]
    for i, c in enumerate(items, 1):
        a, b = int(c.get("inicio_s", c["t"] - 3)), int(c.get("fin_s", c["t"] + 25))
        rows.append(f"""<tr><td>{i}</td>
<td><a href="{e(v['url'])}&t={max(a, 0)}s" target="_blank">{_fmt(a)}</a> → {_fmt(b)}<br>
<span class="mut">{b - a}s · Ssemble: <code>{a}</code>–<code>{b}</code></span></td>
<td><b>{e(str(c.get('hook_pantalla', '')))}</b><br><span class="mut">{e(str(c.get('titulo', '')))}</span></td>
<td>{e(str(c.get('tipo', '')))}<br>nota {e(str(c.get('nota', '')))} · fuerza {c['score']}</td>
<td class="small">{e(str(c.get('por_que', '')))}<br><i>“{e(c['en_el_pico'][:220])}”</i></td></tr>""")
    page = f"""<!doctype html><html lang="es"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Picos de reacción</title>
<style>
:root{{--bg:#fafafa;--fg:#111;--card:#fff;--mut:#666;--acc:#e8590c;--bd:#e5e5e5}}
@media (prefers-color-scheme:dark){{:root{{--bg:#0f0f10;--fg:#eee;--card:#18181b;--mut:#a1a1aa;--bd:#27272a}}}}
body{{margin:0;padding:24px 16px;background:var(--bg);color:var(--fg);font:15px/1.5 system-ui,sans-serif}}
main{{max-width:1100px;margin:auto}} a{{color:var(--acc)}} .mut{{color:var(--mut)}} .small{{font-size:13px}}
table{{width:100%;border-collapse:collapse;background:var(--card)}} td,th{{border-bottom:1px solid var(--bd);padding:8px;vertical-align:top;text-align:left}}
code{{background:var(--bd);padding:1px 5px;border-radius:5px}} .wrap{{overflow-x:auto}}
</style></head><body><main>
<h1>Picos de reacción · <a href="{e(v['url'])}" target="_blank">{e(v['title'])}</a></h1>
<p class="mut">{len(result['candidatos'])} picos detectados · {len(result['clips'])} elegidos por Claude.
En Ssemble: AI Clipping → pega el link → Timeframe con los segundos de la columna → duración &lt;30s.</p>
<div class="wrap"><table><tr><th>#</th><th>Corte</th><th>Hook / título</th><th>Tipo</th><th>Por qué</th></tr>
{''.join(rows)}</table></div></main></body></html>"""
    out_dir.mkdir(parents=True, exist_ok=True)
    p = out_dir / f"peaks_{v['id']}.html"
    p.write_text(page, encoding="utf-8")
    return p
