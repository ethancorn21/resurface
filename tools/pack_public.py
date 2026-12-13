"""Pack the public copy (dist/public, from tools/export_public.py) for speed: minified code, content-named files cached for
a year, and a _headers file for Cloudflare.

usage: called by tools/export_public.py (skip with --no-pack); alone: .venv/bin/python tools/pack_public.py [dist/public]

What it does to the copy, in place:
  - minifies the page's inline <script> and <style> blocks, arrive.js, config.js, pmtiles and the MapLibre stylesheet
    with esbuild (comments dropped, local names mangled; top-level names kept, because the page's classic scripts share
    one global scope). maplibre-gl and three.js ship already minified and are left as they are.
  - inlines the Inter rules of vendor/fonts.css into the page (one request fewer before the first paint) and ships
    only Inter's files: the page draws nothing in the other faces
  - splits the site index: the page boots from data/sites.json cut to the scored sites and the fields the pins, the
    list, search and the first flight need (coordinates to 6 decimals); every other field of a site is in its
    depictions.json "meta" (tools/export_public.py), read when the site is opened; the unscored sites go whole to
    data/sites-more.json, fetched only for "More sites" or a link to one. The pack stops if a scored site has no meta.
  - inlines data/align.json (the saved nudges) into config.js, which the page already loads
  - moves every script, stylesheet, font and data index the page asks for by a fixed name into _/ under a content
    hash (_/maplibre-gl-5.6.0.3f9c1a2b7d.js), rewrites the page's references, and serves _/ as immutable: a returning
    visitor asks for nothing but the page itself until a file really changes
  - drops HTML comments from the page
  - inlines the 256 px globe (data/globe/world-256.webp) so the first frame of the map already has the whole Earth
  - writes _headers: _/ and the baked globe tiles under data/globe/ for a year; the site images under data/sites/ for a day, served stale for a week while they
    revalidate (their names are fixed, so they cannot be immutable); the page itself revalidates on every visit

esbuild: $ESBUILD, else esbuild on PATH, else the one wrangler installed in ../digitalgarden/node_modules, else npx.
"""
import base64
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

HASHED = [
    ("config.js", "js"),
    ("arrive.js", "js"),
    ("vendor/maplibre-gl-5.6.0.js", None),
    ("vendor/maplibre-gl-5.6.0.css", "css"),
    ("vendor/pmtiles-3.2.1.js", "js"),
    ("vendor/three-r128.min.js", None),
    ("data/sites-more.json", None),
    ("data/sites.json", None),
    ("data/catalog.json", None),
]
WORLD_THUMB = "data/globe/world-256.webp"
LEAN = ("id", "name", "aka", "place", "region", "kind", "lon", "lat", "size_m", "score", "oldest")
FONT_FAMILIES = {"Inter"}
KEEP_PLAIN = {"data/sites.json", "data/catalog.json"}

HEADERS = """\
# written by tools/pack_public.py
/_/*
  Cache-Control: public, max-age=31536000, immutable
/data/sites/*
  Cache-Control: public, max-age=86400, stale-while-revalidate=604800
/data/globe/*
  Cache-Control: public, max-age=31536000, immutable
/
  Cache-Control: no-cache
/index.html
  Cache-Control: no-cache
"""


def find_esbuild():
    for c in (os.environ.get("ESBUILD"), shutil.which("esbuild"),
              os.path.join(ROOT, "..", "digitalgarden", "node_modules", ".bin", "esbuild")):
        if c and os.path.exists(c):
            return [c]
    if shutil.which("npx"):
        return ["npx", "--yes", "esbuild@0.25.12"]
    sys.exit("pack: no esbuild (set ESBUILD, or npm i -g esbuild); --no-pack builds without it")


def minify(esbuild, code, loader):
    r = subprocess.run(esbuild + [f"--loader={loader}", "--minify", "--legal-comments=none", "--log-level=error"],
                       input=code.encode(), capture_output=True)
    if r.returncode:
        sys.exit(f"pack: esbuild failed on a {loader} block:\n{r.stderr.decode()}")
    return r.stdout.decode().strip()


def short_hash(data):
    return hashlib.sha256(data).hexdigest()[:10]


def hashed_name(rel, data):
    stem, ext = os.path.splitext(os.path.basename(rel))
    return f"_/{stem}.{short_hash(data)}{ext}"


def put(out, rel, data):
    p = os.path.join(out, rel)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "wb") as f:
        f.write(data)


def refs(page, rel):
    """the page's references to rel: a quoted, parenthesised or template-literal path (an optional ?query after it)"""
    return re.compile(r"(?<=[\"'(`])" + re.escape(rel) + r"(?=[\"'?)`])")


def _round(o, nd=7):
    """floats to nd decimals (7: about a centimetre in degrees): the corners were written with 15"""
    if isinstance(o, float):
        return round(o, nd)
    if isinstance(o, list):
        return [_round(x, nd) for x in o]
    if isinstance(o, dict):
        return {k: _round(v, nd) for k, v in o.items()}
    return o


def dump(o):
    return json.dumps(o, ensure_ascii=False, separators=(",", ":")).encode()


def lean(s):
    out = {k: s[k] for k in LEAN if s.get(k) is not None}
    out["lon"], out["lat"] = round(s["lon"], 6), round(s["lat"], 6)
    out["size_m"] = [round(v) for v in s["size_m"]]
    return out


