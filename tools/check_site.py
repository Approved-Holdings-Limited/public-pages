#!/usr/bin/env python3
"""Refuse to publish a public site that is not fit to be public.

    python3 tools/check_site.py [site folder]        # every rule
    python3 tools/check_site.py --draft [folder]     # allow unconfirmed lines (data-tbc)

The rules are this file; the site's own facts are site.json beside the pages.
Standard library only, no network. Exit 0 = fit to publish, 1 = findings printed.
The same file checks any static site: copy tools/ and write that site's site.json.
"""
import json
import re
import sys
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urljoin, urlsplit


class Page(HTMLParser):
    def __init__(self):
        super().__init__()
        self.lang = self.title = self.description = self.canonical = None
        self.links, self.loads, self.tbc, self.ids, self.text = [], [], 0, set(), []
        self.inline = 0
        self._in = None

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "html":
            self.lang = a.get("lang")
        if tag in ("title", "script", "style"):
            self._in = tag
        if tag in ("script", "style") or "style" in a or any(k.startswith("on") for k in a):
            self.inline += 1
        if tag == "meta" and a.get("name") == "description":
            self.description = a.get("content")
        if tag == "link" and a.get("rel") == "canonical":
            self.canonical = a.get("href")
        if "data-tbc" in a:
            self.tbc += 1
        if a.get("id"):
            self.ids.add(a["id"])
        if tag == "a" and a.get("href"):
            self.links.append(a["href"])
        for key in ("src", "poster"):
            if a.get(key):
                self.loads.append(a[key])
        for candidate in re.split(r",\s+|(?<=\d[wx]),", a.get("srcset") or ""):  # "a.png 1x, b.png 2x"
            if candidate.strip(" ,\n\t"):
                self.loads.append(candidate.split()[0])
        if tag == "link" and a.get("href") and a.get("rel") != "canonical":
            self.loads.append(a["href"])
        if tag == "img" and "alt" not in a:
            self.loads.append("MISSING-ALT:" + a.get("src", ""))

    def handle_endtag(self, tag):
        if tag == self._in:
            self._in = None

    def handle_data(self, data):
        if self._in == "title":
            self.title = (self.title or "") + data
        elif self._in is None:
            self.text.append(data)


def local(domain: str, page: str, ref: str) -> tuple[str | None, str]:
    """The site's own file that ref reaches from page, and its #section; None if it is another site's."""
    url = urlsplit(urljoin(f"https://{domain}/{page}", ref))
    if url.scheme != "https" or url.netloc.lower() != domain:
        return None, ""
    path = unquote(url.path).lstrip("/")
    return (path + "index.html" if path == "" or path.endswith("/") else path), unquote(url.fragment)


def check(root: Path, draft: bool) -> list[str]:
    found = []
    facts = json.loads((root / "site.json").read_text())
    for name in facts["required_files"]:
        if not (root / name).is_file():
            found.append(f"{name}: missing")
    if (root / "CNAME").is_file() and (root / "CNAME").read_text().strip() != facts["domain"]:
        found.append("CNAME: does not match site.json's domain")

    sec = root / ".well-known/security.txt"
    if sec.is_file():
        m = re.search(r"^Expires:\s*(\S+)", sec.read_text(), re.M)
        if not m or datetime.fromisoformat(m.group(1).replace("Z", "+00:00")) < datetime.now(timezone.utc):
            found.append("security.txt: Expires is missing or in the past")

    pages = {}
    for path in sorted(root.rglob("*.html")):  # every folder: GitHub Pages publishes them all
        if ".git" in path.relative_to(root).parts:
            continue
        page = Page()
        page.feed(path.read_text(encoding="utf-8"))
        pages[path.relative_to(root).as_posix()] = page
    titles = {}
    for name, p in pages.items():
        text = re.sub(r"\s+", " ", " ".join(p.text))
        if p.lang is None:
            found.append(f"{name}: <html> has no lang")
        if not p.title or not p.description:
            found.append(f"{name}: needs a <title> and a meta description")
        titles.setdefault(p.title, []).append(name)
        if name != "404.html" and not (p.canonical or "").startswith(f"https://{facts['domain']}/"):
            found.append(f"{name}: canonical link must be on https://{facts['domain']}/")
        if p.inline:
            found.append(f"{name}: {p.inline} inline script, style or event handler; keep them in files so the content policy holds")
        for must in facts["every_page_must_say"]:
            if must not in text:
                found.append(f"{name}: does not say '{must}' (a UK company's site must show its registered details)")
        raw = (root / name).read_text(encoding="utf-8")
        for link in facts.get("allowed_links", []):  # a link may go there; the words may not appear
            raw = raw.replace(f'href="{link}"', "")
        for never in facts.get("never_say", []):
            if never in raw:
                found.append(f"{name}: mentions '{never}', which this site never shows")
        if p.tbc and not draft:
            found.append(f"{name}: {p.tbc} unconfirmed line(s) still marked data-tbc; the site's owner confirms or removes each")
        for load in p.loads:
            if load.startswith("MISSING-ALT:"):
                found.append(f"{name}: image {load[12:]} has no alt attribute")
                continue
            target, _ = local(facts["domain"], name, load)
            if target is None:
                found.append(f"{name}: loads {load} from another site; a public page loads only its own files")
            elif not (root / target).is_file():
                found.append(f"{name}: {load} does not exist")
        for href in p.links:
            target, section = local(facts["domain"], name, href)
            if target is None:
                if not href.startswith(("https://", "mailto:")):
                    found.append(f"{name}: {href} is not an https or mail link")
            elif not (root / target).is_file():
                found.append(f"{name}: link {href} goes nowhere")
            elif section and target in pages and section not in pages[target].ids:
                found.append(f"{name}: link {href} names a section that does not exist")
    for title, names in titles.items():
        if len(names) > 1:
            found.append(f"{', '.join(names)}: share the title '{title}'")
    for css in root.glob("assets/*.css"):
        for url in re.findall(r"url\(([^)]+)\)", css.read_text()):
            url = url.strip("'\"")
            if re.match(r"(https?:)?//", url):
                found.append(f"{css.name}: loads {url} from another site")
            elif not url.startswith("data:") and not (css.parent / url).is_file():
                found.append(f"{css.name}: {url} does not exist")
    return found


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if a != "--draft"]
    root = Path(args[0]) if args else Path(__file__).resolve().parent.parent
    findings = check(root, "--draft" in sys.argv)
    for line in findings:
        print(line)
    print(f"{len(findings)} finding(s)" if findings else "fit to publish")
    sys.exit(1 if findings else 0)
