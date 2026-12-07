"""Export desktop sizes from the cleaned, transparent logo masters.

Developer utility; requires Pillow. Source alpha is preserved: black-matte
JPEG brightness keying would reintroduce the green edge artifacts. The small
mark has its own master, so a guessed text crop cannot cut off its lower tip.
"""

from pathlib import Path

from PIL import Image

OUT = Path(__file__).resolve().parent
SRC_FULL = OUT / "aterm-logo.png"
SRC_MARK = OUT / "aterm-mark.png"
SIZES_MARK = (16, 24, 32, 48, 64)
SIZES_FULL = (128, 256, 512)


def square(image: Image.Image, size: int, pad: float = 0.06) -> Image.Image:
    """Fit visible artwork inside a transparent square without clipping its contour."""
    # Ignore near-invisible alpha only when measuring padding; preserve the
    # master's antialiasing when rendering, instead of keying RGB colours.
    box = image.getchannel("A").point(lambda alpha: 255 if alpha > 8 else 0).getbbox()
    if box is None:
        raise ValueError("Icon master has no visible artwork")
    cropped = image.crop(box)
    inner = max(1, int(size * (1 - 2 * pad)))
    cropped.thumbnail((inner, inner), Image.Resampling.LANCZOS)
    canvas = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    canvas.paste(cropped, ((size - cropped.width) // 2, (size - cropped.height) // 2))
    return canvas


def main() -> int:
    with Image.open(SRC_FULL) as source:
        full = source.convert("RGBA")
    with Image.open(SRC_MARK) as source:
        mark = source.convert("RGBA")
    for size in SIZES_FULL:
        square(full, size).save(OUT / f"aterm-{size}.png")
    for size in SIZES_MARK:
        square(mark, size, pad=0.04).save(OUT / f"aterm-{size}.png")
    square(full, 512).save(OUT / "aterm.png")
    square(full, 512).save(OUT / "aterm-about.png")
    for size in (*SIZES_MARK, *SIZES_FULL):
        print(f"aterm-{size}.png: {size} × {size}, transparent")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
