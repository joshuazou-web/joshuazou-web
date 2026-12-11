#!/usr/bin/env python3
"""Step 2b · repair a cutout mask that missed part of the product (pads, base, thin legs).

BiRefNet on the full photo sometimes drops parts whose colour is close to the background.
Re-cutting a CROP around the missing part usually catches it; this merges that crop back.

  python3 patch_mask.py photo.png mask.png --box x0 y0 x1 y1 [--box ...] [--fill R G B --tol 40] --out mask_fixed.png

--box   region (in photo pixels) to re-cut with BiRefNet and merge (union) into the mask
--fill  optional: also add pixels close to this colour (e.g. the cushion colour) that touch the
        existing mask, for flat areas the model still misses
Run ONE process at a time: BiRefNet needs several GB of RAM.
"""
import argparse, os
import numpy as np
from PIL import Image, ImageChops


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("photo"); ap.add_argument("mask")
    ap.add_argument("--box", nargs=4, type=int, action="append", default=[])
    ap.add_argument("--fill", nargs=3, type=int); ap.add_argument("--tol", type=float, default=40)
    ap.add_argument("--model", default="birefnet-general")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    im = Image.open(a.photo).convert("RGB")
    mask = Image.open(a.mask).convert("L").resize(im.size)
    if a.box:
        from rembg import new_session, remove
        os.environ.setdefault("U2NET_HOME", os.path.expanduser("~/.rembg/models"))
        sess = new_session(a.model)
        for x0, y0, x1, y1 in a.box:
            crop_mask = remove(im.crop((x0, y0, x1, y1)), session=sess, post_process_mask=True).split()[-1]
            full = Image.new("L", im.size, 0); full.paste(crop_mask, (x0, y0))
            mask = ImageChops.lighter(mask, full)
    if a.fill:
        from scipy import ndimage as nd
        px = np.asarray(im).astype(np.float32)
        near = np.linalg.norm(px - np.array(a.fill, np.float32), axis=2) < a.tol
        cur = np.asarray(mask) >= 128
        lab, n = nd.label(near)
        touching = np.unique(lab[nd.binary_dilation(cur, iterations=2) & near])
        add = np.isin(lab, touching[touching > 0])
        mask = Image.fromarray(np.where(cur | add, 255, 0).astype("uint8"))
    mask.save(a.out); print(a.out)


if __name__ == "__main__":
    main()
