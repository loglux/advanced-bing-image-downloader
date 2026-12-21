import hashlib
import html
import io
import re
import urllib.parse
import urllib.request

from PIL import Image

"""
Forked version of Python API to download images from Bing.
Original Author: Guru Prasad (g.gaurav541@gmail.com)
Modified By: Loglux
Updated save_image function: Now it includes exception handling for HTTPError and URLError.
Added features: Resizing, file types, size filters, and label_filename
"""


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
        max_stale_pages=20,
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
        assert type(limit) == int, "limit must be integer"
        self.limit = limit
        assert type(timeout) == int, "timeout must be integer"
        self.timeout = timeout
        self.page_counter = 0
        self.headers = {
            "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) "
            "AppleWebKit/537.11 (KHTML, like Gecko) "
            "Chrome/23.0.1271.64 Safari/537.11",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Charset": "ISO-8859-1,utf-8;q=0.7,*;q=0.3",
            "Accept-Encoding": "none",
            "Accept-Language": "en-US,en;q=0.8",
            "Connection": "keep-alive",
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

    def download_image(self, link, resize_dim=None, file_types=None):
        if self.verbose:
            print(f"[%] Downloading Image #{self.download_count + 1} from {link}")
        try:
            data, extension = self.fetch_image(link, resize_dim)
            if file_types and extension not in file_types:
                return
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
                print("[%] File Downloaded !\n")
        except Exception as e:
            print(f"[!] Issue getting: {link}\n[!] Error:: {e}")

    def run(self, file_types=None, resize_dim=None):
        file_types = normalise_types(file_types)
        self.scan_existing()
        stale_pages = 0
        while self.download_count < self.limit:
            if self.verbose:
                print(f"\n\n[!!]Indexing page: {self.page_counter + 1}\n")
            # Parse the page source and download pics
            request_url = (
                "https://www.bing.com/images/async?q="
                + urllib.parse.quote_plus(self.label)
                + "&first="
                + str(self.page_counter)
                + "&count="
                + str(self.limit)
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

            # Bing often repeats the same links, but new ones can show up many requests later.
            stale_pages = 0 if set(links) - self.seen else stale_pages + 1
            if stale_pages >= self.max_stale_pages:
                print(f"[%] No new links in {stale_pages} pages, stopping.")
                break

            for link in links:
                if self.download_count < self.limit and link not in self.seen:
                    self.seen.add(link)
                    self.download_image(link, resize_dim, file_types)

            self.page_counter += 1
        print(f"\n\n[%] Done. Downloaded {self.download_count} images.")
