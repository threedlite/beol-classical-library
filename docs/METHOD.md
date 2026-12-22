# Method

This document describes what translate_kit does and why each step exists. Examples come
from the reference work, Ibn Khaldūn's *Muqaddimah* (classical Arabic → English).

Governing priorities, in order (when they conflict, the earlier wins):

1. **Fidelity.** Nothing is added, dropped, summarized or modernized.
2. **Consistency.** One source term gets one rendering; one name gets one spelling.
3. **Readability.** Plain, grammatical prose, improved only within the limits of 1 and 2.
4. **Standalone operation.** Every decision is made by the local models under a written
   procedure, so the kit can run on a new work with no human or cloud model in the loop.
   Work-specific rules written by hand (term lists, regexes for formulas, style rules)
   are avoided: they do not carry over to a new work, and they are fragile even on the
   work they were written for.

## Models and roles

| model | roles |
|---|---|
| `gemma4:31b` | drafter A; synthesis, revision, fluency, repair, glossary and name-spelling adjudication; reviewer |
| `muse-glimmer:latest` | drafter B; reviewer |
| `granite4.1:30b` | drafter C; reviewer |

All three also propose glossary candidates, vote in the sense check (§8b), verify each
other's objections (§8b), vote on name spellings (§8c) and judge the evaluations
([EVALUATION.md](EVALUATION.md)).
Every stage is model-driven: no human or external model writes or edits any translation,
glossary entry or repair.

The three were chosen by a benchmark of local models on hard passages of the reference
work, rich in terms of art (عصبية, ملك, عمران), archaic vocabulary and rhymed doublets.
Domain knowledge matters more than size: a 120B general model ranks below all three, and
it is slow because it does not fit in 32 GB of VRAM. gemma4 writes the best English with
near-top accuracy, muse-glimmer is the most literal and faithful, and granite4.1 is
steady. Three models from different families give independent drafts and independent
reviews. For another language pair, choose models by a pilot (see
[NEW_WORK.md](NEW_WORK.md)).

## 1. Source preparation (`sources.py`)

The input is `src/units.json`: an ordered list of units (pages, files or parts). Each unit
is a list of blocks, `["h", heading]` or `["p", paragraph]`; a block of a cited edition
carries its citation as a third element and, when the encoder tagged words in it as another
language (`xml:lang`), their count as a fourth. Only the author's text belongs there.

