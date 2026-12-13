"""Serve Resurface (codename ancient-works) from this Mac: the page and its data from web/, a small JSON document store, and live
LiDAR relief tiles.

usage: .venv/bin/python server/serve.py [--lan] [--port 8642] [--allow 10.0.0.0/16 ...]
   (the normal run is /Users/ethan/code/projects/ancient-works/.venv/bin/python server/serve.py --lan)

  default   listens on 127.0.0.1 only
  --lan     listens on every interface so a phone on the home Wi-Fi can open it; requests from addresses
            outside --allow (default: loopback + 10.0.0.0/16, the home VLANs) are refused outright, so the
            site stays closed on other networks the Mac joins

Document store (replaces the claude.ai artifact database the page used before):
  GET    /api/db/<collection>          -> {"docs": [{"id": ..., "data": {...}}, ...]}
  GET    /api/db/<collection>/<doc>    -> the document, or 404
  PUT    /api/db/<collection>/<doc>    -> replace the document (JSON object body)
  DELETE /api/db/<collection>/<doc>
Documents live in data/db/<collection>/<doc>.json. A save to "platefits" (the plate-fitting tool) runs
the one-site line (tools/site_done.py) for that site in a background thread: the drawing lands as an
overlay on the map, the site's square is recoloured and its review item is resolved - without any other
step (task 305). A delete runs the old all-fits sweep (pipeline/plan_fit.py), so a deleted overlay leaves
the map. A save through the page is the owner's act, so PUTs to platefits are stamped "by": "hand"
(task 303 provenance): the batches and scripts stamp "by": "agent" in the file themselves, and a document
without a mark is agent.

Relief tiles (server/relief_tiles.py; needs numpy/scipy/PIL, i.e. the venv python):
  GET    /tiles/relief/<z>/<x>/<y>.webp -> z 12-17; transparent outside LiDAR coverage; 503 while a DEM
                                          service is failing. DEMs and PNGs are cached in data/tilecache/.
Old book pages for the plate-fitting tool:
  GET    /books/<ia>/n<N>.jpg           -> data/raw/books/<ia>/full/n<N>.jpg (pipeline/books.py full)
  GET    /media/commons/<site>/<h>.jpg  -> data/raw/commons/<site>/<h>.jpg (pipeline/commons.py thumbs)
Pages, scripts, styles, JSON and SVG go out gzipped to a browser that asks for it (Accept-Encoding: gzip); a client
that does not ask gets the plain file.
The rest is stdlib only, so the system python3 still runs the site; tiles then answer 404.
"""
import argparse
import email.utils
import gzip
import ipaddress
import json
import os
import re
import select
import shutil
import socket
import sys
import tempfile
import threading
from collections import OrderedDict
from http import HTTPStatus
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WEB = os.path.join(ROOT, "web")
DB = os.path.join(ROOT, "data", "db")
SEG = re.compile(r"^[A-Za-z0-9_][A-Za-z0-9_.\-]{0,199}$")
TILE = re.compile(r"^/tiles/relief/(\d{1,2})/(\d{1,6})/(\d{1,6})\.webp$")
BOOK = re.compile(r"^/books/([A-Za-z0-9_.\-]{1,80})/(n\d{1,5}\.jpg)$")
COMMONS = re.compile(r"^/media/commons/([a-z0-9_\-]{1,120})/([0-9a-f]{16}\.jpg)$")
RELIEF = None
MAX_BODY = 1 << 20
GZIP_TYPES = (".html", ".js", ".css", ".json", ".svg")
GZIP_KEEP = 64
ACCEPTS_GZIP = re.compile(r"(?:^|,)\s*gzip\s*(?:;\s*q=(?!0(?:\.0*)?\s*(?:,|$))[\d.]+\s*)?(?:,|$)")
_gzipped = OrderedDict()
_gzip_lock = threading.Lock()
for _d in ("fit", "tools", "pipeline"):
    _p = os.path.join(ROOT, _d)
    if os.path.isdir(_p) and _p not in sys.path:
        sys.path.insert(0, _p)


def read_json(path):
    with open(path) as f:
        return json.load(f)


def gzipped(path, st):
    key = (path, st.st_mtime_ns, st.st_size)
    with _gzip_lock:
        if key in _gzipped:
            _gzipped.move_to_end(key)
            return _gzipped[key]
    with open(path, "rb") as f:
        body = gzip.compress(f.read(), compresslevel=6, mtime=0)
    with _gzip_lock:
        _gzipped[key] = body
        while len(_gzipped) > GZIP_KEEP:
            _gzipped.popitem(last=False)
    return body


