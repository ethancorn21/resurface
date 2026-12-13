"""Bake the NASA Blue Marble globe tiles the page serves itself, so the globe never shows an unloaded square.

usage: .venv/bin/python tools/build_globe.py [--out web/data/globe] [--force]

What to bake is the page's BAKED constant (web/index.html): every tile up to BAKED.maxzoom, and BAKED.detail.zoom
inside BAKED.detail.bbox (the start view on big screens). Writes, from NASA GIBS (public domain, the same imagery the
page asks GIBS for outside that set), re-encoded as WebP (half the bytes of GIBS's JPEGs at the same look):
  world-256.webp   the zoom 0 tile (quality 60), inlined into the packed page: under every layer at every zoom, so
                   nothing is ever black
  {z}/{y}/{x}.webp the baked tiles (quality 72), served same-origin and immutable
JPEG tiles an earlier run left in --out are converted in place (and removed) instead of fetched again.
"""
import argparse
import io
import json
import math
import os
import re
import sys
import urllib.request
from concurrent.futures import ThreadPoolExecutor

from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GIBS = ("https://gibs.earthdata.nasa.gov/wmts/epsg3857/best/BlueMarble_ShadedRelief_Bathymetry/default/"
        "GoogleMapsCompatible_Level8/{z}/{y}/{x}.jpeg")


def fetch(z, y, x, tries=4):
    url = GIBS.format(z=z, y=y, x=x)
    for attempt in range(tries):
        try:
            with urllib.request.urlopen(url, timeout=30) as r:
                return r.read()
        except Exception as e:
            if attempt == tries - 1:
                raise RuntimeError(f"{url}: {e}") from e


def baked_set():
    with open(os.path.join(ROOT, "web", "index.html")) as f:
        m = re.search(r"^var BAKED = (\{.*?\});$", f.read(), re.M)
    if not m:
        sys.exit("build_globe: web/index.html has no `var BAKED = {...};` line")
    baked = json.loads(m.group(1))
    tiles = [t for z in range(baked["maxzoom"] + 1) for t in every_tile(z)]
    dz, (w, s, e, n) = baked["detail"]["zoom"], baked["detail"]["bbox"]
    k = 2 ** dz
    mx = lambda lon: (lon + 180) / 360
    my = lambda lat: (1 - math.log(math.tan(math.pi / 4 + lat * math.pi / 360)) / math.pi) / 2
    x0, x1, y0, y1 = math.floor(mx(w) * k), math.floor(mx(e) * k), math.floor(my(n) * k), math.floor(my(s) * k)
    return tiles + [(dz, y, x) for y in range(y0, y1 + 1) for x in range(x0, x1 + 1)]


TILE_Q, WORLD_Q = 72, 60


def webp(data, quality, method=4):
    buf = io.BytesIO()
    Image.open(io.BytesIO(data)).convert("RGB").save(buf, "WEBP", quality=quality, method=method)
    return buf.getvalue()


def write(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".part", "wb") as f:
        f.write(data)
    os.replace(path + ".part", path)


def every_tile(z):
    return [(z, y, x) for y in range(2 ** z) for x in range(2 ** z)]


def save_tile(out, force, zyx):
    z, y, x = zyx
    stem = os.path.join(out, str(z), str(y), str(x))
    path, jpg = stem + ".webp", stem + ".jpg"
    if os.path.exists(path) and not force:
        if os.path.exists(jpg):
            os.remove(jpg)
        return path
    if os.path.exists(jpg) and not force:
        with open(jpg, "rb") as f:
            write(path, webp(f.read(), TILE_Q))
        os.remove(jpg)
        return path
    write(path, webp(fetch(z, y, x), TILE_Q))
    return path


def save_world(out, force):
    path = os.path.join(out, "world-256.webp")
    if force or not os.path.exists(path):
        jpg = os.path.join(out, "0", "0", "0.jpg")
        if os.path.exists(jpg) and not force:
            with open(jpg, "rb") as f:
                src = f.read()
        else:
            src = fetch(0, 0, 0)
        write(path, webp(src, WORLD_Q, method=6))
    old = os.path.join(out, "world-256.jpg")
    if os.path.exists(old):
        os.remove(old)
    return path


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", default=os.path.join(ROOT, "web", "data", "globe"))
    ap.add_argument("--force", action="store_true", help="fetch again even where a file exists")
    a = ap.parse_args(argv)
    os.makedirs(a.out, exist_ok=True)
    small_path = save_world(a.out, a.force)
    with ThreadPoolExecutor(16) as pool:
        done = list(pool.map(lambda t: save_tile(a.out, a.force, t), baked_set()))
    size = sum(os.path.getsize(p) for p in done)
    print(f"globe: {len(done)} tiles ({size / 1e6:.1f} MB), world-256.webp {os.path.getsize(small_path) / 1e3:.1f} kB -> {a.out}")


if __name__ == "__main__":
    sys.exit(main())
