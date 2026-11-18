"""Agente Estratega: encuentra patrones entre los virales y genera ideas concretas."""
import json
from collections import Counter

from .models import Video

SYSTEM = """Eres el estratega de contenido de un creador de short-form del nicho de videojuegos.
Recibes el análisis de los videos más virales del momento y su rendimiento. Tu trabajo:
1) detectar los PATRONES que se repiten en lo que funciona (con evidencia: cuántos videos, ejemplos),
2) detectar huecos/oportunidades (sobre todo en español, donde hay menos competencia),
3) proponer ideas de videos ORIGINALES y accionables que el creador pueda grabar/editar hoy.
Reglas: nada de re-subir contenido ajeno; las ideas deben aportar valor propio (gameplay propio, comentario,
edición, datos, humor). Hooks escritos listos para usar. Responde en español y SOLO con JSON válido."""


def _quick_stats(videos: list[Video], analyses: dict) -> dict:
    an = [analyses[v.key] for v in videos if v.key in analyses]
    durs = sorted(v.duration for v in videos if v.duration)
    tags = Counter(h.lower() for v in videos for h in v.hashtags)
    return {
        "videos_analizados": len(an),
        "por_plataforma": dict(Counter(v.platform for v in videos)),
        "formatos": dict(Counter(a.get("formato", "?") for a in an).most_common()),
        "tipos_hook": dict(Counter(a.get("hook_tipo", "?") for a in an).most_common()),
        "idiomas": dict(Counter(a.get("idioma", "?") for a in an).most_common()),
        "disparadores": dict(Counter(a.get("disparador_emocional", "?") for a in an).most_common()),
        "duracion_mediana_s": durs[len(durs) // 2] if durs else None,
        "hashtags_top": [h for h, _ in tags.most_common(20)],
    }


def strategize(videos: list[Video], analyses: dict, claude, cfg: dict) -> dict:
    stats = _quick_stats(videos, analyses)
    rows = []
    for v in videos:
        a = analyses.get(v.key)
        if not a:
            continue
        rows.append({
            "plataforma": v.platform, "url": v.url, "vistas": v.views, "vistas_hora": round(v.views_per_hour),
            "outlier": v.outlier_ratio, "score": v.score, "duracion": v.duration,
            **{k: a.get(k) for k in ("formato", "hook_texto", "hook_tipo", "estructura", "audio",
                                     "idioma", "disparador_emocional", "por_que_funciono", "plantilla_replicable")},
        })
    n = cfg.get("strategy", {}).get("n_ideas", 12)
    schema = {
        "resumen_ejecutivo": "3-4 frases: qué está funcionando AHORA en el nicho",
        "patrones": [{"patron": "", "evidencia": "n videos + ejemplos", "como_aplicarlo": ""}],
        "hooks_ganadores": [{"plantilla": "", "ejemplo_es": "", "ejemplo_en": ""}],
        "formatos_ranking": [{"formato": "", "por_que": "", "plataforma_ideal": ""}],
        "duracion_recomendada": "",
        "hashtags_recomendados": {"es": [], "en": []},
        "oportunidades": ["huecos de contenido, sobre todo en español"],
        "evitar": ["lo que no funciona o es riesgoso (copyright, baneos)"],
        "ideas": [{
            "titulo": "", "formato": "", "plataforma": "tiktok|youtube|instagram|todas", "idioma": "es|en",
            "hook_texto_pantalla": "", "hook_voz": "", "guion": ["0-3s ...", "3-10s ...", "..."],
            "material_necesario": "qué grabar/conseguir", "duracion_s": 0, "caption": "", "hashtags": [],
            "inspirado_en": ["url"], "potencial": "alto|medio", "esfuerzo": "bajo|medio|alto",
        }],
    }
    prompt = (f"Nicho: {cfg.get('niche')}\nContexto: {cfg.get('context','')}\n\n"
              f"ESTADÍSTICAS AGREGADAS:\n{json.dumps(stats, ensure_ascii=False)}\n\n"
              f"VIDEOS VIRALES ANALIZADOS (ordenados por score):\n{json.dumps(rows, ensure_ascii=False)[:60000]}\n\n"
              f"Genera {n} ideas (mitad español, mitad inglés aprox., priorizando español). "
              f"Devuelve JSON con este esquema:\n{json.dumps(schema, ensure_ascii=False, indent=1)}")
    result = claude.json(SYSTEM, prompt, max_tokens=8000)
    result["_stats"] = stats
    return result
