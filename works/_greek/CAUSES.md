# Causes: the queue's failures and the rules they produced

A dated record, moved out of GREEK_PLAN.md 4.11 and kept for audit. Each entry is one quarantine
or export refusal of the Greek queue and the generic rule it produced; the rules in force are
documented in GREEK_PLAN.md 4.1, 4.3 and 4.11, docs/NEW_WORK.md and the docstrings of
`sources.py`, `export.py` and `runqueue.py`. Nothing here is needed to reproduce the pass
(docs/REPRODUCING_GREEK.md). The record is not continued.

**Failure policy.** A stage that fails (exception, Ollama unreachable for more than 30
minutes, a chunk that exhausts the kit's retries) is retried once from its files; a second
failure quarantines the batch with the log excerpt (the last meaningful lines of the step log,
progress lines dropped) and the queue moves on; the first such case, 2026-11-07, was Chariton's
`__cts__.xml`, the one Perseus file written with the `cts:` namespace prefix instead of `ti:`, which
the exporter now follows (it reads the prefix from the file's work element; test in
`tests/test_cite.py`), and the batch was requeued. The second (2026-11-08 01:08, three batches at once): the verse and
drama registers in `queue.json` name both languages (`{SRC}`, `{TGT}`) and the kit filled only
`{TGT}` (now both, test in `tests/test_offline.py`); and a batch mixing Perseus and First1K works
could not fetch (one repo per batch now, 3.2). All four batches were requeued. The third (01:20):
the translated *Podagra* could not be exported because its speeches are cited as line ranges (fixed
in the exporter, 4.3; requeued). The fourth (01:30): Pseudo-Lucian's low draft dropped two markers
and the sections vanished from the citation map (`force_marks` at assembly, 4.3; requeued). The fifth (01:45): Theocritus's nine editor-deleted lines
had no English and the completeness check refused (deleted-whole passages owe none, 4.3; requeued). The sixth (02:04): Gregory's prologue is cited at
section level in a line-cited poem (passages at any scheme level, 4.3; requeued). The seventh (02:29) stopped the queue itself: its
catalogue writer escaped backslashes and its reader did not, so the `levels` regex of one row doubled
with every batch until the row passed the CSV field limit and `read_catalog` raised; the writer now
mirrors `catalog.write_tsv` (plain tabs, exact round trip, test `CatalogRoundTrip`), the catalogue was
rebuilt from the clones with the state carried, and the queue was restarted (02:32). The eighth (03:37):
Aristophanes's numbered strophe divs made the exporter read line 208 as `1.208` and refuse the complete
translation as incomplete (references composed from the scheme's levels only, 4.3; requeued). The
failure reason in the catalogue now leads with the step's last log line, so the error survives the
reason column's 300-character cut. The ninth (05:48): Aristides's *Oration 40* ends in a 31-word
tail unit and the input check applied its 50-word minimum per unit; the minimum now applies per
edition (a work under 50 words is suspicious, a short last unit is not; requeued). The tenth
(10:50): Onasander's 76 `del` elements hold 578 words, 5% of the file; the catalogue counted them
and the adapter drops them, so the 2% word-count check fired on a clean fetch. The catalogue now
counts on the adapter's rule (section 2 rule 1; the rebuild also found that its old count dropped
the text after every cleared note, undercounting the catalogue by 1.4 million words, and released
four Latin-share quarantines that the apparatus text had caused). The same rebuild showed two
First1K commentaries (Theophylactus `tlg3129.ogl001`, Michael of Ephesus `tlg4034.tlg006`) whose
edition div carries `type="commentary"`; the adapter now takes the div with the CTS URN as the
text whatever its type (4.1), so they are fetched and counted rather than dropped. Requeued. The
eleventh (11:43): in Philostratus's *Imagines* a model copied the prompt's example marker `⟦3.12.4⟧`
into one chunk; the mechanical check flags an added marker, but a low-effort final has no repair
round, and assembly cut a passage `3.12.4` that the exporter refused (three levels in a two-level
scheme). A survey of every finished work found one more case the exporter had accepted: in Cebes
(`tlg0560`) a heading marker left in place had become a passage `#`, exported and served. Assembly
now removes every marker that is not the chunk's own and keeps its text (4.3 Assembly); `requeue
--redo <batch>` runs a finished batch again from its files, so Cebes is re-assembled and re-exported
through the fixed process rather than edited. Both requeued. The twelfth (17:45): Dio
Chrysostom's passage 11.138 is a lone full stop in the Perseus file; the chunker skips a block
without a countable word, the exporter demanded its English and refused the complete translation.
The exporter now applies the chunker's rule (4.3). The thirteenth and fourteenth (17:45, one
batch): Eusebius `tlg2018.tlg009` has two edition files, `1st1K-grc1` and `opp-grc1` (book 3
again, with a table of contents); the catalogue keeps the longer and counts it, but fetch took the
work URN and delivered both, 38% more words than the catalogue, so the 2% check fired. The queue
now gives fetch the edition URNs of the catalogue's files. In the same batch one editor's note
printed in the text of `tlg020` 3.59.3, `(COd. V ξά)`, met the apparatus-sigla pattern; the
check now fires at three or more sigla in a unit (`sigla_per_unit`), the density of a leaking
apparatus, not of a stray note. Both requeued. The fifteenth (19:07): in Cassius Dio two chunks
ended with a bare marker; the draft had dropped the last passage's marker and ended mid-sentence,
the one redraft produced the marker with nothing after it and, having fewer hard problems (the
marker was back), was kept; the chunk-level length ratio did not see one passage lost among 22
table-of-contents lines, and the exporter refused the two empty passages. The mechanical check
now judges each passage against its own source, a low-effort draft is redrafted up to three times,
and a final with an empty or omitted passage is drafted again on resume (4.3 Passage lengths).
Requeued; Chariton (`tlg0554`, one passage of one word for 38, exported and served) is run again
with `requeue --redo`. The sixteenth (20:24): in Eusebius's *Life of Constantine* (`tlg020`) a
chunk of fourteen table-of-contents entries all cited `1.TOC.2` came back without a marker;
`force_marks` folded the run into `⟦1.TOC.2-1.TOC.2⟧`, assembly took that for a passage distinct
from `1.TOC.2`, and the exporter refused the duplicate as out of order, naming nothing. A run of
one reference now becomes that reference, a model's range of one reference collapses to it, the
refusal names the reference cited twice and the first divergence, and the per-passage length check
also judges a text whose markers were dropped, as assembly will fold it (4.3). Under that wider
check a survey of 11,709 finished chunks found one more omission, in the same batch: the
*Praeparatio* fragment (`tlg023`) 1.2 opens with 91 printed lacuna dots, the draft model echoed
the dots and stopped, four times, and the chunk was kept as dots (a probe with the dots collapsed
translated the whole passage). The adapter now renders a printed run of three or more dots as the
gap mark `[…]`, like `gap`, and the exporter refuses a passage with no letter or digit as empty.
Requeued; fetch and chunk run again on resume, so the batch takes the adapter fix and redrafts
only that chunk. The seventeenth (20:26): Ptolemy's *Syntaxis* (`tlg0363`, First1K) failed the
sigla check in seven units; the edition has 1,203 literal `U+2220` (the code point of ∠, Heiberg's
½ sign) and a few `U+00AF`, `U+02D8`, `U+03F2` where the characters should be, and diagram letters
typed as Latin capitals (`BΓΕ`, `Zυγοῦ`). The adapter now turns a code point left as text into its
character and, in a Greek edition, a Latin capital that looks like a Greek one, alone or inside a
Greek word, into the Greek capital (docs/NEW_WORK.md); the fetched text passes the checks.
Requeued. Found at the same checkpoint: the measured pace was a third too fast, because a
requeued batch recorded only its resume's hours (Cassius Dio 0.01 h for a 1.35 h run); hours now
add up over a batch's runs and the pace reads the kit's run log when larger, which moved the
whole-run ETA from 11-18 to 11-19. The eighteenth (02:37): Ptolemy's *Syntaxis* again, at export:
twelve chapters with words and no English (1.11, 1.15, 2.8, 3.2, 3.6, 4.4, 4.10, 5.8, 5.18, 6.3, 6.8,
6.12). Each is a numerical table, in the edition a heading (`ια΄. Κανόνιον τῶν ἐν κύκλῳ εὐθειῶν`,
"Table of chords") and the table as figures; the chunker gave no heading a citation marker, so the
heading was rendered as the lead of the next chapter's passage and the chapter had no passage at all
(seven of the twelve open their adapter unit, where the heading was the unit's title and the block
itself was dropped as its duplicate). A heading that is all the text of its passage now carries the
passage's marker before the heading marker, the prompt rule names that form, a marker a model writes
after the heading's `## ` is moved before it, a heading line right before a marker is judged and
assembled with that marker's passage, and a resumed chunk whose final lacks a marker of its current
text is drafted again (4.3). A survey of every fetched work's units found these twelve the only
heading-only passages. Requeued: the chunk ids are unchanged and twelve chunk texts changed, so
twelve chunks are redrafted and 908 finals kept. The nineteenth (05:27): Dionysius son of
Calliphon's *Description of Greece* (`tlg0069`, First1K, 913 words), whose export refused all 152
lines as not found by the scheme after writing: the scheme cites lines inside an `lg` under each
section div and the exporter wrote them directly in the div. The exporter now writes the scheme's
uncited elements once per parent around the cited ones (4.3, Uncited elements of the scheme; a
survey of 1,940 editions found `lg` in two, an untyped div in 22, a `p` in three). The dry run then
refused line 1.111 (`πόλις […]`), rendered as the gap mark alone; the passage check judged no
passage under 12 source words, so a verse line left out passed. An empty passage is now a hard
problem at any length, so the chunk is redrafted on resume. Requeued. The twentieth (05:29): the
*Batrachomyomachia* (`tlg1220`, First1K) failed the input check "no unit carries a citation": its
lines are cited inside `p` elements (`tei:p//tei:l[@n]`), and the adapter took a paragraph as one
block, its lines as inline text. A paragraph that holds cited elements is now their container and
a cited segment of a paragraph (Antiphon, `tei:p/tei:seg[@n]`) a passage of its own
(docs/NEW_WORK.md); requeued. The twenty-first (06:19): Nicander's *Theriaca* (`tlg0022`), export
refused line 230 as empty: the drafter rendered the chunk's last line as a bare marker and the
lines before it shifted by one, in the draft and in all three redrafts, so the best text kept still
failed. A chunk the drafter cannot get past the passage check is now taken up by the other two
models in turn (4.3 Passage lengths); requeued. The twenty-second (09:57): the *Greek Anthology*
(`tlg7000`, 137k words), 5–7% Latin-script words in fourteen units: Perseus writes a Latin
ascription (`docAuthor xml:lang="lat"`, "Anonymi Epigrammatici", "Gregorius Nazianzenus") above
every one of its 4,114 epigrams. Words the encoder tagged as another language are deliberate, so
the adapter now counts them per block and the Latin-share check leaves them out (above);
requeued. The twenty-third (09:57): Porphyry (`tlg2034`, six works), 3.6% and 5.5% digit runs in
the two units of the *Quaestiones Homericae* (`tlg015`), whose First1K transcription carries
Schrader's apparatus and references in the text; the batch's other five works were clean. A batch
now quarantines the failing works alone and runs the rest (above); requeued. Not changed: an
*Epitaphium Sicili* of 37 Greek words (`tlg2139`) under the 50-word floor, and Philodemus
(`tlg1595`), whose two papyrus editions carry Kemke's Latin commentary inline; they stay listed
with their reasons. The twenty-fourth (11:52): the *Anthology* again, at export: 7.212 cited
twice. The drafter rendered the ten lines of epigrams 7.212–213 one for one but marked every line
`⟦7.212⟧`; the passage check cannot judge markers that do not line up, the marker failure alone
did not send the chunk to the fallback models, and `force_marks` widened the first `⟦7.212⟧` to
`⟦7.212-7.213⟧` while the nine behind it stayed. Of the work's 474 chunks, 32 kept a final failing
the marker check after three redrafts (mostly one marker missing, folded into a range at
assembly). Now a line-by-line source is relabelled by line when the counts match (4.3 Chunker),
a widened marker's repeats join its range, and the fallback models take up a chunk failing the
marker check as well as the passage check; requeued (its finals that fail are drafted again on
resume). The twenty-fifth (12:29, found on inspection, no quarantine): the *Anthology*'s export
held books 13–16 only. The exporter wrote one file per Greek edition under the work's translation
name, so the five volume files overwrote one another and the last won; Diodorus (`tlg0060`, three
volume files) was exported the same way. A work's edition files now go into one translation file
(3.3), and a passage marked on every line must keep its line count (above); both works requeued
with `--redo` (assembly and export from their files; the *Anthology*'s one-line-short epigrams
are drafted again: of 30 chunks, 19 came right under the drafter's retries, 9 under the second
model and 2 under the third, 3 keep a line short or a marker astray and export as a range; the
work now exports 229k words in 16 books, Diodorus 547k in 15). The twenty-sixth (13:17, the
first work quarantined on its own inside a batch): Epictetus' *Gnomologium* from Stobaeus books 3–4
(`tlg0557.tlg005`), 6.7% digit runs: every saying opens with the editor's number and
Schweighäuser's concordance as a `label` inside the paragraph ("1. (1 Schw. fr. 1)."). A label
inside a paragraph without a word of the text's language is the editor's numbering and the adapter
drops it, the citation carrying the number (docs/NEW_WORK.md); requeued, the batch's other work
having finished. The twenty-seventh and twenty-eighth (14:20, 14:27), with the digit-run
quarantines before them re-fetched offline: Alypius' *Isagoge musica* (`tlg2135`, 2.9%: Meibom's
page numbers printed in the text in parentheses, "(p. 45)", then the editor's Latin "Reliqua
desunt." and a table of page numbers), the *Stadiasmus maris magni* (`tlg0077`, 5–6%), Hanno's
*Periplus* (`tlg0064`) and the *Anametresis* (`ggm0001`) (every paragraph printed with its own
number, "2. Ὡς δʼ…" cited 2), Porphyry's *Homeric questions* (`tlg2034.tlg015`, the Homeric
references "(β 318 — 20)"), and `tlg0575`'s concordance paragraphs ("1. 2. = Stob. (C) 4. 7.").
Three adapter rules (4.1, docs/NEW_WORK.md): a parenthesis with a digit and no Greek word of two
letters is an editor's reference (34,600 in 324 files); a block's leading number equal to the last
component of its citation is the editor's; a cited paragraph without a Greek word whose
Latin-script words nobody tagged as another language is the editor's. All of these requeued.
Philodemus (`tlg1595.tlg221`, a Latin commentary printed in the text) still fails and stays; the
other seven works are trials (Porphyry's removed references held 251 single Greek letters that the
catalogue counts as words, 2.15% of its figure; the word-count check sums a batch's works, so the
six-work batch is within tolerance). The twenty-ninth (15:46): Pseudo-Polemon (`tlg2233`, two
works, 2.3–2.5% digit runs), Foerster's page numbers in square brackets with an OCR's "|" for
either bracket ("[p. 169 Fr.]", "[ p. 1 71 |", "|p. 173]"); the reference rule covers square
brackets and a "|" standing for one; requeued. The thirtieth (16:06, a work quarantined on its own
in the nine-work batch of the *Lives of Homer*): Eustathius' life (`tlg1805.tlg009`, 92 Greek
words), 2.1% digit runs from the editor's source reference above it, `foreign xml:lang="lat"`
"Eustathius in Iliadem 4. 17": the queue's checks now count neither the words nor the digits of a
block tagged as another language throughout (runqueue.py loads at a restart: STOP file, launcher
started again); requeued. The thirty-first (20:05): Irenaeus (`tlg1447`, 2.4–2.9%), Harvey's
footnote marks printed against or between the words ("2ἘΠΙ", "πανούργως 1 συγκεκροτημένης"), the
notes themselves already dropped; a number of one or two digits against or between Greek words is
the editor's mark (the shape also of line and verse numbers, 4,900 in 374 files); requeued. The
thirty-second (2026-11-10 03:53): Euclid's *Data* (`tlg1799.tlg007`, five apparatus abbreviations in
one unit), a footnote the encoder closed after its first line, the remaining six lines of apparatus
running as paragraph text to the page break; the tail of a `note` before a page break that has the
apparatus shape is the footnote's and goes (13 such tails in 12 files); requeued. The thirty-third
(07:48): Polyaenus' *Excerpta* (`tlg0616.tlg002`, 2.5% digit runs in the first unit), the table of
contents, 58 chapter titles each opening with the editor's Arabic number and cited "toc", so the
leading-number rule (number equal to the citation) did not reach them; in a run of three or more
consecutive blocks opening with consecutive numbers the numbers are the editor's and go (3,569 runs
in 179 files); requeued. The thirty-fourth (16:03): Apollonius Dyscolus, two works. *De constructione*
(`tlg0082.tlg004`, Uhlig 1910, 2.4% digit runs): the editor's references in curly braces ("{Α 2}", "{α 1
seq.}", 400 in the file), the shape of the parentheses rule, which now covers braces and, in a Greek
edition, a parenthesis holding only Latin words ("(ibid.)", "(fr. Ahrens)"; 2,380 in 223 files). *De
pronominibus* (`tlg0082.tlg001`, Schneider 1878, six single Latin capitals in one unit): the digamma of
the Aeolic quotations set as Latin F ("Fέθεν", "τὸ Fῦ"), which is now the Greek letter (35 in 12 files,
Swete's psalm numbers among them); a lone F between Greek words stays. Both requeued. The thirty-fifth
(23:25): Olympiodorus *In Meteora* (`tlg4019.tlg003`, Stüve 1900, 2.1% digit runs in one unit): every lemma
opens with the Bekker reference of Aristotle's passage printed as text ("p. 338a20 Περὶ …", 790 in
the file; 6,459 in 38 files, nearly all the pending commentaries on Aristotle, with 3,447 bare "273b 5." in
34 and 269 Stephanus "p. 264 d" in 9); in a Greek edition an editor's page reference, with a Bekker or
Stephanus column letter and line or a page alone, is now removed; requeued. The thirty-sixth (03:20, 2026-11-11):
Hippocrates *Coa praesagia* (`tlg0627.tlg017`, Littré 1846, 4–7% digit runs in every unit): Littré's continuous
numbering of the 640 prenotions printed inside the 35 chapter paragraphs, cited by chapter ("1. Οἱ … 2. Αἱ … 3.
Τὸ …"; 622 numbers; 651 in 4 files); three or more consecutive numbers inside one block, each with a period
at a sentence start before a Greek capital, now go, the inline counterpart of the numbered-list rule; requeued. The
thirty-seventh (05:25, 2026-11-11): Themistius *Analyticorum Posteriorum Paraphrasis* (`tlg2001.tlg038`, Wallies 1900,
8–14% Latin-script words and 28–48% digit runs in two units): the edition's index of words, index of names, index
of passages and addenda are cited as chapters of the work (36 such divisions in 13 First1K files, all pending
commentaries on Aristotle but one); a cited division labelled as the edition's back matter in `n` or `subtype`,
or headed without a Greek word by a heading that names it, now goes; requeued. The thirty-eighth (04:58,
2026-11-11): Epiphanius *Panarion* (`tlg2021.tlg002`, Holl 1933, 8% and 22% Latin-script words in two units):
nine of Holl's footnotes, German and Latin around Greek quotations, are `p` elements of the text instead of
`note`s (105 such paragraphs in 14 files); in a Greek edition a paragraph opening with the editor's line
number and a Latin-script word, with five or more untagged Latin-script words, now goes, or loses its Latin
source line when all the Latin stands before a Greek fragment; requeued. Both fixes change the adapter's
text, so the catalogue was rebuilt (`catalog.py`, section 2: 378 word counts changed, six rows the build had
quarantined for Latin share came back under 5% and are pending, no finished row lost its state) and the four
finished batches whose text the footnote rule changes (`tlg1551`, `tlg1402`, `tlg0643`, `tlg0628`) were set
back with `requeue --redo`; the kit now retires a chunk whose text differs from the text it had when the
work was last chunked (its files go, the run translates it again), so a redo re-translates what a fixed
adapter changed and keeps the rest. The thirty-ninth (09:06, 2026-11-11): Themistius again
(`tlg2001.tlg038`): the rerun translated and the export's completeness check refused, because the index and
addenda divisions the adapter now drops are still cited passages with Greek words and had no English; the
exporter now asks the adapter's own rule (`sources.unread`), so a passage inside a division the adapter does
not read owes no English; requeued, the batch exports on resume. The fortieth (09:07): Cyril of Alexandria
*In XII Prophetas* (`tlg4090.tlg001`, Pusey 1868, 13 and 7 apparatus abbreviations and 11 sigla in two units):
on two pages the footnote's critical apparatus runs on as text of the paragraph, from its first line number
through the line breaks to the page break or the paragraph's end (19 such runs in 12 First1K files, 810 Greek
words; Pusey's Cyril, the CAG Philoponus, Simplicius and Ammonius, Dindorf's Chronicon Paschale; none in
Perseus); the rule in 4.1 now cuts the rest of the page from that line number. A first version counting
lemma brackets as marks also cut 66 scholia of Dindorf's Homeric scholia, which have the brackets, line
numbers and sigla of an apparatus and no Latin abbreviations: the count is of abbreviations alone, and the
corpus survey of every candidate rule is what catches this. Requeued; the catalogue rebuilt (section 2). The forty-first (13:32, 2026-11-11): Galen *De compositione
medicamentorum secundum locos*, *per genera* and *De antidotis* (`tlg0057.tlg076`–`078`, Kühn 1827, five to
twenty-six single Latin capitals in each of 29 units): the half sign of the receipts' measures, set as a Latin S
with a double prime (476 in 5 First1K files), counted by the sigla check as a manuscript siglum; the adapter
now reads it, and the astronomers' half set as L with a keraia (64 in Rome's Theon, pending), as the fraction
½ (4.1), and drops the byte-order marks and zero-width spaces Kühn's files carry between the words (2,063 in
92 files). Neither rule changes a Greek word count, so the catalogue stands. Requeued once the batch ended
(the resume re-chunks the batch's other works too, so the two half signs of *De theriaca* are translated
again); the eleven finished batches whose text the rules change (66,182 Greek words in 270 of their 6,400
chunks; the pseudo-Galenic receipts of `tlg0530` with twelve half signs among them) set back with `requeue
--redo`, so only the chunks the rules changed are translated again. The forty-second (14:20, 2026-11-11, at the
user's request, no failure): the angle sign ∠ the previous rule left in Heiberg's Ptolemy as "the ½ sign" is,
the survey of all 9,003 in 42 First1K files shows, the half only with a prime or after a small-letter numeral
(1,657) and the encoder's capital delta everywhere else (7,346: "ΑΒΓ∠Ε", "∠ημοσθένης"); the rule in 4.1
reads it as ½ or Δ by that shape. The catalogue was rebuilt (section 2; the delta is a Greek letter, so a
few word counts rise, none past the tolerance) and the ten finished batches with the sign (`tlg0065`,
`tlg0075`, `tlg0363`, `tlg0559`, `tlg1181`, `tlg1210`, `tlg1764`, `tlg1799`, `tlg2029`, `tlg2032`) set back
with `requeue --redo`. The forty-third (00:02, 2026-11-12, Aristotle `tlg0086.tlg003` quarantined on its own in
batch `tlg0086-first1k_01`): two shapes. In the text file, the editor's variant readings in parentheses with a
Greek word and an apparatus abbreviation ("(… cod.)", "(leg. …)"), which the parentheses rule kept for the
Greek word; the survey of both clones finds 119 in 27 files, every one the editor's, so a parenthesis or
bracket holding an apparatus abbreviation goes whatever else it holds (4.1). In the second file, Kenyon's
testimonia: the editor's Latin prose between the Greek quotations (6.7 % of the words beyond the source
abbreviations), OCR-broken variant parentheses and digits, a file the checks rightly stop; the queue now
runs a work without the edition file that fails when its other files pass (above), and the row says so.
Requeued; the catalogue rebuilt (section 2); the finished batches holding the parenthesis shape set back
with `requeue --redo`. Ollama
unreachable at preflight stops the queue (systemd restarts it after a delay, so it waits
for Ollama to come back). Disk below threshold stops the queue. Nothing waits for a human
answer; everything a human might want to look at is in QUEUE.md and the per-batch
RESULTS.md. The forty-fourth (02:34, Zonaras' *Argumenta* `tlg3135.tlg011`, 2.5–2.9% digit runs in two units): the edition's footnote marks set as a number with a closing parenthesis after a word or its punctuation ("… 3) …", "….1) …"; 284 in the file, its 117 footnotes opening with the same numbers, the notes themselves already dropped); the survey of the three clones finds 588 in 56 Greek files, 503 after a Greek word or its punctuation, so such a number goes unless it closes a parenthesis opened in the block; eleven finished batches holding the shape set back with `requeue --redo`, the batch itself requeued at the restart below. The same night showed the forty-third's queue rule needed a restart: the queue process runs the runqueue.py it loaded at its start (2026-11-09), so the Aristotle work resumed at 02:32 was quarantined whole again by the old code; STOP written at 02:35, the launcher started again after the running batch, both batches requeued then. The forty-fifth (04:59, Philodemus *De musica* `tlg1595.tlg221` in the redo batch `tlg1595`, 2.5% digit runs in one unit): the fragment headings of a Herculaneum papyrus edition, volume, page, fragment and letter ("VIII 145 fr. 6 Α"; 25 in the file, 60 of the unit's 127 digit runs), which the label-heading rule missed because the homoglyph rule had made the fragment's Latin letter Greek before it; a heading with no Greek word of two letters, no word mixing the scripts and a digit or a Latin word is the editor's label (167 in 61 files; an OCR's title in mixed capitals, 57 in 18 files, stays); nine finished batches holding the shape set back with `requeue --redo`, the work requeued. The forty-sixth (05:36, Theocritus `tlg0005-perseus`, a redo batch, export refused: one passage without text): the edition prints three lost lines of an idyll as one line of lacuna dots numbered for the range; the retranslated speech had one English line per Greek line, so the exporter aligned the dots under that reference and its completeness check, which asked only whether the English had a word, refused; the check now asks, as its missing-passage check already did, whether the Greek passage has words, so a line of lacuna dots alone owes no English and may be rendered as the dots; requeued (export only, the drafts on disk).
