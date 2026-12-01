"""US bird's-eye-view staging, batch 4 (task 240, part of 236; GOAL.md point 5: artists' aerial and
bird's-eye views count as much as surveys): four more US cities from the LOC "Panoramic Maps"
collection (about 1,500 US bird's-eye views, 1847-1929, public domain; this machine cannot reach
loc.gov, so the files are fetched from their Wikimedia Commons mirrors - the 236b route, its lead
doc), each a NEW site of its own in this task's own staging files (one module + one staging file
set per batch, so 240 and 241 build in parallel): Denver first - the 1908 Birdseye View Publishing
Co. sheet looking south from the Twenty-Third Street Viaduct - then St. Paul (the 1906 Robert M.
Saint sheet), Minneapolis (the 1885 W. V. Herancourt / I. Monasch sheet) and Cleveland (the 1877
A. Ruger / Shober & Carqueville sheet): all four of the task's cities, one steepest
near-vertical whole-city view each (a city with no usable view would have got a lead-doc note
and the next candidate - none did). The tests are offline: a
socket-blocking fixture makes any network fetch fail loud, so the evidence check runs from the
stored fields only (200's fail-closed box). The negative control pins the trap the hand record
exists for: a staged row with a foreign place point (Venice) instead of the site's own point -
~8673 km away, a name-search-style resolution that record --live could store - must be reported
FAIL, never kept. The golden file (tests/golden/src_us_birdseye_batch4_sample.json) pins the staged
rows as a whole; it is regenerated only via the module's --golden flag for an intended change.
The check-staged test covers the merge states of the --check guards hermetically - pre-merge; the
236c first-row-wins merge already run (an already-merged row is a no-op); and a same-key different
row still failing loud - with the batch-4 new sites held by the site-level guards (a staged id/QID
held by a different site fails; this batch stages NO shared owner-named cities, so the staged ids
are new in every state: 236a's and 236b's read-only extras files hold none of them).
"""
import json
import os
import socket
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for d in (os.path.join(ROOT, "fit"), os.path.join(ROOT, "pipeline")):
    if d not in sys.path:
        sys.path.insert(0, d)
import evidence  # noqa: E402  fit/evidence.py
import src_us_birdseye_batch4  # noqa: E402  fit/src_us_birdseye_batch4.py, the module under test


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    """The check is offline by contract; make any network attempt in this module's tests fail loud."""
    def boom(*args, **kwargs):
        raise AssertionError(f"network access attempted: {args} {kwargs}")
    monkeypatch.setattr(socket, "socket", boom)
    monkeypatch.setattr(socket, "create_connection", boom)
    monkeypatch.setattr(socket, "getaddrinfo", boom)


def test_check_staged_files_join_and_pass(capsys):
    """src_us_birdseye_batch4 --check, offline: the staged files join (every file row names an
    existing or staged site - the batch-4 ids via this task's own extras file, never a QID on two
    sites, (site, title) unique, no clash with the canonical files.jsonl, classified rows 1:1,
    every new site has a picture) and every staged row PASSes the evidence check. The key list
    grows one entry per city landing (Denver first; all four now)."""
    code = src_us_birdseye_batch4.check_staged()
    out = capsys.readouterr().out
    assert code == 0, out
    assert "join:" not in out, f"join problems:\n{out}"
    n = len(src_us_birdseye_batch4._load(src_us_birdseye_batch4.FILES_BIRDS))
    assert f"evidence: {n} rows, {n} pass, 0 fail, 0 no-tie" in out, out
    for key in ("denver-q16554|File:Bird's eye view of Denver, Colorado, 1908. LOC 75693133.jpg",
                "st-paul-q28848|File:St. Paul, Minn. LOC 75694650.jpg",
                "minneapolis-q36091|File:Minneapolis, Minnesota. LOC 75694644.jpg",
                "cleveland-q37320|File:Birds eye view of Cleveland, Ohio 1877. LOC 73694507.jpg"):
        assert f"PASS caption_coords  {key}" in out, f"missing PASS line for {key}:\n{out}"


