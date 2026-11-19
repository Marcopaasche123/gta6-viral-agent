"""Agente Director de edición: para una campaña concreta, analiza los clips que MÁS vistas
están sacando dentro de esa campaña y decide cómo editar y publicar los nuestros
(qué momentos buscar, hooks, ajustes de Ssemble, captions, hashtags, cadencia)."""
import html
import json
import logging
from pathlib import Path

from .analyst import analyze_video
from .config import DATA, OUTPUT
from .models import Video

log = logging.getLogger(__name__)

SYSTEM = """Eres el director de edición y COO de una cuenta de clipping de GTA 6 (Leonida Clips:
TikTok, YouTube Shorts e Instagram Reels). Ganamos dinero en campañas de Content Rewards (Whop)
que pagan por vistas. Tu trabajo: a partir de las reglas de la campaña y de los clips que más vistas
están sacando DENTRO de esa campaña, decidir exactamente cómo editar y publicar nuestros clips para
ganar más vistas que la competencia, sin romper las reglas. Editamos con el AI Clipping de Ssemble
(opciones: Video type Normal/Game/Sports; Layout Auto/Fill/Fit/Square/Split screen; duración <30s,
30-60s, 60-90s; Hook Title con estilos; captions con N palabras; CTA; música de fondo) y retoques en CapCut.
Sé concreto y decidido: das órdenes, no opciones. Responde en español y SOLO con JSON válido."""

SCHEMA = {
    "veredicto": "entrar ya | entrar con cuidado | no merece la pena, y por qué (1-2 frases)",
    "reglas_clave": ["reglas obligatorias extraídas de la descripción (plataformas, duración, tags, menciones, idioma, prohibiciones)"],
    "fuente_del_contenido": "de dónde sacar el material (stream/VOD/canal) según la descripción, o 'revisar link de reglas'",
    "que_esta_funcionando": ["patrón observado en los clips top, con evidencia (vistas)"],
    "momentos_a_buscar": ["tipo de momento concreto a cortar del stream (p. ej. reacción exagerada ante X)"],
    "config_ssemble": {"video_type": "", "layout": "", "duracion": "", "hook_title": "estilo y cuánto tiempo visible",
                       "captions": "on/off y palabras por caption", "musica": "", "cta": "", "otros": ""},
    "hooks": [{"en": "hook en inglés", "es": "versión en español"}],
    "plantilla_caption": "texto de la descripción del post con placeholders",
    "hashtags": ["#..."],
    "plan_publicacion": {"clips_por_dia": "número", "reparto_plataformas": "", "horarios_espana": ["HH:MM"],
                         "notas": "p. ej. no subir el mismo clip idéntico a todas las redes a la vez"},
    "evitar": ["lo que provoca rechazo o pocas vistas"],
    "checklist_envio": ["pasos para enviar el clip a la campaña en Whop y que cuente"],
}


def _clip_videos(camp: dict) -> list[Video]:
    vids = []
    for t in camp.get("top_clips", []):
        if not t.get("videoUrl"):
            continue
        vids.append(Video(platform=t.get("platform") or "clip", id=(t.get("submissionId") or t["postUrl"])[-24:],
                          url=t.get("postUrl") or "", author=t.get("username") or "",
                          caption=t.get("title") or "", views=int(t.get("totalViews") or 0),
                          video_url=t["videoUrl"]))
    return vids


def find_campaign(prefix: str) -> dict:
    f = DATA / "campaigns" / "latest.json"
    if not f.exists():
        raise SystemExit("Primero ejecuta: python -m gta6agent campaigns")
    camps = json.loads(f.read_text(encoding="utf-8"))["campaigns"]
    hits = [c for c in camps if c["id"].startswith(prefix)] or \
           [c for c in camps if prefix.lower() in c["title"].lower()]
    if not hits:
        raise SystemExit(f"No encuentro la campaña '{prefix}'. Mira output/campanas.html")
    return hits[0]


