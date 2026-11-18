# gta6-viral-agent

Pipeline en Python de agentes para detectar y analizar videos virales del nicho GTA 6
(TikTok, Instagram Reels, YouTube Shorts) y generar ideas de videos.

## Arquitectura (gta6agent/)
- `scout.py` — Agente Scout: Apify (TikTok `clockworks/tiktok-scraper`, Instagram `apify/instagram-hashtag-scraper`) + yt-dlp (YouTube, gratis). Normaliza todo a `models.Video`.
- `scoring.py` — filtra por fecha/duración y calcula `score` (percentiles por plataforma: velocidad 35%, vistas 30%, outlier vistas/seguidores 25%, engagement 10%).
- `media.py` — descarga (URL directa o yt-dlp), frames clave con ffmpeg (imageio-ffmpeg) y transcripción opcional con faster-whisper.
- `analyst.py` — Agente Analista: Claude con visión analiza cada video (hook, formato, estructura...). Cache en `data/cache/analysis/`.
- `strategist.py` — Agente Estratega: patrones + ideas accionables.
- `dashboard.py` — Reporter: HTML autocontenido en `output/dashboard.html`.
- `cli.py` — `python -m gta6agent run|scout|analyze|report|check`.

## Convenciones
- Todo el texto de salida y prompts en español.
- Config del nicho en `config.yaml`; claves en `.env` (nunca commitear).
- Tests sin red: `python -m unittest discover -s tests -v`.
- Para cambiar de nicho basta con editar `config.yaml` (hashtags, búsquedas, contexto).
