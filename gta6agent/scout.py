"""Agente Scout: busca videos del nicho en TikTok, Instagram y YouTube."""
import logging
from datetime import datetime, timezone

from .models import Video, to_int

log = logging.getLogger(__name__)


# ----------------------------------------------------------------- Apify
def _apify_run(token: str, actor: str, run_input: dict, max_items: int = 2000) -> list:
    from apify_client import ApifyClient

    client = ApifyClient(token)
    log.info("Apify: ejecutando %s ...", actor)
    run = client.actor(actor).call(run_input=run_input, timeout_secs=900)
    if not run:
        raise RuntimeError(f"El actor {actor} no devolvió resultado")
    items = list(client.dataset(run["defaultDatasetId"]).iterate_items(limit=max_items))
    log.info("Apify: %s -> %d items", actor, len(items))
    return items


# ----------------------------------------------------------------- TikTok
def parse_tiktok(item: dict) -> Video | None:
    if not item.get("id") or item.get("isSlideshow"):
        return None
    a = item.get("authorMeta") or {}
    vm = item.get("videoMeta") or {}
    mm = item.get("musicMeta") or {}
    url = item.get("webVideoUrl") or f"https://www.tiktok.com/@{a.get('name','')}/video/{item['id']}"
    media = item.get("mediaUrls") or []
    return Video(
        platform="tiktok", id=str(item["id"]), url=url,
        author=a.get("name") or a.get("nickName") or "",
        author_followers=to_int(a.get("fans")),
        caption=item.get("text") or "",
        views=to_int(item.get("playCount")), likes=to_int(item.get("diggCount")),
        comments=to_int(item.get("commentCount")), shares=to_int(item.get("shareCount")),
        saves=to_int(item.get("collectCount")),
        duration=float(vm.get("duration") or 0),
        posted_at=item.get("createTimeISO") or "",
        thumbnail=vm.get("coverUrl") or vm.get("originalCoverUrl") or "",
        video_url=media[0] if media else "",
        music=mm.get("musicName") or "",
        hashtags=[h.get("name") for h in (item.get("hashtags") or []) if isinstance(h, dict) and h.get("name")],
        language=item.get("textLanguage") or "",
        source_query=item.get("searchQuery") or item.get("input") or "",
    )


def scout_tiktok(cfg: dict, token: str) -> list[Video]:
    c = cfg["tiktok"]
    run_input = {
        "hashtags": c.get("hashtags", []),
        "searchQueries": c.get("search_queries", []),
        "resultsPerPage": c.get("results_per_query", 30),
        "shouldDownloadVideos": False,
        "shouldDownloadCovers": False,
        "shouldDownloadSubtitles": False,
        **(c.get("extra_input") or {}),
    }
    items = _apify_run(token, c["actor"], run_input)
    return [v for v in (parse_tiktok(i) for i in items) if v]


# ----------------------------------------------------------------- Instagram
def parse_instagram(item: dict) -> Video | None:
    is_video = item.get("type") == "Video" or item.get("productType") == "clips" or item.get("videoUrl")
    if not is_video or not (item.get("shortCode") or item.get("id")):
        return None
    sc = item.get("shortCode") or ""
    return Video(
        platform="instagram", id=str(item.get("id") or sc),
        url=item.get("url") or f"https://www.instagram.com/reel/{sc}/",
        author=item.get("ownerUsername") or "",
        caption=item.get("caption") or "",
        views=to_int(item.get("videoPlayCount") or item.get("videoViewCount")),
        likes=max(to_int(item.get("likesCount")), 0),
        comments=to_int(item.get("commentsCount")),
        duration=float(item.get("videoDuration") or 0),
        posted_at=item.get("timestamp") or "",
        thumbnail=item.get("displayUrl") or "",
        video_url=item.get("videoUrl") or "",
        music=((item.get("musicInfo") or {}).get("song_name") or ""),
        hashtags=item.get("hashtags") or [],
        source_query=item.get("inputUrl") or "",
    )


def scout_instagram(cfg: dict, token: str) -> list[Video]:
    c = cfg["instagram"]
    run_input = {
        "hashtags": c.get("hashtags", []),
        "resultsLimit": c.get("results_per_hashtag", 30),
        **(c.get("extra_input") or {}),
    }
    items = _apify_run(token, c["actor"], run_input)
    videos = [v for v in (parse_instagram(i) for i in items) if v]
    if c.get("enrich_followers") and videos:
        top_authors = []
        for v in sorted(videos, key=lambda x: x.views, reverse=True):
            if v.author and v.author not in top_authors:
                top_authors.append(v.author)
            if len(top_authors) >= 40:
                break
        try:
            profiles = _apify_run(token, c["profile_actor"], {"usernames": top_authors})
            fans = {p.get("username"): to_int(p.get("followersCount")) for p in profiles}
            for v in videos:
                v.author_followers = fans.get(v.author, 0)
        except Exception as e:  # no es crítico
            log.warning("No pude obtener seguidores de Instagram: %s", e)
    return videos


