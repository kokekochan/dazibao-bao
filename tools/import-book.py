#!/usr/bin/env python3
"""Fetch the full Quotations from Chairman Mao Tse-tung from the Marxists
Internet Archive and write book/book.json for the Dazibao apps.

  python3 tools/import-book.py                   # -> book/book.json
  python3 tools/import-book.py --out FILE        # somewhere else (e.g. for Holmgang)
  python3 tools/import-book.py --offline         # use only the cache, never the network

Only the index and the 33 chapter pages are requested, over HTTPS, at most one
a second, each kept in .cache/mia/ so later runs make no requests at all. The
text is parsed to plain text (no markup survives) and checked for shape: if
the site's layout changes, this fails instead of writing a broken book.

The output is never committed (see .gitignore); CI fetches it fresh.
"""
import argparse
import datetime
import html
import json
import os
import re
import sys
import time
import urllib.request
from html.parser import HTMLParser

BASE = "https://www.marxists.org/reference/archive/mao/works/red-book/"
PAGES = ["index.htm"] + [f"ch{n:02d}.htm" for n in range(1, 34)]
MAX_BYTES = 512 * 1024
USER_AGENT = "Mozilla/5.0 (compatible; dazibao-book-importer/1.0)"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CACHE = os.path.join(ROOT, ".cache", "mia")


def fetch(name, offline):
    """One page, from the cache if we have it."""
    assert name in PAGES, name
    path = os.path.join(CACHE, name)
    if os.path.isfile(path) and os.path.getsize(path) > 0:
        with open(path, "rb") as handle:
            return handle.read().decode("utf-8", errors="replace")
    if offline:
        sys.exit(f"import-book: {name} is not cached and --offline was given")
    request = urllib.request.Request(BASE + name, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=30) as response:
        if not response.geturl().startswith("https://www.marxists.org/"):
            sys.exit(f"import-book: {name} redirected off marxists.org")
        data = response.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        sys.exit(f"import-book: {name} is larger than {MAX_BYTES} bytes")
    os.makedirs(CACHE, exist_ok=True)
    with open(path + ".tmp", "wb") as handle:
        handle.write(data)
    os.replace(path + ".tmp", path)
    time.sleep(1.0)  # be gentle with a volunteer-run archive
    return data.decode("utf-8", errors="replace")


class Chapter(HTMLParser):
    """Collects the <h3> title and the run of <p> blocks: plain paragraphs are
    quotation text, a <p class="inline"> closes the quotation with its source."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.title = ""
        self.blocks = []          # [(kind, text)] with kind "text" or "source"
        self._in = None           # "h3" | "text" | "source" | None
        self._buf = []

    def handle_starttag(self, tag, attrs):
        classes = (dict(attrs).get("class") or "").split()
        if tag == "h3":
            self._start("h3")
        elif tag == "p":
            if "inline" in classes:
                self._start("source")
            elif not set(classes) & {"title", "skip", "next", "footer", "information", "updat"}:
                self._start("text")
            else:
                self._finish()
        elif tag == "br" and self._in:
            self._buf.append(" ")

    def handle_endtag(self, tag):
        if tag in ("h3", "p"):
            self._finish()

    def handle_data(self, data):
        if self._in:
            self._buf.append(data)

    def _start(self, kind):
        self._finish()
        self._in, self._buf = kind, []

    def _finish(self):
        if not self._in:
            return
        text = re.sub(r"\s+", " ", html.unescape("".join(self._buf))).strip()
        if self._in == "h3":
            self.title = self.title or text
        elif text:
            self.blocks.append((self._in, text))
        self._in, self._buf = None, []


def clean_source(text):
    # "*" marks a footnote in the printed edition; the stray "(.July" is a typo in the transcription.
    text = re.sub(r"\s*\*+\s*$", "", text)
    return re.sub(r"\(\.(?=[A-Z])", "(", text).strip()


def parse_chapter(n, page):
    parser = Chapter()
    parser.feed(page)
    parser.close()
    # Most headings read "7. Title"; a few have no number. A number that is
    # there must match the page, and a heading must be there at all.
    m = re.match(r"^\s*(?:(\d+)\s*\.\s*)?(.+)$", parser.title)
    if not parser.title or not m or (m.group(1) and int(m.group(1)) != n):
        sys.exit(f"import-book: chapter {n} has an unexpected heading; the page layout may have changed")
    quotes, pending = [], []
    for kind, text in parser.blocks:
        if kind == "text":
            pending.append(text)
        elif pending:
            quotes.append({"id": f"c{n:02d}q{len(quotes) + 1:02d}", "text": "\n\n".join(pending), "source": clean_source(text)})
            pending = []
    if pending:  # a final quotation without a source line
        quotes.append({"id": f"c{n:02d}q{len(quotes) + 1:02d}", "text": "\n\n".join(pending), "source": ""})
    return {"n": n, "title": m.group(2).strip(), "quotes": quotes}


def check(book):
    problems = []
    if len(book["chapters"]) != 33:
        problems.append(f"{len(book['chapters'])} chapters, expected 33")
    total = sum(len(c["quotes"]) for c in book["chapters"])
    if not 300 <= total <= 600:
        problems.append(f"{total} quotations, expected roughly 400")
    for c in book["chapters"]:
        if not c["quotes"]:
            problems.append(f"chapter {c['n']} is empty")
        for q in c["quotes"]:
            for field in ("text", "source"):
                if re.search(r"[<>]", q[field]):
                    problems.append(f"{q['id']} {field} still contains markup")
            if len(q["text"]) > 4000:
                problems.append(f"{q['id']} is suspiciously long")
    return problems, total


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=os.path.join(ROOT, "book", "book.json"))
    ap.add_argument("--offline", action="store_true")
    args = ap.parse_args()

    index = fetch("index.htm", args.offline)
    if "ch33.htm" not in index:
        sys.exit("import-book: the index no longer lists 33 chapters")
    chapters = [parse_chapter(n, fetch(f"ch{n:02d}.htm", args.offline)) for n in range(1, 34)]
    book = {
        "title": "Quotations from Chairman Mao Tse-tung",
        "edition": "Foreign Languages Press, Peking, 1966 (English)",
        "source": "Marxists Internet Archive transcription, " + BASE,
        "retrieved": datetime.date.today().isoformat(),
        "chapters": chapters,
    }
    problems, total = check(book)
    if problems:
        sys.exit("import-book: " + "; ".join(problems))
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    with open(args.out + ".tmp", "w", encoding="utf-8") as handle:
        json.dump(book, handle, ensure_ascii=False, indent=1)
        handle.write("\n")
    os.replace(args.out + ".tmp", args.out)
    print(f"import-book: {len(chapters)} chapters, {total} quotations -> {os.path.relpath(args.out)}")


if __name__ == "__main__":
    main()
