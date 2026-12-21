"""Checks against the real Bing: run these before a release."""

import re
import urllib.request

import pytest

from advanced_bing_image_downloader import download
from advanced_bing_image_downloader.bing import Bing

pytestmark = pytest.mark.live


def search_links(first=1, qft=""):
    headers = Bing("x", 1, None, "off", 20).headers
    url = f"https://www.bing.com/images/async?q=grizzly+bear&first={first}&count=35&qft={qft}"
    request = urllib.request.Request(url, headers=headers)
    page = urllib.request.urlopen(request, timeout=20).read().decode("utf8", "replace")
    return set(re.findall("murl&quot;:&quot;(.*?)&quot;", page))


def test_bing_still_returns_images(tmp_path):
    download("grizzly bear", limit=3, output_dir=tmp_path, timeout=15)
    assert len(list((tmp_path / "grizzly bear").iterdir())) == 3


# Bing serves a cut-down page without these two to a browser it considers outdated.
def test_bing_still_pages_through_results():
    first = search_links()
    assert len(search_links(first=len(first) + 1) - first) > 10


def test_bing_still_applies_filters():
    assert len(search_links(qft="+filterui:photo-linedrawing") - search_links()) > 10
