"""One regression test per bug found in 1.1.6."""

import pytest
from conftest import image_bytes

from bing_image_downloader import downloader


def names(path):
    return sorted(p.name for p in path.iterdir())


@pytest.mark.xfail(strict=True, reason="force_replace removes the whole output_dir")
def test_force_replace_with_label_filename_keeps_other_files(web, tmp_path):
    (tmp_path / "keep.txt").write_text("mine")
    (tmp_path / "black_bear_cub_0001.jpg").write_bytes(b"other label")
    (tmp_path / "black_bear_0007.jpg").write_bytes(b"old")
    web.pages = [[web.add("https://example.com/a.jpg")]]
    downloader.download(
        "black bear", limit=1, output_dir=tmp_path, label_filename=True, force_replace=True
    )
    assert names(tmp_path) == ["black_bear_0001.jpg", "black_bear_cub_0001.jpg", "keep.txt"]


@pytest.mark.xfail(strict=True, reason="label is used as a path unchanged")
def test_label_cannot_leave_output_dir(web, tmp_path):
    web.pages = [[web.add("https://example.com/a.jpg")]]
    downloader.download("../escape", limit=1, output_dir=tmp_path / "data")
    assert names(tmp_path) == ["data"]


@pytest.mark.xfail(reason="imghdr rejects JPEG without a JFIF or Exif header")
def test_jpeg_without_jfif_header(web, tmp_path):
    data = image_bytes()
    start = data.index(b"\xff\xdb")  # drop the APP0 segment, as many CDNs do
    web.pages = [[web.add("https://example.com/a.jpg", data[:2] + data[start:])]]
    downloader.download("x", limit=1, output_dir=tmp_path)
    assert names(tmp_path / "x") == ["Image_0001.jpg"]


@pytest.mark.xfail(strict=True, reason="endless loop when Bing repeats the same links")
def test_stops_when_no_new_links(web, tmp_path):
    web.pages = [[web.add("https://example.com/a.jpg")]]
    downloader.download("x", limit=5, output_dir=tmp_path)
    assert len(web.page_requests) <= 25


@pytest.mark.parametrize("file_type", ["jpg", "JPG, png", ["jpeg"]])
@pytest.mark.xfail(reason="file_type is matched against the URL tail")
def test_file_type_uses_real_format(web, tmp_path, file_type):
    web.pages = [
        [
            web.add("https://example.com/a.gif", image_bytes("GIF")),
            web.add("https://example.com/photo.jpeg?w=100"),
        ]
    ]
    downloader.download("x", limit=1, output_dir=tmp_path, file_type=file_type)
    assert names(tmp_path / "x") == ["Image_0001.jpg"]


@pytest.mark.xfail(strict=True, reason="a second run overwrites the first")
def test_second_run_adds_files(web, tmp_path):
    web.pages = [[web.add("https://example.com/a.jpg")]]
    downloader.download("x", limit=1, output_dir=tmp_path)
    first = (tmp_path / "x" / "Image_0001.jpg").read_bytes()
    web.pages = [[*web.files, web.add("https://example.com/b.jpg")]]
    web.page_requests.clear()
    downloader.download("x", limit=1, output_dir=tmp_path)
    assert names(tmp_path / "x") == ["Image_0001.jpg", "Image_0002.jpg"]
    assert (tmp_path / "x" / "Image_0001.jpg").read_bytes() == first


@pytest.mark.xfail(strict=True, reason="failed resize leaves the file behind")
def test_failed_resize_leaves_nothing(web, tmp_path):
    web.pages = [[web.add("https://example.com/a.jpg")]]
    downloader.download("x", limit=1, output_dir=tmp_path, resize_dim=(0, 0))
    assert names(tmp_path / "x") == []


@pytest.mark.xfail(strict=True, reason="page request has no timeout")
def test_page_request_has_timeout(web, tmp_path):
    web.pages = [[web.add("https://example.com/a.jpg")]]
    downloader.download("x", limit=1, output_dir=tmp_path, timeout=7)
    assert web.timeouts == [7]


@pytest.mark.parametrize(
    ("link", "requested"),
    [
        ("https://example.com/a.jpg?x=1&amp;y=2", "https://example.com/a.jpg?x=1&y=2"),
        ("https://example.com/caf\u00e9 1.jpg", "https://example.com/caf%C3%A9%201.jpg"),
    ],
)
@pytest.mark.xfail(strict=True, reason="links are used raw")
def test_link_is_decoded_and_encoded(web, tmp_path, link, requested):
    web.add(requested)
    web.pages = [[link]]
    downloader.download("x", limit=1, output_dir=tmp_path)
    assert names(tmp_path / "x") == ["Image_0001.jpg"]


@pytest.mark.xfail(strict=True, reason="file:// links are opened")
def test_only_web_links_are_opened(web, tmp_path):
    local = web.add("file:///etc/photo.jpg")
    web.pages = [[local]]
    downloader.download("x", limit=1, output_dir=tmp_path)
    assert names(tmp_path / "x") == []
