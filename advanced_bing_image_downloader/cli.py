"""Command line interface: advanced-bing "grizzly bear" --limit 30"""

import argparse
import sys

from .bing import FILTERS, LICENSES
from .downloader import download
from .images import RESIZE_MODES


def dimensions(text):
    """Parse "224x224"."""
    try:
        width, height = (int(side) for side in text.lower().split("x"))
    except ValueError:
        raise argparse.ArgumentTypeError(f"expected WIDTHxHEIGHT, got {text!r}") from None
    return width, height


def build_parser():
    parser = argparse.ArgumentParser(
        prog="advanced-bing", description="Download images from Bing in bulk."
    )
    add = parser.add_argument
    add("label", help="search query and folder name")
    add("-n", "--limit", type=int, default=100, help="images to save (default: %(default)s)")
    add("-o", "--output-dir", default="dataset", help="default: %(default)s")
    add("-q", "--query", action="append", dest="queries", help="search this instead; repeatable")
    add("--size", choices=["small", "medium", "large", "wallpaper"], default="")
    add("--filter", choices=sorted(FILTERS), default="")
    add("--license", choices=list(LICENSES))
    add("--type", dest="file_type", help='for example "jpg,png"')
    add("--min-size", type=dimensions, metavar="WxH", help="skip smaller images")
    add("--resize", type=dimensions, metavar="WxH", dest="resize_dim")
    add("--resize-mode", choices=RESIZE_MODES, default="stretch")
    add("--similar", type=int, metavar="0-64", dest="similar_distance", help="skip near copies")
    add("--sources", action="store_true", dest="save_sources", help="write sources.csv")
    add("--dataset-file", action="store_true", dest="save_dataset", help="list all in dataset.csv")
    add("--label-filename", action="store_true", help="name files after the label")
    add("--force-replace", action="store_true", help="remove this label's earlier images")
    add("--adult-filter", action="store_true", help="keep Bing's adult filter on")
    add("--timeout", type=int, default=60, help="seconds per request")
    add("--workers", type=int, default=8, help="parallel downloads")
    add("--quiet", action="store_true", help="print only problems")
    return parser


def main(argv=None):
    parser = build_parser()
    options = vars(parser.parse_args(argv))
    options["adult_filter_off"] = not options.pop("adult_filter")
    options["verbose"] = not options.pop("quiet")
    try:
        saved = download(**options)
    except ValueError as e:
        parser.error(str(e))
    except KeyboardInterrupt:
        return 130
    return 0 if saved else 1


if __name__ == "__main__":
    sys.exit(main())
