---
name: real-photo-look
description: "Remove the studio / advertising / AI-render look from generated ecommerce and lifestyle images so they read as real phone snapshots taken in an ordinary home: a prompt block for the image model plus a post-processing script (sensor noise, white balance, lens vignette, handheld tilt, JPEG). Use for 去AI感, 去影棚感, 真实感, 手机实拍感, 买家秀, 小红书种草图, UGC 风格, 'looks too fake / too polished'."
---

# Real Photo Look · 去影棚感 / 手机实拍感

Two layers. Use both: the prompt fixes *what* is in the picture, the script fixes *how the camera recorded it*.

## Layer 1 · Prompt block (append to every scene prompt)

Delete these words from any prompt first — they cause the studio look:
`editorial, premium, luxury, magazine, cinematic, commercial, advertising, studio, softbox, rim light, hero shot, 8k, ultra detailed, perfect, flawless, showroom, styled, minimalist interior design`.

Then append:

```text
REAL SNAPSHOT, NOT AN AD:
- Shot handheld on an iPhone main camera (26 mm, f/1.8), auto exposure, Smart-HDR phone look. Taken casually by a family member, slightly off-centre, tilted 1–2°, objects cut by the frame edge.
- Available light only: {window daylight | ceiling LED | warm floor lamp}, mixed colour temperatures, uneven falloff, a window slightly blown out. No softbox, no rim light, no studio lighting, no dramatic shafts of light.
- An ordinary lived-in {Chinese apartment / office} with normal clutter: {charging cable, slippers, tissue box, remote, water bottle, kids' toys, laundry}. Walls with switches and sockets, slightly worn surfaces, real proportions of a small room.
- Natural, slightly muted colours, realistic white balance, visible noise in shadows, no colour grading, no portrait-mode bokeh, no perfect symmetry.
- People look like ordinary people: natural skin, messy hair, wrinkled everyday clothes, unposed.
- NOT a 3D render, NOT CGI, NOT a showroom, NOT a magazine interior, NOT a stock photo.
```

Scene words that read as real in China: 米色瓷砖 / 木纹地板革, 布艺沙发+沙发巾, 电视柜, 晾衣架, 推拉铝合金窗, 吸顶灯, 出租屋书桌, 工位隔板.

## Layer 2 · Post-processing (after generation, after any compositing)

```bash
python3 scripts/phone_look.py in.png out.jpg --strength 1.0 --warm 0.3 --tilt 1.2
```
`--strength` 0.6 subtle · 1.0 normal · 1.4 very "phone". Use `--warm` for evening/lamp scenes, negative for daylight/office. Only global camera effects: nothing is moved or reshaped, so product structure is unaffected.

## Checklist before delivering
- Would this pass as a photo a customer posted? If it looks like an ad, lower lighting drama and add clutter.
- Highlights not glowing, shadows not lifted to perfection, no symmetrical staging.
- For Taobao first images / white-background images, skip this skill: those should stay clean.
