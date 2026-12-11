---
name: product-lock-scene
description: "Unify the scene of many real product photos for ecommerce (淘宝/天猫/小红书/抖音) while the product structure stays EXACTLY as photographed: BiRefNet cutout (once per photo) -> image model repaints the whole photo in a shared scene / style reference -> original product + person pixels aligned and pasted back, edge from the model, light from the model, detail from the photo -> phone-snapshot look -> comparison sheet. Stacks product-cutout and real-photo-look. Use for 统一场景, 换场景, 换背景, 产品不变形, 产品结构不能变, 场景图, 种草图, 买家秀, 参考图风格, when AI images changed the product's shape or each image came out in a different room."
---

# Product Lock Scene · 统一场景，产品结构不变

**One line:** the image model paints the room and the light; the original photo supplies the product; the seam between them is handed back to the model.

Why AI images deform products: an image model redraws every pixel, the product included. "Keep it identical" in a prompt only lowers the odds. And the stronger the scene constraint (one shared room, a reference photo), the more the model re-composes the picture — moves, zooms, changes the camera — and redraws the product to fit. So scene consistency and product fidelity pull against each other inside ONE generation. This skill splits them: consistency comes from a shared scene card / reference image, fidelity comes from pasting the original pixels back.

Stack: `product-cutout` (mask, once per photo) → image model (scene) → `scripts/batch_inplace.py` (align + lock + relight) → `real-photo-look` (phone look).

## Setup (once)
```bash
pip install -r requirements.txt          # pillow numpy scipy "rembg[cpu]"
export APIMART_API_KEY=...               # never write the key into a file or a commit
```
Windows (PowerShell): `pip install -r requirements.txt`, then `setx APIMART_API_KEY "..."` and open a new terminal; use `python` instead of `python3` in the commands below.
First cutout downloads BiRefNet (~970 MB) into `~/.rembg/models`.

## The workflow

| Step | What | Time | Cost |
|---|---|---|---|
| 1 Prep | `prep.py` EXIF rotate, trim black bars, detect repeats | s | 0 |
| 2 Cutout | `product-cutout/scripts/cutout.py`, fix with `patch_mask.py` | 15–20 s / photo | 0 (local) |
| 3 Scene | scene card + optional reference photo | once | 0 |
| 4 Generate | model repaints each photo, all in parallel | ~15–35 s / task, tasks run in parallel | ~$0.05 / image |
| 5 Lock | align, paste original, edge + relight | s / photo | 0 |
| 6 Look + QC | phone look, residual check, `make_sheet.py` | s | 0 |

A photo already cut out only needs steps 4–6 for every new scene: **~1 min per batch, ~$0.05 per image** (×2 with `--cands 2`).

### 1 · Prep
```bash
python3 scripts/prep.py new/*.jpg --out-dir src --known src/*.png
```
Real photos of the product in use are the raw material. One photo = one camera angle; this skill never changes the angle (a new angle means redrawing the product → shoot it instead). Captions burnt into the photo need no work: step 4 removes them.

### 2 · Cutout (once per photo, re-used forever)
```bash
python3 ../product-cutout/scripts/cutout.py src/a.png --out-dir masks      # -> masks/a_mask.png
```
- The mask covers **person + product + what they hold** (book, phone). Dogs, slippers etc. are left to the model.
- **Run one BiRefNet process at a time** (several GB RAM each; parallel runs or one process looping many photos get OOM-killed).
- Check thin parts and parts close to the floor colour (cushions, folding base, legs, wheels). If missed:
  `python3 scripts/patch_mask.py src/a.png masks/a_mask.png --box x0 y0 x1 y1 [--fill R G B --tol 40] --out masks/a_mask.png`
  (re-cuts a crop around the missing part and merges it; `--fill` adds touching pixels of one colour). Remove stray objects (a lamp cord) by painting them black in the mask.

### 3 · Scene: card + reference
Three ways, best last:

| Way | Input | Result |
|---|---|---|
| Text scene card | `templates/scene_*.txt` | consistent style, room imagined by the model |
| Reference, `--ref-mode same` | photo of a real room | nearly that room, but the model copies the reference's framing → ghosts |
| **Reference, `--ref-mode style` (default)** | photo of a real room or just a floor + a style card | same home, different corners; stable and real |

A scene card always lists: **floor** (material, colour, gloss, plank layout) · **walls** (paint / wallpaper, skirting, window) · **furniture** · **everyday clutter** (slippers, charger, tissues, bag — this is what makes it real) · **light** (ordinary window + ceiling light, uneven, no studio, no sun beams) · and ends with "REMOVE all overlaid caption text… Replace everything of the old room…". See `templates/`.

