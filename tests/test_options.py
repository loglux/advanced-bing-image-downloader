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


@pytest.mark.parametrize("kwargs", [{"file_type": "jpg,docx"}, {"max_stale_pages": 0}])
def test_invalid_options_are_rejected(web, tmp_path, kwargs):
    with pytest.raises(ValueError, match="file types|max_stale_pages"):
        package.download("x", output_dir=tmp_path, **kwargs)
    assert web.page_requests == []


@pytest.mark.parametrize(("fmt", "mode"), [("GIF", "P"), ("PNG", "RGBA"), ("WEBP", "RGB")])
def test_resize_keeps_format(web, tmp_path, fmt, mode):
    web.pages = [[web.add("https://example.com/a", image_bytes(fmt, color=1, mode=mode))]]
    package.download("x", limit=1, output_dir=tmp_path, resize_dim=(5, 4))
    with Image.open(tmp_path / "x" / f"Image_0001.{fmt.lower()}") as image:
        assert (image.format, image.size) == (fmt, (5, 4))
