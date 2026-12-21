import csv
import io
import logging
import random
import re

import pytest
from conftest import image_bytes
from PIL import Image

from advanced_bing_image_downloader import download
from advanced_bing_image_downloader.cli import main


def textured(seed, size=(64, 48), fmt="PNG"):
    rng = random.Random(seed)
    image = Image.frombytes("L", (8, 6), bytes(rng.randrange(256) for _ in range(48)))
    buffer = io.BytesIO()
    image.resize(size, Image.Resampling.BILINEAR).convert("RGB").save(buffer, fmt)
    return buffer.getvalue()


def names(path):
    return sorted(p.name for p in path.iterdir())


def rows(path):
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.reader(f))


def test_returns_saved_paths(web, tmp_path):
    web.pages = [[web.add("https://example.com/a.jpg")]]
    assert download("x", limit=1, output_dir=tmp_path) == [tmp_path / "x" / "Image_0001.jpg"]


def test_several_queries_fill_one_folder(web, tmp_path):
    first, second = web.add("https://example.com/a.jpg"), web.add("https://example.com/b.jpg")
    web.pages = [[first], [], [second]]
    saved = download("bears", limit=2, output_dir=tmp_path, queries=["one", "two"])
    assert len(saved) == 2
    assert [re.search(r"q=(\w+)", url)[1] for url in web.page_requests] == ["one", "one", "two"]
    assert re.search(r"first=(\d+)", web.page_requests[2])[1] == "1"


def test_sources_are_recorded_and_replaced_per_label(web, tmp_path):
    a, b = web.add("https://example.com/a.jpg"), web.add("https://example.com/b.jpg")
    options = {"limit": 1, "output_dir": tmp_path, "label_filename": True, "save_sources": True}
    web.pages = [[a]]
    download("cat", **options)
    web.pages, web.page_requests = [[b]], []
    download("dog", **options)
    web.page_requests = []
    download("dog", force_replace=True, **options)
    assert rows(tmp_path / "sources.csv") == [
        ["file", "query", "url"],
        ["cat_0001.jpg", "cat", a],
        ["dog_0001.jpg", "dog", b],
    ]


@pytest.mark.parametrize(
    ("name", "code"),
    [("public_domain", "license-L1"), ("modify_commercially", "license-L2_L3")],
)
def test_license_filter(web, tmp_path, name, code):
    web.pages = [[web.add("https://example.com/a.jpg")]]
    download("x", limit=1, output_dir=tmp_path, license=name, size="large")
    assert f"qft=+filterui:imagesize-large+filterui:{code}" in web.page_requests[0]


def test_min_size_checks_the_original(web, tmp_path):
    web.pages = [
        [
            web.add("https://example.com/small.jpg", image_bytes(size=(30, 30))),
            web.add("https://example.com/big.jpg", image_bytes(size=(120, 90))),
        ]
    ]
    saved = download("x", limit=1, output_dir=tmp_path, min_size=(100, 80), resize_dim=(10, 10))
    assert len(saved) == 1
    assert web.files["https://example.com/small.jpg"] != saved[0].read_bytes()


@pytest.mark.parametrize(("mode", "corner_is_black"), [("crop", False), ("pad", True)])
def test_resize_modes_keep_proportions(web, tmp_path, mode, corner_is_black):
    web.pages = [[web.add("https://example.com/a.png", image_bytes("PNG", size=(100, 50)))]]
    (path,) = download("x", limit=1, output_dir=tmp_path, resize_dim=(40, 40), resize_mode=mode)
    with Image.open(path) as image:
        assert image.size == (40, 40)
        assert (image.getpixel((0, 0)) == (0, 0, 0)) is corner_is_black


def test_near_copies_are_skipped_also_across_runs(web, tmp_path):
    original = web.add("https://example.com/a.png", textured(1))
    rescaled = web.add("https://example.com/b.jpg", textured(1, (128, 96), "JPEG"))
    other = web.add("https://example.com/c.png", textured(2))
    web.pages = [[original]]
    download("x", limit=1, output_dir=tmp_path, similar_distance=4)
    web.pages, web.page_requests = [[rescaled, other]], []
    saved = download("x", limit=2, output_dir=tmp_path, similar_distance=4)
    assert [p.read_bytes() for p in saved] == [web.files[other]]


@pytest.mark.parametrize(
    "kwargs",
    [
        {"license": "free"},
        {"min_size": (0, 5)},
        {"resize_mode": "zoom"},
        {"similar_distance": 65},
        {"queries": []},
    ],
)
def test_invalid_options(web, tmp_path, kwargs):
    with pytest.raises(ValueError, match="must"):
        download("x", output_dir=tmp_path, **kwargs)


def test_output_without_logging_setup(web, tmp_path, capsys, monkeypatch):
    monkeypatch.setattr(logging.getLogger(), "handlers", [])
    web.pages = [["https://example.com/gone.jpg", web.add("https://example.com/a.jpg")]]
    download("x", limit=1, output_dir=tmp_path)
    assert "Saved Image_0001.jpg" in capsys.readouterr().out
    assert logging.getLogger("advanced_bing_image_downloader").handlers == []


def test_quiet_reports_only_problems(web, tmp_path, caplog):
    caplog.set_level(logging.DEBUG)
    web.pages = [["https://example.com/gone.jpg", web.add("https://example.com/a.jpg")]]
    download("x", limit=1, output_dir=tmp_path, verbose=False)
    assert [record.levelname for record in caplog.records] == ["WARNING"]


def test_command_line(web, tmp_path):
    web.pages = [[web.add("https://example.com/a.jpg")]]
    code = main(["x", "-n", "1", "-o", str(tmp_path), "--resize", "8x6", "--sources", "--quiet"])
    assert code == 0
    assert names(tmp_path / "x") == ["Image_0001.jpg", "sources.csv"]


@pytest.mark.parametrize("arguments", [["x", "--resize", "big"], ["x", "--workers", "0"]])
def test_command_line_errors(web, tmp_path, arguments):
    with pytest.raises(SystemExit) as error:
        main([*arguments, "-o", str(tmp_path)])
    assert error.value.code == 2