`templates/lock_example.txt` is the identity lock (what the product and person look like; which model variants exist). Write one per product.

Reference photo handling: crop to the room part (no foreground slippers / bed edge — the model pastes them into the frame), shrink to ~640 px so it reads as a mood board, not a composition. A close-up of a floor works as a reference too (`templates/scene_floor_reference.txt`).

### 4 + 5 + 6 · Generate, lock, look (one command)
```bash
python3 scripts/batch_inplace.py \
  --images src/a.png src/b.png --masks masks/a_mask.png masks/b_mask.png \
  --scene templates/scene_style_small_study.txt --lock templates/lock_example.txt \
  --ref ref/room_crop.jpg --ref-mode style \
  --out-dir out --tag study --cands 2 --workers 8 --warm 0
```
What happens:
1. **Prompt** = identity lock + edit rules (keep product/person position, size, pose; change only the room; draw contact shadows) + **camera lock** (same lens, height, horizon, floor plane and vanishing lines; floor meets every leg where it did; no zoom/crop/re-centre; light the subject with the new room's light) + reference instruction + scene card + realism block (`real_block.txt`). Model `gemini-nano-banana-3` (nano banana 3), `size 3:4` + `resolution 2K` (→ 1752×2336; this model rejects pixel sizes and has no quality setting); photo = image 1, reference = image 2. The previous model still works: `--model gpt-image-2.5-sunburst --size 1152x1536 --quality medium`.
2. **Align.** The model still moves the subject (measured 0–220 px, scale 0.95–1.3). Uniform scale (0.80–1.50) + shift (±320 px) found by phase correlation of edge maps around the subject on a 1/4 copy (seconds). Uniform only: proportions can never change.
3. **Pick** (with `--cands N`): score = residual + 0.05·|shift| + 60·|1−scale| → the candidate whose camera moved least wins (best perspective).
4. **Composite**, three layers:
   - interior = original pixels (structure, stickers, wheels, logo, folds);
   - outer `--edge 3` px = the model's own render (kills the bright halo of old background in hair / edges);
   - `--relight 0.85` = low-frequency light & colour from the model's render of the subject in the new room, high-frequency detail from the original (masked Gaussian, σ ≈ 1.2 % of width, ratio clamped 0.5–1.8). The subject is lit by the new room; its structure is the photo's.
5. **Phone look**: `real-photo-look/scripts/phone_look.py` (noise, white balance, vignette, JPEG), `--strength 0.6`.
6. Raw model outputs are kept (`*_raw*.png`) and re-used: changing compositing settings and re-running costs nothing. `REGEN=1` forces new generations.

### 6 · QC and sheet
- Printed per photo: `shift`, `scale`, `residual`. **residual < 25 normal · > 35 = ghost** (two subjects): widen `--scale-range/--max-shift` and re-run (free), or regenerate.
- Look at: ghosting, hair edge, contact shadow under every leg/wheel, floor perspective vs the legs, the dog (model-drawn).
- `python3 scripts/make_sheet.py --ref ref.jpg --pairs src/a.png out/a_study.jpg ... --out sheet.jpg`
- Text / captions: render with code (Noto Sans CJK), never with the model. 小红书: no 治疗 / 缓解疼痛 / 最 / 第一.

## Pitfalls we hit (and the fix now built in)

| Symptom | Cause | Fix |
|---|---|---|
| product deformed | model redrew it (new angle / new person / strong constraint) | original pixels always pasted back |
| subject floating | empty-room plate + synthetic shadow | model repaints the whole photo incl. shadows; paste onto that |
| ghost, two subjects | model moved / zoomed beyond the search range | scale 0.8–1.5, shift ±320; residual check |
| copies the reference's framing | full-frame reference | crop + shrink reference; `--ref-mode style` |
| bright halo around hair | old background in the cutout edge | `--edge 3` |
| subject looks pasted | old room's light on the subject | `--relight 0.85` |
| perspective off | model changed the camera | camera lock in prompt + `--cands 2` |
| slow | full-res alignment; parallel BiRefNet OOM | 1/4-res alignment; one cutout at a time, masks re-used |

## Limits (tell the user)
- Same camera angle as the source photo. New angles / new people need new real photos.
- "Unified" = same home and style, different corners — not one camera on one room.
- Everything outside the mask (dog, slippers, a second person) is model-drawn.
- If the model zoomed a lot, the pasted subject is upscaled (e.g. 1.2×) and slightly softer.
- Lighting fix is low-frequency: hard cast shadows ON the subject from the old room can remain.