# ----------------------------------------------------------------- YouTube (gratis, yt-dlp)
def _yt_iso(info: dict) -> str:
    ts = info.get("timestamp") or info.get("release_timestamp")
    if ts:
        return datetime.fromtimestamp(ts, tz=timezone.utc).isoformat()
    d = info.get("upload_date")
    if d:
        return datetime.strptime(d, "%Y%m%d").replace(tzinfo=timezone.utc).isoformat()
    return ""


def parse_youtube(info: dict, source: str = "") -> Video | None:
    if not info.get("id"):
        return None
    vid = info["id"]
    return Video(
        platform="youtube", id=vid, url=f"https://www.youtube.com/shorts/{vid}",
        author=info.get("channel") or info.get("uploader") or "",
        author_followers=to_int(info.get("channel_follower_count")),
        caption=((info.get("title") or "") + "\n" + (info.get("description") or "")).strip(),
        views=to_int(info.get("view_count")), likes=to_int(info.get("like_count")),
        comments=to_int(info.get("comment_count")),
        duration=float(info.get("duration") or 0),
        posted_at=_yt_iso(info),
        thumbnail=info.get("thumbnail") or f"https://i.ytimg.com/vi/{vid}/hqdefault.jpg",
        hashtags=[t.lstrip("#") for t in (info.get("tags") or [])][:15],
        language=info.get("language") or "",
        source_query=source,
    )


def scout_youtube(cfg: dict) -> list[Video]:
    import yt_dlp

    c = cfg["youtube"]
    n = c.get("results_per_query", 30)
    sources = [f"https://www.youtube.com/hashtag/{h}/shorts" for h in c.get("hashtags", [])]
    # sp=EgIYAQ%3D%3D -> filtro "menos de 4 minutos"
    sources += [
        "https://www.youtube.com/results?search_query=" + q.replace(" ", "+") + "&sp=EgIYAQ%253D%253D"
        for q in c.get("search_queries", [])
    ]
    flat_opts = {"quiet": True, "no_warnings": True, "extract_flat": "in_playlist",
                 "playlistend": n, "skip_download": True, "ignoreerrors": True}
    candidates = {}
    with yt_dlp.YoutubeDL(flat_opts) as ydl:
        for src in sources:
            try:
                res = ydl.extract_info(src, download=False) or {}
            except Exception as e:
                log.warning("YouTube: fallo en %s: %s", src, e)
                continue
            for e in (res.get("entries") or [])[:n]:
                if e and e.get("id") and e["id"] not in candidates:
                    e["_source"] = src
                    candidates[e["id"]] = e
    log.info("YouTube: %d candidatos", len(candidates))
    ranked = sorted(candidates.values(), key=lambda e: to_int(e.get("view_count")), reverse=True)
    ranked = ranked[: c.get("max_detail_lookups", 80)]

    videos = []
    detail_opts = {"quiet": True, "no_warnings": True, "skip_download": True, "ignoreerrors": True}
    with yt_dlp.YoutubeDL(detail_opts) as ydl:
        for e in ranked:
            try:
                info = ydl.extract_info(f"https://www.youtube.com/watch?v={e['id']}", download=False)
            except Exception as ex:
                log.debug("YouTube detalle falló %s: %s", e["id"], ex)
                info = None
            v = parse_youtube(info or e, e.get("_source", ""))
            if v:
                videos.append(v)
    return videos


# ----------------------------------------------------------------- orquestador
def scout_all(cfg: dict, platforms: set[str] | None = None) -> list[Video]:
    token = cfg["_env"]["APIFY_TOKEN"]
    out: list[Video] = []
    jobs = [
        ("tiktok", lambda: scout_tiktok(cfg, token), True),
        ("instagram", lambda: scout_instagram(cfg, token), True),
        ("youtube", lambda: scout_youtube(cfg), False),
    ]
    for name, fn, needs_apify in jobs:
        if platforms and name not in platforms:
            continue
        if not cfg.get(name, {}).get("enabled", True):
            continue
        if needs_apify and not token:
            log.warning("%s omitido: falta APIFY_TOKEN en .env", name)
            continue
        try:
            got = fn()
            log.info("%s: %d videos", name, len(got))
            out.extend(got)
        except Exception as e:
            log.error("%s falló: %s", name, e)
    return out
