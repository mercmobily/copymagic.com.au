# copymagic.com.au

The Copy Magic website, a static site served by GitHub Pages at https://copymagic.com.au.

- `site/` is the website. Each page is a folder with an `index.html`.
- Every push to `main` that changes `site/` publishes it ([workflow](.github/workflows/pages.yml)).

## Preview

```
python3 -m http.server -d site 8000
```

Then open http://localhost:8000.

## Check links

```
python3 -I tools/check_links.py
```

Lists any link, image, script or stylesheet in `site/` that points at a missing file.

## Forms

`tools/google_form.py` connects a form on the site (quote, contact) to a Google Form, so
its answers go there, and adds `tools/static/static-forms.js` to the pages that need it.
Run it with `--help` for usage.
