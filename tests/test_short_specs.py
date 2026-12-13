import pytest

from video_factory.specs import ShortVideoSpec, VideoProbe


def test_vertical_short_is_valid() -> None:
    spec = ShortVideoSpec.from_probe(VideoProbe(width=1080, height=1920, duration_seconds=45))
    assert spec.format_label == "vertical"


def test_square_short_is_valid() -> None:
    spec = ShortVideoSpec.from_probe(VideoProbe(width=1080, height=1080, duration_seconds=180))
    assert spec.format_label == "square"


def test_long_video_is_rejected() -> None:
    with pytest.raises(ValueError, match="180 seconds"):
        ShortVideoSpec.from_probe(VideoProbe(width=1080, height=1920, duration_seconds=181))


def test_landscape_video_is_rejected() -> None:
    with pytest.raises(ValueError, match="square or vertical"):
        ShortVideoSpec.from_probe(VideoProbe(width=1920, height=1080, duration_seconds=30))
