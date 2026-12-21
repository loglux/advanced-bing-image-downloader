"""Checking, resizing and comparing downloaded images."""

import io

from PIL import Image, ImageOps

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
RESIZE_MODES = ("stretch", "crop", "pad")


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


def inspect_image(data):
    """Return (format, (width, height)) of a complete, supported image, else None."""
    try:
        with Image.open(io.BytesIO(data)) as image:
            image.load()
            return (image.format, image.size) if image.format in EXTENSIONS else None
    except Exception:
        return None


def resize_image(data, image_format, dimensions, mode="stretch"):
    """Resize to dimensions: distort ("stretch"), cut the edges ("crop") or add bars ("pad")."""
    with Image.open(io.BytesIO(data)) as image:
        if image.mode in ("P", "1"):
            image = image.convert("RGBA" if image_format != "JPEG" else "RGB")
        lanczos = Image.Resampling.LANCZOS
        if mode == "crop":
            result = ImageOps.fit(image, dimensions, lanczos)
        elif mode == "pad":
            result = ImageOps.pad(image, dimensions, lanczos)
        else:
            result = image.resize(dimensions, lanczos)
        buffer = io.BytesIO()
        result.save(buffer, "JPEG" if image_format == "MPO" else image_format)
    return buffer.getvalue()


def difference_hash(data):
    """A 64-bit fingerprint that barely changes when an image is rescaled or recompressed."""
    with Image.open(io.BytesIO(data)) as image:
        small = image.convert("L").resize((9, 8), Image.Resampling.LANCZOS).tobytes()
    bits = 0
    for row in range(8):
        for column in range(8):
            bits = bits << 1 | (small[row * 9 + column] > small[row * 9 + column + 1])
    return bits


def hash_distance(first, second):
    """Number of differing bits between two fingerprints (0 to 64)."""
    return bin(first ^ second).count("1")
