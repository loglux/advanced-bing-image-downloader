import re
import threading
import urllib.request

import pytest
from conftest import image_bytes
from PIL import Image

import advanced_bing_image_downloader as package


def test_same_image_under_two_links_is_saved_once(web, tmp_path):
    data = image_bytes()
    web.pages = [
        [web.add("https://example.com/a.jpg", data), web.add("https://example.com/b.jpg", data)]
    ]
    package.download("x", limit=2, output_dir=tmp_path, max_stale_pages=1)
    assert [p.name for p in (tmp_path / "x").iterdir()] == ["Image_0001.jpg"]


def test_late_new_links_are_picked_up(web, tmp_path):
    first = [web.add("https://example.com/a.jpg")]
    web.pages = [first, first, first, [web.add("https://example.com/b.jpg")]]
    package.download("x", limit=2, output_dir=tmp_path, max_stale_pages=3)
    assert len(list((tmp_path / "x").iterdir())) == 2


@pytest.mark.parametrize(
    "kwargs", [{"file_type": "jpg,docx"}, {"max_stale_pages": 0}, {"workers": 0}]
)
def test_invalid_options_are_rejected(web, tmp_path, kwargs):
    with pytest.raises(ValueError, match="file types|max_stale_pages|workers"):
        package.download("x", output_dir=tmp_path, **kwargs)
    assert web.page_requests == []


@pytest.mark.parametrize(("fmt", "mode"), [("GIF", "P"), ("PNG", "RGBA"), ("WEBP", "RGB")])
def test_resize_keeps_format(web, tmp_path, fmt, mode):
    web.pages = [[web.add("https://example.com/a", image_bytes(fmt, color=1, mode=mode))]]
    package.download("x", limit=1, output_dir=tmp_path, resize_dim=(5, 4))
    with Image.open(tmp_path / "x" / f"Image_0001.{fmt.lower()}") as image:
        assert (image.format, image.size) == (fmt, (5, 4))


def test_downloads_run_in_parallel(web, tmp_path, monkeypatch):
    urls = [web.add(f"https://example.com/{i}.jpg") for i in range(4)]
    web.pages = [urls]
    barrier = threading.Barrier(4, timeout=5)
    fake = urllib.request.urlopen

    def urlopen(request, data=None, timeout=None):
        if request.full_url in urls:
            barrier.wait()  # breaks unless four requests are in flight together
        return fake(request, data, timeout)

    monkeypatch.setattr(urllib.request, "urlopen", urlopen)
    package.download("x", limit=4, output_dir=tmp_path, workers=4)
    saved = [(tmp_path / "x" / f"Image_{i:04}.jpg").read_bytes() for i in range(1, 5)]
    assert saved == [web.files[url] for url in urls]  # numbered in Bing's order


@pytest.mark.parametrize("workers", [1, 8])
def test_requests_no_more_images_than_needed(web, tmp_path, monkeypatch, workers):
    web.pages = [[web.add(f"https://example.com/{i}.jpg") for i in range(20)]]
    fake = urllib.request.urlopen
    requested = []

    def urlopen(request, data=None, timeout=None):
        requested.append(request.full_url)
        return fake(request, data, timeout)

    monkeypatch.setattr(urllib.request, "urlopen", urlopen)
    package.download("x", limit=3, output_dir=tmp_path, workers=workers)
    assert len(requested) == 1 + 3  # the result page and three images


def test_next_page_starts_after_the_results_already_seen(web, tmp_path):
    web.pages = [
        [web.add("https://example.com/a.jpg"), web.add("https://example.com/b.jpg")],
        [web.add("https://example.com/c.jpg")],
    ]
    package.download("x", limit=3, output_dir=tmp_path)
    offsets = [re.search(r"first=(\d+)", url)[1] for url in web.page_requests]
    assert offsets == ["1", "3"]


@pytest.mark.parametrize("kwargs", [{"file_type": "jpg,docx"}, {"workers": 0}, {"timeout": "5"}])
def test_invalid_options_remove_nothing(web, tmp_path, kwargs):
    (tmp_path / "x").mkdir()
    (tmp_path / "x" / "Image_0001.jpg").write_bytes(b"old")
    with pytest.raises((ValueError, AssertionError)):
        package.download("x", output_dir=tmp_path, force_replace=True, **kwargs)
    assert (tmp_path / "x" / "Image_0001.jpg").read_bytes() == b"old"