def split_sites(out):
    """(boot index bytes, plain index bytes): the boot index holds the scored sites' LEAN fields; the unscored sites go
    whole to data/sites-more.json; every scored site must have a depictions.json with its "meta" (export_public.py)"""
    with open(os.path.join(out, "data", "sites.json"), "rb") as f:
        plain = f.read()
    sites = json.loads(plain)["sites"]
    boot = [s for s in sites if (s.get("score") or 0) > 0]
    more = [s for s in sites if not (s.get("score") or 0) > 0]
    no_meta = []
    for s in boot:
        p = os.path.join(out, "data", "sites", s["id"], "depictions.json")
        try:
            with open(p) as f:
                ok = isinstance(json.load(f).get("meta"), dict)
        except (OSError, ValueError):
            ok = False
        if not ok:
            no_meta.append(s["id"])
    if no_meta:
        sys.exit(f"pack: {len(no_meta)} scored sites have no depictions.json with meta (export_public.py writes it): {no_meta[:10]}")
    put(out, "data/sites-more.json", dump({"sites": _round(more)}))
    index = {"sites": [lean(s) for s in boot], "split": True}
    if more:
        index["more"] = True
    return dump(index), plain


def fonts_kept(css):
    blocks = re.findall(r"(?:/\*[^*]*\*/\s*)?@font-face\s*\{[^}]*\}", css)
    keep = [b for b in blocks
            for m in [re.search(r"font-family:\s*['\"]?([^'\";]+)['\"]?", b)] if m and m.group(1).strip() in FONT_FAMILIES]
    return "\n".join(keep)


def inline_align(out, cfg):
    p = os.path.join(out, "data", "align.json")
    with open(p) as f:
        align = json.load(f)
    os.remove(p)
    return cfg.rstrip("\n") + f"\nwindow.RESURFACE.align = {json.dumps(align, separators=(',', ':'))};\n"


def inline_world_thumb(out, page):
    path = os.path.join(out, WORLD_THUMB)
    with open(path, "rb") as f:
        uri = "data:image/webp;base64," + base64.b64encode(f.read()).decode()
    page, n = refs(page, WORLD_THUMB).subn(uri, page)
    if n != 1:
        sys.exit(f"pack: the page should name {WORLD_THUMB} exactly once, found {n}")
    os.remove(path)
    return page


def pack(out, esbuild=None):
    esbuild = esbuild or find_esbuild()
    page_path = os.path.join(out, "index.html")
    with open(page_path) as f:
        page = f.read()

    fonts_css_path = os.path.join(out, "vendor", "fonts.css")
    with open(fonts_css_path) as f:
        fonts_css = fonts_kept(f.read())
    font_names = {}
    for rel in sorted(set(re.findall(r"url\((fonts/[^)]+\.woff2)\)", fonts_css))):
        with open(os.path.join(out, "vendor", rel), "rb") as f:
            data = f.read()
        font_names["vendor/" + rel] = name = hashed_name(rel, data)
        put(out, name, data)
        fonts_css = fonts_css.replace(f"url({rel})", f"url({name})")
    link = '<link rel="stylesheet" href="vendor/fonts.css">'
    if page.count(link) != 1:
        sys.exit("pack: the page no longer links vendor/fonts.css exactly once")
    page = page.replace(link, "<style>" + minify(esbuild, fonts_css, "css") + "</style>")

    def block(tag, loader):
        def sub(m):
            return f"<{tag}>" + minify(esbuild, m.group(1), loader) + f"</{tag}>"
        return re.compile(rf"<{tag}>(.*?)</{tag}>", re.S), sub
    for tag, loader in (("script", "js"), ("style", "css")):
        rx, sub = block(tag, loader)
        page = rx.sub(sub, page)

    page = re.sub(r"<!--.*?-->\n?", "", page, flags=re.S)
    page = inline_world_thumb(out, page)

    names = dict(font_names)
    index, plain_sites = split_sites(out)
    for rel, loader in HASHED:
        p = os.path.join(out, rel)
        if not os.path.exists(p):
            sys.exit(f"pack: {rel} is missing from the copy")
        with open(p, "rb") as f:
            data = f.read()
        if rel == "config.js":
            data = inline_align(out, data.decode()).encode()
        if loader:
            data = minify(esbuild, data.decode(), loader).encode()
        if rel == "data/sites.json":
            data = index
        names[rel] = name = hashed_name(rel, data)
        put(out, name, data)
        if rel not in KEEP_PLAIN:
            os.remove(p)
    put(out, "data/sites.json", plain_sites)
    for rel, name in names.items():
        page, n = refs(page, rel).subn(name, page)
        if not n and rel not in font_names:
            sys.exit(f"pack: the page never names {rel}: update HASHED in tools/pack_public.py")
    os.remove(fonts_css_path)
    shutil.rmtree(os.path.join(out, "vendor", "fonts"))
    if not os.listdir(os.path.join(out, "vendor")):
        os.rmdir(os.path.join(out, "vendor"))
    left = [x for x in re.findall(r"""(?:src|href)=["']((?:vendor/|data/)[^"']+)["']""", page) if "${" not in x]
    if left:
        sys.exit(f"pack: the page still names unpacked files: {left}")

    with open(page_path, "w") as f:
        f.write(page)
    with open(os.path.join(out, "_headers"), "w") as f:
        f.write(HEADERS)
    return names


if __name__ == "__main__":
    out = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "dist", "public")
    for rel, name in pack(out).items():
        print(f"  {rel} -> {name}")
