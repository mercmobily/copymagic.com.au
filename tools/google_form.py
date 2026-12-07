#!/usr/bin/env python3
"""Connect the site's forms to Google Forms.

Reads a Google Form's public page, matches its questions to a site form's fields by label
(Name, Email, Products, Message, ...), records the pairing in tools/forms.json and applies
it to the pages in site/: each page with a connected form gets a config block and
/static-forms.js (tools/static/static-forms.js).

Needs: pip install requests beautifulsoup4

Usage:
  python3 -I tools/google_form.py --list
      show the site's forms, their ids and fields
  python3 -I tools/google_form.py FORM_ID GOOGLE_FORM_URL [--success "Thanks!"] [--map field=Question ...]
      FORM_ID: the form id from --list (e.g. 30b0851)
      GOOGLE_FORM_URL: the form's share link (forms.gle/... or .../viewform)
      --map: pair a field with a question whose title doesn't match its label
  python3 -I tools/google_form.py --apply
      re-apply tools/forms.json to site/ (after editing it by hand)
"""
import argparse
import json
import re
import sys
from pathlib import Path

import requests
from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parent.parent
SITE = ROOT / "site"
CONFIG = ROOT / "tools" / "forms.json"
FORMS_JS = ROOT / "tools" / "static" / "static-forms.js"
FORM_ID = re.compile(r'name="form_id" value="([^"]+)"')
BLOCK = re.compile(r'<script id="static-forms-config" type="application/json">.*?</script>\n'
                   r'<script src="/static-forms\.js" defer></script>\n', re.S)


def load_config():
    return json.loads(CONFIG.read_text()) if CONFIG.exists() else {}


def apply(site=SITE, config=None):
    """Write each page's form config block (or remove it when none of its forms is connected)."""
    config = load_config() if config is None else config
    changed = 0
    for f in sorted(site.rglob("*.html")):
        text = f.read_text("utf-8")
        ids = set(FORM_ID.findall(text))
        if not ids and not BLOCK.search(text):
            continue
        cfg = {i: {k: config[i][k] for k in ("action", "fields", "success") if k in config[i]}
               for i in sorted(ids) if i in config}
        new = BLOCK.sub("", text)
        if cfg:
            block = ('<script id="static-forms-config" type="application/json">'
                     + json.dumps({"forms": cfg}).replace("</", "<\\/")
                     + '</script>\n<script src="/static-forms.js" defer></script>\n')
            i = new.rfind("</body>")
            new = new[:i] + block + new[i:]
        if new != text:
            f.write_text(new, "utf-8")
            changed += 1
    js = site / "static-forms.js"
    if config:
        js.write_bytes(FORMS_JS.read_bytes())
    elif js.exists():
        js.unlink()
    return changed


def site_forms():
    """{form_id: {"name", "page", "fields": {field: label}}} from the pages in site/."""
    out = {}
    for f in sorted(SITE.rglob("index.html")):
        soup = BeautifulSoup(f.read_text("utf-8"), "html.parser")
        for form in soup.select("form.elementor-form"):
            fid = form.find("input", attrs={"name": "form_id"})["value"]
            fields = {}
            for grp in form.select(".elementor-field-group"):
                inp = grp.find(["input", "textarea", "select"], attrs={"name": re.compile(r"^form_fields\[")})
                if not inp:
                    continue
                name = re.match(r"form_fields\[(.+)\]", inp["name"]).group(1)
                label = grp.find("label")
                fields[name] = {"label": label.get_text(strip=True) if label else name,
                                "type": inp.get("type") or inp.name, "required": inp.has_attr("required")}
            folder = f.parent.relative_to(SITE).as_posix()
            out[fid] = {"name": form.get("name"), "page": "/" if folder == "." else f"/{folder}/", "fields": fields}
    return out


def google_questions(url):
    r = requests.get(url, timeout=60, headers={"User-Agent": "Mozilla/5.0"})
    r.raise_for_status()
    m = re.search(r"FB_PUBLIC_LOAD_DATA_\s*=\s*(\[.*?\]);\s*</script>", r.text, re.S)
    if not m:
        sys.exit("That page has no public form data. Use the form's share link (Send > link), "
                 "and make sure it doesn't require signing in.")
    data = json.loads(m.group(1))
    questions = []
    for item in data[1][1] or []:
        if len(item) > 4 and item[4]:
            questions.append({"title": item[1] or "", "entry": f"entry.{item[4][0][0]}", "required": bool(item[4][0][2])})
    action = re.sub(r"/viewform.*$", "/formResponse", r.url.split("?")[0])
    return action, questions, data[3] if len(data) > 3 else ""


def norm(s):
    return re.sub(r"[^a-z0-9]+", " ", (s or "").lower()).strip()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("form_id", nargs="?")
    ap.add_argument("url", nargs="?")
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--success", help="success message (default: 'Your submission was successful.')")
    ap.add_argument("--map", nargs="*", default=[], help="field=Question title")
    a = ap.parse_args()

    if a.apply:
        print(f"updated {apply()} pages from {CONFIG}")
        return
    forms = site_forms()
    if a.list or not (a.form_id and a.url):
        for fid, f in forms.items():
            print(f"{fid}  '{f['name']}' on {f['page']}")
            for name, info in f["fields"].items():
                print(f"    {name:16} {info['label']!r} ({info['type']}{', required' if info['required'] else ''})")
        return
    if a.form_id not in forms:
        sys.exit(f"Unknown form id {a.form_id}; see --list")

    action, questions, title = google_questions(a.url)
    print(f"Google Form '{title}': {len(questions)} questions -> {action}")
    manual = dict(m.split("=", 1) for m in a.map)
    fields, used = {}, set()
    for name, info in forms[a.form_id]["fields"].items():
        if info["type"] == "file":
            print(f"  {name:16} {info['label']!r}: file uploads can't be sent to Google Forms; skipped")
            continue
        want = norm(manual.get(name, info["label"]))
        q = next((q for q in questions if q["entry"] not in used and norm(q["title"]) == want), None) \
            or next((q for q in questions if q["entry"] not in used and norm(q["title"]).startswith(want)), None)
        if q:
            fields[name] = q["entry"]
            used.add(q["entry"])
            print(f"  {name:16} {info['label']!r} -> {q['title']!r} ({q['entry']})")
        else:
            print(f"  {name:16} {info['label']!r} -> NO MATCHING QUESTION (use --map {name}=\"Question title\")")
    for q in questions:
        if q["entry"] not in used:
            print(f"  unused Google question {q['title']!r}{' (REQUIRED: submissions will fail)' if q['required'] else ''}")

    config = load_config()
    config[a.form_id] = {"form": forms[a.form_id]["name"], "page": forms[a.form_id]["page"],
                         "google_form": a.url, "action": action, "fields": fields}
    if a.success:
        config[a.form_id]["success"] = a.success
    CONFIG.write_text(json.dumps(config, indent=2) + "\n")
    print(f"saved to {CONFIG}; updated {apply(config=config)} pages in {SITE}")


if __name__ == "__main__":
    main()
