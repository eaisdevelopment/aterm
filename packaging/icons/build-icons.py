"""Generate the packaged icon sizes from ``aterm-logo.jpg``.

Developer utility, not part of the application. Needs Pillow:

    python3 packaging/icons/build-icons.py

The artwork is neon on black, so the background is keyed out by brightness
rather than by colour distance: alpha rises with a pixel's peak channel, which
keeps the outer glow translucent, while fully-lit pixels keep their own colour
so the mark stays mint on a light panel. Sizes up to 64 px carry the A mark
alone, because the wordmark is illegible below roughly 128 px.
"""

from pathlib import Path

from PIL import Image

SRC = Path(__file__).resolve().parent / "aterm-logo.jpg"
OUT = Path(__file__).resolve().parent
SIZES_MARK = (16, 24, 32, 48, 64)
SIZES_FULL = (128, 256, 512)
ALPHA_FLOOR = 8  # JPEG noise on black; below this, treat as transparent
OPAQUE_AT = 150  # brightness at which a pixel is fully opaque


def unmultiply(path: Path) -> Image.Image:
    """Key out the black background while keeping the artwork's own colours.

    Fully-lit pixels (m >= OPAQUE_AT) become opaque and keep their RGB, so the
    mint mark stays mint on a light panel. Dimmer pixels are the outer glow and
    fade proportionally, which reproduces the original when drawn on black.
    """
    image = Image.open(path).convert("RGB")
    width, height = image.size
    pixels = image.load()
    out = Image.new("RGBA", (width, height))
    target = out.load()
    for y in range(height):
        for x in range(width):
            r, g, b = pixels[x, y]
            peak = max(r, g, b)
            if peak <= ALPHA_FLOOR:
                target[x, y] = (0, 0, 0, 0)
                continue
            alpha = min(255, (peak * 255) // OPAQUE_AT)
            target[x, y] = (r, g, b, alpha)
    return out


def split_mark(image: Image.Image) -> tuple[Image.Image, Image.Image]:
    """Return (A mark alone, full lockup).

    The wordmark is a wide band sitting at the very bottom; the mark's V tip
    above it is much narrower. Walking up from the bottom while rows stay wide
    finds the wordmark without relying on a fixed fraction.
    """
    alpha = image.getchannel("A")
    width, height = image.size
    data = alpha.load()
    box = alpha.getbbox()
    if box is None:
        return image, image
    left, top, right, bottom = box
    content_width = right - left

    def extent(y: int) -> int:
        xs = [x for x in range(width) if data[x, y] > 24]
        return (max(xs) - min(xs)) if xs else 0

    cut = bottom
    floor = top + int((bottom - top) * 0.75)
    wide = [
        y
        for y in range(floor, bottom)
        if extent(y) >= content_width * 0.55
    ]
    if wide:
        cut = min(wide)
    mark = image.crop((left, top, right, max(top + 1, cut - 2)))
    return mark, image


def square(image: Image.Image, size: int, pad: float = 0.04) -> Image.Image:
    box = image.getbbox()
    cropped = image.crop(box)
    inner = max(1, int(size * (1 - 2 * pad)))
    cropped.thumbnail((inner, inner), Image.LANCZOS)
    canvas = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    canvas.paste(
        cropped,
        ((size - cropped.width) // 2, (size - cropped.height) // 2),
    )
    return canvas


def main() -> int:
    if not SRC.exists():
        print(f"missing source {SRC}")
        return 1
    OUT.mkdir(parents=True, exist_ok=True)
    logo = unmultiply(SRC)
    mark, full = split_mark(logo)

    master = square(full, 512)
    master.save(OUT / "aterm-512.png")
    master.save(OUT / "aterm.png")  # master copy used by the app window

    for size in SIZES_FULL:
        square(full, size).save(OUT / f"aterm-{size}.png")
    for size in SIZES_MARK:
        square(mark, size, pad=0.02).save(OUT / f"aterm-{size}.png")

    for path in sorted(OUT.glob("*.png")):
        with Image.open(path) as image:
            print(f"{path.name:16s} {image.size} {path.stat().st_size} bytes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