- **Editorial apparatus is removed** in the adapter, because a modern editor's notes can be
  under copyright even when the work is not. The one exception is a cited unit of a Greek edition
  whose text the encoder put inside `note` elements and nowhere else (the Suda's entries Αι 73 and
  Κ 1755, a chapter of Aristotle set as notes page by page): its notes are read when together they
  hold more Greek words than Latin-script ones, no apparatus shape, no editor's `resp` and no other
  `xml:lang`, a rule drawn from the ten such units in the two Greek clones (NEW_WORK.md). The Wikisource adapter removes `<ref>`
  footnotes, reference lists, header and navigation templates, and note labels. The cts
  adapter's list is in [NEW_WORK.md](NEW_WORK.md): TEI apparatus elements, and editorial matter
  printed as text (a numbering label, a paragraph's own number (with a period or bare), a scholion's manuscript attribution after a tilde, a numbered list's numbers or an editor's numbering of the sentences inside a paragraph (a scholion's line address, in a division keyed to the commented text by `corresp`, stays), a reference in parentheses, an editor's page reference (Bekker, Stephanus, with the editor's name after the page), the editor's source line or chapter numeral heading a paragraph and his reference between the sentences ("Suid. s.v.", "II.", "cf. schol. or. I 69"), a paragraph that is only a Latin title, a
  footnote mark (bare, with a closing parenthesis, or a letter in an edition whose lettered keys run through the alphabet), line number or manuscript folio between the words, the editor's attribution of a scholion or reading to a manuscript or hand (between the words or closing the block), a paragraph nobody tagged as another language that is the editor's prose (no Greek word, or ten or more Latin-script words four times its Greek), a
  footnote or apparatus entry the encoder left as a paragraph, the editor's note of a manuscript's reading closing a block, the page's apparatus left running on
  as text to the page break, the edition's own indices (of words, names, passages or the authors a catena quotes), addenda, sigla and collations cited as divisions of the
  work, the rest of a footnote the encoder closed too early, a byte-order mark or zero-width space between
  two words, a parenthesis holding an apparatus abbreviation, the editor's variant reading). A tokenised edition (`w` and `pc` tokens, the Patristic Text Archive) reads as running
  text: a punctuation token attaches to its word.
- **Order** comes from the source's own tables of contents (`--toc`). Only links in list
  items are followed, because header templates also carry previous/next/parent links.
- **Duplicates:** redirects resolve to one canonical page, and identical units are dropped.
  A naive fetch of the *Muqaddimah* is about 40% duplicates.
- **Overlap:** if a unit ends with an abridged copy of chapters that the next unit opens
  with, the abridged copy is cut.
- **Chapter titles inside paragraphs:** a paragraph's first line that matches
  `chapter_regex` becomes a heading.
- `sources.py fetch --work DIR` rebuilds all of this from the `source` block of
  `work.json`. Raw API responses are cached in `src/raw/`.

## 2. Chunking (`kit.py chunk`)

Chunks hold about `target_words` (default 250) source words and are paragraph-bounded:

- A heading always opens a chunk and never ends one. A heading that is all the text of its cited
  passage (Ptolemy's table chapters: a heading and the table as figures) carries the passage's
  citation marker before the heading marker, `⟦1.11⟧ ⟦#⟧ …`, also when it opens its unit as the
  unit's title; every other heading carries none, since the prose after it is cited.
- A short chapter ending (under `min_tail` words) is folded into the previous chunk.
- A paragraph over `max_words` is split at sentence ends.
- A single sentence over `max_words` is cut at a **clause boundary** defined by the
  language profile. In Arabic that is a word ending in ، or beginning with the
  conjunctions و/ف; in Greek a word after `,` `·` `:` `;`, a prepositive conjunction
  (καί, ἀλλά, ὅτι, εἰ, ἵνα, ὡς …) or the word before a postpositive particle (δέ, γάρ,
  μέν, οὖν …). A bare word cut is used only if no boundary exists, and both kinds of
  cut are counted in the log.
- Word counts use the language profile; CJK languages count characters.
- **Citations** (works whose units carry a passage reference on each block, from the `cts`
  adapter; `cite_marks` set in work.json): the chunk text carries a marker such as `⟦3.12.4⟧`
  where each cited passage begins, a passage cut into pieces marks its continuations `⟦3.12.4+⟧`,
  verse lines (`v` blocks) stay one per line and are never split, and the chunk records its
  `refs`. The prompts tell the models to copy each marker unchanged at the same point of the
  English; the mechanical check requires every marker once, in the source's order, then judges
  each cited passage against its own source (no text at all is a hard problem at any length, a
  verse line left out; for a passage of 12 or more source words so is a length outside half
  the lower and twice the upper calibrated chunk bound: a chunk-level ratio
  cannot see one passage lost among many; when markers were dropped the text is judged as assembly
  will fold it, a range against the passages it covers; text before the first marker belongs to the
  first passage, a heading line right before a marker to that marker's passage, and only tokens
  with a letter or digit count, so lacuna dots alone are no text),
  and strips the markers before the chunk length check; a passage marked on every line (verse)
  must have as many lines in the rendering, since the exporter aligns verse line by line only then
  and a line short is a line dropped or merged; a speech cited as one range and rendered in fewer
  lines than it has is served whole under its first line, and the file says which source lines
  it covers (TEI `corresp`, their CTS URNs), which the viewer's PDF export sets against it; a line the
  edition's own scheme cannot cite (a direct-child pattern does not descend into a speech or a line
  group: Perseus's Theocritus) is served under its division, as the edition cites it, and the viewer's
  PDF export sets the division's lines against that passage;
  reviewers, the fluency editor and the judges are told to ignore them. A model that rewrites a marker as a heading or label (`## 8.7.1`, `**8.7.1**`,
  `8.7.1.` at the start of a line) has it put back deterministically (`restore_marks`, which also
  moves a marker written after a heading's `## ` before it, and relabels a line-by-line source
  rendered with the same number of lines but not its markers by position, line i of the rendering
  taking the markers of line i of the source: a model's label is less reliable than the line it
  stands on) on every
  synthesis, revision and conformance output and once more at assembly; and no rewrite is
  accepted that loses markers the text before it had (revision, conformance, fluency pass and
  repair guards), since a lost marker is a passage the viewer cannot show. Markers that are
  still missing at assembly (a single low-effort draft and its redraft can both drop them) are
  folded by `force_marks` into one range marker per run of missing references (`⟦48-49⟧` at the
  chunk start, or the kept marker before the run widened to a range, whose later repeats on verse
  lines join the range; a run of one reference,
  fourteen table-of-contents entries all cited `1.TOC.2`, becomes that reference, not a range), so
  the passages stay in the citation map under their first reference; the quality report counts such chunks. The
  opposite error, a marker in the final text that is not the chunk's own (the heading marker left
  in place, the prompt's example marker copied by a model, an invented reference), is no passage:
  `drop_foreign_marks` removes it at assembly and its text stays in the passage it is in (a
  low-effort final has no repair round, so the mechanical check's hard flag alone does not remove
  it). A citation marker a model wrote after a heading's `## ` (`## ⟦1.1⟧ A certain island…`) is
  moved before it on every final text (`heading_after_marks`): the passage begins at the marker, and
  split as written the `## ` became the passage's lead and was served as the text `##` (189 passages
  of 34 served low files, 2026-12-01). A passage rendered as nothing but `## ` heading lines, where its source passage has no
  heading marker, is text a model set as a heading (a chapter whose bracketed title opens its
  paragraph, a lexicon's one-line entry, every verse of a quoted speech): `headings_to_text`
  drops the markers and keeps the lines, since a line-level passage left empty makes the export
  refuse the file and a prose one becomes a `head`; a heading line before other text (an
  epigram's lemma) and a heading-only passage whose source has heading markers stay. Works
  without `cite_marks` (the Muqaddimah) are unchanged.

## 3. Glossary built by the models (`glossary.py`)

Terminology consistency usually needs an expert's term list. Here the models build it:

1. **Discovery.** Every drafting model reads 24 samples of about 700 words, spread evenly
   over the whole work. Each lists technical terms and key concepts, titles and offices,
   fixed formulas (blessings, invocations, set phrases) and proper names, copied exactly
   as written.
2. **Selection.** Candidates are normalized with the language profile (clitics, possessive
   suffixes and spelling variants are folded). A candidate is kept if it:
   - occurs at least 3 times in the whole work;
   - occurs in no more than 50% of chunks (otherwise it's a function word); and
   - was proposed by at least 2 models, or occurs at least 15 times.

   Up to 90 terms and formulas and up to 110 names are kept, ranked by model agreement
   and frequency.
3. **Rendering vote.** Every model sees each term with three passages where it occurs, from
   different parts of the work. It proposes the single rendering to use throughout, says
   whether the term is used in clearly different senses, and says whether it is really a
   term at all, or an ordinary word in its everyday sense.
   - Placeholder answers ("ambiguous", "n/a") don't count as proposals.
   - A majority "ordinary word" verdict drops the item.
   - A rendering at least two models agree on wins. Agreement is computed on content-word
     stems, ignoring case, articles and parenthetical additions.
   - Otherwise the synthesis model adjudicates among the proposals, with the passages in
     front of it.
   - Names follow the language profile's transliteration convention (IJMES style for
     Arabic and Persian).
4. **Critic.** Every model checks every decided entry against two passages: right meaning
   (not a broader, narrower or different term), right kind (a name rendered as a name, an
   ordinary word not treated as a name), and the transliteration convention. A majority
   objection sends the entry back to adjudication with the critics' comments. Typical
   catches: "Commander of the Faithful" for plain أمير, "the Abbasids" for the person
   al-ʿAbbās, and unmarked transliterations.
5. **Collisions.** Distinct source terms that ended up with the same rendering are
   re-decided together: give them distinct renderings, or confirm they are synonyms in
   this work. This keeps central distinctions such as العمران vs الحضارة, which a
   per-term vote can render identically ("civilization").
6. **Dual-use names.** Many names are also ordinary words: الحسن is al-Ḥasan or "the good",
   and المهدي is al-Mahdī or "the guided one". The models see six passages from across the
   work and judge, passage by passage, whether the form is the name. If a majority judge
   any usage to be an ordinary word, the entry becomes advisory, so the engine never forces
   the name onto the common word. A forced name turns "from the good to the ugly" into
   nonsense, or الحسن والحسين into "good, al-Husayn". The check applies to single-word
   names only: single words are the ones that are also ordinary words (سيف "sword", يزيد
   "he increases", السند "chain of transmission"), while multi-word names (ما وراء النهر,
   بني العبّاس) are flagged by the models only out of over-caution.
7. **Spelling convention for names.** Adjudication often returns plain-ASCII forms
   (al-Rashid, Mu'awiya), so a final pass respells every name in the language profile's
   convention. A respelling is accepted only if it is the same name: identical letters once
   diacritics, apostrophes, hyphens, case and a leading article are ignored. The pass can
   therefore change orthography but never meaning (al-Rashid → al-Rashīd is accepted;
   "the Maghreb" → "al-Maghrib", which swaps an English exonym for an Arabic form, is not).
8. **Feedback from reviews.** After the first review round, the kit looks for mandated
   renderings the reviewers object to repeatedly: an issue that quotes the term in the
   source and the rendering in the target, at least twice and in at least 10% of the chunks
   containing the term. Each such entry is re-adjudicated once with the objections attached,
   and **becomes advisory whatever the outcome**: the reviewers have shown that the models
   do not agree on one rendering for the term, so forcing any rendering of it, old or new,
   is unjustified. The adjudicator's answer (changed or kept) is what the prompts recommend
   from then on. The revision rounds work with the glossary as updated by this pass, because
   revisions recompute the automatic checks rather than reusing the old ones. There is no
   second pass after the last round: re-deciding core terms at that point changes the
   vocabulary after most chunks have passed review, and terminology conformance (§7b) then
   rewrites hundreds of chunks that the blind evaluation rates worse than before. The pass
   catches glossary errors the glossary critic missed, such as الصناعة = "art" where it means
   "craft", by withdrawing the mandate.
8b. **What counts as a rendering.** A rendering is stored only if it is one: in the target
   script, at most seven words, no semicolon, and none of the words that mark an instruction
   a model has written into the field ("render X as Y", "for the first occurrence", "depending
   on context"). Every rendering is normalised before storage and use: Unicode NFC,
   typographic hyphens (U+2010–U+2013) to ASCII hyphen, whitespace collapsed. Proposals that
   fail are dropped at adjudication, and an entry with no valid rendering is left out of the
   glossary rather than forced.
9. **Modes.**
   - **hard:** a miss is sent to the reviser.
   - **soft:** the models judged the term ambiguous, or it is a single word found in more
     than 25% of chunks. A miss is reported, never forced.
   - **count:** formulas. The rendering must occur exactly as often as the formula
     occurs, which catches both dropped and invented blessings. Formulas come from
     discovery, not from hand-written patterns, and are matched token by token with
     spacing-tolerant normalization. Hand-written patterns miss spelling variants (a
     separately written و, عليه الصلاة والسلام), and every miss becomes a false "added
     formula" flag that tells the reviser to delete a real blessing.
   - Only multi-word, unambiguous formulas are count-checked. A one-word "formula" is
     often an ordinary word in context (اللَّهمّ is usually "unless" in the
     *Muqaddimah*).

`glossary_build.json` keeps every proposal, vote, critique and adjudication, and nobody edits
the glossary by hand.

**Applying the glossary.**
- **Per-passage lists:** each prompt lists only the entries that occur in that chunk. That
  keeps prompts short even with 200 entries, and focuses the model on what matters.
- **No parentheticals in prompts:** renderings are shown without their parenthetical
  transliterations. Otherwise models repeat "(ʿumrān)" at every occurrence, and the
  reviewers rightly flag it as an addition.
- **Exact name matching:** names match exact word forms only:
  - no possessive suffixes, so الأبواب ("al-Abwāb", a place) is not forced onto أبوابه
    ("his gates");
  - a name written with the article requires the article, so it is not forced onto the
    common noun in أبواب الإمارة ("the branches of authority");
  - only the conjunction and preposition proclitics are stripped.

  Concepts match with suffixes, so عصبيتهم counts as عصبية.
- **Nested entries:** an entry whose every occurrence lies inside a longer matched entry
  (العبّاس inside بني العبّاس) is not listed separately.

## 4. Drafts

Each drafting model translates every chunk independently. Its context is the tail of its
own previous chunk, for continuity of terms and argument, plus the passage's terminology
block. The models run one at a time over the whole work, so each model is loaded once
per stage.

**Entry-based texts** (scholia, a commentary keyed to its text, a lexicon) are about words: the
headword before "]" and the words a note discusses (a reading, a form, an accent, a spelling) are
the object of the text, not text to translate. The kit decides the shape from the source
(`entry_text`: a tenth of the paragraphs with a lemma bracket, half of them opening with the
address of the line commented on, or a Greek headword heading each entry), unless work.json says
(`entries`). For such a text every prompt carries two more rules: the headword is copied in the
source script, then "]", then the translated note (a headword heading as "## ἄβιος (without
livelihood)"); a word discussed as a word stays in the source script with its meaning in single
quotation marks at its first occurrence, and nothing is transliterated. The reviewers are told
that such a kept word is not an omission and that a transliteration is a mistranslation; the
fluency editor ignores source-script words. The mechanical "no source script in the output" check
is replaced by `entry_checks`: the headwords are owed in the source script (as speaker labels are
in drama), every other source-script word in the output must be a word of the passage, and the
output must still be mostly in the target language. Without these rules the Greek low pass of
2026-11 transliterated the headwords ("herkos odonton]") and the high run of 2026-12 translated
them away, which in a note on a variant reading loses the note's point (GREEK_PLAN 4.6).

After drafting, **length bounds are calibrated** from the drafts themselves. For each
chunk the kit takes the median of target words per source word across the drafts. The
bounds are set at the 3rd and 97th percentiles, widened by 15%. Outside them a text is
probably missing or adding something. This replaces fixed ratios, which differ between
language pairs.

## 5. Synthesis

The synthesis model receives the source passage, all drafts (labelled as witnesses, not
authorities), the terminology block, and the previous chunk's final text. It works
through the source sentence by sentence and writes what the source supports. It must not
include anything absent from the source even if every draft has it, and must not omit
anything present even if every draft omits it. If the result fails a mechanical check, it
is retried once with the problems listed, and the retry is kept only if it is better.

## 6. Cross-validated review

Every reviewer model (by default, all drafting models) checks the final text against the
source on its own. Its prompt asks for OMISSION, ADDITION and MISTRANSLATION only, each
quoting the source and target words, or the single word OK.

- **Why several reviewers:** each model catches real errors the others miss. One finds a
  reversed relation ("Rustam's hosts *with whom* Saʿd marched", where Saʿd marched
  *against* them), another a wrong word sense ("his closest attendants were 1,400
  horses"). A single lenient reviewer passes most chunks with such errors left in.
- **Merging:** issues are grouped across reviewers when their quoted source words overlap.
  Each group carries an agreement count (1/3, 2/3, 3/3).
- **Mechanical checks** run alongside:
  - source script left in the output (a drama's speaker labels, "Name:" on its own line, are
    copied verbatim by the register and are owed as such; they are no source script and carry no term);
  - a preamble ("Here is the translation");
  - length outside the calibrated bounds;
  - missing heading lines, and a heading line without text (`##` alone, or `## ⟦1.1⟧` with only a
    citation marker: the check reads the text without its markers; a drafting artefact that the
    exporter refuses in verse and would serve as text in prose; the Greek low pass left one in 320
    of 299,632 passages of 20 works, none at medium or high);
  - glossary terms (hard misses only) and formula counts;
  - optional user-supplied `count_rules`.
- An empty review is retried and never counts as a pass.
- A chunk **passes only if no reviewer raised anything and the mechanical checks are clean.**
  For the final text, a single-reviewer issue that every other reviewer rejects on
  verification (§8b) no longer counts.

## 7. Revision

The reviser (the synthesis model) receives the source, the current text, and the grouped
problems with their agreement counts. It is told that reviewers are often wrong, though
problems raised by several are more likely real. It fixes the real problems with minimal
changes and leaves false alarms alone. Guards: a revision is discarded if it is
mechanically worse or more than 30% shorter.

Review and revision repeat for up to `max_rounds` (default 2) rounds. Problems still open
go to `QUALITY_REPORT.md`, highest agreement first.

## 7b. Terminology conformance

Glossary feedback (§3) changes which renderings are forced after some chunks have already
passed review with the old glossary, and a revision can miss a mandated term. Without this
stage the book could switch terminology midway. Because feedback only ever withdraws a
mandate (§3, item 8), the chunks this stage touches are those missing a term that was never
contested, and the stage stays small.

After the last review round, every chunk whose text still fails a terminology or formula
check gets a targeted revision told to change only the required wording. The edit is kept
only if all of the following hold:

- it stays within ±10% of the length;
- the texts are at least 85% similar character by character;
- it reduces the terminology problems;
- it adds no other mechanical problem.

The fluency pass then starts from the conformed text. Edits that fail the guards leave
the chunk failing its term check, so it goes to targeted repair (§8b).

## 8. Fluency pass

This pass is borrowed from the editorial practice of reading the translation alone:

1. An editor model reads the final text **without the source** and lists sentences that are
   ungrammatical, unclear or ambiguous, quoting them exactly.
2. The synthesis model rewrites **only those sentences**, with the source in front of it,
   and returns `old → new` pairs. The kit applies only exact matches of listed sentences
   whose length stays within 0.6–1.6×, so nothing else can change.
3. All reviewers review the polished text from scratch. The polished version is kept only
   if its reviewer burden (the sum of agreement counts, plus 2 per hard mechanical
   problem) and its hard mechanical problem count are no worse than before. Otherwise the
   chunk keeps its pre-polish text.

## 8b. Targeted repair (`kit.py repair`)

Whole-passage revision leaves some issues open even when several reviewers agree on them,
for two reasons:

- **The rewrite is discarded.** A rewrite that breaks a guard anywhere in the passage is
  thrown out whole, along with the fix it contained.
- **The glossary is the error.** A mandated rendering can be wrong in a particular
  passage, where the term is used in another sense: العجم "the non-Arabs" where the text
  means mute animals, or الصنائع "arts" where it means protégés. The reviser cannot fix
  it, because changing a mandated term counts as a new mechanical failure. On the
  reference work, about a quarter of the agreed issues left after revision are of this
  kind.

Repair works on the final text, after the fluency pass:

1. **Sense check.** A mandated term can be missing from a translation because the term is
   used in another sense in that passage (النفس "the soul" where it means "himself"), and
   no reviewer objects because the translation is right. For each mandated term the final
   text does not render, every reviewer model reads the source passage and answers, per
   term, whether the mandated rendering fits its sense there. A majority "no" releases the
   term for that passage (`sense.json`). The vote sees only the source, so a translation
   cannot argue its way out of a term. Terms the vote keeps stay a problem for repair.
2. **Verification of single-reviewer issues.** Most open issues are raised by one
   reviewer only, and many of those are false alarms. Each one goes to every other
   reviewer, who checks the source and answers VALID or INVALID. A confirmed issue gains
   the confirmers in its agreement count, so repair treats it as agreed. An issue every
   other reviewer rejects is dismissed: it stays in the record but no longer blocks a
   pass. Results are tied to the text they judged (`verify_<origin>.json`), so every
   repaired text is verified afresh (step 6).
3. **Selection.** Chunks whose current review has an issue raised by 2+ reviewers, or a
   hard mechanical failure. These include terminology still unconformed after §7b.
4. **Release.** A hard glossary term that 2+ reviewers object to in this passage (an issue
   quoting the term in the source and its rendering in the target) is released for
   this passage only. It is shown as "usually X (choose by sense)" and checked as
   advisory. Elsewhere it stays mandatory.
5. **Exact edits.** The correcting model sees only the agreed issues and the failing checks,
   and answers with `old → new` replacements. An edit is applied only if its `old` occurs
   exactly once, so nothing outside the edited phrases can change. A chunk's first
   correction is written by the synthesis model; when an attempt is rejected, kept with an
   objection still standing, or proposes no edit, the next round's correction is written by
   one of the reviewers who raised the open issues, other than the last writer, taken in
   turn (`repair_model`). A reviewer who keeps rejecting a rendering is thereby asked to
   write the one it wants; across the 13 failed high runs of 2026-11 the synthesis model's
   corrections were rejected 1,937 times in 2,926 rounds, 1,216 of them with a targeted
   issue still standing.
6. **Cross-review gate.** All reviewers review the edited text from scratch, and its
   single-reviewer issues are verified as in step 2. Both sides of the comparison are
   therefore cross-validated in the same way. Without this, the text before would carry
   confirmed counts and the text after raw ones, and an edit that introduces an error only
   one reviewer notices would look like an improvement. The edit is judged by what it was
   asked about (`edit_outcome`): a targeted issue is *resolved* when no agreed issue of the
   edited text is about the same place (quoted source words overlapping as the reviewers'
   lines are grouped), and a new agreed issue lies *inside the edit* when its quoted target
   words occur in the edit's new text. The edit is kept only if all of these hold:
   - it resolves at least one of the issues it was asked about;
   - no new agreed issue lies inside the edited words;
   - no hard mechanical failure is added, and every citation marker is kept.
   An edit asked only about failing checks (no agreed issue) is kept when the agreed burden
   (agreement counts of 2+ issues plus 2 per hard failure) goes down. New agreed issues
   elsewhere in the passage do not reject the edit: the reviewers raise them against words
   the edit did not touch and did not raise them against the same words before, they stay
   in the record, and the next round takes them up. Before this rule the whole passage's
   burden had to fall, and reviewer noise on untouched text rejected 352 of the 641 rounds
   that had resolved every issue they targeted (survey of the 13 failed high runs).
7. **Vote on a removed rendering.** A mandated glossary rendering that the text before
   carried and the edited text no longer does (a hard term check newly failing) is put to
   the sense vote of step 1 (`sense_r<round>_<key>.txt`); a majority NO releases it for the
   chunk, and both sides are then checked without it. The glossary is built by the models
   and can be wrong for a passage: a key that is a stem shared with an unrelated word, a
   name conflated with a place, a word used in another sense. Such a term blocked 119 of the
   1,937 rejected rounds in the survey, 26 of them with every targeted issue resolved and
   no other objection.

Rounds repeat until the gain diminishes. After each round, the issues the round's edits
targeted (plus, for checks-only edits, the failing checks) are compared with what the kept
edits resolved. The loop stops when a round resolves less than `repair_min_gain` (default
5%) of them, when no chunk needs repair, or after `repair_rounds` (default 8) rounds. The
cap bounds the running time. Each round is smaller than the last, because only chunks with
agreed issues take part. The gain is computed from the saved decisions, so a resumed run
stops at the same round. A later round continues chunks whose previous repair was
accepted, retries those whose repair was rejected, and takes up chunks whose issues were
confirmed since. A chunk for which the model proposes no edit is asked once more in the
same round about its failing automatic checks alone, with a note that each check is a
mechanical comparison with the source and that the place it points to should be corrected
if the problem is real; when that yields no edit either, another model (step 5) is asked in
the next round, and a chunk two models find nothing to change in is not retried. A retry
after a rejection shows the model its rejected edits and the reviewers' objections to them,
and asks for a different correction; a round after a kept edit that left an objection
standing shows the kept edits and asks for a different correction of what still stands.
Each round writes `repair_<r>_edits.json` (with a hash of the text it edited and the
model), `repaired_<r>.txt`, `review_r<r>_*.txt` and `repair_<r>.json` (the decision, the
counts of targeted, resolved, persisting and new-inside-the-edit issues, burdens, model and
released terms). Decisions are recorded as made by the verified gate; a repair stage run on
older decisions makes them again, and when a decision changes, the later rounds of that
chunk, which started from the other text, are removed and redone.

A change to the repair logic is applied to finished work by setting the work back to before
the stage, never by editing it: `kit.py retire --stage repair` removes every round's files
(`REPAIR_FILE`), the reports and evaluation (`out/`), the export copies and `STATUS.txt`, and
keeps the first sense check, the verification of the text before repair, `sense.json` (a
release is a judgement about the passage, whichever round asked) and `names.json` (votes
cached by spelling group); the next `all` then redoes repair, names, assembly, evaluation and
export from the unchanged drafts, reviews and polish. After a stricter mechanical check,
`kit.py retire --stage draft` retires only the chunks whose final text the current checks
reject, and the next run translates those again from the start; the others keep everything.
The queue does this for a finished run with `kit.py queue requeue <name> --redo --stage
repair|draft [--effort high]`. The change is
measured first on a copy with `scripts/repair_probe.sh` (retire, then `kit.py repair`,
then the gate's agreement line of the original and the copy).

## 8c. Name spelling (`kit.py names`)

The glossary fixes the spelling of the names it holds (at most 110). Every other name, and
every name element inside a longer name, is spelled by each model as it goes, and the
glossary check deliberately ignores diacritics so that a term counts as rendered in any
orthography. Left alone, a book therefore mixes Abū and Abu, ʿAbd and Abd, Muḥammad and
Muhammad. Reviewers never flag this, because it is not a fidelity error.

The stage works on the whole final text at once:

1. Every capitalized token (a possessive 's and a leading article excluded) is grouped by
   its letters once diacritics, ʿ/ʾ, apostrophes, hyphens and case are ignored. Groups with
   more than one spelling are the candidates.
2. A group containing a spelling used by a glossary name takes that spelling: the glossary
   is the work's convention.
3. Every other group goes to every reviewer model, in batches, with a passage per spelling.
   Each model says whether the spellings are one name or word, and which spelling the
   language profile's transliteration convention requires. A majority must agree that
   they are one name; otherwise the group is left as it is, because spellings that differ
   only in diacritics can be different names. A spelling at least two models give wins;
   otherwise the synthesis model adjudicates among the proposals.
4. A proposed spelling is valid only if it is the same name as the group (same letters
   once diacritics and apostrophes are ignored, as in §3.7) and contains no source script.
   Orthography can change, meaning cannot.
5. The resulting map is applied to whole tokens, article kept, wherever the book is
   assembled or judged. The per-chunk state is not changed, so repair can continue
   underneath; the map is kept only where it adds no hard mechanical problem to any chunk.

Decisions and votes are in `work/names.json`. Votes are cached per group, so a rerun after
further repair asks only about groups that are new.

## 8d. Title and author in the target language (`kit.py title`)

A translation is a book, and its title page and cover name the work and the author in the
reader's language. The clone's own metadata names them as a library catalogue does (`__cts__.xml`:
the work's title, for most of First1K in Latin, "Menippi periplus maris interni (epitome Marciani)",
and the textgroup's name, "Marcianus, of Heraclea"). For each source edition the synthesis model
receives those two names and the opening of the text with its final translation, and answers with
one JSON object: the author's name in the form the target language's scholarship uses (an epithet
of origin becomes "of …", no honorifics or dates) and the work's title as it is known in that
language where a customary title exists, else a plain rendering of the catalogue title, keeping a
parenthesis that distinguishes the work (an epitome, a fragment). A name on a cover must be spelled
right, and one model alone misspells (one wrote "Strategems"), so two models render the names, a name
both give (case and spacing aside) stands, and where they differ a third model picks one of the two;
a name without such a majority is not written. An answer is read only when it is one JSON object
whose two strings are non-empty, on one line, under 160 characters and free of the source script;
an edition without names in the target language gets none in the export, so the viewer shows the
catalogue's. `titles.json` caches the names and the votes by a hash of the inputs and the models, so
a rerun asks only when something changed; `kit.py retire --stage title`
removes it for a work finished before the stage existed, and the queue's `requeue --redo --stage
title` brings a whole set up to date. The export writes the names as a second `title` and
`author` with `xml:lang="eng"` in the TEI header beside the catalogue's, and the library entry's
label uses the English title; the viewer's PDF export sets them on the title page (the catalogue's
title in grey beneath) and on the cover.

## 9. Assembly and reports

- `out/<output_name>`: the translation, one chunk after another, headings as `##`, name
  spellings as decided in §8c. A passage whose final text the kit itself regards as
  uncertain, that is, with an open issue raised or confirmed by 2+ reviewers or a failing
  hard mechanical check, is followed by a note in a blockquote ("Uncertain passage: possible
  mistranslation at «…» (flagged by 3 of 3 reviewers)"). The note is composed from the
  review record, not written by a model, and the translation itself is left as it is: the
  reader sees where the doubt lies and what it concerns. The colloquial poetry of the
  reference work is where most such notes fall.
- `out/QUALITY_REPORT.md`:
  - counts of passed, still-flagged, polished, repaired and uncertainty-marked chunks.
    Review status is that of the final text: the review of the accepted repair or polish if
    there is one, else the last review round. Its mechanical checks are recomputed with the
    current glossary and the chunk's released terms;
  - the name-spelling stage's tally: groups unified, judged different names, undecided;
  - advisory terminology;
  - every open issue with the reviewers' quotes;
  - name-spelling variants left after §8c: groups the models judged to be different names
    or could not decide. They are listed, never auto-merged.
- `out/quality.json`: the report's figures as numbers for the exporter (source words, passages, passed,
  open issues by agreement, reviewers, effort, and `final_sha`, one digest of the final texts);
  `out/eval.json` carries the sign-test p values and `out/retest.json` (§10) the independent reading's
  figures the quality record leads with, used only while its `final_sha` is the book's.
- `out/draft_*.md`: the raw drafts.
- `work/manifest.jsonl`: one record per invocation, with model digests, Ollama version,
  kit version and commit (`-dirty` when the engine files differed from it), options, and
  checksums of the inputs.

**Cited works** (`cite_marks`): the book shows each passage number in bold where its passage
begins (markers a model turned into headings are restored first; the quality report counts
them); `out/<name>.cts.json` lists, per source edition, every passage with its reference,
English text (headings as `## ` lines, a `ref+` continuation joined to its passage) and the
chunk's uncertainty note, each of its items under the passage holding the phrase the reviewers quoted and the rest under the chunk's last passage, in source order. `kit.py export --into <clone>` (`export.py`) turns it
into one TEI translation file per work beside the Greek edition, nesting the English exactly as
the edition's `refsDecl` cites the Greek, extended where that declaration stops above the text's
numbered divisions (`sources.cts_patterns`: First1K's *De morbis* declares one level for the books
that hold its chapters; the translation's `refsDecl` carries the extended scheme, the levels named by
the divisions' own subtypes; a work in several edition files, the *Greek Anthology*'s
five volumes, is one translation holding every book in file order, so any passage resolves under
the one translation URN; the files must cite by the same scheme in depth and XPath, a level named
differently per file takes the union of the names, no reference may appear in two of them, and
each file's passages are validated against it), with a header that names the kit,
the three models and their digests, every edition file and its checksum, and the run mode (header
material copied from several edition files keeps each `xml:id` once, since libxml2, the viewer's
parser, rejects a document defining one twice). The header's `notesStmt` carries the run's **quality
record** so a reader can weigh the text rather than take a verdict: a `note type="quality"` paragraph
that leads with the figures of the **independent reading** of the finished text (§10, `kit.py retest`:
source words and passages read, passages the reviewers passed, open issues all reviewers agree on and
open issues a majority raises, each per 1,000 source words), gives beside them the counts at which the
repair loop stopped and says why those understate the rate (the loop re-reads a passage until a reading
finds nothing left, so the reading it stops at is the most favourable of several), how many of the
loop's open issues the reading raised again at the same place, the sign test of the final text against
the drafts, and the **relative quality score**: the reference rate of open all-reviewer issues per 1,000
source words divided by the reading's rate (1.00 equals the reference, higher is better, no upper bound;
a reading with no such issue is above every finite score). The score is given only like for like: the
reference (the queue's gate record, carried in `work.json` as `queue.gate`) must itself be the rate of
an independent reading of the kit's reference run (`basis` "independent", set by `kit.py queue reference
<work>` from that work's `out/retest.json`); a text without a reading gives the loop's counts, named as
such, and no score; a run without reviewers (effort low) says it was not reviewed; a work without a
reference gives the rates alone. One `note type="quality-part"` per run holds the same figures as
`measure` elements (a work translated book by book keeps one per book; each ranged export reads the
others back and the paragraph sums them, saying how much of the file the reading covers). The paragraph
states the counts' **reliability**: the score rests on the all-reviewer count, and the count a majority
raises varies between two readings of the same text by the same reviewers (§10), so it is given as an
indication. The `__cts__` description,
the line the viewer lists, repeats the rates and the score in one clause. Finished runs get the
record with `kit.py queue reexport` (assemble and export again, no model run). It adds the
`ti:translation` entry to the work's `__cts__.xml` (replacing an earlier one of the same URN) and
writes the text group's `__cts__.xml` when the clone has none (the viewer lists no work of a group
without it; one PTA group lacks it upstream),
re-parses the result and looks every passage up through the scheme's own XPaths (the scheme's
uncited elements between cited levels, an `lg` holding a section's lines or an untyped `div`
between the edition div and the first cited div, are written once per parent so those XPaths
find the translation), and refuses
to write when a passage has no text, a reference does not resolve, an `xml:id` is defined twice, the order differs from the
Greek, or (outside a range trial, unless `--allow-partial`) a Greek passage with a countable word
has no English (a passage that is only punctuation, Dio Chrysostom 11.138, is skipped by the chunker
and owes none; the words are counted after the adapter's own skip rules, `sources.not_text` and
`sources.editors_prose`, so a line that is only an editor's deletion or `surplus` reading with a note,
or a passage that is only the editor's Latin prose with a Greek title quoted inside, owes none either;
nor does a passage of a cited division that is the editor's prose throughout, `sources.editors_divisions`,
judged on the blocks the adapter reads from the same file: an excursus, a Latin version or a Latin preface
cited as a chapter of the work). A heading line (`## `) of more than 40 words in a passage is
written as a paragraph, not a `head` (`export.HEAD_WORDS`): a model opens a continuation with
"## " and the paragraph follows on the line; the editions' own headings run to 24 words at the
99th percentile, and a heading set as a paragraph loses nothing a reader needs, while a paragraph
set as a centred heading taller than a page broke the viewer's facing-page books.
It drafts `COMMIT_MSG.txt`; committing is the user's. `--dry-run` writes only the copies under
`<work>/export/`.

**Works without citation markers** (every other adapter) are cited chunk by chunk: chapter = the
adapter's unit, section = the chunk (`U002.010` → `3.11`), so `cts.json` always exists. For such a
work `kit.py export` first builds the source edition in that scheme from `chunks.json` (the
adapter's `§` heading lines become `head`, blank-line paragraphs `p`), with the textgroup and work
inventory files, under URNs derived from the language, author and output name (`cts` in work.json
overrides them), and then exports the English against it, so the viewer shows source and
translation aligned section by section (the Muqaddimah: `urn:cts:arabicLit:ibnkhaldun.muqaddimah`).

## 10. Evaluation

See [EVALUATION.md](EVALUATION.md). In short: review statistics, plus blind, order-swapped
pairwise judging by every reviewer model, comparing the final text against each draft or
against another method's output; `--align ref` compares two differently chunked runs of a
cited work on shared citation blocks.

**The independent reading** (`kit.py retest [--sample N]`, the last stage of `all` at every reviewed
level): the same reviewers read the final text once more, the lines are merged as a review round is,
the single-reviewer issues are verified by the other reviewers as the first reading's were, and the
agreed issues of the second reading are matched by place (`same_place`) against those of the record
the repair loop stopped at. `out/RETEST.md` and `out/retest.json` give the agreed issues of each reading
and those raised in both (Jaccard), the open all-reviewer issues of each and their rates per 1,000
source words, the chunks each reading passes, and `final_sha`, the digest of the texts read (a repair
after the reading makes it stale; the exporter and the queue's gate then ignore it until it is run
again, which costs nothing while the texts are unchanged, the reviews being cached by the text's hash).

Why the reading, not the loop's record, is the figure that counts: the repair loop re-reads a passage
until a reading finds nothing agreed left, so the record it stops at is the most favourable of several
readings of a noisy measure and understates the rate. Measured on four finished high runs (2026-12-01,
351 chunks, 91,157 source words; the Meditations, Julian's *Misopogon*, Diodorus 17 and 5): the loop
stopped at 9 open all-reviewer and 65 majority issues with 294 chunks passed; the independent reading
of the same texts found 50 and 256, of which 4 and 49 stood at the places the loop had left open, and
passed 200. Chunks the loop passed at their first review passed the second reading 65–80% of the time,
chunks it passed after eight repair rounds about a quarter of the time: a pass is partly a stopping
rule, not a property of the text. Verification is not the cause (the other reviewers confirm 35–40% of
single-reviewer issues in both readings). So the quality record leads with the reading's figures (§9),
the queue's gate judges them (`runqueue.gate`), the reference is the rate of the reference run's own
reading (`kit.py queue reference <work>`), and finished runs get their reading with `kit.py queue
audit` (reading, assemble, export, the gate verdict redone, one viewer refresh). An agreed objection
raised in only one of two readings is not a stable defect of the text; the share raised in both is the
reliability of the counts, and the majority count (49 of 65 and 256 matched) is given as an indication.


## 11. Settings

`entries` (work.json; default `null`): whether the text is a sequence of entries (section 4);
`null` lets the kit decide from the source's shape, `true` or `false` overrule it. The Greek
queue sets it from the catalogue's genre.

All calls use `temperature 0`, `num_ctx 16384`, `num_predict 4096`, `repeat_penalty 1.05`
and thinking off. Models stay loaded for 30 minutes and are explicitly unloaded between
stages, so only one ~30B model is resident at a time. Independent calls (reviews,
revisions, fluency, evaluation) run `parallel` (default 3) at a time; this only helps if the
Ollama server is started with `OLLAMA_NUM_PARALLEL` at least that large (REPRODUCING.md),
otherwise the second request waits. Drafts and synthesis run sequentially, because each
uses the previous chunk as context. `review_batch` (per reviewer key, default 1) lets a
reviewer check several passages in one call, sectioned by "## PASSAGE n"; a missing section
falls back to a single-passage call, so no review is lost. It applies to all of that
reviewer's checks (review rounds, fluency fidelity check, repair checks). The reference run
leaves it at 1: measured on 100 chunks, muse two-per-call found 55 issues against 78
one-per-call on the same text, so batching trades away the reviewer's thoroughness
(EFFICIENCY_PLAN.md, E7). `cite_marks`
(default none; `["⟦", "⟧"]` for works from the `cts` adapter) turns on the citation markers of
§2 and the `.cts.json` output of §9. `options_by_model`
(model tag → option overrides, default none) can give one model a smaller `num_ctx`: its
context cache shrinks so more sequences fit in VRAM, and every token inside the window is
computed exactly as before. A guard sizes each call by a conservative character count and
uses the full window whenever the prompt plus the output cap could exceed 80% of the small
one, so no prompt is ever cut; the call ledger records the window used and logs a warning if
a call came within 90% of it. Adopted for a model only when the ledger of a full pilot shows
at least 2× headroom (EFFICIENCY_PLAN.md, E10); the published configuration has none. It exists for a model with a fixed
per-call overhead (a hidden reasoning pass), and is enabled for a model only after its
reviews with and without batching have been compared on the same chunks (EFFICIENCY_PLAN.md,
E7); the published configuration has it off. Every call is recorded in `work/calls.jsonl` with its
stage, model, token counts and seconds (`kit.py status` summarises), which is how the cost
of a stage or a model is measured.

## 12. Known limitations

- **Single textual witness.** There's no manuscript collation; the source is taken as
  given.
- **Shared blind spots.** Reviewers are the same models that draft, so a misreading all of
  them share can survive. Agreement counts are evidence, not proof.
- **Temperature 0 is not bit-reproducible on GPUs.** Reruns can differ in wording. The
  evaluation numbers, not identical text, are the reproducibility target (see
  [REPRODUCING.md](REPRODUCING.md)).
- **Literal register.** Prose is faithful but often literal; the fluency pass improves
  clarity only where it is safe.

## 13. Effort levels

`effort` in `work.json` (`low`, `medium`, `high`; default high) chooses how much of the
pipeline runs, so a corpus can be covered cheaply first and improved later. A preset fills the
keys the work does not set itself; a work's own `models`, `max_rounds`, `polish`,
`repair_rounds`, `names` or `glossary_build` override it. At `low` the work's `models` still names the
set: the one draft is by its `synth`, and its drafters are the models that take up a chunk the drafter
cannot get past the checks and the judges of `eval`; nothing falls back to the kit's defaults.

| level | what runs | what the reader is told |
|---|---|---|
| `low` | the synthesis model drafts each passage once; the mechanical checks (length per chunk and per passage, numbers, structure, citations) run and a failing draft is redrafted up to `single_draft_retries` (3) times with the problems listed, each redraft kept only when it has fewer hard problems; a chunk still failing the passage or citation-marker check after them is taken up by each of the other two models in turn, one loaded at a time, and keeps the first text with fewer problems (`fallback.json` names the model; the quality report counts such chunks); a final whose passage check fails (a passage left as a bare marker or omitted) or that lacks a marker of the chunk's current text is drafted again whenever the work is resumed or run again; assembly. No glossary, review, fluency pass, repair or names stage. | the book header says the text is a single draft by one model, checked only by automatic tests and unreviewed; no uncertainty notes exist because nothing reviewed it |
| `medium` | glossary, three drafts, synthesis, review round 0, revision, review round 1, terminology conformance, names; no fluency pass, no sense check, verification or repair | the usual header minus the fluency pass; uncertainty notes from the one review round |
| `high` | everything in sections 3–8c | the full header |

A medium work raised to high in place resumes from its files (the drafts, synthesis and the
first two reviews are the same stages); a low work shares nothing with the others, since its
drafts are made without a glossary, and is kept in its own directory. `kit.py status` prints the
level and the stages it enables; the manifest, `out/<name>.cts.json` and the exported TEI
header carry it (the `__cts__` description says "effort level low/medium/high"). Cost on the
Greek slice: see `works/_greek/TRIALS.md` (trials 4 and 5) and GREEK_PLAN.md 4.11.

## 14. Run ETA

Every progress line (`run.log`, `STATUS.txt`, every tenth passage) ends with the ETA of the
whole command, not only of the running stage: `run ETA 2:13:04 (~08:31)`. The first line of
a command lists how many stages it plans and the ETA before anything has run.

`eta_plan` lists the stages the command will run on its chunks, in order, each with the
number of items it is expected to process and the kind of model call (`gen` for a passage
written out, `rev` for a review or check, `judge` for a pairwise judgment). Outputs that
already exist are not counted, so a resumed run plans only what is left. Sizes that depend
on review outcomes use planning fractions until the run measures them: a review round sends
95% of the chunks to revision after round 0 and 80% after round 1; repair starts with half
the chunks and each later round takes three quarters of the previous one. When a stage
starts, its real size replaces the planned one and propagates to the stages that depend on it
(the reviews of a revision round, the checks and verification of a repair round, and the
later repair rounds through the measured shrink). Every repair round is counted, so the
figure is a worst reasonable case; the kit stops repair early when a round gains too little.

Each stage is timed at its model's pace in wall seconds per item, taken from the first of
three sources that has the figure: this run's own measurements in `work/pace.json`, written
as stages finish and keyed by model and kind; the finished runs beside this work (every
`*/work/pace.json` under the works directory, `pace_history`), where the figure is the
pace at the `PACE_PERCENTILE` rank (the 90th percentile, nearest rank from the fastest) of the
runs that measured it on at least `PACE_MIN_ITEMS` items, a worst reasonable case that one
slow genre cannot set for every work, or the item-weighted mean when no run measured that many; and last the planning values in
`PACE` (gemma4, muse-glimmer and granite4.1 at the default parallelism, from the Meditations
pilot; an unknown model gets a slow default). The time between two planned stages, model
swaps and the stages the plan does not know such as conform and the names vote, is measured
the same way (key `gap`, this run's own mean once three gaps are measured) and counted once
before every planned stage left; until measured anywhere it is `PACE_GAP`. A stage the plan
does not know counts only itself while it runs and leaves the plan after it in place.
`kit.py status` prints the planned stages left for `all` and their time, counting the running
stage whole. Whole-work estimates before a run starts come from the queue's measured paces
(GREEK_PLAN.md 4.11, `ESTIMATES.md`).
