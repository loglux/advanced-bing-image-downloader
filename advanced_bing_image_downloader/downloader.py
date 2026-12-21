import re
import shutil
from pathlib import Path

from .bing import Bing, normalise_types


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
    max_stale_pages=3,
    workers=8,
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

    # Check every option before anything is removed.
    bing = Bing(
        label,
        limit,
        image_dir,
        adult,
        timeout,
        filter,
        size,
        verbose,
        prefix,
        max_stale_pages,
        workers,
    )
    file_types = normalise_types(file_type)

    if force_replace and image_dir.is_dir():
        if label_filename:
            remove_label_files(image_dir, prefix)
        else:
            shutil.rmtree(image_dir)
    image_dir.mkdir(parents=True, exist_ok=True)

    print(f"[%] Downloading Images to {str(image_dir.absolute())}")
    bing.run(file_types, resize_dim)