class Handler(SimpleHTTPRequestHandler):
    allow = []
    protocol_version = "HTTP/1.1"
    timeout = 30

    def __init__(self, *a, **kw):
        super().__init__(*a, directory=WEB, **kw)

    def allowed(self):
        ip = ipaddress.ip_address(self.client_address[0])
        if ip.version == 6 and ip.ipv4_mapped:
            ip = ip.ipv4_mapped
        return any(ip in net for net in self.allow)

    def refuse(self):
        self.send_error(HTTPStatus.FORBIDDEN, "not on the home network")

    def end_headers(self):
        path = self.path.split("?")[0]
        if path in ("/", "/index.html") or path.endswith(".json"):
            self.send_header("Cache-Control", "no-cache")
        elif path.startswith(("/data/", "/vendor/")):
            self.send_header("Cache-Control", "max-age=3600")
        super().end_headers()

    def do_GET(self):
        if not self.allowed():
            return self.refuse()
        if self.path.startswith("/api/"):
            return self.api("GET")
        if self.path.startswith("/tiles/"):
            return self.tile()
        if self.path.startswith("/books/") or self.path.startswith("/media/commons/"):
            return self.book_page()
        if self.send_gzipped():
            return
        super().do_GET()

    def send_gzipped(self):
        if not ACCEPTS_GZIP.search(self.headers.get("Accept-Encoding", "")):
            return False
        path = self.translate_path(self.path)
        if os.path.isdir(path):
            if not self.path.split("?")[0].endswith("/"):
                return False
            path = os.path.join(path, "index.html")
        if not path.endswith(GZIP_TYPES) or not os.path.isfile(path):
            return False
        st = os.stat(path)
        last = email.utils.formatdate(st.st_mtime, usegmt=True)
        if self.headers.get("If-Modified-Since") == last:
            self.send_response(HTTPStatus.NOT_MODIFIED)
            self.send_header("Last-Modified", last)
            self.send_header("Vary", "Accept-Encoding")
            self.end_headers()
            return True
        body = gzipped(path, st)
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", self.guess_type(path))
        self.send_header("Content-Encoding", "gzip")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Last-Modified", last)
        self.send_header("Vary", "Accept-Encoding")
        self.end_headers()
        try:
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            self.close_connection = True
        return True

    def do_HEAD(self):
        if not self.allowed():
            return self.refuse()
        super().do_HEAD()

    def do_PUT(self):
        if not self.allowed():
            return self.refuse()
        self.api("PUT")

    def do_DELETE(self):
        if not self.allowed():
            return self.refuse()
        self.api("DELETE")

    def book_page(self):
        p = self.path.split("?")[0]
        m = BOOK.match(p)
        path = m and os.path.join(ROOT, "data", "raw", "books", m.group(1), "full", m.group(2))
        if not m:
            m = COMMONS.match(p)
            path = m and os.path.join(ROOT, "data", "raw", "commons", m.group(1), m.group(2))
        if not path or ".." in m.group(1) or not os.path.isfile(path):
            return self.send_error(HTTPStatus.NOT_FOUND)
        with open(path, "rb") as f:
            self.send_response(200)
            self.send_header("Content-Type", "image/jpeg")
            self.send_header("Content-Length", str(os.fstat(f.fileno()).st_size))
            self.send_header("Cache-Control", "max-age=86400")
            self.end_headers()
            try:
                shutil.copyfileobj(f, self.wfile)
            except (BrokenPipeError, ConnectionResetError):
                self.close_connection = True

    def tile(self):
        m = TILE.match(self.path.split("?")[0])
        if not m or RELIEF is None:
            return self.send_error(HTTPStatus.NOT_FOUND)
        try:
            body = RELIEF.tile(*map(int, m.groups()), alive=self.client_waiting)
        except ValueError:
            return self.send_error(HTTPStatus.NOT_FOUND)
        except RELIEF.Cancelled:
            self.close_connection = True
            return
        except RELIEF.Unavailable:
            self.send_response(HTTPStatus.SERVICE_UNAVAILABLE)
            self.send_header("Retry-After", str(RELIEF.RETRY_AFTER_S))
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", "0")
            super().end_headers()
            return
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", "image/webp")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "max-age=86400")
        super().end_headers()
        try:
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            self.close_connection = True

    def client_waiting(self):
        """False once the browser has closed this connection (MapLibre aborts tiles that left the view)."""
        try:
            ready, _, _ = select.select([self.connection], [], [], 0)
            return not ready or self.connection.recv(1, socket.MSG_PEEK) != b""
        except OSError:
            return False

    def reply(self, code, obj=None):
        body = json.dumps(obj if obj is not None else {}).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        if code >= 400 and self.command == "PUT":
            self.close_connection = True
            self.send_header("Connection", "close")
        super().end_headers()
        try:
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            self.close_connection = True

    def api(self, method):
        parts = self.path.split("?")[0].strip("/").split("/")
        if len(parts) not in (3, 4) or parts[:2] != ["api", "db"] or not all(SEG.match(p) for p in parts[2:]):
            return self.reply(404, {"error": "unknown path"})
        coll = os.path.join(DB, parts[2])
        if len(parts) == 3:
            if method != "GET":
                return self.reply(405, {"error": "collections are read-only"})
            docs = []
            if os.path.isdir(coll):
                for f in sorted(os.listdir(coll)):
                    if f.endswith(".json"):
                        try:
                            docs.append({"id": f[:-5], "data": read_json(os.path.join(coll, f))})
                        except (OSError, ValueError):
                            pass
            return self.reply(200, {"docs": docs})
        path = os.path.join(coll, parts[3] + ".json")
        if method == "GET":
            if not os.path.exists(path):
                return self.reply(404, {"error": "no such document"})
            return self.reply(200, read_json(path))
        if method == "DELETE":
            old = None
            if os.path.exists(path):
                if parts[2] == "notthis":
                    try:
                        old = read_json(path)
                    except (OSError, ValueError):
                        old = None
                os.remove(path)
            if parts[2] == "notthis" and isinstance(old, dict):
                not_this(old.get("site"), old.get("plan"), False)
            after_write(parts[2])
            return self.reply(200, {"ok": True})
        try:
            n = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            return self.reply(400, {"error": "bad Content-Length"})
        if not 0 < n <= MAX_BODY:
            return self.reply(413, {"error": "body missing or over 1 MB"})
        try:
            data = json.loads(self.rfile.read(n))
        except ValueError:
            return self.reply(400, {"error": "body is not JSON"})
        if not isinstance(data, dict):
            return self.reply(400, {"error": "a document is a JSON object"})
        if parts[2] == "platefits":
            data["by"] = "hand"
        os.makedirs(coll, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=coll, suffix=".tmp")
        with os.fdopen(fd, "w") as f:
            json.dump(data, f, indent=1)
        os.replace(tmp, path)
        if parts[2] == "platefits":
            site = data.get("site") if isinstance(data.get("site"), str) and data.get("site") else parts[3].split(".")[0]
            after_write(parts[2], "line", site)
        elif parts[2] == "notthis":
            not_this(data.get("site"), data.get("plan"), True, data.get("title"))
        else:
            after_write(parts[2])
        return self.reply(200, {"ok": True})

    def log_message(self, fmt, *args):
        if fmt.startswith("Request timed out"):
            return
        path = getattr(self, "path", "")
        if path.startswith("/api/") or len(args) < 2 or str(args[1]) not in ("200", "304"):
            sys.stderr.write("%s %s\n" % (self.client_address[0], fmt % args))