def test_check_staged_three_states(tmp_path, monkeypatch, capsys):
    """The 236c merge states of the --check guards, hermetically (temp copies of the canonical
    files, so the test holds whether or not 236c's live merge has run on this checkout): (a)
    staged rows ABSENT from the canonical files (the pre-merge state) - check 0, no join problems,
    evidence all PASS; (b) staged rows present with IDENTICAL content (the 236c first-row-wins
    merge has run) - check 0, no join problems: an already-merged row is a no-op; (c) the same
    (site, title) key held by a DIFFERENT row - still fails loud, naming exactly that problem and
    no other. This batch stages NO shared (owner-named) cities, so every staged id is NEW in every
    state: known_sites() is built from the real catalog/extras + 236a's + 236b's extras files and
    the temp web file, none holding a batch-4 id (236a's four owner cities and 236b's sixteen stay
    known as other sites, never colliding - the QID-unique guards are what make that true)."""
    staged_files = src_us_birdseye_batch4._load(src_us_birdseye_batch4.FILES_BIRDS)
    staged_sites = src_us_birdseye_batch4._load(src_us_birdseye_batch4.EXTRAS_BIRDS)
    skeys = {(r.get("site"), r.get("title")) for r in staged_files}
    sids = {s["id"] for s in staged_sites}

    def write(name, text):
        p = tmp_path / name
        p.write_text(text, encoding="utf-8")
        return str(p)

    files_pre = [json.dumps(r, ensure_ascii=False) for r in src_us_birdseye_batch4._load(src_us_birdseye_batch4.FILES_CANONICAL)
                 if (r.get("site"), r.get("title")) not in skeys]
    extras_pre = [json.dumps(r, ensure_ascii=False) for r in src_us_birdseye_batch4._load(src_us_birdseye_batch4.EXTRAS)
                  if r.get("id") not in sids]
    web = json.load(open(src_us_birdseye_batch4.WEB_SITES, encoding="utf-8"))
    monkeypatch.setattr(src_us_birdseye_batch4, "WEB_SITES",
                        write("sites.json", json.dumps(dict(web, sites=[s for s in web["sites"]
                                                               if s.get("id") not in sids]),
                                                       ensure_ascii=False)))
    sites = tmp_path / "sites.jsonl"
    sites.write_text(open(src_us_birdseye_batch4.SITES_JSONL, encoding="utf-8").read(), encoding="utf-8")
    monkeypatch.setattr(src_us_birdseye_batch4, "SITES_JSONL", str(sites))

    def point(files_rows, extras_rows):
        monkeypatch.setattr(src_us_birdseye_batch4, "FILES_CANONICAL",
                            write("files.jsonl", "\n".join(files_rows) + "\n"))
        monkeypatch.setattr(src_us_birdseye_batch4, "EXTRAS", write("extras.jsonl", "\n".join(extras_rows) + "\n"))

    staged_file_lines = [json.dumps(r, ensure_ascii=False) for r in staged_files]
    staged_site_lines = [json.dumps(s, ensure_ascii=False) for s in staged_sites]
    evidence_line = f"evidence: {len(staged_files)} rows, {len(staged_files)} pass, 0 fail, 0 no-tie"

    point(files_pre, extras_pre)
    code = src_us_birdseye_batch4.check_staged()
    out = capsys.readouterr().out
    assert code == 0, out
    assert "join:" not in out, out
    assert evidence_line in out, out

    point(files_pre + staged_file_lines, extras_pre + staged_site_lines)
    code = src_us_birdseye_batch4.check_staged()
    out = capsys.readouterr().out
    assert code == 0, out
    assert "join:" not in out, out
    assert evidence_line in out, out

    victim = staged_files[0]
    k = (victim["site"], victim["title"])
    other = dict(victim, name="a different row holds this key")
    lines = [json.dumps(other, ensure_ascii=False) if (r.get("site"), r.get("title")) == k
             else json.dumps(r, ensure_ascii=False) for r in staged_files]
    point(files_pre + lines, extras_pre + staged_site_lines)
    code = src_us_birdseye_batch4.check_staged()
    out = capsys.readouterr().out
    assert code == 1, out
    join = [l for l in out.splitlines() if l.startswith("join:")]
    assert join == [f"join: staged title already in the canonical files.jsonl: {k}"], join
    assert evidence_line in out, out


