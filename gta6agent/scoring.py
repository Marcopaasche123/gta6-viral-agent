"""Calcula qué tan viral es cada video, relativo a su plataforma."""
import math
from datetime import datetime, timezone

from .models import Video


def _parse(ts: str):
    if not ts:
        return None
    try:
        return datetime.fromisoformat(ts.replace("Z", "+00:00")).astimezone(timezone.utc)
    except ValueError:
        return None


def _pct_ranks(values):
    """Percentil (0-1) de cada valor dentro de la lista. None -> None."""
    present = sorted(v for v in values if v is not None)
    n = len(present)
    out = []
    for v in values:
        if v is None or n == 0:
            out.append(None)
        else:
            below = sum(1 for p in present if p < v)
            out.append((below + 0.5) / n)
    return out


def filter_recent(videos, days_back: int, max_duration: float, now=None):
    now = now or datetime.now(timezone.utc)
    kept = []
    for v in videos:
        dt = _parse(v.posted_at)
        if dt and (now - dt).days > days_back:
            continue
        if v.duration and v.duration > max_duration:
            continue
        kept.append(v)
    return kept


def dedupe(videos):
    seen, out = set(), []
    for v in videos:
        if v.key in seen or not v.id:
            continue
        seen.add(v.key)
        out.append(v)
    return out


def score_videos(videos, now=None):
    """Score = mezcla de percentiles dentro de cada plataforma:
    35% velocidad (vistas/hora), 30% vistas totales,
    25% outlier (vistas/seguidores), 10% engagement."""
    now = now or datetime.now(timezone.utc)
    for v in videos:
        dt = _parse(v.posted_at)
        hours = max((now - dt).total_seconds() / 3600, 1.0) if dt else 24 * 7
        v.views_per_hour = round(v.views / hours, 2)
        v.outlier_ratio = round(v.views / v.author_followers, 3) if v.author_followers > 0 else 0.0
        inter = v.likes + v.comments + v.shares + v.saves
        v.engagement_rate = round(inter / v.views, 4) if v.views else 0.0

    by_platform = {}
    for v in videos:
        by_platform.setdefault(v.platform, []).append(v)

    for group in by_platform.values():
        vph = _pct_ranks([math.log1p(v.views_per_hour) for v in group])
        views = _pct_ranks([math.log1p(v.views) for v in group])
        outl = _pct_ranks([v.outlier_ratio if v.author_followers else None for v in group])
        eng = _pct_ranks([v.engagement_rate if v.views else None for v in group])
        for i, v in enumerate(group):
            o = outl[i] if outl[i] is not None else vph[i]
            e = eng[i] if eng[i] is not None else 0.5
            v.score = round(100 * (0.35 * vph[i] + 0.30 * views[i] + 0.25 * o + 0.10 * e), 1)
    return sorted(videos, key=lambda v: v.score, reverse=True)


def pick_top(videos, top_k: int, min_per_platform: int):
    ranked = sorted(videos, key=lambda v: v.score, reverse=True)
    chosen, keys = [], set()
    for p in {v.platform for v in ranked}:
        for v in [x for x in ranked if x.platform == p][:min_per_platform]:
            chosen.append(v)
            keys.add(v.key)
    for v in ranked:
        if len(chosen) >= top_k:
            break
        if v.key not in keys:
            chosen.append(v)
            keys.add(v.key)
    return sorted(chosen, key=lambda v: v.score, reverse=True)[:max(top_k, len(chosen))]