_fit_wake = None
_fit_jobs = []
_fit_lock = threading.Lock()
_files_lock = threading.Lock()


NOT_THIS_WHY = "dropped by the owner on the page: the picture does not show this structure"


def not_this(site, plan, on, title=None):
    """The owner's "Not this structure" on the page (2026-10-13; db notthis/<site>.<plan>). On: the
    site's review-item candidate for the picture gets dropped: true (added when the item lacks it),
    which fit/matchfit.py already honours and tools/fit_queue.py leaves out; then review.json and
    fit_queue.json are rebuilt. Off (the doc deleted): an owner drop is lifted again; a drop the
    lead or a batch made is left alone. A tree without fit/ or tools/ writes nothing."""
    if not (isinstance(site, str) and site and isinstance(plan, str) and plan):
        return
    try:
        import review
        import fit_queue
    except BaseException as e:
        print(f"  not-this {site}.{plan}: unavailable in this tree ({e!r}); nothing written", flush=True)
        return
    with _files_lock:
        try:
            _, item = review._find_item(ROOT, site)
            cur = next((c for c in (item or {}).get("candidates") or [] if c.get("plan") == plan), None)
            if on:
                e = dict(cur or {"plan": plan, "title": title or plan})
                e.update(dropped=True, why=NOT_THIS_WHY)
            elif cur and cur.get("dropped") and cur.get("why") == NOT_THIS_WHY:
                e = {k: v for k, v in cur.items() if k not in ("dropped", "why")}
            else:
                e = None
            if e is not None:
                review.upsert_item(ROOT, site, [e])
            review.export(ROOT)
            fit_queue.main(["--root", ROOT])
            print(f"  not-this {site}.{plan}: {'dropped' if on else 'lifted'}", flush=True)
        except BaseException as ex:
            print(f"  not-this {site}.{plan} failed: {ex!r}", flush=True)