def test_sites_table_and_staged_rows():
    """The hand-checked tables and the staged rows are exactly them: batch 4 stages NO shared
    (owner-named) cities - 236a's four owner cities are tied to their 236a site ids by 236b's
    module (its tests) - so this task's extras file has NO owner-city rows at all: it is EXACTLY
    the SITES set, one new site per city (all four: denver-q16554, st-paul-q28848,
    minneapolis-q36091 and cleveland-q37320, region "United States", kind "town", aerial_ok
    true) and one steepest view each; the staged file rows are exactly the module's source rows:
    the Denver 1908, St. Paul 1906, Minneapolis 1885 and Cleveland 1877 picks' page dates match
    the drawings (no Zwolle-style swap needed), and every row's evidence point is the
    site's own point (the city's verified P625) with the short caption name."""
    assert {qid: s["id"] for qid, s in src_us_birdseye_batch4.SITES.items()} == {
        "Q16554": "denver-q16554", "Q28848": "st-paul-q28848", "Q36091": "minneapolis-q36091",
        "Q37320": "cleveland-q37320"}
    for s in src_us_birdseye_batch4.SITES.values():
        assert s["region"] == "United States" and s["kind"] == "town" and s["named"]
        assert s["note"]
    extras = src_us_birdseye_batch4._load(src_us_birdseye_batch4.EXTRAS_BIRDS)
    assert {s["id"]: s["qid"] for s in extras} == {
        s["id"]: qid for qid, s in src_us_birdseye_batch4.SITES.items()}
    assert all(s["region"] == "United States" and s["kind"] == "town" and s["aerial_ok"] is True
               for s in extras)

    files = src_us_birdseye_batch4._load(src_us_birdseye_batch4.FILES_BIRDS)
    want = {(r[0], r[1]) for src in src_us_birdseye_batch4.SOURCES.values() for r in src["rows"]}
    assert {(r["title"], r["qid"]) for r in files} == want
    assert len(files) == len(src_us_birdseye_batch4.SITES)
    years = {"File:Bird's eye view of Denver, Colorado, 1908. LOC 75693133.jpg": 1908,
             "File:St. Paul, Minn. LOC 75694650.jpg": 1906,
             "File:Minneapolis, Minnesota. LOC 75694644.jpg": 1885,
             "File:Birds eye view of Cleveland, Ohio 1877. LOC 73694507.jpg": 1877}
    points = {"denver-q16554": (-104.984722, 39.739167),
              "st-paul-q28848": (-93.093611, 44.944167),
              "minneapolis-q36091": (-93.26916666666666, 44.981944444444444),
              "cleveland-q37320": (-81.69472222222223, 41.49916666666667)}
    named_by_qid = {"Q16554": "Denver", "Q28848": "St. Paul", "Q36091": "Minneapolis",
                    "Q37320": "Cleveland"}
    for r in files:
        assert r["year"] == years[r["title"]]
        assert r["site"] in points and r["qid"] in named_by_qid
        assert r.get("evidence") and r["evidence"]["kind"] == "caption_coords"
        assert r["evidence"]["named_place"] == named_by_qid[r["qid"]]
        assert (r["evidence"]["site_lon"], r["evidence"]["site_lat"]) == points[r["site"]]
        assert (r["evidence"]["place_lon"], r["evidence"]["place_lat"]) == points[r["site"]]
        assert r["evidence"]["dist_m"] == 0.0
        assert r["license"] == "Public domain"
    denver = next(r for r in files
                  if r["title"] == "File:Bird's eye view of Denver, Colorado, 1908. LOC 75693133.jpg")
    assert denver["date"] == "1908" and "date_commons" not in denver
    st_paul = next(r for r in files
                   if r["title"] == "File:St. Paul, Minn. LOC 75694650.jpg")
    assert st_paul["date"] == "1906" and "date_commons" not in st_paul
    minneapolis = next(r for r in files
                       if r["title"] == "File:Minneapolis, Minnesota. LOC 75694644.jpg")
    assert minneapolis["date"] == "1885" and "date_commons" not in minneapolis
    cleveland = next(r for r in files
                     if r["title"] == "File:Birds eye view of Cleveland, Ohio 1877. LOC 73694507.jpg")
    assert cleveland["date"] == "1877" and "date_commons" not in cleveland


