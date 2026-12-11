#!/usr/bin/env python3
"""Unified-scene batch with the product structure locked (the main tool of this skill).

For every photo: the image model repaints the WHOLE photo in the new scene (so light, shadows,
floor contact and reflections are natural), then the ORIGINAL subject pixels (product + person,
from the cutout mask) are aligned onto the model's copy and pasted back:
  - alignment: uniform scale + shift only (no stretching), phase correlation of edge maps
  - edge: the outermost --edge px come from the model's render (no halo from the old background)
  - relight: low-frequency light/shading from the model's render, high-frequency detail from the
    original photo (--relight), so the subject is lit by the new room but keeps its exact structure
  - --cands N: N model outputs per photo, the one whose camera/subject moved least is kept

  python3 batch_inplace.py --images a.png b.png --masks a_mask.png b_mask.png \
      --scene templates/scene_x.txt --lock templates/lock_example.txt \
      [--ref room.jpg --ref-mode style] --out-dir out --tag study [--cands 2] [--warm 0]

Writes <name>_<tag>.jpg (final), <name>_<tag>_locked.png (before phone look) and the model's raw
outputs <name>_<tag>_raw*.png (re-used on the next run unless REGEN=1, so re-compositing is free).
Prints shift / scale / residual per photo: residual < 25 is normal, > 35 means a ghost (check it).
"""
import argparse, os, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
import numpy as np
from PIL import Image, ImageFilter

HERE = os.path.dirname(os.path.abspath(__file__))
SKILLS = os.path.dirname(os.path.dirname(HERE))
GEN = os.path.join(HERE, "apimart_gen.py")
LOOK = os.path.join(SKILLS, "real-photo-look", "scripts", "phone_look.py")
REAL = os.path.join(HERE, "real_block.txt")
KEEP = """STRICT EDIT RULES:
- This is an EDIT of the input photo. Keep the product and the person using it EXACTLY where they are: same position, size, angle, pose, outline and details. Do not move, resize, rotate or redesign them.
- Change ONLY the room around them. Draw realistic contact shadows under every leg / wheel and soft shadows on the new floor that match the new room's light.
- Keep the same camera position, angle and framing as the input: same lens, same camera height and distance, same horizon line, same floor plane and vanishing lines. The new floor must meet every leg / wheel / base exactly where it touches the floor in the input. Do not zoom, crop or re-centre.
- Light the product and person with the NEW room's light (direction, colour, brightness) so they sit naturally in it.
"""


def edges(img):
    g = np.asarray(img.convert("L")).astype(np.float32)
    gx = np.zeros_like(g); gy = np.zeros_like(g)
    gx[:, 1:-1] = g[:, 2:] - g[:, :-2]; gy[1:-1] = g[2:] - g[:-2]
    return np.hypot(gx, gy)


def _affine(img, s, cx, cy, dx, dy, resample):
    """uniform scale s about (cx,cy), then shift by (dx,dy). Same size canvas."""
    # PIL affine maps output->input: x_in = (x_out - dx - cx)/s + cx
    a = 1 / s
    return img.transform(img.size, Image.AFFINE, (a, 0, cx - (cx + dx) * a, 0, a, cy - (cy + dy) * a), resample=resample)


