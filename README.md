# Advanced Bing Image Downloader

[![CI](https://github.com/loglux/advanced-bing-image-downloader/actions/workflows/ci.yml/badge.svg)](https://github.com/loglux/advanced-bing-image-downloader/actions/workflows/ci.yml)
[![PyPI](https://img.shields.io/pypi/v/advanced-bing-image-downloader)](https://pypi.org/project/advanced-bing-image-downloader/)

Download images from Bing in bulk, for example to prepare a dataset. Images can be filtered by
size, style and file type, resized while downloading, and named after the search label.

Based on [bing_image_downloader](https://github.com/gurugaurav/bing_image_downloader) by Guru Prasad. The idea of the extensions came from
[Deep Learning for Coders with Fastai and PyTorch](https://course.fast.ai/Resources/book.html).

Please do not download or use any image in violation of its copyright terms.

![The advanced-bing command downloading six images](https://raw.githubusercontent.com/loglux/advanced-bing-image-downloader/master/docs/images/command-line.png)

## Installation

Python 3.10 or newer.

```bash
pip install advanced-bing-image-downloader
```

## Usage

```python
from advanced_bing_image_downloader import download

for label in ["grizzly bear", "black bear", "teddy bear"]:
    download(
        label,
        limit=30,
        output_dir="dataset",
        size="medium",
        resize_dim=(224, 224),
        file_type="jpg,png",
        timeout=10,
    )
```

This creates `dataset/grizzly bear/Image_0001.jpg` and so on.

## Parameters

| Parameter | Default | Meaning |
|---|---|---|
| `label` | required | Search query; also the folder name |
| `limit` | `100` | Number of new images to save |
| `output_dir` | `"dataset"` | Where to save |
| `adult_filter_off` | `True` | Set to `False` to keep Bing's adult filter on |
| `force_replace` | `False` | Remove this label's earlier images first |
| `timeout` | `60` | Seconds per request |
| `filter` | `""` | `line`, `photo`, `clipart`, `gif` or `transparent` |
| `size` | `""` | `small`, `medium`, `large` or `wallpaper` |
| `resize_dim` | `None` | `(width, height)`, see `resize_mode` |
| `file_type` | `None` (any) | `"jpg,png"` or a list; `jpg`, `png`, `gif`, `bmp`, `webp`, `tiff` |
| `verbose` | `True` | Print progress |
| `label_filename` | `False` | Save `grizzly_bear_0001.jpg` directly into `output_dir` |
| `workers` | `8` | Images downloaded at the same time |
| `queries` | `None` | Searches to run for this label instead of the label itself |
| `license` | `None` | `public_domain`, `creative_commons`, `share`, `share_commercially`, `modify`, `modify_commercially` |
| `min_size` | `None` | `(width, height)`; smaller originals are skipped |
| `resize_mode` | `"stretch"` | `stretch` distorts, `crop` cuts the edges, `pad` adds bars |
| `similar_distance` | `None` | Skip near copies; `0` to `64`, try `4` |
| `save_sources` | `False` | Record file, query and URL in `sources.csv` |
| `save_dataset` | `False` | List every image and its label in `output_dir/dataset.csv` |
| `max_stale_pages` | `3` | Give up after this many result pages in a row with no new links |

`download()` returns the list of files it saved.

## Resizing

![The same drawing resized with stretch, crop and pad](https://raw.githubusercontent.com/loglux/advanced-bing-image-downloader/master/docs/images/resize-modes.png)

## A dataset from several searches

```python
saved = download(
    "grizzly",
    queries=["grizzly bear", "grizzly bear fishing", "grizzly cub"],
    limit=300,
    size="large",
    min_size=(400, 400),
    similar_distance=4,
    resize_dim=(224, 224),
    resize_mode="crop",
    save_sources=True,
)
print(len(saved))
```

The `license` filter relies on how Bing classifies each image. Check the source before you reuse
a picture; `sources.csv` tells you where it came from.

## One file for the whole dataset

```python
for label in ["grizzly bear", "black bear", "teddy bear"]:
    download(label, limit=100, output_dir="bears", save_dataset=True)
```

`bears/dataset.csv` then has a row for every image:

```text
file,label,query,url
grizzly bear/Image_0001.jpg,grizzly bear,grizzly bear,https://...
```

It loads directly with pandas, or with fastai:
`ImageDataLoaders.from_csv("bears", csv_fname="dataset.csv", item_tfms=Resize(224))`.

Rows are added as images are saved, so earlier downloads made without `save_dataset` are not
listed, and files you delete by hand stay in the list. `force_replace` removes the label's rows.

## Command line

```bash
advanced-bing "grizzly bear" --limit 30 --size large --resize 224x224 --resize-mode crop
advanced-bing "grizzly" -q "grizzly bear" -q "grizzly cub" --license share --sources
python -m advanced_bing_image_downloader --help
```

The options follow the parameters above: `-n` for `limit`, `-o` for `output_dir`, `-q` for
`queries`, `--type` for `file_type`, `--resize 224x224`, `--min-size 400x400`, `--similar 4`,
`--dataset-file` for `save_dataset`, `--adult-filter` and `--quiet`. The exit code is `1` when nothing was saved.

Messages go through the `logging` logger `advanced_bing_image_downloader`. If your program has not
configured logging, progress is printed to stdout; `verbose=False` turns it off.

## How many images you can get

A single query usually has a few hundred results. Downloading stops at `limit`, or earlier when
`max_stale_pages` result pages in a row bring nothing new. For larger datasets use several
different queries.

## Moving from `bing-image-downloader-ext`

```bash
pip uninstall bing-image-downloader-ext
```

Change `from bing_image_downloader import downloader` and `downloader.download(...)` to
`from advanced_bing_image_downloader import download` and `download(...)`.
The earlier parameters are unchanged. What behaves differently:

- `filter` and `size` now take effect; before, Bing ignored them.
- Running again adds new images instead of overwriting; identical images are skipped.
- `force_replace` with `label_filename=True` removes only that label's images.
- The file extension and `file_type` follow the image content, not the URL.
- Characters such as `/` or `:` in a label become `_` in file and folder names.
- Errors creating the folder raise an exception instead of exiting the program.

## Development

```bash
pip install -e ".[dev]"
pre-commit install
ruff check . && ruff format --check . && mypy
pytest --cov          # offline
pytest -m live        # talks to Bing
```

Run the live tests before a release: they notice when Bing changes its pages or starts treating
the User-Agent in `bing.py` as outdated. Publishing a GitHub release runs the checks and uploads
to PyPI.

Changes are listed in [CHANGELOG.md](https://github.com/loglux/advanced-bing-image-downloader/blob/master/CHANGELOG.md).
