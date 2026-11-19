"""Orquestador: Scout -> Score -> Analista -> Estratega -> Dashboard.

Uso:
  python -m gta6agent run                 # pipeline completo
  python -m gta6agent run -p tiktok,youtube
  python -m gta6agent scout               # solo buscar y puntuar
  python -m gta6agent analyze             # analizar la última búsqueda
  python -m gta6agent report              # re-generar estrategia + dashboard
  python -m gta6agent check               # verificar claves y conexión
"""
import argparse
import json
import logging
import sys
import webbrowser
from datetime import datetime
from pathlib import Path

from .config import DATA, OUTPUT, load_config
from .models import Video

log = logging.getLogger("gta6agent")
RUNS = DATA / "runs"


def _new_run() -> Path:
    d = RUNS / datetime.now().strftime("%Y-%m-%d_%H%M")
    d.mkdir(parents=True, exist_ok=True)
    (DATA / "latest_run.txt").write_text(str(d.name), encoding="utf-8")
    return d


def _latest_run() -> Path:
    f = DATA / "latest_run.txt"
    if not f.exists():
        sys.exit("No hay búsquedas previas. Ejecuta primero: python -m gta6agent scout")
    return RUNS / f.read_text(encoding="utf-8").strip()


def _save(path: Path, obj):
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=1), encoding="utf-8")


def _load(path: Path):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def cmd_scout(cfg, platforms) -> Path:
    from .scoring import dedupe, filter_recent, pick_top, score_videos
    from .scout import scout_all

    run = _new_run()
    raw = dedupe(scout_all(cfg, platforms))
    _save(run / "raw.json", [v.to_dict() for v in raw])
    recent = filter_recent(raw, cfg.get("days_back", 14), cfg.get("max_duration_sec", 180))
    ranked = score_videos(recent)
    _save(run / "ranked.json", [v.to_dict() for v in ranked])
    a = cfg.get("analysis", {})
    top = pick_top(ranked, a.get("top_k", 24), a.get("min_per_platform", 5))
    _save(run / "top.json", [v.to_dict() for v in top])
    log.info("Scout: %d encontrados, %d recientes, top %d -> %s", len(raw), len(recent), len(top), run)
    if not raw:
        log.warning("No se encontró ningún video. Revisa `python -m gta6agent check`.")
    return run


def _claude(cfg):
    from .llm import Claude
    env = cfg["_env"]
    return Claude(env["ANTHROPIC_API_KEY"], env["ANTHROPIC_MODEL"])


def cmd_analyze(cfg, run: Path):
    from .analyst import analyze_all
    top = [Video.from_dict(d) for d in (_load(run / "top.json") or [])]
    analyses = analyze_all(top, _claude(cfg), cfg, run)
    _save(run / "analyses.json", analyses)
    return analyses


def cmd_report(cfg, run: Path, open_browser=True, skip_strategy=False):
    from .dashboard import build_dashboard
    from .strategist import strategize
    top = [Video.from_dict(d) for d in (_load(run / "top.json") or [])]
    analyses = _load(run / "analyses.json") or {}
    strategy = _load(run / "strategy.json") if skip_strategy else None
    if strategy is None:
        if not analyses:
            sys.exit("No hay análisis. Ejecuta: python -m gta6agent analyze")
        log.info("Estratega: buscando patrones y generando ideas...")
        strategy = strategize(top, analyses, _claude(cfg), cfg)
        _save(run / "strategy.json", strategy)
    total = len(_load(run / "raw.json") or [])
    analyzed = [v for v in top if v.key in analyses]
    path = build_dashboard(analyzed, analyses, strategy, total, OUTPUT)
    log.info("Dashboard listo: %s", path)
    if open_browser:
        webbrowser.open(path.resolve().as_uri())
    return path


def cmd_check(cfg):
    import requests
    env = cfg["_env"]
    ok = True
    print("APIFY_TOKEN      :", "OK" if env["APIFY_TOKEN"] else "FALTA (TikTok/Instagram desactivados)")
    print("ANTHROPIC_API_KEY:", "OK" if env["ANTHROPIC_API_KEY"] else "FALTA (necesario para analizar)")
    print("Modelo           :", env["ANTHROPIC_MODEL"])
    for name, url in [("YouTube", "https://www.youtube.com"), ("TikTok", "https://www.tiktok.com"),
                      ("Apify", "https://api.apify.com/v2/store"), ("Anthropic", "https://api.anthropic.com")]:
        try:
            r = requests.get(url, timeout=10)
            print(f"Conexión {name:9}: OK ({r.status_code})")
        except Exception as e:
            ok = False
            print(f"Conexión {name:9}: ERROR {type(e).__name__}")
    if env["APIFY_TOKEN"]:
        try:
            r = requests.get("https://api.apify.com/v2/users/me", params={"token": env["APIFY_TOKEN"]}, timeout=15)
            if r.ok:
                u = r.json().get("data", {})
                print("Cuenta Apify     :", u.get("username"), "| plan:", (u.get("plan") or {}).get("id"))
            else:
                ok = False
                print("Cuenta Apify     : token inválido", r.status_code)
        except Exception as e:
            print("Cuenta Apify     : error", e)
    if env["ANTHROPIC_API_KEY"]:
        try:
            c = _claude(cfg)
            m = c.client.messages.create(model=c.model, max_tokens=5, messages=[{"role": "user", "content": "ok"}])
            print("Claude           : OK")
        except Exception as e:
            ok = False
            print("Claude           : ERROR", str(e)[:200])
    try:
        import faster_whisper  # noqa
        print("Whisper          : instalado")
    except ImportError:
        print("Whisper          : no instalado (opcional: pip install faster-whisper)")
    return ok


