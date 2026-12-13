"""Build the public, read-only copy of the site (resurface.ethanlawcorn.com) into dist/public/.

usage: .venv/bin/python tools/export_public.py [--out dist/public] [--no-pack] [--allow-partial --out /tmp/preview]

A deployable copy needs every built site: before anything is written, every site sites.json marks as built (a score,
overlays, a plate or a block) must have its depictions.json, plate and block files under web/data/sites/. When any is
missing the export stops with exit 1 and leaves the output alone (web/data/sites/ is mostly gitignored: a checkout
without the full tree from the build machine would otherwise ship a globe with only the few sites it has). After the
marker fields are recomputed from the copy, a scored-site count below the source's is also exit 1 and the copy is
removed. --allow-partial skips both checks for local previews and profiling, and only with an --out other than
dist/public (the folder wrangler deploys).

The LAN copy (server/serve.py) is the owner's: it writes fits, reviews and Finder marks. The public copy is static
files only, so it carries none of that:
  - the page and the local scripts it includes (arrive.js), vendor/
  - no owner tools: the owner.js, review.js, fitqueue.js and fitkit.js tags and the old-plan pane are cut from the page
    and the files are not copied (nor test.html); config.js sets public: true, which makes the page skip the Finder
    tab, plate/drawing nudges and the plan pictures (web/index.html PUBLIC)
  - no private data: web/data/scan, scans.json, amazon, fit_queue.json, review.json, plans.json, and nothing from
    data/ (db, raw, finder) is copied except the saved nudges below
  - data/globe: the baked Blue Marble tiles (tools/build_globe.py, run here; it fetches only what is missing)
  - only the site files the page draws: relief.jpg, block_h.png, block_top.jpg, imagery.jpg, the plate images, and
    every old map and drawing in depictions.json
  - data/align.json: the hand-saved plate and drawing nudges (data/db plates, depalign), read-only
  - each scored site's depictions.json also carries the site's detail fields under "meta" (summary, corners, block,
    plate, ...): the packed page boots from a lean index and reads them when the site is opened (tools/pack_public.py)
  - config.js comes from deploy/config.js (gitignored: the Esri key) with public: true added
  - no dev canvas (devkit.js and its tag): tuning happens on the local page, the live page carries none of it
  - then tools/pack_public.py: minified code, content-named files under _/ cached for a year, _headers
    (--no-pack leaves the copy readable, for debugging a build; never deploy it)

Every old map and drawing is published. The maps are 150+ years old (OS six-inch 1840s-1900s, Roy 1747-55, TMK 1850,
Cassini, Etat-major), so the works themselves are public domain, and a faithful scan of a public-domain 2D work adds no
new copyright (UK IPO guidance; EU DSM Directive art. 14, in force in NL/FR/DE). Each overlay keeps its source credit
in the site panel. Contrast the modern Esri aerial, which is copyrighted and served under its own key and terms.
"""
import argparse
import json
import os
import re
import shutil
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WEB = os.path.join(ROOT, "web")
sys.path.insert(0, os.path.join(ROOT, "pipeline"))
import build_site  # noqa: E402  (marks: the marker fields, recomputed from what the public copy shows)

SITE_FILES = ("relief.jpg", "block_h.png", "block_top.jpg", "imagery.jpg")
WEB_DATA = ("sites.json", "catalog.json")
DEFAULT_OUT = os.path.join(ROOT, "dist", "public")
OWNER_SCRIPTS = ("owner.js", "review.js", "fitqueue.js", "fitkit.js")
TEMP_ROOTS = ("/tmp", "/var/tmp", "/private/tmp", "/private/var/tmp")
EXPORT_MARKERS = (("index.html",), ("config.js", "_headers"))
LEAN = ("id", "name", "aka", "place", "region", "kind", "lon", "lat", "size_m", "score", "oldest")


