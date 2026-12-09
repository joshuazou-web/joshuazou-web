#!/usr/bin/env python3
"""Step 6 · one comparison sheet: reference photo (optional) + original | result pairs.

  python3 make_sheet.py --pairs src/a.png out/a_study.jpg src/b.png out/b_study.jpg ... \
      [--ref room.jpg] [--labels 原图 统一后] --out sheet.jpg

Labels are drawn by code (Noto Sans CJK), never by the image model.
"""
import argparse, glob
from PIL import Image, ImageDraw, ImageFont


def font(size):
    for f in glob.glob("/usr/share/fonts/**/NotoSansCJK-Bold.ttc", recursive=True):
        return ImageFont.truetype(f, size, index=2)  # index 2 = Simplified Chinese
    return ImageFont.load_default()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pairs", nargs="+", required=True)
    ap.add_argument("--ref"); ap.add_argument("--ref-label", default="参考图")
    ap.add_argument("--labels", nargs=2, default=["原图", "统一后"])
    ap.add_argument("--cols", type=int, default=2, help="pairs per row")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    pairs = list(zip(a.pairs[0::2], a.pairs[1::2]))
    cw, ch, pad, top = 600, 800, 20, 70
    refw = cw + pad if a.ref else 0
    rows = (len(pairs) + a.cols - 1) // a.cols
    W = refw + a.cols * (2 * cw + pad) + pad; H = rows * (ch + top) + pad
    S = Image.new("RGB", (W, H), "white"); d = ImageDraw.Draw(S); F = font(34)
    if a.ref:
        S.paste(Image.open(a.ref).convert("RGB").resize((cw, ch)), (pad, top))
        d.text((pad + 10, 18), a.ref_label, fill=(180, 60, 40), font=F)
    for i, (src, res) in enumerate(pairs):
        ox = refw + pad + (i % a.cols) * (2 * cw + pad); oy = (i // a.cols) * (ch + top)
        for j, f in enumerate((src, res)):
            S.paste(Image.open(f).convert("RGB").resize((cw, ch)), (ox + j * cw, oy + top))
            d.text((ox + j * cw + 10, oy + 18), a.labels[j], fill=(40, 40, 40), font=F)
    S.save(a.out, quality=88); print(a.out, S.size)


if __name__ == "__main__":
    main()