def main(argv=None):
    p = argparse.ArgumentParser(prog="gta6agent", description="Radar de videos virales de GTA 6")
    p.add_argument("command", choices=["run", "scout", "analyze", "report", "check", "campaigns", "brief", "peaks"])
    p.add_argument("target", nargs="?", help="brief: id/nombre de la campaña · peaks: URL del VOD")
    p.add_argument("--start", type=float, help="peaks: segundo inicial del VOD a analizar")
    p.add_argument("--end", type=float, help="peaks: segundo final del VOD a analizar")
    p.add_argument("--clips", type=int, default=12, help="peaks: cuántos clips elegir")
    p.add_argument("--rules", default="1d2bcb00", help="peaks: id8 de la campaña cuyas reglas aplicar")
    p.add_argument("-p", "--platforms", help="tiktok,instagram,youtube (por defecto todas)")
    p.add_argument("-c", "--config", help="ruta a config.yaml")
    p.add_argument("--no-open", action="store_true", help="no abrir el dashboard en el navegador")
    p.add_argument("--reuse-strategy", action="store_true", help="report: no volver a llamar al estratega")
    p.add_argument("-v", "--verbose", action="store_true")
    a = p.parse_args(argv)
    logging.basicConfig(level=logging.DEBUG if a.verbose else logging.INFO,
                        format="%(asctime)s %(levelname)s %(message)s", datefmt="%H:%M:%S")
    for noisy in ("httpx", "apify_client", "urllib3"):
        logging.getLogger(noisy).setLevel(logging.WARNING)
    cfg = load_config(a.config)
    platforms = set(a.platforms.split(",")) if a.platforms else None

    if a.command == "check":
        sys.exit(0 if cmd_check(cfg) else 1)
    if a.command == "scout":
        cmd_scout(cfg, platforms)
    elif a.command == "analyze":
        cmd_analyze(cfg, _latest_run())
    elif a.command == "report":
        cmd_report(cfg, _latest_run(), not a.no_open, a.reuse_strategy)
    elif a.command == "run":
        run = cmd_scout(cfg, platforms)
        cmd_analyze(cfg, run)
        cmd_report(cfg, run, not a.no_open)
    elif a.command == "campaigns":
        cmd_campaigns(cfg, not a.no_open)
    elif a.command == "brief":
        if not a.target:
            sys.exit("Uso: python -m gta6agent brief <id-o-nombre-de-campaña>")
        cmd_brief(cfg, a.target, not a.no_open)
    elif a.command == "peaks":
        if not a.target:
            sys.exit("Uso: python -m gta6agent peaks <URL del VOD> [--start s --end s]")
        cmd_peaks(cfg, a.target, a.start, a.end, a.clips, a.rules, not a.no_open)


def cmd_peaks(cfg, url, start=None, end=None, n=12, rules=None, open_browser=True):
    from .peaks import build_page, detect
    claude = _claude(cfg) if cfg["_env"]["ANTHROPIC_API_KEY"] else None
    result = detect(url, cfg, claude, start, end, n=n, rules_id=rules)
    path = build_page(result)
    for i, c in enumerate(result["clips"] or result["candidatos"][:n], 1):
        a = int(c.get("inicio_s", c["t"] - 3)); b = int(c.get("fin_s", c["t"] + 25))
        print(f"{i:2}. {a//3600}:{a%3600//60:02d}:{a%60:02d}  ({b-a:2}s)  Ssemble {a}-{b}  "
              f"{c.get('hook_pantalla', '')}")
    print("Página:", path)
    if open_browser:
        webbrowser.open(path.resolve().as_uri())
    return result


def cmd_campaigns(cfg, open_browser=True):
    from .campaigns import build_page, hunt
    result = hunt(cfg)
    path = build_page(result)
    print(f"\nCAMPAÑAS GTA 6: {len(result['campaigns'])} activas | NUEVAS: {len(result['new'])}")
    for c in result["campaigns"]:
        flag = "NUEVA " if c["is_new"] else "      "
        print(f"{flag}{c['id'][:8]}  {c['title'][:55]:55}  {c['type']:4} {c['rate_label']:6} "
              f"${c['budget_available']:>8,.0f} libre  {c['creators']:>4} clippers  ${c['usd_per_clipper']:,.2f}/clipper")
    print("Página:", path)
    if open_browser:
        webbrowser.open(path.resolve().as_uri())
    return result


def cmd_brief(cfg, target, open_browser=True):
    from .director import build_brief_page, find_campaign, make_brief
    camp = find_campaign(target)
    brief = make_brief(camp, _claude(cfg), cfg)
    out = DATA / "campaigns" / f"brief_{camp['id'][:8]}.json"
    _save(out, brief)
    path = build_brief_page(brief)
    log.info("Brief listo: %s", path)
    if open_browser:
        webbrowser.open(path.resolve().as_uri())
    return path


if __name__ == "__main__":
    main()
