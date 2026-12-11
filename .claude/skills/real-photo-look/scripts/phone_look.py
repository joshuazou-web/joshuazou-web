#!/usr/bin/env python3
"""Make an AI image read like a real phone snapshot (post-processing only, no redraw).

  python3 phone_look.py IN.png OUT.jpg [--strength 1.0] [--warm 0.0] [--tilt 0] [--seed 7]

Steps (all global camera effects, none of them moves or reshapes anything):
  1. tame the "studio" look: lift blacks slightly, pull back saturation & local contrast
  2. white balance shift (--warm > 0 warmer / < 0 cooler)
  3. phone-lens vignette + very slight edge softness
  4. luminance sensor noise (stronger in shadows) + faint chroma noise
  5. optional tiny handheld tilt (--tilt degrees, cropped back to size)
  6. JPEG re-encode at phone-like quality
"""
import argparse
import numpy as np
from PIL import Image, ImageFilter, ImageEnhance


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("inp"); ap.add_argument("out")
    ap.add_argument("--strength", type=float, default=1.0)
    ap.add_argument("--warm", type=float, default=0.0)
    ap.add_argument("--tilt", type=float, default=0.0)
    ap.add_argument("--seed", type=int, default=7)
    a = ap.parse_args()
    k = a.strength
    rng = np.random.default_rng(a.seed)
    im = Image.open(a.inp).convert("RGB")
    W, H = im.size

    # 1. de-studio: less saturation and punch, slightly lifted blacks
    im = ImageEnhance.Color(im).enhance(1 - 0.10 * k)
    im = ImageEnhance.Contrast(im).enhance(1 - 0.07 * k)
    x = np.asarray(im).astype(np.float32) / 255
    x = 0.025 * k + x * (1 - 0.025 * k)

    # 2. white balance
    if a.warm:
        x[..., 0] *= 1 + 0.04 * a.warm
        x[..., 2] *= 1 - 0.05 * a.warm

    # 3. vignette
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    r = np.sqrt(((xx - W / 2) / (W / 2)) ** 2 + ((yy - H / 2) / (H / 2)) ** 2)
    x *= (1 - 0.16 * k * np.clip(r - 0.45, 0, None) ** 1.6)[..., None]

    # 4. sensor noise, stronger in shadows
    lum = x.mean(axis=2, keepdims=True)
    sigma = (0.012 + 0.022 * (1 - lum)) * k
    x += rng.normal(0, 1, (H, W, 1)).astype(np.float32) * sigma
    x += rng.normal(0, 0.004 * k, (H, W, 3)).astype(np.float32)
    out = Image.fromarray((np.clip(x, 0, 1) * 255).astype(np.uint8))

    # 3b. phone lens: corners a touch softer
    soft = out.filter(ImageFilter.GaussianBlur(0.9 * k))
    m = Image.fromarray((np.clip((r - 0.7) * 1.5, 0, 1) * 255).astype(np.uint8))
    out = Image.composite(soft, out, m)

    # 5. handheld tilt
    if a.tilt:
        rot = out.rotate(a.tilt, resample=Image.BICUBIC, expand=False)
        z = 1 + abs(np.sin(np.radians(a.tilt))) * 1.2
        cw, ch = int(W / z), int(H / z)
        out = rot.crop(((W - cw) // 2, (H - ch) // 2, (W + cw) // 2, (H + ch) // 2)).resize((W, H), Image.LANCZOS)

    out.save(a.out, quality=int(88 - 6 * k), subsampling=2)
    print(a.out)


if __name__ == "__main__":
    main()
