import io
import urllib.error
import urllib.request

import pytest
from PIL import Image

PAGE_PREFIX = "https://www.bing.com/images/async?"


def image_bytes(fmt="JPEG", color=(200, 30, 30), size=(32, 24), mode="RGB"):
    buffer = io.BytesIO()
    Image.new(mode, size, color).save(buffer, fmt)
    return buffer.getvalue()


class FakeWeb:
    """Stands in for urlopen: Bing result pages and the images they link to."""

    def __init__(self):
        self.pages = [[]]
        self.files = {}
        self.page_requests = []
        self.timeouts = []

    def add(self, url, data=None):
        number = len(self.files)
        self.files[url] = image_bytes(color=(number * 37 % 256, 30, 30)) if data is None else data
        return url

    def urlopen(self, request, data=None, timeout=None):
        url = request.full_url
        if url.startswith(PAGE_PREFIX):
            if len(self.page_requests) >= 200:
                raise AssertionError("downloader keeps requesting pages")
            index = min(len(self.page_requests), len(self.pages) - 1)
            self.page_requests.append(url)
            self.timeouts.append(timeout)
            links = self.pages[index]
            body = "".join(f"<a m='{{murl&quot;:&quot;{link}&quot;}}'></a>" for link in links)
            return io.BytesIO((body or "<html></html>").encode())
        if url not in self.files:
            raise urllib.error.HTTPError(url, 404, "Not Found", None, None)
        return io.BytesIO(self.files[url])


@pytest.fixture
def web(monkeypatch):
    fake = FakeWeb()
    monkeypatch.setattr(urllib.request, "urlopen", fake.urlopen)
    return fake
