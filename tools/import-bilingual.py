"""Import the 611-page Chinese-English edition into a separate local review folder."""
import argparse
import csv
import json
import re
from difflib import SequenceMatcher
from pathlib import Path

import pymupdf

ROOT = Path(__file__).resolve().parents[1]
# Zero-based offsets would hide the printed chapter and quotation references.
# Each of these entries in the first English import covers two PDF entries.
SPLITS = {4: 9, 22: 4}


def lines(page):
    for block in page.get_text("dict")["blocks"]:
        for line in block.get("lines", []):
            spans = line["spans"]
            text = "".join(s["text"] for s in spans).strip()
            if text:
                yield round(max(s["size"] for s in spans), 1), text


def extract(pages, start, stop, lang):
    entries = []
    heading = []
    for number in range(start + (lang == "en"), stop, 2):
        for size, text in pages[number]:
            if size == 10:  # page number
                continue
            if size == 15 and not entries:
                heading.append(text)
                continue
            # Two citations end with a line set in the main text font.
            citation = size == 7.6 or (number, text) in {
                (35, "二九六页。"), (219, "第四卷第一二三九页")}
            if not entries or (not citation and entries[-1]["source"]):
                entries.append(dict(page=number, text="", source=""))
            q = entries[-1]
            field = "source" if citation else "text"
            if lang == "zh":
                q[field] += re.sub(r"\s", "", text)
            else:
                q[field] = (q[field] + " " + text).strip()
    if not heading or not entries or any(not q["text"] or not q["source"] for q in entries):
        raise ValueError(f"Incomplete {lang} chapter at PDF page {start}")
    return "".join(heading).replace(" ", "").split("、")[-1], entries


def letters(text):
    return re.sub("[^a-z]", "", text.lower())


def han(text):
    return re.sub("[^一-鿿]", "", text)


def import_book(pdf, first):
    with pymupdf.open(pdf) as doc:
        if len(doc) != 611 or len(first) != 33:
            raise ValueError("Expected the 611-page bilingual edition and 33 English chapters")
        pages = {n: list(lines(doc[n-1])) for n in range(23, 609)}
    starts = [n for n, rows in pages.items() if rows and rows[0][0] == 15]
    if len(starts) != 66 or any(b != a+1 for a,b in zip(starts[::2], starts[1::2])):
        raise ValueError("Expected 33 pairs of chapter headings")
    chapters = []
    for n, (start, stop, chapter) in enumerate(zip(starts[::2], starts[2::2]+[609], first), 1):
        title, zh = extract(pages, start, stop, "zh")
        _, en = extract(pages, start, stop, "en")
        old = chapter["quotes"]
        split = SPLITS.get(n) if len(en) == len(old)+1 else None
        if chapter["n"] != n or len(zh) != len(en) or len(en) != len(old)+int(bool(split)):
            raise ValueError(f"Check quotation counts in chapter {n}")
        quotes = []
        for j, (left, right) in enumerate(zip(zh, en), 1):
            index = j-1-int(bool(split and j > split))
            ref = old[index]
            quotes.append(dict(id=f"c{n:02d}q{j:02d}", firstImportId=ref["id"], zh=left, en=right))
            if split and j == split+1:
                continue
            text = right["text"] + (en[j]["text"] if j == split else "")
            similarity = SequenceMatcher(None, letters(text), letters(ref["text"]), autojunk=False).ratio()
            if similarity < .80:
                raise ValueError(f"Check English alignment at {ref['id']}")
        chapters.append(dict(n=n, zhTitle=title, enTitle=chapter["title"], quotes=quotes))
    return chapters


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pdf", type=Path)
    parser.add_argument("--english", type=Path, default=ROOT/"book/book.json")
    parser.add_argument("--out", type=Path, default=ROOT/"book/bilingual")
    args = parser.parse_args()
    first = json.loads(args.english.read_text(encoding="utf-8"))["chapters"]
    chapters = import_book(args.pdf, first)
    quotes = [q for c in chapters for q in c["quotes"]]
    if len(quotes) != 427 or len({q["id"] for q in quotes}) != 427:
        raise ValueError("Expected 427 unique bilingual IDs")
    daily = json.loads((ROOT/"quotes/quotes.json").read_text(encoding="utf-8"))["quotes"]
    reviews = []
    for lesson in daily:
        target = han(lesson["zh"])
        matches = [q for q in quotes if target and target in han(q["zh"]["text"])]
        reviews.append([lesson["id"], lesson["zh"], "match" if matches else "check",
                        ", ".join(q["id"] for q in matches),
                        ", ".join(str(q["zh"]["page"]) for q in matches)])
    # Keep manual review work safe. A second run needs a fresh output directory.
    args.out.mkdir(parents=True, exist_ok=False)
    data = dict(source=args.pdf.name, status="Draft. Pages use PDF numbering.", chapters=chapters)
    (args.out/"book.json").write_text(json.dumps(data, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
    with (args.out/"lessons.csv").open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["Lesson", "Chinese", "Result", "Bilingual IDs", "Chinese PDF pages"])
        writer.writerows(reviews)
    with (args.out/"quotations.csv").open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["ID", "First import ID", "ZH page", "EN page", "Chinese", "English",
                         "Chinese source", "English source"])
        for q in quotes:
            z, e = q["zh"], q["en"]
            writer.writerow([q["id"], q["firstImportId"], z["page"], e["page"],
                             z["text"], e["text"], z["source"], e["source"]])
    print(f"33 chapters, 427 pairs. Check {sum(r[2]=='check' for r in reviews)} of {len(reviews)} lessons.")


if __name__ == "__main__":
    main()
