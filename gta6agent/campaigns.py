"""Agente Cazador de campañas: busca campañas de clipping de GTA 6 en Content Rewards (Whop).

Lee la página pública https://contentrewards.com/discover (los datos vienen embebidos en el
HTML de Next.js), filtra las de GTA 6, entra al detalle de cada una (reglas + clips top de la
campaña) y guarda el estado para avisar solo de las NUEVAS.
"""
import html
import json
import logging
import re
import time
from datetime import datetime, timezone
from pathlib import Path

import requests

from .config import DATA, OUTPUT

log = logging.getLogger(__name__)
BASE = "https://contentrewards.com"
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130 Safari/537.36"}
STATE_DIR = DATA / "campaigns"

DEFAULTS = {
    "keywords": ["gta 6", "gta6", "gta vi", "gtavi", "grand theft auto", "vice city", "leonida"],
    "exclude": ["1win", "casino", "betting", "bet365", "stake.com", "gambl"],
    "pages": ["/discover"],
    "max_top_clips": 10,
}

_PUSH = re.compile(r'self\.__next_f\.push\(\[1,"((?:[^"\\]|\\.)*)"\]\)')


def _rsc_text(page: str) -> str:
    """Une los trozos del stream RSC de Next.js en un solo texto con JSON."""
    out = []
    for chunk in _PUSH.findall(page):
        try:
            out.append(json.loads('"' + chunk + '"'))
        except json.JSONDecodeError:
            pass
    return "".join(out)


def _get(url: str) -> str:
    r = requests.get(url, headers=UA, timeout=40)
    r.raise_for_status()
    return r.text


def _money(label) -> str:
    return (label or "").replace("$$", "$")


def parse_listing(page: str) -> list[dict]:
    txt = _rsc_text(page)
    dec = json.JSONDecoder()
    found = {}
    for m in re.finditer(r'"campaign":\{', txt):
        try:
            obj, _ = dec.raw_decode(txt, m.end() - 1)
        except json.JSONDecodeError:
            continue
        if obj.get("id") and obj.get("title"):
            found[obj["id"]] = obj
    return list(found.values())


def parse_detail(page: str, cid: str) -> dict:
    """Devuelve el objeto más completo del detalle (descripción, métricas, clips top)."""
    txt = _rsc_text(page)
    dec = json.JSONDecoder()
    best = {}
    for m in re.finditer(re.escape(f'"id":"{cid}"'), txt):
        start, tries = txt.rfind("{", 0, m.start()), 0
        while start > 0 and tries < 400:
            tries += 1
            try:
                obj, end = dec.raw_decode(txt, start)
                if end > m.start():
                    if "metrics" in obj and len(json.dumps(obj)) > len(json.dumps(best)):
                        best = obj
                    break
            except json.JSONDecodeError:
                pass
            start = txt.rfind("{", 0, start)
    return best


def _matches(c: dict, cfg: dict) -> bool:
    blob = " ".join(str(c.get(k) or "") for k in ("title", "description", "brand", "category")).lower()
    if any(x in blob for x in cfg["exclude"]):
        return False
    return any(k in blob for k in cfg["keywords"])


def _summarize(c: dict, detail: dict) -> dict:
    metrics = detail.get("metrics") or {}
    clips = []
    for t in (metrics.get("topClips") or []):
        clips.append({k: t.get(k) for k in ("rank", "platform", "postUrl", "videoUrl", "title", "totalViews",
                                             "username", "submissionId")})
    available = float(c.get("availableBudgetRaw") or 0)
    creators = int(c.get("creatorCountRaw") or metrics.get("creatorCount") or 0)
    rate = float(c.get("payoutSortRaw") or 0) if c.get("type") == "cpm" else 0.0
    views_today = 0
    pts = metrics.get("chartPoints") or []
    if pts:
        views_today = int(pts[-1].get("totalViews") or 0)
    return {
        "id": c["id"],
        "url": f"{BASE}/discover/{c['id']}",
        "title": c.get("title", ""),
        "brand": c.get("brand", ""),
        "category": c.get("category", ""),
        "type": c.get("type", ""),               # cpm (pago por 1K vistas) | pool (bote repartido)
        "rate_label": _money(c.get("ratePer1kLabel")) or ("pool" if c.get("type") == "pool" else ""),
        "rate": rate,
        "budget_total": float(c.get("budgetTotalRaw") or 0),
        "budget_available": available,
        "progress_pct": float(c.get("progressPercentage") or 0),
        "creators": creators,
        "submissions": int(c.get("submissionCountRaw") or 0),
        "requires_application": bool(c.get("requiresApplication")),
        "platforms": c.get("platforms") or [],
        "launched_at": datetime.fromtimestamp((c.get("launchedAtMs") or 0) / 1000, timezone.utc).isoformat()
        if c.get("launchedAtMs") else "",
        "description": detail.get("description") or c.get("description") or "",
        "views_today": views_today,
        # $ disponibles por clipper: indicador rápido de cuánta competencia hay por el dinero
        "usd_per_clipper": round(available / max(creators, 1), 2),
        "top_clips": clips,
    }


