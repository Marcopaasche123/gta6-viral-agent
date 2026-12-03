# GTA 6 · Radar viral 🎮📈

> 🇬🇧 English version: [README.md](README.md)

Agentes que encuentran los videos de **GTA 6** que se están haciendo virales en **TikTok, YouTube Shorts e Instagram Reels**, los analizan a fondo (hook, formato, estructura, por qué funcionaron) y te dan **ideas de videos listas para grabar**, en español e inglés.

```
Scout ──► Score ──► Analista ──► Estratega ──► Dashboard
(Apify +   (qué tan  (Claude ve     (patrones +    (output/
 yt-dlp)   viral)    frames +       ideas con      dashboard.html)
                     transcript)    hooks)
```

| Agente | Qué hace |
|---|---|
| **Scout** | Busca por hashtags y búsquedas (`config.yaml`) en TikTok e Instagram (vía Apify) y YouTube Shorts (yt-dlp, gratis). |
| **Score** | Filtra los últimos N días y calcula un score por plataforma: velocidad (vistas/hora), vistas, *outlier* (vistas ÷ seguidores) y engagement. |
| **Analista** | Descarga cada viral del top, saca frames del hook (0 s, 1 s, 2,5 s), del medio y del cierre, transcribe el audio (opcional) y Claude lo desarma. |
| **Estratega** | Cruza todos los análisis: patrones, hooks ganadores, formatos, hashtags, huecos en español e ideas con guion. |
| **Dashboard** | Página HTML con 3 pestañas: *Ideas para ti*, *Patrones* y *Virales analizados*. |

## 1. Requisitos
- Windows, macOS o Linux con **Python 3.10+**
- Cuenta de **Apify** (plan gratis ≈ $5/mes de crédito) → [console.apify.com](https://console.apify.com) → *Settings → API & Integrations* → copia el *Personal API token*
- API key de **Anthropic** → [console.anthropic.com](https://console.anthropic.com) → *API Keys* (pago por uso; una corrida completa ≈ $0,30–1)

## 2. Instalación (Windows)
```bat
git clone https://github.com/Marcopaasche123/gta6-viral-agent.git
cd gta6-viral-agent
setup.bat
```
`setup.bat` crea el entorno virtual, instala dependencias, crea `.env` y verifica todo. Abre `.env` y pega tus claves:
```
APIFY_TOKEN=apify_api_...
ANTHROPIC_API_KEY=sk-ant-...
```

<details><summary>macOS / Linux</summary>

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt   # + pip install faster-whisper (opcional)
cp .env.example .env              # y pega tus claves
python -m gta6agent check
```
</details>

## 3. Uso
```bat
run.bat                                   :: pipeline completo y abre el dashboard
```
o paso a paso:
```bash
python -m gta6agent check                 # verifica claves y conexión
python -m gta6agent scout                 # busca + puntúa (data/runs/<fecha>/)
python -m gta6agent analyze               # analiza el top con Claude
python -m gta6agent report                # patrones + ideas + dashboard
python -m gta6agent run -p youtube        # solo YouTube (no gasta Apify)
```
Recomendado: correrlo **2–3 veces por semana**. Los análisis se guardan en caché, así que no pagas dos veces por el mismo video.

## 4. Configuración (`config.yaml`)
- `tiktok/instagram/youtube`: hashtags, búsquedas y cantidad de resultados
- `days_back`: antigüedad máxima (por defecto 14 días)
- `analysis.top_k`: cuántos virales analizar a fondo (más = más caro)
- `analysis.transcribe`: transcribir audio con Whisper (requiere `pip install faster-whisper`)
- Cambiar de nicho = cambiar hashtags, búsquedas y `context`.

## Costes aproximados por corrida
| Servicio | Coste |
|---|---|
| Apify TikTok (~300 videos) | ≈ $0,50–1,50 |
| Apify Instagram (~200 posts + perfiles) | ≈ $0,50–1 |
| YouTube (yt-dlp) | gratis |
| Claude (24 análisis + estrategia) | ≈ $0,30–1 |

## Notas
- Usa las ideas para crear **contenido propio** (tu gameplay, tu comentario, tu edición). Re-subir clips ajenos te expone a reclamos de copyright y a que la plataforma no te monetice.
- Si algún actor de Apify cambia sus parámetros, ajústalo en `extra_input` dentro de `config.yaml`.
- Tests offline: `python -m unittest discover -s tests -v`

Licencia: MIT
