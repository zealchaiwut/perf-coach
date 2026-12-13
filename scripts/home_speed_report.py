#!/usr/bin/env python
"""Home v4 speed report (#2155). Static sizes always; server timings need a running server + session.

Usage: .venv/bin/python scripts/home_speed_report.py [--base http://127.0.0.1:9001 --cookie 'session=...']
Prints JS/CSS sizes vs budget (30 KB JS minified-equivalent, 15 KB CSS) and, when --base is given,
cold / snapshot / warm (ETag 304) timings and gzipped payload size of GET /api/home/revamp.
First paint / time-to-data need a browser (Playwright) and are measured by the operator on dev data.
"""
import argparse, glob, gzip, time, urllib.request

def sizes():
    css = b"".join(open(f, "rb").read() for f in sorted(glob.glob("frontend/css/home-v4*.css")))
    js = b"".join(open(f, "rb").read() for f in sorted(glob.glob("frontend/js/home-v4*.js")))
    print(f"Home CSS: {len(css)} B (budget 15360) gz={len(gzip.compress(css))}")
    print(f"Home JS : {len(js)} B unminified (budget 30720 MINIFIED; no minifier here - run esbuild --minify to confirm) gz={len(gzip.compress(js))}")
    return len(css) < 15360

def timings(base, cookie):
    url = base.rstrip("/") + "/api/home/revamp"
    hdr = {"Cookie": cookie} if cookie else {}
    t = time.perf_counter(); r = urllib.request.urlopen(urllib.request.Request(url, headers=hdr)); body = r.read()
    print(f"first request: {(time.perf_counter()-t)*1000:.0f} ms, {len(body)} B, gz={len(gzip.compress(body))}")
    etag = r.headers.get("ETag")
    t = time.perf_counter()
    try:
        urllib.request.urlopen(urllib.request.Request(url, headers={**hdr, "If-None-Match": etag}))
    except urllib.error.HTTPError as e:
        print(f"conditional (304={e.code==304}): {(time.perf_counter()-t)*1000:.0f} ms")

if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--base"); ap.add_argument("--cookie")
    a = ap.parse_args(); ok = sizes()
    if a.base: timings(a.base, a.cookie)
    raise SystemExit(0 if ok else 1)
