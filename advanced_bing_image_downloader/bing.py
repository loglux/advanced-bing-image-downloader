"""Search Bing Images and save the results.

Based on bing_image_downloader by Guru Prasad (https://github.com/gurugaurav/bing_image_downloader).
"""

import hashlib
import html
import io
import re
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor

from PIL import Image

# Pillow format name -> file extension
EXTENSIONS = {
    "JPEG": "jpg",
    "MPO": "jpg",
    "PNG": "png",
    "GIF": "gif",
    "BMP": "bmp",
    "WEBP": "webp",
    "TIFF": "tiff",
}


TYPE_ALIASES = {"jpeg": "jpg", "jpe": "jpg", "jfif": "jpg", "tif": "tiff"}


def normalise_types(file_types):
    """Accept "jpg,png" or a list; return a set of extensions, or None for any type."""
    if not file_types:
        return None
    if isinstance(file_types, str):
        file_types = file_types.split(",")
    names = {str(t).strip().lower().lstrip(".") for t in file_types} - {""}
    names = {TYPE_ALIASES.get(name, name) for name in names}
    unknown = names - set(EXTENSIONS.values())
    if unknown:
        raise ValueError(f"Unknown file types: {', '.join(sorted(unknown))}")
    return names or None


def resize_image(data, image_format, dimensions):
    with Image.open(io.BytesIO(data)) as image:
        if image.mode in ("P", "1"):
            image = image.convert("RGBA" if image_format != "JPEG" else "RGB")
        buffer = io.BytesIO()
        image.resize(dimensions, Image.Resampling.LANCZOS).save(
            buffer, "JPEG" if image_format == "MPO" else image_format
        )
    return buffer.getvalue()


def detect_format(data):
    """Return the Pillow format name of a complete, supported image, else None."""
    try:
        with Image.open(io.BytesIO(data)) as image:
            image.load()
            return image.format if image.format in EXTENSIONS else None
    except Exception:
        return None


USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140.0.0.0 Safari/537.36"
)
PAGE_SIZE = 35


