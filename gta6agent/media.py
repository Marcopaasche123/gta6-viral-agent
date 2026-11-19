"""Descarga videos, extrae frames clave y transcribe el audio."""
import logging
import subprocess
from pathlib import Path

import requests

from .models import Video

log = logging.getLogger(__name__)
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}


def ffmpeg_exe() -> str:
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return "ffmpeg"


def download(video: Video, folder: Path) -> Path | None:
    folder.mkdir(parents=True, exist_ok=True)
    existing = list(folder.glob(f"{video.key}.*"))
    if existing:
        return existing[0]
    # 1) URL directa del scraper
    if video.video_url:
        try:
            r = requests.get(video.video_url, headers=UA, timeout=60)
            if r.ok and len(r.content) > 50_000:
                p = folder / f"{video.key}.mp4"
                p.write_bytes(r.content)
                return p
        except Exception as e:
            log.debug("descarga directa falló %s: %s", video.key, e)
    # 2) yt-dlp (TikTok, YouTube, Instagram)
    try:
        import yt_dlp
        opts = {
            "quiet": True, "no_warnings": True,
            "outtmpl": str(folder / f"{video.key}.%(ext)s"),
            # YouTube ya casi solo sirve video y audio por separado: se bajan
            # ambos y ffmpeg los une. máx 1280 px por lado (horizontal o vertical).
            "format": "bv*[height<=1280][width<=1280]+ba/b[height<=1280][width<=1280]/bv*+ba/b",
            "merge_output_format": "mp4",
            "ffmpeg_location": ffmpeg_exe(),
        }
        with yt_dlp.YoutubeDL(opts) as ydl:
            ydl.download([video.url])
        found = list(folder.glob(f"{video.key}.*"))
        return found[0] if found else None
    except Exception as e:
        log.warning("No pude descargar %s: %s", video.url, e)
        return None


def extract_frames(path: Path, duration: float, out_dir: Path) -> list[tuple[str, bytes]]:
    """Frames en 0s, 1s, 2.5s (el hook) + 50% y 90% (desarrollo y cierre)."""
    out_dir.mkdir(parents=True, exist_ok=True)
    marks = [("0.0s (primer frame)", 0.0), ("1.0s", 1.0), ("2.5s", 2.5)]
    if duration and duration > 6:
        marks += [(f"{duration*0.5:.0f}s (mitad)", duration * 0.5), (f"{duration*0.9:.0f}s (cierre)", duration * 0.9)]
    frames = []
    for label, t in marks:
        out = out_dir / f"{path.stem}_{t:.1f}.jpg"
        if not out.exists():
            cmd = [ffmpeg_exe(), "-y", "-loglevel", "error", "-ss", f"{t:.2f}", "-i", str(path),
                   "-frames:v", "1", "-vf", "scale=480:-2", "-q:v", "5", str(out)]
            subprocess.run(cmd, check=False, timeout=60)
        if out.exists() and out.stat().st_size > 0:
            frames.append((label, out.read_bytes()))
    return frames


def fetch_thumbnail(video: Video) -> list[tuple[str, bytes]]:
    if not video.thumbnail:
        return []
    try:
        r = requests.get(video.thumbnail, headers=UA, timeout=20)
        if r.ok and r.headers.get("content-type", "").startswith("image"):
            return [("portada/miniatura", r.content)]
    except Exception:
        pass
    return []


_whisper = None


def transcribe(path: Path, model_size: str = "base") -> tuple[str, str]:
    """Devuelve (texto, idioma). Requiere `pip install faster-whisper`; si no está, devuelve vacío."""
    global _whisper
    try:
        from faster_whisper import WhisperModel
    except ImportError:
        return "", ""
    try:
        if _whisper is None:
            log.info("Cargando Whisper (%s)...", model_size)
            _whisper = WhisperModel(model_size, device="cpu", compute_type="int8")
        # Decodificamos el audio con nuestro ffmpeg (16 kHz mono) en vez de PyAV:
        # algunas versiones de PyAV no son compatibles con faster-whisper.
        import numpy as np
        raw = subprocess.run([ffmpeg_exe(), "-nostdin", "-i", str(path), "-vn", "-ac", "1",
                              "-ar", "16000", "-f", "s16le", "-"],
                             capture_output=True, check=True).stdout
        audio = np.frombuffer(raw, np.int16).astype(np.float32) / 32768.0
        if audio.size == 0:
            return "", ""
        segments, info = _whisper.transcribe(audio, vad_filter=True)
        text = " ".join(f"[{s.start:.1f}s] {s.text.strip()}" for s in segments)
        return text[:4000], info.language or ""
    except Exception as e:
        log.warning("Transcripción falló %s: %s", path.name, e)
        return "", ""
