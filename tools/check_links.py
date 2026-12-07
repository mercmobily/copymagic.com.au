#!/usr/bin/env python3
"""Find same-site links and files in site/ that point at nothing.

Checks every page's links, images (including lazy-load and srcset variants), scripts,
stylesheets, inline-style and CSS url()s, slider button links and the sitemaps. Each
target must exist in site/ the way GitHub Pages would serve it. Run it after editing.

Usage: python3 -I tools/check_links.py [SITE_DIR]   (exit code 1 if anything is broken)
"""
import html
import re
import sys
from collections import defaultdict
from pathlib import Path
from urllib.parse import unquote, urljoin, urlsplit

ROOT = Path(__file__).resolve().parent.parent
DOMAIN = "copymagic.com.au"

ATTR = re.compile(r"""\s(?:href|src|action|poster|data-src|data-bg|data-lazy-src|data-lazyload|"""
                  r"""data-thumb|data-link)=(["'])(.*?)\1""", re.S | re.I)
OG = re.compile(r"""<meta\s[^>]*property=["'](?:og:url|og:image|og:image:secure_url)["'][^>]*content=(["'])(.*?)\1""", re.I)
SRCSET = re.compile(r"""\s(?:srcset|data-srcset|data-lazy-srcset)=(["'])(.*?)\1""", re.S | re.I)
CSS_URL = re.compile(r"""url\(\s*(['"]?)([^'")]+?)\1\s*\)""")
SLIDER_URL = re.compile(r"""a:simplelink;[^'"]*?url:([^;'"]+);""")
SITEMAP_LOC = re.compile(r"<(?:loc|image:loc)>([^<]+)</")


def target(ref, base):
    """Map a reference to a site path, or None when it isn't a same-site URL."""
    ref = html.unescape(ref.strip())
    if not ref or ref.startswith(("#", "mailto:", "tel:", "data:", "javascript:", "about:", "sms:")):
        return None
    u = urlsplit(urljoin(base, ref))
    if u.scheme not in ("http", "https") or u.netloc.lower().removeprefix("www.") != DOMAIN:
        return None
    return unquote(u.path) or "/"


def exists(site, path):
    f = site / path.lstrip("/")
    if path.endswith("/"):
        return (f / "index.html").is_file()
    return f.is_file() or (f / "index.html").is_file()


def refs_in(text, kind):
    text = text.replace("\\/", "/")  # JSON-escaped URLs inside inline scripts
    if kind == "html":
        for rx in (ATTR, OG):
            for m in rx.finditer(text):
                yield m.group(2)
        for m in SRCSET.finditer(text):
            for cand in m.group(2).split(","):
                if cand.strip():
                    yield cand.strip().split()[0]
        for m in SLIDER_URL.finditer(text):
            yield m.group(1)
    if kind in ("html", "css"):
        for m in CSS_URL.finditer(text):
            yield m.group(2)
    if kind == "xml":
        for m in SITEMAP_LOC.finditer(text):
            yield m.group(1)


def main():
    site = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "site"
    broken = defaultdict(set)
    checked = 0
    for f in sorted(site.rglob("*")):
        kind = {".html": "html", ".css": "css", ".xml": "xml"}.get(f.suffix.lower())
        if not kind or not f.is_file():
            continue
        rel = "/" + f.relative_to(site).as_posix()
        base = f"https://{DOMAIN}" + (rel[: -len("index.html")] if rel.endswith("/index.html") else rel)
        if rel == "/404.html":
            base = f"https://{DOMAIN}/"  # served at any path; only root-relative links work there
        for ref in refs_in(f.read_text("utf-8", "replace"), kind):
            path = target(ref, base)
            if path is None:
                continue
            checked += 1
            if not exists(site, path):
                broken[path].add(rel)
    print(f"checked {checked} same-site references in {site}")
    for path in sorted(broken):
        where = sorted(broken[path])
        print(f"  BROKEN {path}\n         from {', '.join(where[:4])}{' ...' if len(where) > 4 else ''}")
    print("all same-site references resolve" if not broken else f"{len(broken)} broken targets")
    return 1 if broken else 0


if __name__ == "__main__":
    sys.exit(main())