def _fit_line(site):
    """The one-site line for a saved fit (tools/site_done.py, run in this process): the site's fits
    sync to the map, its drawing count refreshes, its review item resolves. The saved document is
    by: hand (the store stamped it on the PUT), so its overlay is built with no check. Any other
    uncovered candidate is offered to the pretrained matcher first; what it does not fit lands in
    the item with the matcher's recorded reason - in the tests' socket-dead server process that
    reason is "no matcher on this machine". A tree without tools/ (a stripped test tree) writes
    no files at all."""
    try:
        import site_done
    except BaseException as e:
        print(f"  one-site line for {site}: unavailable in this tree ({e!r}); no files written", flush=True)
        return
    try:
        rc = site_done.main([site])
        print(f"  one-site line for {site}: finished (exit {rc})", flush=True)
    except BaseException as e:
        print(f"  one-site line for {site} failed: {e!r}", flush=True)


def _fit_sweep():
    """The all-fits sweep a delete still needs (pipeline/plan_fit.py main: it syncs every document and
    prunes the overlays a deleted document left behind). A tree without pipeline/ (a stripped test
    tree) writes no files at all."""
    try:
        import plan_fit
    except BaseException as e:
        print(f"  plan_fit sweep: unavailable in this tree ({e!r}); no files written", flush=True)
        return
    try:
        plan_fit.main([])
    except BaseException as e:
        print(f"  plan_fit failed: {e!r}", flush=True)


def _fit_worker():
    """One worker thread in this process drains a small job list on every wake: every PUT to platefits
    enqueues ("line", site) and every DELETE ("sweep"), so two saves while a line is busy both run.
    Why in-process: a subprocess launched from here sometimes started and silently did nothing
    (2026-10-10, twice, each time after the server had run a while); running it by hand always worked.
    The page polls depictions.json for the result."""
    while True:
        _fit_wake.wait()
        with _fit_lock:
            _fit_wake.clear()
            todo = list(_fit_jobs)
            _fit_jobs.clear()
        for kind, site in todo:
            with _files_lock:
                if kind == "line":
                    _fit_line(site)
                else:
                    _fit_sweep()


def after_write(coll, kind="sweep", site=None):
    """A write to the platefits store wakes the fit worker. A saved fit (PUT) runs the one-site line
    for that site (tools/site_done.py): the drawing lands on the map, the site's square is recoloured
    and its review item is resolved, without any other step. A delete keeps the old all-fits sweep
    (pipeline/plan_fit.py), so a deleted overlay leaves the map. The worker is created on the first
    platefits write; an identical pending job is coalesced (the file on disk is the state the run
    reads). The page is never blocked: this only enqueues and wakes."""
    global _fit_wake
    if coll != "platefits":
        return
    if _fit_wake is None:
        with _fit_lock:
            if _fit_wake is None:
                _fit_wake = threading.Event()
                threading.Thread(target=_fit_worker, daemon=True, name="plan_fit").start()
    with _fit_lock:
        if (kind, site) not in _fit_jobs:
            _fit_jobs.append((kind, site))
    _fit_wake.set()


def lan_address():
    import socket
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.0.10.1", 53))
        return s.getsockname()[0]
    except OSError:
        return None
    finally:
        s.close()


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--lan", action="store_true", help="listen on the home network, not just this Mac")
    ap.add_argument("--port", type=int, default=8642)
    ap.add_argument("--allow", action="append", default=None, help="client network allowed with --lan")
    a = ap.parse_args()
    nets = ["127.0.0.0/8", "::1/128"] + ((a.allow or ["10.0.0.0/16"]) if a.lan else [])
    Handler.allow = [ipaddress.ip_network(n) for n in nets]
    host = "0.0.0.0" if a.lan else "127.0.0.1"
    global RELIEF
    try:
        import relief_tiles
        RELIEF = relief_tiles
    except ImportError as e:
        print(f"relief tiles off ({e.name or e} not importable); run with .venv/bin/python for the LiDAR relief layer",
              flush=True)
    srv = ThreadingHTTPServer((host, a.port), Handler)
    print(f"Resurface on http://{srv.server_address[0]}:{srv.server_address[1]}/", flush=True)
    if a.lan:
        ip = lan_address()
        print(f"  home network: http://{ip}:{srv.server_address[1]}/  (allowed clients: {', '.join(nets[2:])})", flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