def align_sim(src, ai, mask, scales=None, maxs=160, f=4):
    """best uniform scale + shift mapping the ORIGINAL subject onto the AI's copy.
    Searched on a 1/f downscaled copy (fast), result returned in full-res pixels."""
    from scipy import ndimage as nd
    scales = scales or [round(0.80 + 0.025 * i, 3) for i in range(19)]  # 0.80 .. 1.25
    W, H = src.size
    sw, sh_ = W // f, H // f
    s_small, a_small = src.resize((sw, sh_), Image.BILINEAR), ai.resize((sw, sh_), Image.BILINEAR)
    m_small = np.asarray(Image.fromarray((mask * 255).astype("uint8")).resize((sw, sh_), Image.BILINEAR)) >= 128
    ys, xs = np.nonzero(m_small); cy, cx = ys.mean(), xs.mean()
    E_ai = edges(a_small)
    win0 = nd.gaussian_filter(nd.maximum_filter(m_small.astype(np.float32), 11), 6)
    e_src = edges(s_small)
    ms = maxs // f
    best = (-1e9, 1.0, 0, 0)
    for sc in scales:
        # uniform scale about the subject centre
        mat = np.array([[1 / sc, 0], [0, 1 / sc]])
        off = np.array([cy, cx]) - mat @ np.array([cy, cx])
        es = nd.affine_transform(e_src, mat, offset=off, order=1)
        wn = nd.affine_transform(win0, mat, offset=off, order=1)
        a = es * wn
        R = np.fft.rfft2(a) * np.conj(np.fft.rfft2(E_ai)); R /= np.abs(R) + 1e-6
        cc = np.fft.irfft2(R, s=a.shape)
        sub = np.concatenate([cc[:ms + 1], cc[-ms:]], 0)
        sub = np.concatenate([sub[:, :ms + 1], sub[:, -ms:]], 1)
        iy, ix = np.unravel_index(np.argmax(sub), sub.shape)
        dy = iy if iy <= ms else iy - (2 * ms + 1)
        dx = ix if ix <= ms else ix - (2 * ms + 1)
        if sub[iy, ix] > best[0]:
            best = (sub[iy, ix], sc, -dy, -dx)
    _, sc, dy, dx = best
    return sc, cx * f, cy * f, dx * f, dy * f


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--images", nargs="+", required=True); ap.add_argument("--masks", nargs="+", required=True)
    ap.add_argument("--scene", required=True); ap.add_argument("--lock")
    ap.add_argument("--ref", nargs="*", default=[], help="real photo(s) of the target room, sent as extra reference images")
    ap.add_argument("--out-dir", required=True); ap.add_argument("--tag", default="scene")
    ap.add_argument("--model", default="gemini-nano-banana-3")
    ap.add_argument("--size", default="3:4", help='aspect ratio for Gemini / nano banana; pixel size such as 1152x1536 for gpt-image')
    ap.add_argument("--resolution", default="2K", help="1K / 2K / 4K, used with an aspect-ratio size")
    ap.add_argument("--quality", help="gpt-image only (e.g. medium); not sent unless given")
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--scale-range", type=float, nargs=2, default=[0.80, 1.5]); ap.add_argument("--max-shift", type=int, default=320)
    ap.add_argument("--edge", type=int, default=3, help="px of the cutout edge taken from the AI render (kills halos)")
    ap.add_argument("--harmonize", type=float, default=0.6, help="0..1 global colour match (used only when --relight 0)")
    ap.add_argument("--relight", type=float, default=0.85, help="0..1 take low-frequency light/shading of the subject from the AI render, keep original detail")
    ap.add_argument("--cands", type=int, default=1, help="AI candidates per image; the one whose camera/subject moved least is kept")
    ap.add_argument("--ref-mode", choices=["same", "style"], default="style", help="same = rebuild that exact room; style = only match its decor style")
    ap.add_argument("--warm", type=float, default=0.1); ap.add_argument("--strength", type=float, default=0.6)
    a = ap.parse_args()
    os.makedirs(a.out_dir, exist_ok=True)
    prompt = (open(a.lock, encoding="utf-8").read() + "\n" if a.lock else "") + KEEP
    if a.ref and a.ref_mode == "style":
        prompt += ("\nINPUT IMAGES: image 1 is the photo to edit. The other image(s) are REAL photos of a home used ONLY as a STYLE reference: "
                   "match their decoration style, materials, colour palette, age of the decor, level of everyday clutter and the plain, un-styled realism of a phone photo. "
                   "Do NOT copy the reference room's layout, framing or specific objects one-to-one; show a different part of a home in the same style that fits image 1's camera angle. "
                   "The OUTPUT COMPOSITION MUST BE IMAGE 1: identical framing, camera height, crop, and the product + person in exactly the same pixels and size as in image 1.\n")
    elif a.ref:
        prompt += ("\nINPUT IMAGES: image 1 is the photo to edit. The other image(s) are REAL reference photos of the target room. "
                   "Use the reference ONLY for materials, colours and which furniture exists (like a mood board). "
                   "The OUTPUT COMPOSITION MUST BE IMAGE 1: identical framing, camera height, crop, and the product + person in exactly the same pixels and size as in image 1. "
                   "Rebuild the room in image 1 as THIS SAME room: same floor (colour, plank pattern, gloss), same walls/wallpaper, "
                   "same furniture and objects, same light colour, seen from image 1's camera position. Do NOT copy the reference's "
                   "framing, its foreground objects or its camera angle, and do NOT put anything from the reference in front of the product or the person.\n")
    prompt += "\nNEW SCENE:\n" + open(a.scene, encoding="utf-8").read() + "\n"
    if os.path.exists(REAL):
        prompt += "\n" + open(REAL, encoding="utf-8").read()
    pfile = os.path.join(a.out_dir, f"prompt_{a.tag}.txt"); open(pfile, "w", encoding="utf-8").write(prompt)

    def gen(job):
        img, k = job
        name = os.path.splitext(os.path.basename(img))[0]
        raw = os.path.join(a.out_dir, f"{name}_{a.tag}_raw{'' if k == 0 else k}.png")
        if not os.path.exists(raw) or os.environ.get("REGEN"):
            opt = ["--resolution", a.resolution] + (["--quality", a.quality] if a.quality else [])
            r = subprocess.run([sys.executable, "-I", GEN, "--model", a.model, "--size", a.size, *opt,
                                "--image", img, *sum([["--image", r] for r in a.ref], []), "--prompt-file", pfile, "--out", raw], capture_output=True, text=True)
            if r.returncode:
                return img, None, (r.stdout + r.stderr)[-300:]
            cost = [l for l in r.stdout.splitlines() if l.startswith("cost_usd")]
            print(f"{os.path.basename(raw)}: {cost[0] if cost else 'generated'}", flush=True)
        return img, raw, ""

    jobs = [(img, k) for img in a.images for k in range(a.cands)]
    with ThreadPoolExecutor(a.workers) as ex:
        results = list(ex.map(gen, jobs))
    lo, hi = a.scale_range; nsc = int(round((hi - lo) / 0.025)) + 1
    scales = [round(lo + 0.025 * i, 3) for i in range(nsc)]
    for img, mk in zip(a.images, a.masks):
        name = os.path.splitext(os.path.basename(img))[0]
        src = Image.open(img).convert("RGB"); W, H = src.size
        m_soft = Image.open(mk).convert("L").resize((W, H)); m = np.asarray(m_soft) >= 128
        best = None
        for (im2, raw, err) in results:
            if im2 != img:
                continue
            if not raw:
                print(f"{name}: candidate FAILED {err}"); continue
            ai = Image.open(raw).convert("RGB").resize((W, H), Image.LANCZOS)
            out, res, sc, dx, dy = compose(src, m_soft, m, ai, scales, a)
            score = res + 0.05 * float(np.hypot(dx, dy)) + 60 * abs(1 - sc)
            if best is None or score < best[0]:
                best = (score, out, res, sc, dx, dy, raw)
        if best is None:
            continue
        _, out, res, sc, dx, dy, raw = best
        locked = os.path.join(a.out_dir, f"{name}_{a.tag}_locked.png"); out.save(locked)
        dst = os.path.join(a.out_dir, f"{name}_{a.tag}.jpg")
        subprocess.run([sys.executable, "-I", LOOK, locked, dst, "--warm", str(a.warm), "--strength", str(a.strength)],
                       check=True, capture_output=True)
        print(f"{dst}  shift=({dy},{dx} scale={sc})  residual={res:.1f}  from {os.path.basename(raw)}", flush=True)


