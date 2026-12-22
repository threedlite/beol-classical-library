# Translating a new work

## 1. Create the work directory

```bash
cp -r template works/mybook
```

Edit `works/mybook/work.json`:

| key | set to |
|---|---|
| `title`, `author` | used in prompts and in the book heading |
| `source_lang` | a profile in `langs.py`: `ar fa la fr de es it en grc el zh ja` |
| `source_lang_name`, `target_lang_name` | names used in the prompts ("Arabic", "English") |
| `source` | where the text comes from (see below) |
| `output_name` | file name of the translation in `out/` |

Leave the glossary, style rules and length ratios alone: the kit derives them. Optional
keys are listed in the `DEFAULTS` table at the top of `kit.py`: `effort` (`low`, `medium`,
`high`: how much of the pipeline runs, METHOD 13; default high), `models`, `max_rounds`,
`repair_rounds`, `repair_min_gain`, `chunk`, `register`, `style_rules`, `count_rules`, `entries` (a
commentary or lexicon: headwords stay in the source script, METHOD 4; decided from the source when
absent) and `ollama_options`.

## 2. Get the source text

Plain text, one file per book or part. Paragraphs are separated by blank lines; headings
are lines starting with `#` or matching a regex:

```json
"source": {"adapter": "text", "files": ["src/book1.txt", "src/book2.txt"],
           "heading_regex": "^CHAPTER [IVXLC]+$"}
```

Wikisource (contents pages first, then full-text pages):

```json
"source": {"adapter": "wikisource", "site": "fr",
           "toc": ["Title/Contents", "Title/Part 2+intro"],
           "page": ["Title/Book III"],
           "chapter_regex": "^CHAPITRE\\b"}
```

TEI from Perseus, First1K or the Patristic Text Archive (`cts`), read from a local clone, never the network; a namespace other than `greekLit`/`latinLit` (`urn:cts:pta:…`) takes its language from the edition's own `xml:lang`. A URN may
name an edition, a work (all its Greek editions) or a textgroup; `range` keeps one slice
for trials; blocks carry the passage citation as a third element and, when the encoder
tagged words in them as another language (`xml:lang`: Perseus' Latin ascription above each
epigram of the Anthology, a quoted Latin word), their count as a fourth, which the queue's
Latin-share check leaves out:

```json
"source": {"adapter": "cts", "repo": "/home/claude/data-sources/canonical-greekLit",
           "urns": ["urn:cts:greekLit:tlg0562.tlg001"], "keep_del": false, "range": "1"}
```

