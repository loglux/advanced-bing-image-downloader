"""The download() function: folders, clean-up and console output."""

import contextlib
import csv
import logging
import re
import shutil
import sys
from pathlib import Path

from .bing import DATASET_FILE, DATASET_HEADER, SOURCES_FILE, Bing, logger
from .images import normalise_types


def safe_name(label):
    """A label as a single path component."""
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", label).strip(". ")
    if not name:
        raise ValueError(f"Label cannot be used as a file name: {label!r}")
    return name


def read_rows(path):
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.reader(f))


def write_rows(path, rows):
    with open(path, "w", newline="", encoding="utf-8") as f:
        csv.writer(f).writerows(rows)


def is_our_dataset(path):
    """True for a dataset.csv written by this package; other files are never changed."""
    try:
        return read_rows(path)[:1] == [list(DATASET_HEADER)]
    except (OSError, UnicodeDecodeError, csv.Error):
        return False


def remove_label_files(folder, prefix):
    """Remove the files an earlier run made for this label, and nothing else."""
    own = re.compile(
        re.escape(prefix) + r"_\d{4,}\.(jpe|jpeg|jfif|exif|jpg|png|gif|bmp|webp|tiff)", re.I
    )
    for path in folder.iterdir():
        if path.is_file() and own.fullmatch(path.name):
            path.unlink()

    sources = folder / SOURCES_FILE
    if sources.is_file():
        write_rows(sources, [r for r in read_rows(sources) if not (r and own.fullmatch(r[0]))])


@contextlib.contextmanager
def console_output(verbose):
    """Show progress on stdout when the application has not set up logging itself."""
    if not verbose or logger.hasHandlers():
        yield
        return
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(logging.Formatter("%(message)s"))
    level = logger.level
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)
    try:
        yield
    finally:
        logger.removeHandler(handler)
        logger.setLevel(level)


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
    queries=None,
    license=None,
    min_size=None,
    resize_mode="stretch",
    similar_distance=None,
    save_sources=False,
    save_dataset=False,
):
    """Download up to limit new images for label and return the paths of the saved files."""
    name = safe_name(label)
    if label_filename:
        # Files of all labels share output_dir, so only this label's files may be replaced.
        image_dir = Path(output_dir).absolute()
        prefix = name.replace(" ", "_")
    else:
        image_dir = Path(output_dir, name).absolute()
        prefix = "Image"

    dataset_file = Path(output_dir).absolute() / DATASET_FILE
    if save_dataset and dataset_file.exists() and not is_our_dataset(dataset_file):
        raise ValueError(f"{dataset_file} exists and was not written by this package")

    # Check every option before anything is removed.
    bing = Bing(
        label,
        limit,
        image_dir,
        "off" if adult_filter_off else "on",
        timeout,
        filter,
        size,
        verbose,
        prefix,
        max_stale_pages,
        workers,
        queries=queries,
        license=license,
        min_size=min_size,
        resize_mode=resize_mode,
        similar_distance=similar_distance,
        save_sources=save_sources,
        dataset_file=dataset_file if save_dataset else None,
    )
    file_types = normalise_types(file_type)

    if force_replace and image_dir.is_dir():
        if label_filename:
            remove_label_files(image_dir, prefix)
        else:
            shutil.rmtree(image_dir)
    if force_replace and is_our_dataset(dataset_file):
        # Forget the files of this label: "name/..." in its folder, or "prefix_0001.ext".
        if label_filename:
            listed = re.compile(re.escape(prefix) + r"_\d{4,}\.\w+")
        else:
            listed = re.compile(re.escape(name) + "/.*")
        rows = [r for r in read_rows(dataset_file) if not (r and listed.fullmatch(r[0]))]
        write_rows(dataset_file, rows)
    image_dir.mkdir(parents=True, exist_ok=True)

    with console_output(verbose):
        bing.info("Downloading images to %s", image_dir)
        return bing.run(file_types, resize_dim)
