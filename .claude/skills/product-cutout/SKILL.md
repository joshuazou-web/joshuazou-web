---
name: product-cutout
description: "Local, free product cutout / background removal with BiRefNet (rembg): transparent PNG, mask and pure-white-background image that keep the product's original pixels. Use for 抠图, 去背景, 白底图, 透明图, product mask, background removal, before compositing a product into a new scene."
---

# Product Cutout · 产品抠图（BiRefNet，本地）

Runs BiRefNet locally through `rembg`. No API key, no upload, ~15 s per image on CPU. **Run one image per process, one process at a time** (BiRefNet needs several GB RAM; parallel runs get OOM-killed). To repair a mask that missed parts, see `product-lock-scene/scripts/patch_mask.py`.

## Setup (once)
```bash
pip install "rembg[cpu]" scipy
# first run downloads birefnet-general (~970 MB) into ~/.rembg/models
```

## Use
```bash
python3 scripts/cutout.py product.jpg --out-dir out --white
# -> out/product_cut.png (RGBA)  out/product_mask.png  out/product_white.png
```
Models: `birefnet-general` (default, best for products), `birefnet-massive` (harder edges), `isnet-general-use` (faster, lighter).

## Rules
- The cutout re-uses the **source pixels** inside the mask: nothing is redrawn, so shape, colour and logos are exactly the photo.
- If the photo contains a person using the product, the mask covers person + product together. For a product-only mask, shoot the product alone.
- Check thin parts (legs, wheels, cables, gaps between parts) at 200 % zoom; if background shows through a gap, re-run with `birefnet-massive`.
- White-background images for Taobao/Tmall: product ≥ 85 % of the frame, pure #FFFFFF, no text, no shadow.
