#!/usr/bin/env python3
"""apimart image helper: submit -> poll task -> download.

The skill's own generate.py expects a synchronous OpenAI response; apimart
returns a task_id instead. This wraps the same requests and waits for the task.
API key: read from the APIMART_API_KEY environment variable. Never write the key into a file.
(If your network proxy injects the key itself, leave the variable unset.)

Usage:
  python3 apimart_gen.py --prompt "..." --out out.png [--image ref.jpg ...]
                         [--model gemini-nano-banana-3] [--size 3:4] [--resolution 1K|2K|4K]
                         [--quality low|medium|high]

Size: Gemini / nano banana models take an aspect ratio ("3:4") plus --resolution;
pixel sizes ("1152x1536") are rejected for them. gpt-image models take a pixel size
and --quality (e.g. --model gpt-image-2.5-sunburst --size 1152x1536 --quality medium).
--resolution is sent only with an aspect-ratio size; --quality only when given.
"""
import argparse, base64, json, mimetypes, os, sys, time, uuid, urllib.request, urllib.error

BASE = "https://api.apimart.ai/v1"
AUTH = {"Authorization": "Bearer " + os.environ.get("APIMART_API_KEY", "proxy-injected")}


def call(url, body=None, ctype=None, timeout=120):
    headers = dict(AUTH)
    if ctype:
        headers["Content-Type"] = ctype
    req = urllib.request.Request(url, data=body, headers=headers, method="POST" if body else "GET")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        sys.exit(f"HTTP {e.code}: {e.read().decode('utf-8', 'ignore')[:800]}")


def multipart(fields, files):
    b = uuid.uuid4().hex
    out = bytearray()
    for k, v in fields.items():
        out += f"--{b}\r\nContent-Disposition: form-data; name=\"{k}\"\r\n\r\n{v}\r\n".encode()
    for k, path in files:
        mime = mimetypes.guess_type(path)[0] or "image/png"
        out += (f"--{b}\r\nContent-Disposition: form-data; name=\"{k}\"; filename=\"{os.path.basename(path)}\"\r\n"
                f"Content-Type: {mime}\r\n\r\n").encode()
        out += open(path, "rb").read() + b"\r\n"
    out += f"--{b}--\r\n".encode()
    return bytes(out), f"multipart/form-data; boundary={b}"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--prompt"); ap.add_argument("--prompt-file")
    ap.add_argument("--model", default="gemini-nano-banana-3")
    ap.add_argument("--size", default="3:4", help='aspect ratio ("3:4") or pixel size ("1152x1536", gpt-image only)')
    ap.add_argument("--resolution", default="2K", help="1K / 2K / 4K; used only with an aspect-ratio size")
    ap.add_argument("--quality", help="gpt-image only; Gemini / nano banana models have no quality setting")
    ap.add_argument("--image", action="append")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    prompt = a.prompt or open(a.prompt_file, encoding="utf-8").read()

    p = {"model": a.model, "prompt": prompt, "size": a.size, "n": 1}
    if ":" in a.size and a.resolution:
        p["resolution"] = a.resolution
    if a.quality:
        p["quality"] = a.quality
    if a.image:  # apimart takes reference images inline as data URLs
        p["image_urls"] = ["data:%s;base64,%s" % (mimetypes.guess_type(f)[0] or "image/png",
                           base64.b64encode(open(f, "rb").read()).decode()) for f in a.image]
    res = call(f"{BASE}/images/generations", json.dumps(p).encode(), "application/json", 300)

    item = (res.get("data") or [{}])[0]
    if item.get("b64_json") or item.get("url"):
        data = base64.b64decode(item["b64_json"]) if item.get("b64_json") else urllib.request.urlopen(item["url"]).read()
    else:
        tid = item.get("task_id") or sys.exit(f"Unexpected response: {json.dumps(res)[:500]}")
        print("task", tid, flush=True)
        for _ in range(60):
            time.sleep(5)
            t = call(f"{BASE}/tasks/{tid}")["data"]
            if t["status"] == "completed":
                url = t["result"]["images"][0]["url"]
                url = url[0] if isinstance(url, list) else url
                data = urllib.request.urlopen(url, timeout=120).read()
                print("cost_usd", t.get("cost"), "seconds", t.get("actual_time"))
                break
            if t["status"] in ("failed", "cancelled", "error"):
                sys.exit(f"Task failed: {json.dumps(t)[:800]}")
        else:
            sys.exit("Timed out waiting for task")
    os.makedirs(os.path.dirname(a.out) or ".", exist_ok=True)
    open(a.out, "wb").write(data)
    print(a.out)


if __name__ == "__main__":
    main()
