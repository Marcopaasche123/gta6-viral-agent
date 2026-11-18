from dataclasses import asdict, dataclass, field


@dataclass
class Video:
    platform: str          # tiktok | instagram | youtube
    id: str
    url: str
    author: str = ""
    author_followers: int = 0
    caption: str = ""
    views: int = 0
    likes: int = 0
    comments: int = 0
    shares: int = 0
    saves: int = 0
    duration: float = 0.0
    posted_at: str = ""    # ISO 8601 UTC
    thumbnail: str = ""
    video_url: str = ""    # URL directa del archivo, si el scraper la da
    music: str = ""
    hashtags: list = field(default_factory=list)
    language: str = ""
    source_query: str = ""
    # métricas calculadas
    views_per_hour: float = 0.0
    outlier_ratio: float = 0.0   # vistas / seguidores
    engagement_rate: float = 0.0
    score: float = 0.0

    @property
    def key(self) -> str:
        return f"{self.platform}_{self.id}"

    def to_dict(self) -> dict:
        d = asdict(self)
        d["key"] = self.key
        return d

    @classmethod
    def from_dict(cls, d: dict) -> "Video":
        names = cls.__dataclass_fields__.keys()
        return cls(**{k: v for k, v in d.items() if k in names})


def to_int(x) -> int:
    try:
        return int(float(x or 0))
    except (TypeError, ValueError):
        return 0
