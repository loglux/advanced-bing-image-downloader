import pytest

from advanced_bing_image_downloader import download


@pytest.mark.live
def test_bing_still_returns_images(tmp_path):
    download("grizzly bear", limit=3, output_dir=tmp_path, timeout=15, max_stale_pages=2)
    assert len(list((tmp_path / "grizzly bear").iterdir())) == 3
