import csv

import pytest

from advanced_bing_image_downloader import download
from advanced_bing_image_downloader.cli import main


def rows(path):
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.reader(f))


def fetch(web, label, output_dir, url, **kwargs):
    web.pages, web.page_requests = [[web.add(url)]], []
    return download(label, limit=1, output_dir=output_dir, **kwargs)


@pytest.mark.parametrize(
    ("label_filename", "cat", "dog"),
    [(False, "cat/Image_0001.jpg", "dog/Image_0001.jpg"), (True, "cat_0001.jpg", "dog_0001.jpg")],
)
def test_one_file_lists_every_label(web, tmp_path, label_filename, cat, dog):
    options = {"save_dataset": True, "label_filename": label_filename}
    fetch(web, "cat", tmp_path, "https://example.com/a.jpg", **options)
    fetch(web, "dog", tmp_path, "https://example.com/b.jpg", queries=["puppy"], **options)
    assert rows(tmp_path / "dataset.csv") == [
        ["file", "label", "query", "url"],
        [cat, "cat", "cat", "https://example.com/a.jpg"],
        [dog, "dog", "puppy", "https://example.com/b.jpg"],
    ]


@pytest.mark.parametrize("label_filename", [False, True])
def test_force_replace_drops_only_this_labels_rows(web, tmp_path, label_filename):
    options = {"label_filename": label_filename}
    fetch(web, "cat", tmp_path, "https://example.com/a.jpg", save_dataset=True, **options)
    fetch(web, "dog", tmp_path, "https://example.com/b.jpg", save_dataset=True, **options)
    # Also without save_dataset: the listed files are gone either way.
    fetch(web, "cat", tmp_path, "https://example.com/c.jpg", force_replace=True, **options)
    assert [row[1] for row in rows(tmp_path / "dataset.csv")] == ["label", "dog"]


def test_not_written_by_default(web, tmp_path):
    fetch(web, "cat", tmp_path, "https://example.com/a.jpg")
    assert not (tmp_path / "dataset.csv").exists()


def test_someone_elses_dataset_csv_is_left_alone(web, tmp_path):
    (tmp_path / "dataset.csv").write_text("id,price\n1,2\n")
    (tmp_path / "cat").mkdir()
    (tmp_path / "cat" / "Image_0001.jpg").write_bytes(b"old")
    with pytest.raises(ValueError, match="dataset.csv"):
        fetch(
            web, "cat", tmp_path, "https://example.com/a.jpg", save_dataset=True, force_replace=True
        )
    assert (tmp_path / "cat" / "Image_0001.jpg").read_bytes() == b"old"
    fetch(web, "cat", tmp_path, "https://example.com/b.jpg", force_replace=True)
    assert (tmp_path / "dataset.csv").read_text() == "id,price\n1,2\n"


def test_command_line_option(web, tmp_path):
    web.pages = [[web.add("https://example.com/a.jpg")]]
    assert main(["cat", "-n", "1", "-o", str(tmp_path), "--dataset-file", "--quiet"]) == 0
    assert len(rows(tmp_path / "dataset.csv")) == 2
