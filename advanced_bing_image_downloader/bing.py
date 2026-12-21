"""Search Bing Images and save the results.

Based on bing_image_downloader by Guru Prasad (https://github.com/gurugaurav/bing_image_downloader).
"""

import csv
import hashlib
import html
import logging
import re
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor

from .images import (
    EXTENSIONS,
    RESIZE_MODES,
    difference_hash,
    hash_distance,
    inspect_image,
    normalise_types,
    resize_image,
)

logger = logging.getLogger("advanced_bing_image_downloader")

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140.0.0.0 Safari/537.36"
)
PAGE_SIZE = 35

FILTERS = {
    "line": "photo-linedrawing",
    "linedrawing": "photo-linedrawing",
    "photo": "photo-photo",
    "clipart": "photo-clipart",
    "gif": "photo-animatedgif",
    "animatedgif": "photo-animatedgif",
    "transparent": "photo-transparent",
}
# The choices in the "License" menu of Bing Images.
LICENSES = {
    "creative_commons": "licenseType-Any",
    "public_domain": "license-L1",
    "share": "license-L2_L3_L4_L5_L6_L7",
    "share_commercially": "license-L2_L3_L4",
    "modify": "license-L2_L3_L5_L6",
    "modify_commercially": "license-L2_L3",
}
SOURCES_FILE = "sources.csv"
SOURCES_HEADER = ("file", "query", "url")
DATASET_FILE = "dataset.csv"
DATASET_HEADER = ("file", "label", "query", "url")


