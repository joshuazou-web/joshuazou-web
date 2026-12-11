#!/usr/bin/env python3
"""Product cutout with BiRefNet (local, via rembg).

  python3 cutout.py IN.png --out-dir DIR [--model birefnet-general] [--white]

Writes DIR/<name>_cut.png (RGBA), DIR/<name>_mask.png (L) and, with --white,
DIR/<name>_white.png (product on pure #FFFFFF). Pixels inside the mask are the
original photo's pixels, untouched.
First run downloads the model (~970 MB for birefnet-general) to ~/.rembg/models.
"""
import argparse, os, sys


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("image")
    ap.add_argument("--out-dir", default=".")
    ap.add_argument("--model", default="birefnet-general",
                    help="birefnet-general (default, products) | birefnet-massive | isnet-general-use | u2net")
    ap.add_argument("--white", action="store_true", help="also write a pure white background version")
    a = ap.parse_args()
    try:
        from rembg import new_session, remove
    except ImportError:
        sys.exit('rembg missing: pip install "rembg[cpu]"')
    from PIL import Image
    os.environ.setdefault("U2NET_HOME", os.path.expanduser("~/.rembg/models"))
    im = Image.open(a.image).convert("RGB")
    cut = remove(im, session=new_session(a.model), post_process_mask=True)
    name = os.path.splitext(os.path.basename(a.image))[0]
    os.makedirs(a.out_dir, exist_ok=True)
    mask = cut.split()[-1]
    # keep original pixels exactly: rebuild RGBA from the source image + mask
    rgba = im.copy(); rgba.putalpha(mask)
    rgba.save(os.path.join(a.out_dir, f"{name}_cut.png"))
    mask.save(os.path.join(a.out_dir, f"{name}_mask.png"))
    if a.white:
        w = Image.new("RGB", im.size, (255, 255, 255)); w.paste(im, (0, 0), mask)
        w.save(os.path.join(a.out_dir, f"{name}_white.png"))
    print(os.path.join(a.out_dir, f"{name}_cut.png"))


if __name__ == "__main__":
    main()
