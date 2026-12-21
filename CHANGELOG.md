# Changelog

## 2.2.0 (unreleased)

### Added
- `dataset.csv`: one list of every image and its label in `output_dir` (`save_dataset`,
  `--dataset-file`).

## 2.1.0 (2026-12-21)

The first release as `advanced-bing-image-downloader`. It continues `bing-image-downloader-ext`
1.1.6 and includes everything prepared as 2.0.0, which was never published.

### Added
- Several searches for one label (`queries`).
- `sources.csv` with the query and URL of every saved image (`save_sources`).
- `download()` returns the paths of the saved files.
- `min_size`, `similar_distance` (skip near copies) and `resize_mode` (`stretch`, `crop`, `pad`).
- `license` filter, using the choices of Bing Images.
- `advanced-bing` command and `python -m advanced_bing_image_downloader`.
- Parallel downloads (`workers`).
- Messages through `logging`.
- Tests, ruff, mypy, pre-commit and CI for Python 3.10 to 3.15.

### Fixed
- `filter` and `size` had no effect, and only the first page of results was ever seen.
- `force_replace` with `label_filename=True` removed the whole output directory.
- Import failed on Python 3.13 and newer.
- The download loop could keep requesting the same results.
- `file_type` was matched against the URL instead of the image content.
- A second run overwrote earlier files; a failed resize left a file behind.
- Encoded and non-ASCII image links failed; non-web links were opened; page requests had no timeout.

### Changed
- Package name `advanced-bing-image-downloader`, import `advanced_bing_image_downloader`.
- `max_stale_pages` ends the search when result pages bring nothing new.

See "Moving from `bing-image-downloader-ext`" in the README.
