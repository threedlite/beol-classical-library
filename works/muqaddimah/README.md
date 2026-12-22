# Reference work: Ibn Khaldūn, *The Muqaddimah*

- **Source:** Arabic Wikisource, the six "Part" pages of `مقدمة ابن خلدون` (Parts 1–2 are
  tables of contents linking to per-chapter subpages; Parts 3–6 are full text). The
  exact pages and the chapter-title regex are in `work.json`.
- **Status:** the text is from the 14th century and is in the public domain. All editorial
  footnotes (Part 3 alone has 281 `<ref>` notes) are removed by the adapter.
- **Known gap:** Ibn Khaldūn's opening *khuṭba* is not on Wikisource, so it is not translated.
- **Size:** 43 units, 1,068 chunks, 245,252 source words (including headings).
- **Configuration:** only the title, languages, source and output name. The glossary,
  length bounds and formulas are derived by the kit (see `../../docs/METHOD.md`).

Reproduce with the commands in `../../docs/REPRODUCING.md`. Results: `RESULTS.md`.
