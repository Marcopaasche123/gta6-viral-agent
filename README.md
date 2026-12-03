# AI Clipping Agents 🎮✂️

A Python multi-agent pipeline that runs a short-form clipping operation end to end: it finds paid clipping campaigns, picks the best moments from long livestreams, edits them into vertical shorts, and researches what is going viral in the niche. Built for GTA 6 content, but the niche lives in `config.yaml`.

> 🇪🇸 Versión en español: [README.es.md](README.es.md)

```
            ┌──────────────┐   ┌───────────────┐   ┌───────────────┐   ┌─────────────────┐
 campaigns ─► Campaign     ├──►│ Director      ├──►│ Peak detector ├──►│ Vertical editor │──► Shorts / Reels
            │ hunter       │   │ (brief/rules) │   │ (stream VODs) │   │ (FFmpeg)        │
            └──────────────┘   └───────────────┘   └───────────────┘   └─────────────────┘

 viral radar:  Scout ──► Score ──► Analyst ──► Strategist ──► Dashboard
```

## What each agent does

| Module | Role |
|---|---|
| `campaigns.py` | **Campaign hunter.** Lists active paid campaigns (CPM / pool), remaining budget, clippers per campaign and expected $ per clipper, and flags new ones. |
| `director.py` | **Director.** Uses Claude to turn a campaign's official rules into an editing brief: required hashtags, overlays, captions, audience requirements. |
| `peaks.py` | **Peak detector.** Downloads only the audio + auto-subtitles of a multi-hour VOD (yt-dlp), measures loudness against a rolling 60 s baseline, adds signals from reaction words, laughter and speech rate, filters out non-gameplay frames, and lets Claude choose the exact cut, hook and title. Falls back to Whisper on the candidate windows when a VOD has no subtitles. |
| `tools/vertical_editor.py` | **Vertical editor.** Builds 1080×1920 shorts with FFmpeg: single crop or facecam-over-gameplay split, word-by-word animated captions, on-screen hook, end CTA and brand overlay. |
| `scout.py` + `scoring.py` | **Viral radar.** Scrapes TikTok and Instagram (Apify) and YouTube Shorts (yt-dlp), then ranks videos per platform by view velocity, views, outlier ratio (views ÷ followers) and engagement. |
| `analyst.py` | Claude (vision) breaks down each top video from keyframes + transcript: hook, format, structure, why it worked. Results are cached. |
| `strategist.py` | Finds cross-video patterns and produces ready-to-shoot video ideas. |
| `dashboard.py` | Self-contained HTML report. |

Day-to-day publishing (uploading to each platform, submitting to campaigns, tracking views and budgets) is run by Claude agents following a written operating procedure, with a human in the loop for logins, payments and analytics proof.

## Results

First month (Nov–Dec 2026): 68 clips submitted to 5 paid clipping campaigns (10 joined), published on YouTube Shorts, Instagram Reels and TikTok.

## Quickstart

```bash
python -m venv .venv && source .venv/bin/activate   # Windows: setup.bat
pip install -r requirements.txt                     # optional: pip install faster-whisper
cp .env.example .env                                # add APIFY_TOKEN and ANTHROPIC_API_KEY
python -m gta6agent check
```

```bash
python -m gta6agent campaigns                 # active campaigns + new ones
python -m gta6agent brief <campaign-id>       # editing brief from the campaign rules
python -m gta6agent peaks <VOD-url> --rules <campaign-id>   # best moments to clip
python tools/vertical_editor.py tools/clips.example.json --src raw --out output/clips
python -m gta6agent run                       # viral radar: scout → analyze → report
```

## Configuration

`config.yaml` holds the niche: hashtags, search queries, look-back window, how many videos to analyze and whether to transcribe. Changing niche means changing that file only.

## Tests

Offline tests (no network, no API keys, Claude mocked):

```bash
python -m unittest discover -s tests -v
```

## Stack

Python · Claude API (text + vision) · yt-dlp · FFmpeg · NumPy · faster-whisper · Apify · PyYAML

## License

MIT
