"""Agente Analista: desarma cada video viral (hook, formato, estructura, por qué funcionó)."""
import json
import logging
from pathlib import Path

from . import media
from .config import DATA
from .models import Video

log = logging.getLogger(__name__)
CACHE = DATA / "cache" / "analysis"

SYSTEM = """Eres un analista experto en contenido short-form viral (TikTok, YouTube Shorts, Instagram Reels)
especializado en videojuegos. Analizas videos virales para que un creador pueda replicar lo que funciona
con contenido propio y original. Sé concreto y específico: cita textos exactos del hook, describe lo que se ve.
Responde SIEMPRE en español y SOLO con JSON válido."""

SCHEMA = {
    "resumen": "qué pasa en el video, 1-2 frases",
    "formato": "uno de: gameplay_momento | noticia_leak | analisis_trailer | easter_egg_secreto | comparacion | tutorial_tip | meme_humor | reaccion | ranking_top | glitch_bug | lore_historia | otro",
    "hook_texto": "texto en pantalla y/o primeras palabras dichas en los primeros 3s (literal si se puede)",
    "hook_visual": "qué se ve en el primer segundo",
    "hook_tipo": "uno de: pregunta | afirmacion_polemica | curiosidad_secreto | promesa_valor | shock_visual | numero_lista | comparacion | urgencia_novedad | humor | otro",
    "estructura": ["beat 1 (0-3s)", "beat 2", "..."],
    "ritmo": "lento | medio | rapido, y cada cuántos segundos hay corte aprox.",
    "texto_en_pantalla": "estilo de subtítulos/texto (tamaño, color, posición, palabra a palabra, etc.)",
    "audio": "voz en off / música trending / sonido del juego / sin voz",
    "cta": "llamada a la acción si hay, o ''",
    "idioma": "es | en | otro | sin_voz",
    "disparador_emocional": "curiosidad | sorpresa | nostalgia | humor | FOMO | polémica | asombro | otro",
    "por_que_funciono": ["razón 1", "razón 2", "razón 3"],
    "plantilla_replicable": "plantilla reutilizable: 'HOOK: ... / CUERPO: ... / CIERRE: ...'",
    "dificultad_replicar": "baja | media | alta",
    "riesgo_copyright": "bajo | medio | alto (¿es re-subida de contenido ajeno sin aporte?)",
    "puntuacion_hook": "1-10",
}


def _stats(v: Video) -> str:
    return (f"Plataforma: {v.platform}\nURL: {v.url}\nAutor: @{v.author} ({v.author_followers:,} seguidores)\n"
            f"Vistas: {v.views:,} | Likes: {v.likes:,} | Comentarios: {v.comments:,} | Compartidos: {v.shares:,} | Guardados: {v.saves:,}\n"
            f"Vistas/hora: {v.views_per_hour:,.0f} | Vistas/seguidores: {v.outlier_ratio:.2f} | Engagement: {v.engagement_rate:.2%}\n"
            f"Duración: {v.duration:.0f}s | Publicado: {v.posted_at} | Música: {v.music}\n"
            f"Hashtags: {' '.join('#'+h for h in v.hashtags[:15])}\n"
            f"Caption/título:\n{v.caption[:1200]}")


def analyze_video(v: Video, claude, cfg: dict, run_dir: Path) -> dict:
    CACHE.mkdir(parents=True, exist_ok=True)
    cached = CACHE / f"{v.key}.json"
    a_cfg = cfg.get("analysis", {})
    want_video = a_cfg.get("download_videos", True)
    if cached.exists():
        prev = json.loads(cached.read_text(encoding="utf-8"))
        # Si la vez anterior falló la descarga (solo miniatura), se reintenta.
        if prev.get("_video") or not want_video:
            return prev

    frames, transcript, lang = [], "", ""
    from_video = False
    if want_video:
        path = media.download(v, DATA / "media")
        if path:
            frames = media.extract_frames(path, v.duration, DATA / "media" / "frames")
            from_video = bool(frames)
            if a_cfg.get("transcribe", True):
                transcript, lang = media.transcribe(path, a_cfg.get("whisper_model", "base"))
    if not frames:
        frames = media.fetch_thumbnail(v)

    content = [{"type": "text", "text": "DATOS DEL VIDEO\n" + _stats(v)}]
    for label, data in frames:
        content.append({"type": "text", "text": f"Frame {label}:"})
        from .llm import image_block
        content.append(image_block(data))
    content.append({"type": "text", "text":
        ("TRANSCRIPCIÓN (Whisper, idioma " + lang + "):\n" + transcript) if transcript else
        "No hay transcripción del audio; infiere a partir de frames, caption y métricas."})
    content.append({"type": "text", "text":
        f"Nicho: {cfg.get('niche')}. Contexto: {cfg.get('context','')}\n"
        "Analiza este video viral. Devuelve un JSON con exactamente estas claves:\n"
        + json.dumps(SCHEMA, ensure_ascii=False, indent=1)})

    result = claude.json(SYSTEM, content, max_tokens=2000)
    result["_frames_usados"] = len(frames)
    result["_transcripcion"] = bool(transcript)
    result["_video"] = from_video
    cached.write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    return result


def analyze_all(videos: list[Video], claude, cfg: dict, run_dir: Path) -> dict:
    out = {}
    for i, v in enumerate(videos, 1):
        log.info("[%d/%d] Analizando %s (%s vistas)", i, len(videos), v.url, f"{v.views:,}")
        try:
            out[v.key] = analyze_video(v, claude, cfg, run_dir)
        except Exception as e:
            log.error("Análisis falló %s: %s", v.key, e)
    return out