def dep_files(d):
    out = [d.get("file"), d.get("ink")]
    ck = d.get("check")
    if isinstance(ck, dict):
        out += [ck.get("file"), ck.get("ink")]
    return [f for f in out if f]


def read_json(path):
    with open(path) as f:
        return json.load(f)


def copy(src, dst):
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    shutil.copy2(src, dst)


def scored(s):
    return (s.get("score") or 0) > 0


def claims_built(s):
    return scored(s) or (s.get("overlays") or 0) > 0 or bool(s.get("plate")) or bool(s.get("block"))


def site_gaps(s):
    d = os.path.join(WEB, "data", "sites", s["id"])
    gaps = []
    if ((s.get("overlays") or 0) > 0 or (s.get("drawings") or 0) > 0) and not os.path.exists(os.path.join(d, "depictions.json")):
        gaps.append("depictions.json")
    for part, keys in (("plate", ("ink", "paper")), ("block", ("height", "top"))):
        decl = s.get(part)
        if isinstance(decl, dict):
            gaps += [decl[k] for k in keys if decl.get(k) and not os.path.exists(os.path.join(d, decl[k]))]
    return gaps


def missing_sites(index):
    return {s["id"]: g for s in index["sites"] if claims_built(s) for g in [site_gaps(s)] if g}


def preflight(index):
    missing = missing_sites(index)
    if not missing:
        return None
    by_id = {s["id"]: s for s in index["sites"]}
    n_scored = sum(1 for s in index["sites"] if scored(s))
    miss_scored = [sid for sid in missing if scored(by_id[sid])]
    sample = ", ".join(f"{sid} ({' '.join(g[:2])})" for sid, g in list(missing.items())[:10])
    return (f"export_public: refusing to build: {len(miss_scored)} of {n_scored} scored sites are missing their built files "
            f"under web/data/sites/ ({len(missing)} sites in all, counting unscored LiDAR-only ones).\n"
            f"  first missing: {sample}\n"
            f"  A deployable export needs the full web/data/sites/ tree (it is gitignored: copy it from the build machine,\n"
            f"  e.g. the Mac or harnessvm). For a local preview only: --allow-partial --out /tmp/resurface-preview")


def meta_of(s):
    meta = {k: v for k, v in s.items() if k not in LEAN}
    if meta.get("corners"):
        meta["corners"] = [[round(x, 7) for x in p] for p in meta["corners"]]
    return meta


def write_meta(out, index):
    for s in index["sites"]:
        if not scored(s):
            continue
        p = os.path.join(out, "data", "sites", s["id"], "depictions.json")
        doc = {"depictions": []}
        if os.path.exists(p):
            with open(p) as f:
                doc = json.load(f)
        doc["meta"] = meta_of(s)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w") as f:
            json.dump(doc, f, ensure_ascii=False, separators=(",", ":"))


def strip_owner(page):
    page, n = re.subn(r'(?:<!--[^>]*-->\n)?<script src="devkit\.js"></script>\n?', "", page)
    if n != 1:
        sys.exit("the page no longer includes devkit.js exactly once: update the dev canvas strip in export_public.py")
    for name in OWNER_SCRIPTS:
        page, n = re.subn(rf'<script src="{re.escape(name)}"></script>\n?', "", page)
        if n != 1:
            sys.exit(f"the page no longer includes {name} exactly once: update OWNER_SCRIPTS in export_public.py")
    page, n = re.subn(r'<section class="fitpane"[^>]*>.*?</section>\n?', "", page, flags=re.S)
    if n != 1:
        sys.exit("the page no longer has the fitpane section exactly once: update strip_owner in export_public.py")
    left = [name for name in OWNER_SCRIPTS if name in page] + (['id="fitpane"'] if 'id="fitpane"' in page else [])
    if left:
        sys.exit(f"the stripped page still mentions {', '.join(left)}: update strip_owner in export_public.py")
    return page