def compose(src, m_soft, m, ai, scales, a):
    from scipy import ndimage as nd
    W, H = src.size
    sc, cx, cy, dx, dy = align_sim(src, ai, m, scales=scales, maxs=a.max_shift)
    src_t = _affine(src, sc, cx, cy, dx, dy, Image.BICUBIC)
    m_t = _affine(m_soft, sc, cx, cy, dx, dy, Image.BILINEAR)
    mt = np.asarray(m_t) >= 128
    res = np.abs(np.asarray(ai).astype(np.float32) - np.asarray(src_t).astype(np.float32)).mean(axis=2)[mt].mean()
    if a.edge > 0:   # outermost pixels (old-background spill, hair halo) come from the AI's own render
        feather = m_t.filter(ImageFilter.MinFilter(2 * a.edge + 1)).filter(ImageFilter.GaussianBlur(a.edge * 0.8))
    else:
        feather = m_t.filter(ImageFilter.MaxFilter(3)).filter(ImageFilter.GaussianBlur(1.2))
    S_ = np.asarray(src_t).astype(np.float32); A_ = np.asarray(ai).astype(np.float32)
    wi = (np.asarray(m_t.filter(ImageFilter.MinFilter(11))) >= 128).astype(np.float32)
    if a.relight > 0 and wi.sum() > 500:
        # relight: shading/colour (low frequency) from the AI render of the subject in the new room,
        # structure and detail (high frequency) from the original photo
        sig = max(6.0, 0.012 * W)
        den = nd.gaussian_filter(wi, sig)[..., None] + 1e-4
        lowS = nd.gaussian_filter(S_ * wi[..., None], (sig, sig, 0)) / den
        lowA = nd.gaussian_filter(A_ * wi[..., None], (sig, sig, 0)) / den
        ratio = np.clip((lowA + 8) / (lowS + 8), 0.5, 1.8)
        S_ = S_ + a.relight * (S_ * ratio - S_)
    elif a.harmonize > 0 and wi.sum() > 500:
        mi = wi > 0
        ms, ss = S_[mi].mean(0), S_[mi].std(0) + 1e-3; ma, sa = A_[mi].mean(0), A_[mi].std(0)
        S_ = S_ + a.harmonize * ((S_ - ms) / ss * sa + ma - S_)
    src_t = Image.fromarray(np.clip(S_, 0, 255).astype("uint8"))
    out = ai.copy(); out.paste(src_t, (0, 0), feather)
    return out, res, sc, dx, dy


if __name__ == "__main__":
    main()
