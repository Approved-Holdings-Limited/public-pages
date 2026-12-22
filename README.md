# approved-holdings.com

The public site of Approved Holdings Limited. Plain files, no build step, served by GitHub Pages from `main`.

- Pages: `index.html`, `privacy.html`, `404.html`. Look: `assets/site.css` (change the tokens at the top).
- The company's facts, and what must and must never appear: `site.json`.
- The rules a public page has to pass: `tools/check_site.py`. Run `python3 tools/check_site.py` before a pull request; it also runs on every pull request.
- A line nobody has confirmed is wrapped in `data-tbc`. It shows hatched, and the check refuses to publish it. Only the site's owner confirms a fact.
- `main` is the live site. Change it by pull request; the merge is the publish.

For another site: copy `tools/` and `.github/`, write its `site.json`, and the same rules apply.