def hunt(cfg: dict) -> dict:
    """Busca campañas de GTA 6. Devuelve {'campaigns': [...], 'new': [ids]}."""
    ccfg = {**DEFAULTS, **(cfg.get("campaigns") or {})}
    ccfg["keywords"] = [k.lower() for k in ccfg["keywords"]]
    ccfg["exclude"] = [k.lower() for k in ccfg["exclude"]]
    listing = {}
    for path in ccfg["pages"]:
        try:
            for c in parse_listing(_get(BASE + path)):
                listing[c["id"]] = c
        except Exception as e:
            log.warning("No pude leer %s: %s", path, e)
    log.info("Content Rewards: %d campañas visibles", len(listing))
    matches, groups = [], set()
    for c in listing.values():
        if not _matches(c, ccfg):
            continue
        # Varias campañas del mismo grupo (misma marca y bote) son la misma oportunidad.
        g = (c.get("brand"), c.get("title"), c.get("budgetTotalRaw"))
        if g in groups:
            continue
        groups.add(g)
        matches.append(c)

    STATE_DIR.mkdir(parents=True, exist_ok=True)
    state_f = STATE_DIR / "state.json"
    state = json.loads(state_f.read_text(encoding="utf-8")) if state_f.exists() else {"seen": {}}
    now = datetime.now(timezone.utc).isoformat()

    out, new = [], []
    for c in matches:
        try:
            detail = parse_detail(_get(f"{BASE}/discover/{c['id']}"), c["id"])
        except Exception as e:
            log.warning("Detalle falló %s: %s", c["id"], e)
            detail = {}
        s = _summarize(c, detail)
        s["top_clips"] = s["top_clips"][: ccfg["max_top_clips"]]
        if c["id"] not in state["seen"]:
            new.append(c["id"])
            state["seen"][c["id"]] = {"first_seen": now, "title": s["title"]}
        s["first_seen"] = state["seen"][c["id"]]["first_seen"]
        s["is_new"] = c["id"] in new
        out.append(s)
        time.sleep(0.5)

    out.sort(key=lambda x: (x["budget_available"] > 0, x["usd_per_clipper"]), reverse=True)
    state["last_check"] = now
    state_f.write_text(json.dumps(state, ensure_ascii=False, indent=1), encoding="utf-8")
    result = {"checked_at": now, "campaigns": out, "new": new}
    (STATE_DIR / "latest.json").write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    return result


# ------------------------------------------------------------------ HTML
def _e(x) -> str:
    return html.escape(str(x or ""))


def build_page(result: dict, out_dir: Path = OUTPUT) -> Path:
    rows = []
    for c in result["campaigns"]:
        clips = "".join(
            f'<li><a href="{_e(t["postUrl"])}" target="_blank">{_e(t["platform"])}</a> · '
            f'<b>{(t.get("totalViews") or 0):,}</b> vistas — {_e((t.get("title") or "")[:140])}</li>'
            for t in c["top_clips"][:6])
        rows.append(f"""
<article class="card{' new' if c['is_new'] else ''}">
 <header><h2>{'<span class="badge">NUEVA</span> ' if c['is_new'] else ''}<a href="{_e(c['url'])}" target="_blank">{_e(c['title'])}</a></h2>
 <p class="meta">{_e(c['brand'])} · {_e(c['category'])} · <b>{_e(c['type'])}</b> {_e(c['rate_label'])}
  · disponible <b>${c['budget_available']:,.0f}</b> de ${c['budget_total']:,.0f} ({c['progress_pct']:.0f}% usado)
  · {c['creators']} clippers · <b>${c['usd_per_clipper']:,.2f}/clipper</b>
  · vistas hoy {c['views_today']:,}{' · requiere solicitud' if c['requires_application'] else ''}</p></header>
 <details><summary>Descripción / reglas</summary><pre>{_e(c['description'])}</pre></details>
 <details open><summary>Clips top de la campaña</summary><ol>{clips or '<li>Aún sin clips</li>'}</ol></details>
 <p class="cmd">Brief de edición: <code>python -m gta6agent brief {c['id'][:8]}</code></p>
</article>""")
    page = f"""<!doctype html><html lang="es"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Campañas GTA 6</title>
<style>
:root{{--bg:#fafafa;--fg:#111;--card:#fff;--mut:#666;--acc:#e8590c;--bd:#e5e5e5}}
@media (prefers-color-scheme:dark){{:root{{--bg:#0f0f10;--fg:#eee;--card:#18181b;--mut:#a1a1aa;--bd:#27272a}}}}
body{{margin:0;padding:24px 16px;background:var(--bg);color:var(--fg);font:15px/1.5 system-ui,sans-serif}}
main{{max-width:980px;margin:auto}} a{{color:var(--acc)}} h1{{margin:0 0 4px}} .sub{{color:var(--mut);margin:0 0 20px}}
.card{{background:var(--card);border:1px solid var(--bd);border-radius:12px;padding:14px 18px;margin:0 0 14px}}
.card.new{{border-color:var(--acc)}} .card h2{{font-size:18px;margin:0}} .meta{{color:var(--mut);margin:6px 0}}
.badge{{background:var(--acc);color:#fff;border-radius:6px;padding:1px 6px;font-size:12px}}
pre{{white-space:pre-wrap;font:13px/1.45 ui-monospace,monospace;color:var(--mut)}} ol{{padding-left:20px}}
.cmd code{{background:var(--bd);padding:2px 6px;border-radius:6px}}
</style></head><body><main>
<h1>Campañas de GTA 6 · Content Rewards</h1>
<p class="sub">Revisado: {_e(result['checked_at'][:16].replace('T', ' '))} UTC · {len(result['campaigns'])} campañas · {len(result['new'])} nuevas.
Ordenadas por $ disponibles por clipper (menos competencia por el dinero arriba).</p>
{''.join(rows) or '<p>No hay campañas de GTA 6 visibles ahora mismo.</p>'}
</main></body></html>"""
    out_dir.mkdir(parents=True, exist_ok=True)
    p = out_dir / "campanas.html"
    p.write_text(page, encoding="utf-8")
    return p
