import re
import shutil
from pathlib import Path

try:
    from bing import Bing
except ImportError:  # Python 3
    from .bing import Bing


def safe_name(label):
    """A label as a single path component."""
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", label).strip(". ")
    if not name:
        raise ValueError(f"Label cannot be used as a file name: {label!r}")
    return name


def remove_label_files(folder, prefix):
    """Remove the files an earlier run made for this label, and nothing else."""
    own = re.compile(
        re.escape(prefix) + r"_\d{4,}\.(jpe|jpeg|jfif|exif|jpg|png|gif|bmp|webp|tiff)", re.I
    )
    for path in folder.iterdir():
        if path.is_file() and own.fullmatch(path.name):
            path.unlink()


def download(
    label,
    limit=100,
    output_dir="dataset",
    adult_filter_off=True,
    force_replace=False,
    timeout=60,
    filter="",
    size="",
    resize_dim=None,
    file_type=None,
    verbose=True,
    label_filename=False,
    max_stale_pages=20,
):
    adult = "off" if adult_filter_off else "on"
    name = safe_name(label)

    if label_filename:
        # Files of all labels share output_dir, so only this label's files may be replaced.
        image_dir = Path(output_dir).absolute()
        prefix = name.replace(" ", "_")
    else:
        image_dir = Path(output_dir, name).absolute()
        prefix = "Image"

    if force_replace and image_dir.is_dir():
        if label_filename:
            remove_label_files(image_dir, prefix)
        else:
            shutil.rmtree(image_dir)
    image_dir.mkdir(parents=True, exist_ok=True)

    print(f"[%] Downloading Images to {str(image_dir.absolute())}")
    bing = Bing(
        label, limit, image_dir, adult, timeout, filter, size, verbose, prefix, max_stale_pages
    )
    bing.run(file_type, resize_dim)


if __name__ == "__main__":
    download("dog", output_dir="dataset", limit=10, timeout=5, resize_dim=(224, 224))