class Bing:
    def __init__(
        self,
        label,
        limit,
        output_dir,
        adult,
        timeout,
        filter="",
        size="",
        verbose=True,
        prefix="Image",
        max_stale_pages=3,
        workers=8,
    ):
        self.download_count = 0
        self.label = label
        self.output_dir = output_dir
        self.adult = adult
        self.filter = filter
        self.verbose = verbose
        self.seen = set()
        self.next_number = 1
        self.digests = set()
        self.size = size
        self.prefix = prefix
        if max_stale_pages < 1:
            raise ValueError("max_stale_pages must be at least 1")
        self.max_stale_pages = max_stale_pages
        if workers < 1:
            raise ValueError("workers must be at least 1")
        self.workers = workers
        assert isinstance(limit, int), "limit must be integer"
        self.limit = limit
        assert isinstance(timeout, int), "timeout must be integer"
        self.timeout = timeout
        self.page_counter = 0
        self.offset = 1  # position of the first result of the next page
        self.headers = {
            # Bing gives outdated browsers one page of results and ignores all filters.
            "User-Agent": USER_AGENT,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Encoding": "identity",
            "Accept-Language": "en-US,en;q=0.9",
        }

    def get_filter(self, shorthand):
        if shorthand == "line" or shorthand == "linedrawing":
            return "+filterui:photo-linedrawing"
        elif shorthand == "photo":
            return "+filterui:photo-photo"
        elif shorthand == "clipart":
            return "+filterui:photo-clipart"
        elif shorthand == "gif" or shorthand == "animatedgif":
            return "+filterui:photo-animatedgif"
        elif shorthand == "transparent":
            return "+filterui:photo-transparent"
        else:
            return ""

    @staticmethod
    def clean_link(link):
        """Turn a link as found in the page HTML into a URL that urllib accepts."""
        link = html.unescape(link)
        return urllib.parse.quote(link, safe=":/?#[]@!$&'()*+,;=%-._~")

    def scan_existing(self):
        """Next free file number and digests of the images already saved under this prefix."""
        own = re.compile(re.escape(self.prefix) + r"_(\d{4,})\.\w+")
        for path in self.output_dir.iterdir():
            match = own.fullmatch(path.name)
            if match and path.is_file():
                self.next_number = max(self.next_number, int(match[1]) + 1)
                self.digests.add(hashlib.sha256(path.read_bytes()).digest())

    def fetch_image(self, link, resize_dim=None):
        """Download one image; return (data, extension) as they will be saved."""
        if urllib.parse.urlsplit(link).scheme not in ("http", "https"):
            raise ValueError(f"Not a web link: {link}")
        request = urllib.request.Request(link, None, self.headers)
        data = urllib.request.urlopen(request, timeout=self.timeout).read()
        image_format = detect_format(data)
        if not image_format:
            raise ValueError("Not a supported image")
        if resize_dim:
            data = resize_image(data, image_format, resize_dim)
        return data, EXTENSIONS[image_format]

    def try_fetch(self, link, resize_dim=None):
        """fetch_image for a worker thread: return the error instead of raising it."""
        try:
            return self.fetch_image(link, resize_dim)
        except Exception as e:
            return e

    def save(self, data, extension):
        digest = hashlib.sha256(data).digest()
        if digest in self.digests:
            return
        file_name = f"{self.prefix}_{self.next_number:04}.{extension}"
        with open(self.output_dir.joinpath(file_name), "xb") as f:
            f.write(data)
        self.digests.add(digest)
        self.next_number += 1
        self.download_count += 1
        if self.verbose:
            print(f"[%] Saved {file_name}")

    def download_images(self, pool, links, resize_dim=None, file_types=None):
        """Fetch in parallel, save in the order given, never fetch more than still needed."""
        while links and self.download_count < self.limit:
            size = min(self.workers, self.limit - self.download_count)
            batch, links = links[:size], links[size:]
            self.seen.update(batch)
            if self.verbose:
                for link in batch:
                    print(f"[%] Downloading {link}")
            results = pool.map(lambda link: self.try_fetch(link, resize_dim), batch)
            for link, result in zip(batch, results, strict=True):
                if isinstance(result, Exception):
                    print(f"[!] Issue getting: {link}\n[!] Error:: {result}")
                    continue
                data, extension = result
                if not file_types or extension in file_types:
                    self.save(data, extension)

    def run(self, file_types=None, resize_dim=None):
        file_types = normalise_types(file_types)
        self.scan_existing()
        stale_pages = 0
        with ThreadPoolExecutor(self.workers) as pool:
            while self.download_count < self.limit:
                if self.verbose:
                    print(f"\n\n[!!]Indexing page: {self.page_counter + 1}\n")
                # Parse the page source and download pics
                request_url = (
                    "https://www.bing.com/images/async?q="
                    + urllib.parse.quote_plus(self.label)
                    + "&first="
                    + str(self.offset)
                    + "&count="
                    + str(PAGE_SIZE)
                    + "&adlt="
                    + self.adult
                    + "&qft="
                    + ("" if self.filter is None else self.get_filter(self.filter))
                )
                if self.size:
                    request_url += f"+filterui:imagesize-{self.size}"
                request = urllib.request.Request(request_url, None, headers=self.headers)
                response = urllib.request.urlopen(request, timeout=self.timeout)
                page = response.read().decode("utf8", errors="replace")
                if page == "":
                    print("[%] No more images are available")
                    break
                links = re.findall("murl&quot;:&quot;(.*?)&quot;", page)
                links = [self.clean_link(link) for link in links]
                if self.verbose:
                    print(f"[%] Indexed {len(links)} Images on Page {self.page_counter + 1}.")
                    print("\n===============================================\n")

                # Past the last result Bing repeats links it has already sent.
                stale_pages = 0 if set(links) - self.seen else stale_pages + 1
                if stale_pages >= self.max_stale_pages:
                    print(f"[%] No new links in {stale_pages} pages, stopping.")
                    break

                new_links = [link for link in dict.fromkeys(links) if link not in self.seen]
                self.download_images(pool, new_links, resize_dim, file_types)

                self.page_counter += 1
                self.offset += len(links)
        print(f"\n\n[%] Done. Downloaded {self.download_count} images.")
