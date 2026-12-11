#!/usr/bin/env python3
"""Step 1 · prepare real photos for the unified-scene batch.

  python3 prep.py photo1.jpg photo2.jpg ... --out-dir src [--known src_old/*.png]

- applies the phone's EXIF rotation (photos from iPhones are often stored sideways)
- trims black bars (screenshots / exported video frames) from top, bottom, left, right
- saves <out-dir>/<name>.png at the trimmed size (no resizing, no recompression of the subject)
- with --known: reports photos that are the SAME picture as one already prepared (so its cutout
  mask can be re-used instead of cutting it out again)
"""
import argparse, os
import numpy as np
from PIL import Image, ImageOps


def trim_bars(im, thr=12):
    g = np.asarray(im.convert("L")).astype(np.float32)
    rows = np.where(g.mean(1) > thr)[0]; cols = np.where(g.mean(0) > thr)[0]
    if len(rows) == 0 or len(cols) == 0:
        return im
    return im.crop((cols[0], rows[0], cols[-1] + 1, rows[-1] + 1))


def thumb(im):
    return np.asarray(im.convert("L").resize((48, 64))).astype(np.float32)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("images", nargs="+")
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--known", nargs="*", default=[], help="already prepared photos (to detect repeats)")
    a = ap.parse_args()
    os.makedirs(a.out_dir, exist_ok=True)
    known = {k: thumb(Image.open(k)) for k in a.known}
    for f in a.images:
        im = trim_bars(ImageOps.exif_transpose(Image.open(f)).convert("RGB"))
        t = thumb(im)
        dup = min(((float(np.abs(t - v).mean()), k) for k, v in known.items()), default=(1e9, None))
        name = os.path.splitext(os.path.basename(f))[0]
        if dup[0] < 3:
            print(f"{f}: same photo as {dup[1]} -> re-use its mask"); continue
        out = os.path.join(a.out_dir, name + ".png"); im.save(out)
        print(f"{out}  {im.size[0]}x{im.size[1]}")


if __name__ == "__main__":
    main()