def make_brief(camp: dict, claude, cfg: dict, max_clips: int = 6) -> dict:
    vids = _clip_videos(camp)[:max_clips]
    analyses = []
    for i, v in enumerate(vids, 1):
        log.info("[%d/%d] Analizando clip top de la campaña (%s vistas): %s", i, len(vids), f"{v.views:,}", v.url)
        try:
            a = analyze_video(v, claude, cfg, DATA)
            analyses.append({"vistas": v.views, "plataforma": v.platform, "titulo": v.caption[:200],
                             **{k: a.get(k) for k in ("formato", "hook_texto", "hook_visual", "hook_tipo",
                                                      "estructura", "ritmo", "texto_en_pantalla", "audio",
                                                      "por_que_funciono", "plantilla_replicable")}})
        except Exception as e:
            log.warning("No pude analizar %s: %s", v.url, e)

    general = {}
    latest = DATA / "latest_run.txt"
    if latest.exists():
        sf = DATA / "runs" / latest.read_text(encoding="utf-8").strip() / "strategy.json"
        if sf.exists():
            s = json.loads(sf.read_text(encoding="utf-8"))
            general = {k: s.get(k) for k in ("patrones", "hooks_ganadores", "duracion_recomendada", "evitar")}

    info = {k: camp.get(k) for k in ("title", "brand", "type", "rate_label", "budget_total", "budget_available",
                                     "progress_pct", "creators", "submissions", "views_today", "platforms",
                                     "requires_application", "description")}
    # Reglas completas (si el usuario las guardó en data/campaigns/rules/<id8>.txt): mandan sobre todo lo demás.
    rules_f = DATA / "campaigns" / "rules" / f"{camp['id'][:8]}.txt"
    if rules_f.exists():
        info["reglas_oficiales_completas"] = rules_f.read_text(encoding="utf-8")
    prompt = ("CAMPAÑA (si hay 'reglas_oficiales_completas', cúmplelas al pie de la letra; prevalecen sobre "
              "cualquier patrón de la competencia):\n" + json.dumps(info, ensure_ascii=False, indent=1)
              + "\n\nCLIPS TOP DE ESTA CAMPAÑA (analizados):\n" + json.dumps(analyses, ensure_ascii=False, indent=1)
              + "\n\nPATRONES GENERALES DEL NICHO GTA 6 (radar):\n" + json.dumps(general, ensure_ascii=False)[:6000]
              + "\n\nDevuelve un JSON con exactamente estas claves:\n" + json.dumps(SCHEMA, ensure_ascii=False, indent=1))
    brief = claude.json(SYSTEM, prompt, max_tokens=5000)
    brief["_campaign"] = info | {"id": camp["id"], "url": camp["url"]}
    brief["_clips_analizados"] = len(analyses)
    return brief


def _li(items) -> str:
    return "".join(f"<li>{html.escape(str(x))}</li>" for x in (items or []))


def build_brief_page(brief: dict, out_dir: Path = OUTPUT) -> Path:
    c = brief["_campaign"]
    e = html.escape
    cfg_rows = "".join(f"<tr><th>{e(k)}</th><td>{e(str(v))}</td></tr>" for k, v in (brief.get("config_ssemble") or {}).items())
    hooks = "".join(f"<li><b>EN:</b> {e(h.get('en', ''))}<br><b>ES:</b> {e(h.get('es', ''))}</li>" for h in brief.get("hooks") or [])
    plan = brief.get("plan_publicacion") or {}
    page = f"""<!doctype html><html lang="es"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Brief {e(c['title'][:40])}</title>
<style>
:root{{--bg:#fafafa;--fg:#111;--card:#fff;--mut:#666;--acc:#e8590c;--bd:#e5e5e5}}
@media (prefers-color-scheme:dark){{:root{{--bg:#0f0f10;--fg:#eee;--card:#18181b;--mut:#a1a1aa;--bd:#27272a}}}}
body{{margin:0;padding:24px 16px;background:var(--bg);color:var(--fg);font:15px/1.55 system-ui,sans-serif}}
main{{max-width:900px;margin:auto}} a{{color:var(--acc)}} section{{background:var(--card);border:1px solid var(--bd);
border-radius:12px;padding:12px 18px;margin:0 0 14px}} h2{{font-size:17px;margin:4px 0 8px}}
.v{{font-size:17px;border-left:4px solid var(--acc);padding-left:10px}} th{{text-align:left;padding-right:14px;color:var(--mut);vertical-align:top}}
.mut{{color:var(--mut)}}
</style></head><body><main>
<h1>Brief de edición · <a href="{e(c['url'])}" target="_blank">{e(c['title'])}</a></h1>
<p class="mut">{e(c['brand'])} · {e(c['type'])} {e(c['rate_label'])} · disponible ${c['budget_available']:,.0f} de ${c['budget_total']:,.0f}
 · {c['creators']} clippers · {brief.get('_clips_analizados', 0)} clips top analizados</p>
<section><p class="v">{e(brief.get('veredicto', ''))}</p></section>
<section><h2>Reglas clave</h2><ul>{_li(brief.get('reglas_clave'))}</ul>
<p><b>Fuente del contenido:</b> {e(brief.get('fuente_del_contenido', ''))}</p></section>
<section><h2>Qué está funcionando en esta campaña</h2><ul>{_li(brief.get('que_esta_funcionando'))}</ul></section>
<section><h2>Momentos a cortar</h2><ul>{_li(brief.get('momentos_a_buscar'))}</ul></section>
<section><h2>Ajustes de Ssemble</h2><table>{cfg_rows}</table></section>
<section><h2>Hooks</h2><ol>{hooks}</ol></section>
<section><h2>Caption y hashtags</h2><p>{e(brief.get('plantilla_caption', ''))}</p><p>{e(' '.join(brief.get('hashtags') or []))}</p></section>
<section><h2>Plan de publicación</h2><p><b>Clips/día:</b> {e(str(plan.get('clips_por_dia', '')))} ·
 <b>Reparto:</b> {e(str(plan.get('reparto_plataformas', '')))} · <b>Horarios (España):</b> {e(', '.join(plan.get('horarios_espana') or []))}</p>
<p>{e(str(plan.get('notas', '')))}</p></section>
<section><h2>Evitar</h2><ul>{_li(brief.get('evitar'))}</ul></section>
<section><h2>Checklist de envío</h2><ol>{_li(brief.get('checklist_envio'))}</ol></section>
</main></body></html>"""
    out_dir.mkdir(parents=True, exist_ok=True)
    p = out_dir / f"brief_{c['id'][:8]}.html"
    p.write_text(page, encoding="utf-8")
    return p