or `python3 sources.py cts --work works/mybook --repo <clone> --urn <urn> [--range 1]`,
which writes that block and fetches. Passages are cited by the file's own `refsDecl`
patterns, with plain or escaped quotes in the XPath (what the adapter cites, the viewer resolves; a declaration that stops above
the text, a leaf element holding numbered textpart divisions it does not cite, is extended down to them, the added levels named by
the divisions' own subtype and a misnamed declared level by its elements', `sources.cts_patterns`, which the exporter mirrors into
the translation's `refsDecl`; `scripts/undeclared_levels.py` lists the editions this touches; a paragraph that holds cited lines or
segments is their container, and a cited segment is a passage of its own); notes, variants, bibliography,
page and line breaks are removed and a Greek word broken with a hyphen at a line break, or at a line end of the file, is joined (a cited unit of a Greek edition with no text outside its notes reads the notes that are its text, when together they hold more Greek words than Latin-script ones, no apparatus shape, no `resp` naming an editor and no other `xml:lang`: the Suda's entries Αι 73 and Κ 1755, a chapter of Aristotle's Historia animalium First1K set as notes page by page; of the ten leaf units with text only in notes among the two Greek clones' 752,000, these three are the author's Greek, the others an apparatus footnote, an editor's cast list and Latin, German or English notes in place of lost text; the exporter still owes no English for such a unit, so an edition chunked before the rule exports) (so is a parenthesis or bracket holding an apparatus abbreviation, "(… cod.)", "(leg. …)": the editor's variant reading in the text; 119 in 27 files), editorial deletions omitted (`keep_del` keeps them in
brackets), lacunae (`gap`, a printed run of three or more dots, and an encoder's run of three or more hash signs) become `[…]`, a code point left as text (`U+2220`) becomes its character, the punctuation tokens of a tokenised edition attach to their words (`pc`: a closing mark to the word before, an opening mark to the word after; 19,644 in the Patristic Text Archive, 4 in Perseus and First1K), the angle sign ∠ becomes ½ with a prime after it or a Greek numeral in small letters before it (`κϚ ∠΄`, `η∠.`; 1,657 in 42 First1K files) and the capital Δ otherwise (a point of the figure, `ΑΒΓ∠Ε`; the first letter of a word; 7,346), the half sign set as a Latin letter with a prime becomes ½ (the pharmacologists' `S"` after a measure, `γο α΄ (S'')`, 476 in 5 First1K files; the astronomers' `L΄` among unit fractions, 64 in one; a bare `S.` beside Greek words or another letter with a prime is a siglum and stays), a format character between two words goes (a byte-order mark, a zero-width space, a word joiner; 2,063 U+FEFF in 92 First1K files), a Latin capital that looks like a Greek one standing alone or inside a Greek word becomes the Greek capital (diagram letters, `BΓΕ`), a Latin F against Greek letters becomes the digamma (`Fέθεν`, the numeral six `ΡΙFʹ`; a lone F between Greek words stays), hyphenated line ends are joined, an editor's Latin
or English heading is dropped (also one whose only Greek is a single letter beside a digit or a Latin word, a Roman numeral or a fragment's letter the homoglyph rule made Greek: "Cap. Ι.", "VIII 145 fr. 6 Α"; 167 in 61 files; a title in mixed capitals, an OCR's Greek, stays), so is an editor's numbering label inside a paragraph (a `label`
without a word of the text's language: "1. (1 Schw. fr. 1)." before each saying of Epictetus'
gnomologium; the citation carries the number), a block keeps the words the encoder tagged as another language
(`xml:lang`: a Latin ascription above an epigram, a quoted Latin word) and reports their count
as its fourth element, an editor's page reference printed in a Greek edition's text is removed (a Bekker page, column and line opening a commentary's lemma, "p. 338a20", "p. 15 a 13", bare "273b 5."; a Stephanus page, "p. 264 d"; a page alone or with a line, "p. 18", "p. 206, 6"; 6,459 Bekker references in 38 First1K files, nearly all commentaries on Aristotle; an editor's name abbreviated after the page, "p. 315 Sch.", goes with it), so is the editor's source line or chapter numeral heading a paragraph without a digit ("Suid. s.v.", "Scholia in Hom. Iliad.", Kenyon's "II." before each chapter of the *Constitution of the Athenians*: reference tokens only, abbreviations with periods, reference words, Roman numerals, names written out, with an abbreviation, a reference word or a numeral among them, and five Greek words after; a lead of plain Latin words stays) and his reference between the sentences of a block (after a Greek word's closing punctuation, two or more such tokens before the next Greek word, "cf. schol. or. I 69", "Parmenides Fr. 132", "— Schol. Luc. IV p. 170 Jac."; a run of other Latin words stays, and sigla or numbers alone are the attribution rule's), and a paragraph holding only a `title` is read as a heading (a Latin one, "DE DEMOSTHENE I" over a group of testimonia, goes with the label headings), so is a division that is the edition's own back matter (an index of words, names or passages, or of the authors a catena quotes, addenda and corrigenda, a list of sigla, a conspectus of the manuscripts: labelled in its `n` or `subtype`, or headed without a Greek word by a heading that names it, "INDEX NOMINUM", "AUCTORUM NOMINA", "SUPPLEMENTUM ET VARIETAS LECTIONIS" (the editor's collation of another witness; "SUPPLEMENTUM" alone heads added text and stays), the capitals an OCR set in a Greek font read as Latin; 41 such headings and 36 labelled divisions in 13 First1K files; the edition itself is never back matter; an editor's Latin heading over a book of the work drops only the heading), so is a footnote, testimonium or apparatus entry the encoder left as a paragraph of a Greek edition (a paragraph opening with the editor's line number and a Latin-script word, with five or more untagged Latin-script words, 105 in 14 files: when Latin-script words go on after the Greek begins the paragraph goes whole, quotations included; when all the Latin stands before the Greek it is a source line heading a fragment and only the line goes), so is the page's critical apparatus the encoder left running on as text of a Greek paragraph (the footnote of a page after the page's last line, through the line breaks to the page break or the paragraph's end; 19 runs in 12 First1K files: on each page of a block the apparatus begins at the first editor's line number from which the rest of the page has three or more apparatus abbreviations, the first mark within eight Greek words and no more than ten Greek words per abbreviation or manuscript siglum (a Latin capital, alone or with one small letter, after a Greek word: "γίνεται K", "πρώτιστα Mt"), and the rest of the page goes; a page's footnotes keyed by letters, the key a small Latin letter standing alone after a Greek word ("ἐπανέλθοι. t πείραν L. u ἱμάτιον L.", often in the middle of a sentence the next page goes on with), go from the first key whose every entry to the page's end has at most eight Greek words and an apparatus abbreviation or lemma bracket (29 pages in 18 files, 19 of them Cramer's catenae); a scholion, with lemma brackets and sigla but no Latin abbreviations, stays; a block closing with an apparatus abbreviation, sigla or not, loses the text from its last sentence end to the abbreviation, the reading the editor's note is about ("… χαλεπά. εἰς ἑαυτήν add."), or goes whole when it is a collation entry ("41, 22. οὐ μόνον om."; 99 blocks in 13 files); the exporter owes no English for a passage inside a division the adapter does not read, `sources.unread`; a paragraph whose text before its first Greek letter holds a Latin-script word and a digit is headed by the editor's source line (a fragment's manuscript folio, chapter and verse, or author and page, "Cod. f. 229 a. XXXII. 6. …", "Steph. B. 209, 18: …"; 4,037 in 152 files) and loses it when five Greek words follow), an editor's reference printed in the text in parentheses, square
brackets or curly braces is removed (a digit and no Greek word of two letters inside: "(p. 45)", "(Il. 2, 3)",
"(β 318 — 20)", "(Gen. 1, 2)", "(fr. 3)", "[p. 169 Fr.]", "{Α 2}", also when an OCR made either bracket a
"|"; no ancient author writes Arabic digits; in a Greek edition also one with a Latin word of two
letters and no Greek word of two letters: "(ibid.)", "(fr. Ahrens)", "(IV)", "(sic)"; "[…]", a deletion
in brackets or a Greek letter in braces stays), so is a
number of one or two digits printed against or between Greek words (a footnote mark, "2ἘΠΙ",
"πανούργως 1 συγκεκροτημένης"; a line or verse number; an OCR's digit inside a word), so is a footnote's key set as a small Latin letter after a Greek word ("παρὰ b ταύτην") in an edition whose lone letters run through the alphabet (one run, in document order, of three different consecutive letters: 25 of the 164 files with such letters, every one with lettered footnotes; a grammarian's "τὸ o εἰς τὸ α" forms no run and stays), so is a manuscript's folio set between the words ("e 1v", "a 3 v": a quire letter, a leaf, recto or verso), so is the editor's attribution to a manuscript or hand in a block with more Greek than Latin-script words (between the words two or more apparatus or hand abbreviations, short Latin words of such a phrase or Latin sigla, "add. rec.", "a m. sec.", "om. Lp", "Q. V.", 283 runs in the three clones; a single siglum with a period after a scholion's closing punctuation, "ἄφρων. V. νόστος]", 3,557 in 15 files; a list of manuscript numbers after it, two or more with periods or one closed by a siglum, "κρίσιν. 6. 9. 17. 21. ψῆφος", 496 lists in 5 files, not before a lemma with its bracket; the block's tail after its last Greek letter when it is only sigla, abbreviations of up to five letters, numbers and such words, ". V.", ". Fl. 33.", a dangling "etc.", 7,249 tails in 222 files; other Latin tokens stay, "Ps. Pol.", "ed. Bas."), so is such a number with
a closing parenthesis after a Greek word or its punctuation or opening a block (a 19th-century edition's footnote
mark, "… 3) …", "….1) …", "… 2)."; 588 in 56 Greek files, the footnotes themselves opening with the same numbers; one
closing a parenthesis opened in the block stays), a block's leading number equal to
the last component of its citation is removed ("2. Ὡς δʼ …" as the paragraph cited 2, or bare, "74 Ἀβρέαϲ: …"
as a lexicon's entry 74: the citation carries the number; a different number stays), so is a scholion's
manuscript attribution after a tilde ("~ φS", "~ ΓVΟΩΔ", at the end of a note or between the notes a block
joins), so are the numbers of an editor's numbered list (three or more
consecutive blocks opening with consecutive Arabic numbers: a table of contents, a list of chapter
headings; the lines stay), so are three or more consecutive numbers inside one paragraph, each with a period at a sentence start before a Greek capital (Littré's numbering of the Coan Prenotions; the sentences stay); none of these three rules touches a block of a division keyed to another text by `corresp` that opens with a number of the commented passage (a scholion's line address, "174. πάῤ ἔμοιγε] …": the reader needs it beside the English), a cited paragraph
without a word of the text's language whose Latin-script words nobody tagged as another language
is the editor's ("Reliqua desunt.", a table of page numbers) and is dropped, so is a paragraph of ten or
more untagged Latin-script words with four times its Greek words or more (the editor's prose in any
language with Greek titles quoted inside: a note on authenticity or transmission, a preface, an excursus,
an index of authors; a paragraph with fewer Latin words, or with Greek above a quarter of its Latin, stays:
between one and four times its Greek a paragraph is mostly the author's text with an untagged apparatus
inside, so an editor's introduction quoting the text that heavily stays paragraph by paragraph); a cited
division whose blocks together, once those rules have run, hold fifty or more untagged Latin-script
words, twice its Greek words or more, is the editor's throughout (`sources.editors_divisions`: an
excursus or commentary quoting the Greek at every step, a Latin version, a Latin preface or a Latin
fragment cited as a chapter of the work) and goes whole, named in the fetch log and in work.json's
source notes, and the exporter owes no English for its passages; an editor's prose that is not a division
of its own leaves the Latin-share check to quarantine the work), the rest of a footnote the
encoder closed too early (the tail of a `note` running to the page break with the shape of an apparatus:
a lemma bracket after a Greek word, "ΔΕ] ΒΕ b.", or an abbreviation such as "om.") is dropped with the
note, and the work title from the TEI header or `__cts__.xml` never
enters the text (it becomes `title` in work.json when that is empty). `work.json` records the clone commit (or, for an unpacked release whose root holds a `.snapshot` file
naming it, that release) and the SHA-256 of
every file read; a later `fetch` refuses a changed file unless `--update` is given. A new
work made this way gets `source_lang` from the URN namespace (`greekLit` → `grc`; for another
namespace such as `pta`, from the edition's `xml:lang`), `cite_marks`
`["⟦", "⟧"]` and `heading_marker` `⟦#⟧` unless work.json already sets them; the markers carry
the citations through the pipeline (METHOD §2) and into `out/<name>.cts.json`, which
`kit.py export --into <clone>` turns into the TEI translation file (METHOD §9).

Then run:

```bash
python3 sources.py fetch --work works/mybook
python3 kit.py chunk --work works/mybook
```

Read the printed unit list. It should have no duplicates, nothing missing and no
editorial matter. Open `src/units.json` and check a few units by eye. Most quality
problems that start here can't be fixed later.

## 3. Pilot and evaluate

```bash
python3 kit.py all  --work works/mybook --sample 8
python3 kit.py eval --work works/mybook --sample 8
```

Read `out/EVAL.md`, `out/QUALITY_REPORT.md` and the pilot translation, compared against
the source if you can read it. If a pilot is weak, see "Improving quality" below. To
start the pilot over, delete `work/`, `glossary.tsv` and `glossary_build.json`.

## 4. Full run

```bash
setsid nohup python3 kit.py all --work works/mybook > works/mybook/full.log 2>&1 &
python3 kit.py status --work works/mybook
python3 kit.py eval --work works/mybook --sample 8   # after it finishes
```

Every tenth passage the log prints the stage's progress and the ETA of the whole command
(`run ETA 2:13:04 (~08:31)`, METHOD 14); `status` prints the planned time left.

## A new language

- **A source language without a profile:** add a class to `langs.py`. It needs the
  script regex, normalization, keys/sequence for term matching, sentence enders and a
  clause-boundary rule, and must be registered in `PROFILES`. Add tests for the term
  matching.
- **Model choice:** the default models were chosen for classical Arabic → English. For
  another pair, run a pilot with candidate models and compare runs with
  `kit.py eval --against`. Keep at least three reviewers from different model families
  where possible.

## Improving quality

Change the method, never the output. These are the main levers; A/B-test each with
`eval --against` on the same sample:

| symptom in EVAL / QUALITY_REPORT | lever |
|---|---|
| final text does not beat the drafts | synthesis prompt; synthesis model choice |
| many open 2/3–3/3 issues | `max_rounds`, `repair_rounds`, `repair_min_gain`; reviser and repair prompts; reviewer models |
| terminology misses | glossary selection thresholds in `glossary.py` |
| length failures | language profile counting; chunk size |
| stilted English | `register`; fluency pass |
| name spellings still vary (variant list at the end of `QUALITY_REPORT.md`) | the `names` stage leaves groups the models judge to be different names; `max_names` in `glossary.select` |
| many passages marked uncertain in the book | the same levers as for open 2/3–3/3 issues; the marks are the kit's honesty, not a setting |
