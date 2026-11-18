"""Tests sin red ni claves: parsers, scoring, estratega (con Claude simulado) y dashboard."""
import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from gta6agent.dashboard import build_dashboard
from gta6agent.llm import parse_json
from gta6agent.scoring import dedupe, filter_recent, pick_top, score_videos
from gta6agent.scout import parse_instagram, parse_tiktok, parse_youtube
from gta6agent.strategist import strategize

NOW = datetime(2026, 11, 20, 12, tzinfo=timezone.utc)


def iso(h):
    return (NOW - timedelta(hours=h)).isoformat()


TT = {"id": "7311", "text": "Nadie vio este detalle en GTA 6 😳 #gta6 #gtavi", "webVideoUrl": "https://www.tiktok.com/@a/video/7311",
      "playCount": 2_400_000, "diggCount": 300_000, "commentCount": 4000, "shareCount": 9000, "collectCount": 20000,
      "createTimeISO": iso(20), "authorMeta": {"name": "gtaclips", "fans": 15000},
      "videoMeta": {"duration": 23, "coverUrl": "https://x/c.jpg"}, "musicMeta": {"musicName": "sonido original"},
      "hashtags": [{"name": "gta6"}, {"name": "gtavi"}]}
IG = {"id": "99", "shortCode": "Cabc", "type": "Video", "caption": "GTA 6 map size vs GTA 5", "videoPlayCount": 800_000,
      "likesCount": 50_000, "commentsCount": 900, "ownerUsername": "gamer", "timestamp": iso(30), "videoDuration": 31,
      "displayUrl": "https://x/d.jpg", "hashtags": ["gta6"]}
YT = {"id": "abcDEF12345", "title": "GTA 6 secret you missed #shorts", "description": "", "view_count": 1_200_000,
      "like_count": 40_000, "comment_count": 1200, "duration": 45, "timestamp": int((NOW - timedelta(hours=40)).timestamp()),
      "channel": "LeakHub", "channel_follower_count": 900_000, "tags": ["gta6"]}


class FakeClaude:
    def json(self, system, content, max_tokens=0):
        return {"resumen_ejecutivo": "Los secretos y comparaciones dominan.", "patrones": [{"patron": "Detalle oculto", "evidencia": "3 videos", "como_aplicarlo": "Zoom + flecha roja"}],
                "hooks_ganadores": [{"plantilla": "Nadie vio X", "ejemplo_es": "Nadie vio esto en GTA 6", "ejemplo_en": "Nobody noticed this"}],
                "formatos_ranking": [{"formato": "easter_egg_secreto", "por_que": "curiosidad", "plataforma_ideal": "tiktok"}],
                "duracion_recomendada": "20-35s", "hashtags_recomendados": {"es": ["gta6"], "en": ["gtavi"]},
                "oportunidades": ["Secretos en español"], "evitar": ["Re-subir trailers"],
                "ideas": [{"titulo": "5 secretos de Vice City", "formato": "ranking_top", "plataforma": "todas", "idioma": "es",
                           "hook_texto_pantalla": "El #1 nadie lo vio </script>", "hook_voz": "Esto no lo sabías", "guion": ["0-3s hook", "3-25s lista"],
                           "material_necesario": "gameplay propio", "duracion_s": 30, "caption": "¿Cuál sabías?", "hashtags": ["gta6"],
                           "inspirado_en": ["https://www.tiktok.com/@a/video/7311"], "potencial": "alto", "esfuerzo": "medio"}]}


class T(unittest.TestCase):
    def setUp(self):
        self.videos = [parse_tiktok(TT), parse_instagram(IG), parse_youtube(YT)]

    def test_parsers(self):
        tt, ig, yt = self.videos
        self.assertEqual((tt.platform, tt.views, tt.author_followers, tt.hashtags), ("tiktok", 2_400_000, 15000, ["gta6", "gtavi"]))
        self.assertEqual((ig.platform, ig.views, ig.url), ("instagram", 800_000, "https://www.instagram.com/reel/Cabc/"))
        self.assertEqual((yt.platform, yt.author_followers, yt.duration), ("youtube", 900_000, 45.0))
        self.assertIsNone(parse_instagram({"id": "1", "type": "Image"}))
        self.assertIsNone(parse_tiktok({"id": "2", "isSlideshow": True}))

    def test_scoring(self):
        old = parse_tiktok({**TT, "id": "old", "createTimeISO": iso(24 * 40)})
        longv = parse_youtube({**YT, "id": "long", "duration": 900})
        vids = dedupe(self.videos + [self.videos[0], old, longv])
        self.assertEqual(len(vids), 5)
        recent = filter_recent(vids, 14, 180, now=NOW)
        self.assertEqual(len(recent), 3)
        ranked = score_videos(recent, now=NOW)
        tt = next(v for v in ranked if v.platform == "tiktok")
        self.assertAlmostEqual(tt.views_per_hour, 120000, delta=1)
        self.assertAlmostEqual(tt.outlier_ratio, 160, delta=0.1)
        top = pick_top(ranked, 2, 1)
        self.assertEqual(len({v.platform for v in top}), 3)  # mínimo por plataforma

    def test_parse_json(self):
        self.assertEqual(parse_json('texto ```json\n{"a": 1}\n``` fin'), {"a": 1})
        self.assertEqual(parse_json('Aquí: {"b": [1,2]}'), {"b": [1, 2]})

    def test_strategy_and_dashboard(self):
        vids = score_videos(self.videos, now=NOW)
        analyses = {v.key: {"formato": "easter_egg_secreto", "hook_texto": "Nadie vio esto", "hook_tipo": "curiosidad_secreto",
                            "idioma": "es", "por_que_funciono": ["curiosidad"], "plantilla_replicable": "HOOK/CUERPO/CIERRE"} for v in vids}
        strat = strategize(vids, analyses, FakeClaude(), {"niche": "GTA 6", "strategy": {"n_ideas": 1}})
        self.assertEqual(strat["_stats"]["videos_analizados"], 3)
        with tempfile.TemporaryDirectory() as d:
            p = build_dashboard(vids, analyses, strat, 120, Path(d))
            html = p.read_text(encoding="utf-8")
            self.assertIn("Radar viral", html)
            self.assertNotIn("nadie lo vio </script>", html)  # escapado
            raw = html.split('type="application/json">')[1].split("</script>")[0]
            self.assertEqual(len(json.loads(raw)["videos"]), 3)


if __name__ == "__main__":
    unittest.main()