def unsafe_out(out):
    for out_abs in dict.fromkeys((os.path.abspath(out), os.path.realpath(out))):
        if os.path.dirname(out_abs) == out_abs:
            return "the filesystem root"
        if out_abs == os.path.abspath(os.path.expanduser("~")):
            return "the home directory"
        if out_abs in TEMP_ROOTS or out_abs == os.path.abspath(tempfile.gettempdir()):
            return "a system temp directory"
        if os.path.commonpath([out_abs, ROOT]) == out_abs:
            return "the project root or one of its parents"
        if out_abs == os.path.join(ROOT, "dist"):
            return "dist/ itself (use a folder under it, e.g. dist/public)"
        if os.path.exists(os.path.join(out_abs, ".git")):
            return "a git checkout"
        if os.path.isdir(out_abs) and os.listdir(out_abs) and not all(
                any(os.path.isfile(os.path.join(out_abs, n)) for n in group) for group in EXPORT_MARKERS):
            return "a non-empty folder that is not an earlier export (no index.html with config.js or _headers)"
    return None


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", default=DEFAULT_OUT)
    ap.add_argument("--no-pack", action="store_true", help="skip tools/pack_public.py (readable copy; not for deploy)")
    ap.add_argument("--allow-partial", action="store_true",
                    help="build even when built sites are missing (local preview only; needs an --out other than dist/public)")
    ap.add_argument("--relief", default=os.environ.get("RESURFACE_RELIEF"),
                    help="URL of the relief index (tools/prerender_relief.py pack); none = no relief between sites")
    a = ap.parse_args(argv)
    out = a.out
    if a.allow_partial and os.path.abspath(out) == os.path.abspath(DEFAULT_OUT):
        print("export_public: --allow-partial never writes dist/public (wrangler deploys that folder): "
              "pass a preview folder, e.g. --out /tmp/resurface-preview", file=sys.stderr)
        return 1
    unsafe = unsafe_out(out)
    if unsafe:
        print(f"export_public: refusing --out {out}: it is {unsafe}, and the export deletes the folder first",
              file=sys.stderr)
        return 1
    cfg_src = os.path.join(ROOT, "deploy", "config.js")
    if not os.path.exists(cfg_src):
        sys.exit("deploy/config.js is missing (the Esri key): see web/index.html SAT_TILES")
    with open(os.path.join(WEB, "data", "sites.json")) as f:
        index = json.load(f)
    n_scored_src = sum(1 for s in index["sites"] if scored(s))
    problem = preflight(index)
    if problem and not a.allow_partial:
        print(problem, file=sys.stderr)
        return 1
    if problem:
        print(f"export_public: --allow-partial: building a PREVIEW with missing sites into {out}; never deploy it", file=sys.stderr)
    if os.path.exists(out):
        shutil.rmtree(out)
    os.makedirs(out)

    with open(os.path.join(WEB, "index.html")) as f:
        page = strip_owner(f.read())
    with open(os.path.join(out, "index.html"), "w") as f:
        f.write(page)
    for src in sorted(set(re.findall(r'<script src="([^":/]+\.js)"', page)) - {"config.js"}):
        copy(os.path.join(WEB, src), os.path.join(out, src))
    copy(os.path.join(WEB, "arrive.js"), os.path.join(out, "arrive.js"))
    shutil.copytree(os.path.join(WEB, "vendor"), os.path.join(out, "vendor"))
    with open(cfg_src) as f:
        cfg = f.read()
    with open(os.path.join(out, "config.js"), "w") as f:
        f.write(cfg.rstrip("\n") + "\nwindow.RESURFACE.public = true;\n")
        if a.relief:
            f.write(f"window.RESURFACE.reliefTiles = {json.dumps(a.relief)};\n")
    globe = os.path.join(WEB, "data", "globe")
    import build_globe  # noqa: E402  (tools/, next to this file)
    build_globe.main(["--out", globe])
    shutil.copytree(globe, os.path.join(out, "data", "globe"))
    for name in WEB_DATA:
        p = os.path.join(WEB, "data", name)
        if os.path.exists(p) and name != "sites.json":
            copy(p, os.path.join(out, "data", name))

    kept_deps, missing = 0, []
    for s in index["sites"]:
        sid = s["id"]
        src_dir = os.path.join(WEB, "data", "sites", sid)
        dst_dir = os.path.join(out, "data", "sites", sid)
        for name in SITE_FILES:
            if os.path.exists(os.path.join(src_dir, name)):
                copy(os.path.join(src_dir, name), os.path.join(dst_dir, name))
        plate = s.get("plate")
        if isinstance(plate, dict):
            for k in ("ink", "paper"):
                if plate.get(k):
                    p = os.path.join(src_dir, plate[k])
                    (copy(p, os.path.join(dst_dir, plate[k])) if os.path.exists(p) else missing.append(f"{sid}/{plate[k]}"))
        dj = os.path.join(src_dir, "depictions.json")
        if not os.path.exists(dj):
            continue
        with open(dj) as f:
            doc = json.load(f)
        keep = []
        for d in doc.get("depictions", []):
            for name in dep_files(d):
                p = os.path.join(src_dir, name)
                (copy(p, os.path.join(dst_dir, name)) if os.path.exists(p) else missing.append(f"{sid}/{name}"))
            keep.append(d)
        kept_deps += len(keep)
        doc["depictions"] = keep
        os.makedirs(dst_dir, exist_ok=True)
        with open(os.path.join(dst_dir, "depictions.json"), "w") as f:
            json.dump(doc, f, separators=(",", ":"))
    align = {}
    for coll in ("plates", "depalign"):
        d = os.path.join(ROOT, "data", "db", coll)
        align[coll] = {f[:-5]: read_json(os.path.join(d, f))
                       for f in sorted(os.listdir(d)) if f.endswith(".json")} if os.path.isdir(d) else {}
    with open(os.path.join(out, "data", "align.json"), "w") as f:
        json.dump(align, f, separators=(",", ":"))
    with tempfile.TemporaryDirectory() as tmp:
        os.makedirs(os.path.join(tmp, "web", "data"))
        os.symlink(os.path.join(out, "data", "sites"), os.path.join(tmp, "web", "data", "sites"))
        for s in index["sites"]:
            build_site.marks(s, root=tmp)
    n_scored_out = sum(1 for s in index["sites"] if scored(s))
    if n_scored_out < n_scored_src and not a.allow_partial:
        shutil.rmtree(out)
        print(f"export_public: the copy scores {n_scored_out} sites, the source {n_scored_src}: sites lost their overlays "
              f"on the way; removed {out}", file=sys.stderr)
        return 1
    write_meta(out, index)
    with open(os.path.join(out, "data", "sites.json"), "w") as f:
        json.dump(index, f, separators=(",", ":"))
    if not a.no_pack:
        import pack_public  # noqa: E402  (tools/, next to this file)
        pack_public.pack(out)

    n_files = sum(len(fs) for _, _, fs in os.walk(out))
    size = sum(os.path.getsize(os.path.join(r, f)) for r, _, fs in os.walk(out) for f in fs)
    big = [os.path.relpath(os.path.join(r, f), out) for r, _, fs in os.walk(out) for f in fs
           if os.path.getsize(os.path.join(r, f)) > 25 * 1024 * 1024]
    print(f"public copy: {out}")
    print(f"  sites {len(index['sites'])} ({n_scored_out} scored of {n_scored_src} in the source), depictions {kept_deps}")
    print(f"  files {n_files}, {size / 1e6:.0f} MB; over 25 MiB: {big or 'none'}")
    if missing:
        print(f"  MISSING source files ({len(missing)}): {missing[:10]}")
    return 1 if missing else 0


if __name__ == "__main__":
    sys.exit(main())