def append_row(path, header, row):
    new = not path.exists()
    with open(path, "a", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        if new:
            writer.writerow(header)
        writer.writerow(row)


def is_size(value):
    return len(value) == 2 and all(isinstance(side, int) and side > 0 for side in value)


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
        queries=None,
        license=None,
        min_size=None,
        resize_mode="stretch",
        similar_distance=None,
        save_sources=False,
        dataset_file=None,
    ):
        assert isinstance(limit, int), "limit must be integer"
        assert isinstance(timeout, int), "timeout must be integer"
        if max_stale_pages < 1:
            raise ValueError("max_stale_pages must be at least 1")
        if workers < 1:
            raise ValueError("workers must be at least 1")
        if license and license not in LICENSES:
            raise ValueError(f"license must be one of: {', '.join(LICENSES)}")
        if min_size and not is_size(min_size):
            raise ValueError("min_size must be (width, height)")
        if resize_mode not in RESIZE_MODES:
            raise ValueError(f"resize_mode must be one of: {', '.join(RESIZE_MODES)}")
        if similar_distance is not None and not 0 <= similar_distance <= 64:
            raise ValueError("similar_distance must be between 0 and 64")
        if isinstance(queries, str):
            queries = [queries]
        if queries is not None and not queries:
            raise ValueError("queries must not be empty")

        self.label = label
        self.queries = list(queries or [label])
        self.limit = limit
        self.output_dir = output_dir
        self.adult = adult
        self.timeout = timeout
        self.filter = filter
        self.size = size
        self.license = license
        self.verbose = verbose
        self.prefix = prefix
        self.max_stale_pages = max_stale_pages
        self.workers = workers
        self.min_size = min_size
        self.resize_mode = resize_mode
        self.similar_distance = similar_distance
        self.save_sources = save_sources
        self.dataset_file = dataset_file
        self.headers = {
            # Bing gives outdated browsers one page of results and ignores all filters.
            "User-Agent": USER_AGENT,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Encoding": "identity",
            "Accept-Language": "en-US,en;q=0.9",
        }
        self.saved = []
        self.seen = set()
        self.digests = set()
        self.fingerprints = []
        self.next_number = 1

    @property
    def download_count(self):
        return len(self.saved)

    def info(self, message, *args):
        if self.verbose:
            logger.info(message, *args)

    def get_filter(self, shorthand):
        return f"+filterui:{FILTERS[shorthand]}" if shorthand in FILTERS else ""

    def search_url(self, query, offset):
        qft = self.get_filter(self.filter)
        if self.size:
            qft += f"+filterui:imagesize-{self.size}"
        if self.license:
            qft += f"+filterui:{LICENSES[self.license]}"
        return (
            f"https://www.bing.com/images/async?q={urllib.parse.quote_plus(query)}"
            f"&first={offset}&count={PAGE_SIZE}&adlt={self.adult}&qft={qft}"
        )

    @staticmethod
    def clean_link(link):
        """Turn a link as found in the page HTML into a URL that urllib accepts."""
        link = html.unescape(link)
        return urllib.parse.quote(link, safe=":/?#[]@!$&'()*+,;=%-._~")

    def search(self, query, offset):
        request = urllib.request.Request(self.search_url(query, offset), headers=self.headers)
        response = urllib.request.urlopen(request, timeout=self.timeout)
        page = response.read().decode("utf8", errors="replace")
        return [self.clean_link(link) for link in re.findall("murl&quot;:&quot;(.*?)&quot;", page)]

    def scan_existing(self):
        """Next free file number and fingerprints of the images already saved under this prefix."""
        own = re.compile(re.escape(self.prefix) + r"_(\d{4,})\.\w+")
        for path in self.output_dir.iterdir():
            match = own.fullmatch(path.name)
            if match and path.is_file():
                self.next_number = max(self.next_number, int(match[1]) + 1)
                data = path.read_bytes()
                self.digests.add(hashlib.sha256(data).digest())
                if self.similar_distance is not None and inspect_image(data):
                    self.fingerprints.append(difference_hash(data))

    def fetch_image(self, link, resize_dim=None):
        """Download one image; return (data, extension) as saved, or None if it is too small."""
        if urllib.parse.urlsplit(link).scheme not in ("http", "https"):
            raise ValueError(f"Not a web link: {link}")
        request = urllib.request.Request(link, None, self.headers)
        data = urllib.request.urlopen(request, timeout=self.timeout).read()
        found = inspect_image(data)
        if not found:
            raise ValueError("Not a supported image")
        image_format, (width, height) = found
        if self.min_size and (width < self.min_size[0] or height < self.min_size[1]):
            return None
        if resize_dim:
            data = resize_image(data, image_format, resize_dim, self.resize_mode)
        return data, EXTENSIONS[image_format]

    def try_fetch(self, link, resize_dim=None):
        """fetch_image for a worker thread: return the error instead of raising it."""
        try:
            return self.fetch_image(link, resize_dim)
        except Exception as e:
            return e

    def save(self, data, extension, query, link):
        digest = hashlib.sha256(data).digest()
        if digest in self.digests:
            return
        if self.similar_distance is not None:
            fingerprint = difference_hash(data)
            if any(
                hash_distance(fingerprint, other) <= self.similar_distance
                for other in self.fingerprints
            ):
                return
            self.fingerprints.append(fingerprint)
        path = self.output_dir.joinpath(f"{self.prefix}_{self.next_number:04}.{extension}")
        with open(path, "xb") as f:
            f.write(data)
        self.digests.add(digest)
        self.next_number += 1
        self.saved.append(path)
        if self.save_sources:
            sources = self.output_dir.joinpath(SOURCES_FILE)
            append_row(sources, SOURCES_HEADER, (path.name, query, link))
        if self.dataset_file:
            relative = path.relative_to(self.dataset_file.parent).as_posix()
            append_row(self.dataset_file, DATASET_HEADER, (relative, self.label, query, link))
        self.info("Saved %s", path.name)

    def download_images(self, pool, query, links, resize_dim=None, file_types=None):
        """Fetch in parallel, save in the order given, never fetch more than still needed."""
        while links and self.download_count < self.limit:
            size = min(self.workers, self.limit - self.download_count)
            batch, links = links[:size], links[size:]
            self.seen.update(batch)
            for link in batch:
                self.info("Downloading %s", link)
            results = pool.map(lambda link: self.try_fetch(link, resize_dim), batch)
            for link, result in zip(batch, results, strict=True):
                if isinstance(result, Exception):
                    logger.warning("Could not get %s: %s", link, result)
                elif result and (not file_types or result[1] in file_types):
                    self.save(*result, query, link)

    def search_and_download(self, pool, query, resize_dim=None, file_types=None):
        offset, page, stale_pages = 1, 1, 0
        while self.download_count < self.limit:
            self.info("Searching for %r, page %d", query, page)
            links = self.search(query, offset)
            if not links:
                self.info("No more results for %r", query)
                return
            # Past the last result Bing repeats links it has already sent.
            stale_pages = 0 if set(links) - self.seen else stale_pages + 1
            if stale_pages >= self.max_stale_pages:
                self.info("No new links for %r in %d pages", query, stale_pages)
                return
            new_links = [link for link in dict.fromkeys(links) if link not in self.seen]
            self.download_images(pool, query, new_links, resize_dim, file_types)
            offset += len(links)
            page += 1

    def run(self, file_types=None, resize_dim=None):
        """Download up to limit images and return the paths of the saved files."""
        file_types = normalise_types(file_types)
        self.scan_existing()
        with ThreadPoolExecutor(self.workers) as pool:
            for query in self.queries:
                self.search_and_download(pool, query, resize_dim, file_types)
        self.info("Done. Downloaded %d images.", self.download_count)
        return self.saved
