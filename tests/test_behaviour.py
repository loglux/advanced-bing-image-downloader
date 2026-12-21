"""Behaviour that existed in 1.1.6 and must not regress."""

import pytest
from conftest import image_bytes
from PIL import Image

from advanced_bing_image_downloader import downloader


def names(path):
    return sorted(p.name for p in path.iterdir())


def links(web, count, prefix="img"):
    return [web.add(f"https://example.com/{prefix}{i}.jpg") for i in range(count)]


def test_saves_up_to_limit_into_label_folder(web, tmp_path):
    web.pages = [links(web, 5)]
    downloader.download("grizzly bear", limit=3, output_dir=tmp_path, verbose=False)
    assert names(tmp_path / "grizzly bear") == [f"Image_{i:04}.jpg" for i in (1, 2, 3)]


def test_label_filename_saves_into_output_dir(web, tmp_path):
    web.pages = [links(web, 2)]
    downloader.download("black bear", limit=2, output_dir=tmp_path, label_filename=True)
    assert names(tmp_path) == ["black_bear_0001.jpg", "black_bear_0002.jpg"]


def test_skips_missing_and_non_image_links(web, tmp_path):
    bad = web.add("https://example.com/page.jpg", b"<html>no</html>")
    web.pages = [["https://example.com/gone.jpg", bad, *links(web, 1)]]
    downloader.download("x", limit=1, output_dir=tmp_path)
    assert names(tmp_path / "x") == ["Image_0001.jpg"]


def test_resize(web, tmp_path):
    web.pages = [links(web, 1)]
    downloader.download("x", limit=1, output_dir=tmp_path, resize_dim=(8, 6))
    with Image.open(tmp_path / "x" / "Image_0001.jpg") as image:
        assert image.size == (8, 6)


@pytest.mark.parametrize(
    ("kwargs", "expected"),
    [
        ({}, "adlt=off&qft="),
        ({"adult_filter_off": False}, "adlt=on&"),
        ({"filter": "photo"}, "qft=+filterui:photo-photo"),
        ({"size": "large"}, "+filterui:imagesize-large"),
    ],
)
def test_search_url(web, tmp_path, kwargs, expected):
    web.pages = [links(web, 1)]
    downloader.download("teddy bear", limit=1, output_dir=tmp_path, **kwargs)
    assert "q=teddy+bear&" in web.page_requests[0]
    assert expected in web.page_requests[0]


def test_force_replace_clears_label_folder(web, tmp_path):
    (tmp_path / "x").mkdir()
    (tmp_path / "x" / "old.txt").write_text("old")
    web.pages = [links(web, 1)]
    downloader.download("x", limit=1, output_dir=tmp_path, force_replace=True)
    assert names(tmp_path / "x") == ["Image_0001.jpg"]


def test_png_keeps_its_extension(web, tmp_path):
    web.pages = [[web.add("https://example.com/a.png", image_bytes("PNG"))]]
    downloader.download("x", limit=1, output_dir=tmp_path)
    assert names(tmp_path / "x") == ["Image_0001.png"]