def test_evidence_offline_and_negative_control(tmp_path):
    """fit/evidence.py's check over the staged rows, offline: exit 0, zero FAIL, every row PASS
    caption_coords. The negative control (never written into the staged files) is reported FAIL:
    the Denver row with the Venice point instead of the site's own point - ~8673 km away, a
    name-search-style resolution a live record could store - fails both the stored-distance
    reproduction and the 50 km tolerance (200's fails-closed box)."""
    code, text = evidence.check(src_us_birdseye_batch4.FILES_BIRDS, src_us_birdseye_batch4.NO_BOOKS,
                                catalog=src_us_birdseye_batch4.EXTRAS_BIRDS)
    assert code == 0, text
    n = len(src_us_birdseye_batch4._load(src_us_birdseye_batch4.FILES_BIRDS))
    assert f"evidence: {n} rows, {n} pass, 0 fail, 0 no-tie" in text, text

    denver = src_us_birdseye_batch4._load(src_us_birdseye_batch4.FILES_BIRDS)[0]
    bad = dict(denver)
    bad["evidence"] = dict(denver["evidence"], place_lon=12.33, place_lat=45.44, dist_m=0.0)
    f = tmp_path / "bad_denver.jsonl"
    f.write_text(json.dumps(bad, ensure_ascii=False) + "\n", encoding="utf-8")
    code, text = evidence.check(str(f), src_us_birdseye_batch4.NO_BOOKS,
                                catalog=src_us_birdseye_batch4.EXTRAS_BIRDS)
    assert code == 1, text
    line = next(l for l in text.splitlines() if l.startswith("FAIL"))
    assert "denver-q16554" in line and "does not reproduce (8673157 m)" in line, line
    assert "evidence: 1 rows, 0 pass, 1 fail, 0 no-tie" in text, text
    assert denver["evidence"]["place_lon"] == -104.984722


def test_golden_sample_matches_staged_rows():
    """tests/golden/src_us_birdseye_batch4_sample.json (written by the module's --golden, keys
    sorted, checked/date_commons normalized) is the staged rows exactly - the pin the staging
    files are final against."""
    golden = json.load(open(os.path.join(ROOT, "tests", "golden", "src_us_birdseye_batch4_sample.json"),
                            encoding="utf-8"))
    want = {"extras": src_us_birdseye_batch4._norm(src_us_birdseye_batch4._load(src_us_birdseye_batch4.EXTRAS_BIRDS)),
            "files": src_us_birdseye_batch4._norm(src_us_birdseye_batch4._load(src_us_birdseye_batch4.FILES_BIRDS)),
            "classified": src_us_birdseye_batch4._norm(
                src_us_birdseye_batch4._load(src_us_birdseye_batch4.CLASSIFIED_BIRDS))}
    assert golden == want, "the staged rows differ from the golden sample - an intended change needs --golden"
