from dataclasses import dataclass


YOUTUBE_SHORT_MAX_SECONDS = 180


@dataclass(frozen=True)
class VideoProbe:
    width: int
    height: int
    duration_seconds: float


@dataclass(frozen=True)
class ShortVideoSpec:
    width: int
    height: int
    duration_seconds: float

    @classmethod
    def from_probe(cls, probe: VideoProbe) -> "ShortVideoSpec":
        spec = cls(
            width=probe.width,
            height=probe.height,
            duration_seconds=probe.duration_seconds,
        )
        spec.validate_youtube_shorts()
        return spec

    def validate_youtube_shorts(self) -> None:
        if self.width <= 0 or self.height <= 0:
            raise ValueError("Video dimensions must be positive.")
        if self.duration_seconds <= 0:
            raise ValueError("Video duration must be positive.")
        if self.duration_seconds > YOUTUBE_SHORT_MAX_SECONDS:
            raise ValueError("YouTube Shorts must be no longer than 180 seconds.")
        if self.width > self.height:
            raise ValueError("YouTube Shorts must use a square or vertical aspect ratio.")

    @property
    def aspect_ratio(self) -> float:
        return self.width / self.height

    @property
    def format_label(self) -> str:
        return "square" if self.width == self.height else "vertical"
