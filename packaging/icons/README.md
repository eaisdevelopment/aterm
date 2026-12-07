# ATerm identity assets

The master `aterm-logo.png` contains the full lockup; `aterm-mark.png` contains
the emblem without the wordmark. Both are lossless RGBA cutouts. They retain
the mint A, neural-heart motif and terminal prompt from the original artwork.
The original `aterm-logo.jpg` is retained for provenance and is not a build input.

The December 2026 cleanup removes the sharp lime fringe and noisy exterior
matte. The transparent masters were cleaned with image generation, visually
reviewed against the original, then exported through the deterministic script.
Rebuild with the system Python and Pillow:

```sh
/usr/bin/python3 packaging/icons/build-icons.py
```

Sizes 16–64 use the emblem; 128–512 use the complete logo. `aterm.png` is the
512-pixel master export. `aterm-about.png` supplies a separate packaged icon name
so About does not pick an older installed theme copy. Padding and alpha are preserved; no background colour
is baked into the PNGs. Do not regenerate alpha from JPEG brightness: that
reintroduces the outer-edge defect, particularly on a light GTK theme.

The window uses the 512-pixel master; About uses GTK's scale-aware icon loader
at its compact dialog size instead of inheriting an oversized window icon.
This preserves device-resolution detail on HiDPI displays. Check the actual
**Help → About ATerm** dialog on both light and dark themes after an asset
change, including HiDPI scaling. Inspect the outer silhouette, the negative
space in the A, the lower network tip and the wordmark. Reinstalling a release
refreshes the desktop icon copies; a running window needs a restart to load
new packaged artwork. Do not patch an already published release export.
