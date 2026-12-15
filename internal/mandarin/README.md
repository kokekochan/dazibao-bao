# Mandarin course sources

The project owner supplied the bilingual edition and confirmed permission
for public distribution of the book, quotations and translations in Dazibao.
This permission does not grant a general licence for other uses.

[quotations.json](quotations.json) contains the text, citations and PDF
page numbers from the 611-page bilingual edition. The PDF stays out of
Git. A second run of [the importer](../../tools/import-bilingual.py)
produced the same JSON byte for byte. The import status records the
editorial review stage. The counts do not verify every translation.
Use a script to check the data. Review exceptions against the source.

- Use `chapters[].n`, `zhTitle`, `enTitle` and the ordered `quotes`.
  Each quotation has an `id` and `zh` and `en` records with `text`,
  `source` and `page`. Treat all fields as text.
- Use `id` for progress. There are 427 quotation IDs. The older English
  import has 425 IDs. In chapters 4 and 22, pairs of quotations share
  an older ID. Use `firstImportId` only for that cross-reference.
- [lessons.csv](lessons.csv) compares the daily lessons with these
  passages. The importer found 16 exact character sequences after it
  removed punctuation and spaces. Nine rows need review. A match can
  cover only part of a passage. Keep the daily selections intact.

Run `node tools/check-internal.mjs` from the repository root.
It checks the order, paired text, page references and character totals.
To repeat the stroke coverage check, supply the directory that contains
`hanzi-writer-data@2.0.1` as the first argument.

## Character data

[readings.tsv](readings.tsv) is the source table for 1,604 characters
and 1,662 readings. The first row for a character gives its usual
reading in this book. Other rows give readings for specific contexts.
The compiler uses the longest matching phrase at the character position.
The pinyin field uses `v` for ü and `0` for the neutral tone. The
compiler supplies tone marks for display. These are individual character
readings. Sentence tone changes stay with the daily lessons.

The English definitions adapt CC-CEDICT via cedict-json 1.2.0. We
selected and shortened definitions and added context rules. This table
uses [CC BY-SA 4.0](../../desktop/src/lesson/licenses/CC-BY-SA-4.0.txt).
See [Credits](../../CREDITS.md) for all sources.

[extra.json](extra.json) contains radical forms and stroke counts for
1,431 characters. [strokes.zip](strokes.zip) contains their original
Hanzi Writer Data 2.0.1 files. The app keeps the other 173 files with
the daily lessons. To reproduce the additional files, use Unicode 16.0
[CJKRadicals.txt and Unihan/kRSUnicode.txt](https://github.com/unicode-org/unicodetools/tree/main/unicodetools/data/ucd/16.0.0).
Run these commands from the repository root.

```sh
node tools/check-internal.mjs NODE_MODULES
python3 tools/build-course.py --strokes NODE_MODULES CJKRadicals.txt kRSUnicode.txt
```

[voices.zip](voices.zip) supplies 657 new individual syllables in Opus
and AAC. [voices.json](voices.json) records the score hashes, timing,
tone and file checksums. The app also uses the 174 individual recordings
from the daily lessons. Characters can share a recording only when the
pinyin and tone match. See the [voice instructions](../../VOICES.md).

Run `python3 tools/prepare-internal.py` to compile the app data.
The compiler walks the 427 passages in order. It adds seven characters
from the daily lessons and finds an example for every reading. The
example position counts only Han characters from zero. The compiler
rejects missing examples, unused context rules and incomplete recordings.
It does not change the daily pick or write to the daily source files.

The [tests](../../tools/test-course.py) compare the packaged text to
this edition. Automated checks cannot replace an editorial review of
the source, context, translation or pronunciation.

## Corrections for the reader

[errata.json](errata.json) lists 142 edits for 96 passage IDs. The
compiler first replaces runs of white space in the English text and
citations with a single space. Each edit gives the exact text to find
and its replacement, in order. A match must occur exactly once. Only
`en.text`, `en.source` and `zh.source` accept corrections. The original
import, Chinese passage text, page references and daily lessons stay
unchanged.

The second reference is the owner's 143-page English PDF,
`Quotations_from_Chairman_Mao_Tse-tung.pdf`. These numbers refer to
PDF pages. The project does not include either PDF.

| Check | Evidence |
|---|---|
| Opening words of c04q14 and c11q02 | English PDF pages 32 and 60, and the paired Chinese passages |
| Omitted negative in c08q09 | Page 51 and the corresponding negative in Chinese |
| Line order in c05q02, c08q07, c08q08, c12q12, c18q05, c19q05, c21q12, c22q09 and c23q09 | Pages 34–35, 48–50, 68–69, 84–87, 93–94, 97–98 and 108–109 |
| Boundaries between passages and citations | Pages 10, 81, 83, 87, 97, 121, 124 and 140, plus the paired citations |
| Chinese date characters | English dates and repeated titles in the bilingual edition, including c22q10 and c22q17 |
| Date of *Serve the People* in c27q11 | The Chinese citation and the parallel citation in c17q05 both give 8 September 1944. |

Other entries correct word breaks, spacing, punctuation, and letters
read as numerals. The two editions have differences in spelling,
footnotes and wording. For example, c24q07 keeps the additional text
that occurs in the bilingual edition. The second PDF is a cross-check.
The bilingual edition determines the sequence of the 427 passages.
