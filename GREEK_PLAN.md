# Plan: Greek input for translate_kit, feeding the local Scaife viewer

Status: built and running. Sections 2–4 and 10 describe the catalogue, the queue, the adapter,
the exporter and the viewer integration as they are; the runbook for running the pass again, with
other or newer models, is [docs/REPRODUCING_GREEK.md](docs/REPRODUCING_GREEK.md). The measurements
were taken on the local clones in `/home/claude/data-sources/` (Perseus `canonical-greekLit`,
First1KGreek, the Patristic Text Archive `pta_data`, `scaife-local`) and on classicsviewer's
`GREEK_WORKS_ENGLISH_TRANSLATIONS.md` / `GREEK_WORKS_OVERLAP.md`; every number below was measured
on those files unless marked as an estimate. The kit's own docs (`docs/`) describe the kit's
current state only; section 6 names the docs each part of the work updates.

**Standing rule, not a decision and not negotiable: Claude never commits, pushes, tags,
opens pull requests, creates releases or creates repositories, in the forks, in the kit,
in scaife-local or anywhere else, under any circumstances, in any phase, in any mode.**
Nothing in this plan, no queue step, no script, no systemd service and no "export" runs
`git commit`, `git push`, `git tag`, `gh pr create` or `gh release`. Every write to a
repository stops at the working tree; the user reviews and commits. Any step below that
says "committed" means "committed by the user". A tool or script written for this plan
that is found to commit or push is a defect to be removed, not a convenience.

---

## 0. Goal and end state

The consumer is the local Scaife viewer. Two stages:

1. **Perseus gaps filled.** Every Greek work in `canonical-greekLit` that has no English
   translation gets one from the kit, and it appears in the viewer beside the Greek: in the
   library, the reader (parallel versions) and the search index, like any Perseus translation.
2. **First1KGreek added.** The First1K Greek texts become a second corpus in the viewer, and
   the kit then fills their much larger English gap the same way.
3. **Patristic Text Archive in the viewer (added 2026-11-07 at the user's request).** The PTA
   clone (`~/data-sources/pta_data`, `urn:cts:pta:`) is a third corpus in the viewer. It is not
   in the kit's catalogue: its works are not counted as gaps and nothing from it is queued. The
   cts adapter reads it (the source language comes from the edition's `xml:lang` when the URN
   namespace is not `greekLit` or `latinLit`), so cataloguing it later is a `catalog.py` change,
   not an adapter one.
4. **The Muqaddimah in the viewer (added 2026-11-08 at the user's request).** The kit's finished
   Arabic→English Muqaddimah (`works/muqaddimah`) is served too. Its source (Arabic Wikisource)
   has no CTS edition, so the kit cites such a work chunk by chunk (chapter = adapter unit,
   section = translation chunk, METHOD 9) and the exporter builds the source edition, the
   textgroup and work inventories and the translation in that scheme, into a fourth corpus
   `~/data-sources/kit-texts` (`urn:cts:arabicLit:ibnkhaldun.muqaddimah`, editions `kit-ara1`
   and `kit-eng1`, 1,068 sections; 4.10). The viewer mounts it like the others and renders
   Arabic right to left (scaife-local local change 3).

**Scope decision (2026-11-08, the user).** The low pass covers the whole catalogue; medium and
high are run only on a sample (4.11, `sample` in `queue.json`); everything stops on
2026-11-20 (`deadline`). Within that: all 22 M words at low (worst case 9 days from 11-08),
then as many sampled medium+high pairs as fit before the deadline.

**Quality requirement (2026-11-29; the user: a university has asked to use this, "so it has to be
quality").** The served product is held to the gate of 4.11 on every translation at its label: a sign
test p < 0.05 of the final text over each draft and open 3/3 reviewer issues in an independent reading at or under
the Muqaddimah reference of 0.51 per 1,000 source words (its own reading: 125 issues in 245,252 words, 2026-12-01); the full report of every run (QUALITY_REPORT.md, EVAL.md,
manifest) stays reproducible from the work directory and is cited in the TEI header. Where the high
runs stand against it is in `SAMPLES.md` (34 runs; 21 pass, 13 fail as of 2026-11-24); the failing runs
are being redone from the repair stage with the repair fix below (not translated again), and a run that
still fails is a quality question for its text, not a count to accept. **Decision (the user, 2026-11-29):
"rather than pass/fail it should report a relative quality score in the TEI header so they can make up
their own mind."** Every exported file therefore carries its quality record (0.3: the figures, the
relative quality score against the reference rate, one record per book for a work translated in parts)
and the viewer's library line repeats the rates and the score; a failing run is still served
(`export.on_gate_fail`), with its standing visible. Finished runs received the record through `kit.py
queue reexport` on 2026-11-29 (344 runs; a medium level whose directory the high run resumed in is not
re-exported, its text being no longer on disk as a final, so the nine sampled medium files keep the header
they were exported with). The re-export refused two low files (Aristophanes tlg0019, Lucian tlg0062) for a
verse line without words: a survey found a bare `##` heading line, a drafting artefact, in 320 of 299,632
passages of 20 low works (none at medium or high), served as the text `##` in prose and refused by the
exporter in verse; a heading line without text is a hard mechanical check (`kit.BARE_HEADING`, read on the
text without its citation markers, with a test), and `kit.py retire --stage draft` / `queue requeue … --redo
--stage draft` retires only the chunks the current checks reject for the run to translate again. The 20 low
batches (tlg0019, tlg0545, tlg0284, tlg0638, tlg0612, tlg2003, tlg0081_02, tlg2018-first1k_02, tlg0363,
tlg0081-first1k, tlg0061, tlg0555-first1k, tlg2040, tlg0062, tlg0081-perseus, tlg0074-perseus, tlg0385, tlg0554,
tlg0556, tlg0652; 136 catalogue rows) were requeued that way and ran 2026-12-01 05:04–07:03 after the five high
redo runs, so the user's order held; the two refused files export. The survey of the served files afterwards
still found the text `##` in 189 passages of 34 files: the chunks' final texts hold no bare line; a model had
written the heading marker before the passage's citation marker (`## ⟦1.1⟧ A certain island…`), the marker
rewrite that puts the marker first ran only when a marker was missing, and assembly split the `## ` off as the
passage's lead. The rewrite (`kit.heading_after_marks`, with a test) now runs on every final text at assembly,
after which `headings_to_text` turns the heading-only passage back into text, so a re-export (no model run)
clears the 33 low files; the 34th, the Meditations at medium, has no work directory of its own (the high run
resumed in it) and is re-run at medium in a directory of its own after the audit below: the sample entry's `levels`
now lists medium too (the entry had only high, so a `requeue --effort medium` had nothing to set back), the queue
runs it in `works/tlg0562-meditations-medium`, about 5 h (worst case 10.5 h). **The figures the record leads with are those of the independent
reading** (METHOD 10): the full test-retest of four finished high runs on 2026-12-01 (Meditations, Misopogon, Diodorus 17
and 5; 351 chunks, 91,157 words) showed that the record the repair loop stops at is the most favourable of several
readings, not a property of the text: the loop had stopped at 9 open all-reviewer and 65 majority issues with 294
chunks passed; a second reading of the same texts found 50 and 256 (4 and 49 at the places the loop had left open)
and passed 200; chunks passed at their first review passed again 65–80% of the time, chunks passed after eight
repair rounds about a quarter of the time. The reading (`kit.py retest`, cached by the text's hash, `final_sha`
against a later repair) is therefore the last stage of `all` at medium and high, the header leads with its
figures and gives the loop's beside them as what they are, the gate judges the reading, the score is given only
against a reference that is itself a reading (`kit.py queue reference works/muqaddimah`, measured 2026-12-01 23:41
after a 5.1 h reading: **0.51 per 1,000 words**, 125 open all-reviewer issues in 245,252 words against the loop's
13, 8 at the same place; majority issues 598 against 103; 725 of 1,068 chunks passed against 993), and the served
reviewed runs get theirs through `kit.py queue
audit` (reading, assemble, export, verdict, viewer): **done 2026-12-02 12:16** (the Muqaddimah's reading 5.1 h, the
25 Greek audits 12.6 h, about 1.5 min per 1,000 words). 16 served files carry their reading and score (the 11 audited
plus the five medium re-runs finished by 2026-12-03 02:50); the other five (the Chariton, Varia, Idylls and
Meditations medium editions, the Varia high) get theirs from the queue runs now pending, each of which ends with a
reading (queue restarted 2026-12-02 12:16 with the Acharnians medium). **After them the Suda on high** (sample entry `tlg9010-suda`,
the user's decision 2026-12-01: start once everything scheduled before it is done and the GPU is idle): 473,292
words in 1,815 chunks, 185 h at the measured high pace of 2,564 words/h, 294 h at the planning pace, so a finish
around 2026-12-11 to 12, worst case 2026-12-16; the kit's first reviewed run on an entry-based text (13,243
entries, item V7), whose low pass ran in 4.4 h; at Chariton's rate of open issues it will carry thousands of open
all-reviewer issues into its independent reading, so its score is expected to be low and the record will say so. The run's own ETA (METHOD 14) is seeded since 2026-12-05 from the finished runs' measured paces
(the 90th-percentile pace of the finished runs, not the planning table, which every run exceeded by 1.3–1.8× per item), counts the measured time
between stages, and keeps its plan when conform or the names vote starts (it used to drop to the stage's own ETA
there). **The Homer scholia on high run since 2026-12-06 16:10** (sample
entries `tlg5026-iliad-scholia` then `tlg5026-odyssey-scholia`, the user's decision 2026-12-04; ahead of the Suda since the user stopped it 2026-12-06): Dindorf's *Scholia in
Iliadem* (713,526 words, 9 volumes) then *Scholia in Odysseam* (161,262 words, 2 volumes), one run per volume
(`split_level` 1, as Diodorus) so each volume is served and read as it ends. Volume 1 (111,115 words) finished
2026-12-09 07:45 after 63.6 h, 1,748 words/h: served as a high trial, gate FAIL on the independent reading (1.395
open 3/3 issues per 1,000 words against the reference 0.51; 196 of 425 chunks clean), as every entry-based text so far.
**The volume 2 run was stopped on 2026-12-09 17:31 at the user's direction** (the OGA set goes first, then the
scholia resume where they stopped): the running `kit.py all`, the queue and its launcher were killed by pid after
282 chunks had been drafted and reviewed (the repair rounds were ahead); the work directory keeps its per-chunk
states and the sample stays pending, so the Perseus queue resumes it when it is started again. Before that, the
entries rule landed (4.6) and the chunks failing its checks were retired (27 of 282), so the resumed run drafts
them again and repairs the rest under the new reviewer instruction. The Perseus queue is restarted by the hand-back
(`scripts/queue_handover.sh works/_greek_oga/queue.json works/_greek/queue.json`, armed 2026-12-22 14:59 as the OGA checks
run, with `HANDOVER_BEFORE` switching the viewer back to the clones set first) once the OGA queue has run out of work,
the evening of 2026-12-22 after its coverage pass and two checks (4.10); it then resumes at volume 2 and goes on
down its sample list with no further stop (`stop_after` is `[]` again), then its high pass over canonical-greekLit
(D33, about 53 days). The remaining 764k scholia words take 437 h at
volume 1's pace, 496 h at the slowest high run, so the Iliad scholia end about 2027-01-10 (worst case 01-16) and the
Odyssey scholia about 2027-01-14, worst case 01-21 (SAMPLES.md carries the per-volume figures). Last of all come
the Suda at low (about 5 h) and high (307 h) and volume 1 again (about 64 h), so the Perseus sample list ends in
late February 2027 at the measured paces, worst case mid-March.
**Behind the scholia stand the fourteen Perseus works with no English at all** (no Perseus translation and no kit file; the user's decision 2026-12-06, on high, exempt from the deadline): Aristotle's *Constitution of the Athenians* and Dionysius' *De Demosthene* first, then the rest smallest first (Moschus and Bion fragments, the Epictetus gnomologies and fragments, Clement's *To the Newly Baptized*, *Quis dives* and *Protrepticus*, Callimachus' epigrams, the spurious Hippocratic *De diaeta acutorum*, Ptolemy's *Tetrabiblos*); 125k words, 52 h at the measured high pace, 81 h at the planning pace, ending about 2027-01-12, worst case 2027-01-21. Dionysius' *Libri secundi de antiquis oratoribus reliquiae* (`tlg0081.tlg007`, 177 words of testimonia) is among them from 2026-12-06: the catalogue had quarantined it at 11 % Latin-script words, the editor's source lines and cross-references between the sentences ("p. 315 Sch.", "argumentum or. III p. 352 R.", "cf. schol. or. I 69"); the adapter's reference rules (`sources._references`, `REF_LEAD`, the editor's name after a page, a paragraph that is only a title; tests in `TestEditorsReferences`) read them out, it fetches with no Latin-script word, and the catalogue rebuilt after the fix clears the quarantine (its queue entry waits for the row until then). The same rules take Kenyon's Roman chapter numerals off the paragraphs of the *Constitution of the Athenians*; its second file, Kenyon's fragments (970 words, the editor's Latin commentary with Greek quotations), still fails the input checks on its own and the queue leaves that file out, as it does for any work failing in some of its files. The Suda follows them, and Zonaras is last of all (the user, 2026-12-06): First1K's whole *Epitome* (348k words, one run per book, `split_level` 1), since the catalogue takes the longer text where both repos have one; 146 h at the measured pace, 226 h at the planning pace; the Suda (307 h) and Zonaras end in late January to early February 2027 at the measured pace, worst case mid-February. Until a file's audit lands its header says the loop's counts are
the loop's and that no score is given yet. The Muqaddimah's own served file (`~/data-sources/kit-texts`) was
re-exported with its reading on 2026-12-01 23:51 (score 1.00 by definition; `queue reference` records the gate in
the reference work's work.json for that). **Eight served medium editions cannot be audited**: Acharnians, Misopogon,
Oration 28, Amores, De compositione, Chariton, Varia and Idylls were run at medium in the directory their high run
then resumed in, so only an assembled snapshot (`levels/medium/out`) remains and no per-chunk states to re-read;
their headers keep saying no independent reading has been made. Giving them one means a medium run of their own
each, as for the Meditations (133,654 words): **the user's decision 2026-12-02, requeued** (`kit.py queue requeue
<sample> --redo --effort medium`, status `redo`, each in `works/<sample>-medium`), so the queue after the audit runs,
in sample order, the eight medium runs, the Varia high redo, the Meditations medium and then the Suda. All eight
are done (Acharnians, Misopogon, Oration 28, Amores on 2026-12-02, De compositione, Chariton and Varia 2026-12-03,
Idylls 2026-12-04 09:38; 2.7–3.1 h each for the short works, 6.2 h for the Idylls, 7.4 and 8.0 h for Chariton's
34,733 and Varia's 38,516 words, 2,700–4,800 words/h): every one fails on its reading (1.23–10.51 open issues per
1,000 words against 0.51) and every one reads worse than the same work's high edition (see 6.3). The Varia high redo finished 2026-12-04 03:24 (9.2 h,
reading 0.55, score 0.94, the nearest miss of the gate). The Meditations medium finished 2026-12-04 15:29 (5.8 h, reading
1.95, score 0.26, no bare heading in its file; the high edition reads 0.65). **The Suda** (1,815 chunks, 489,269 words with the entry heads) started 2026-12-04 15:29 and was **stopped by the user 2026-12-06 16:09** at 23 % (48.6 h, review round 0) and moved to the end of the queue: it runs after the Odyssey scholia and the fourteen Perseus works without English (pushed back again 2026-12-06 since its low-effort edition is already served; ends about 2026-12-31, worst case 2027-01-15; Zonaras runs after it), fetched and chunked afresh so it gets every adapter, chunker and pipeline change made meanwhile (user, 2026-12-06; the stopped run's files are kept in `works/_greek/stopped/`). About 198 h at the measured high pace, 307 h at the planning pace, so it ends about 2026-12-31, worst case 2027-01-15. Two of its entries (Αι 73, Κ 1755) are set inside note elements in First1K; the adapter reads such notes since 2026-12-06 (NEW_WORK.md), so the fresh run has them. The gate verdicts in `SAMPLES.md` are redone on the readings as they
land; the pass/fail picture below is the loop's and is replaced then. A bilingual PDF export of the served editions is built into the viewer (2026-12-02, uncommitted in
`~/data-sources/scaife-local`, README "PDF export"): a whole work as a Loeb-style A5 book, the source on every
left-hand page and the translation facing it, aligned passage by passage from the files' citation schemes, built on
demand with Typst; the kit's exports pair cleanly (Chariton 759 units, no passage missing on either side; a Diodorus
volume with the kit's one translation keeps the books both hold), and the kit's uncertainty notes are set as footnotes
at the foot of the translation's page, each under the passage holding the phrase the reviewers quoted (2026-12-08). Still open: the verse works (Idylls,
Acharnians, Epigrams) fail with issues the three reviewers raise independently, which the repair fix does not
address; they need their own treatment (4.6).

**Operating requirement.** Once set up, the whole thing runs unattended: one queue
process works through every batch in order, through translation, evaluation, export and
the viewer refresh, with no human step between batches. It survives reboots and power loss
and resumes where it stopped. It needs no internet connection at any step, and in
**production mode** it refuses to run with one.

Offline is the guarantee of the **integrity of the inputs**, and it is a mode, not a
permanent state. A translation meant for publication must be traceable to exactly three
kinds of input and nothing else: the Greek edition at a recorded commit, the three models
at recorded digests, and the kit's own code and prompts at a recorded commit. With the
network closed, nothing can be fetched into a prompt by accident or by a tool's default
behaviour (a model update, a web lookup, a remote model, a published translation), and the
claim "no published translation was used" rests on a mechanical fact, not on trust in the
software. During **development** (phases 0–3 and any later trial of a changed method),
the same pipeline runs with the network available and no pins enforced, because the
adapter, the Greek profile and the prompts will go through many trials before they are
right, and each trial must not be blocked by a dirty commit or a re-pulled model. Which
mode a batch ran in is recorded in its manifest and stated in its TEI header, so the two
kinds of output are never confused (decision D11). Section 4.11 specifies this; every other
section is written to meet it (no step says "by hand" inside the queue, and no step needs
anything outside the machine).

Generation gives alignment for free. The kit cuts chunks on CTS passage boundaries and
carries the passage reference through drafting, synthesis, review, revision, fluency and
repair, so each English passage is produced for exactly one Greek passage. The viewer
aligns versions of a work by citation, so the English file only has to carry the same
citation tree as the Greek one. That is what the exporter writes.

### 0.1 How the viewer takes a text (verified in scaife-local and scaife-viewer-core `ed7f8777`)

- **Mounts.** Each corpus in the content manifest
  (`scaife/…/data/content-manifests/local.yaml`, entries of the form
  `PerseusDL/canonical-greekLit: {ref: local, sha: local, tarball_url: local}`) is
  bind-mounted read-only from `$SCAIFE_DATA_SOURCES/<repo>/data` to
  `/sv-data/cts/<Org>-<repo>-local/data` (compose override, lines 93–95). `bootstrap.sh`
  defaults `SCAIFE_DATA_SOURCES` to `<scaife-local>/data-sources`; on this machine the
  clones are in `/home/claude/data-sources`, so the variable is set at bring-up.
- **Inventory.** `LocalResolver.parse_from_cache` walks every mounted folder:
  `data/*/__cts__.xml` (textgroups) → `*/__cts__.xml` (works) → each `ti:edition` and
  `ti:translation` URN the work file declares → `process_text` opens the TEI file named by
  the URN and parses its citation scheme. A text that fails to parse or "has no passages"
  is **removed from the inventory with a warning in the container log** (`Removed urn:`),
  and a work with no readable text disappears with it. A malformed export therefore does
  not break the viewer; it silently vanishes. Acceptance tests must look for it in
  `/library/` and grep the log.
- **Cache.** The inventory is stored in a Django file cache (`cts_resolver_cache`, relative
  to the app's working directory inside the container) **with no expiry**. After adding
  or replacing files the cache must be cleared (delete that directory inside the
  container, or recreate the container if the directory is not on a volume; which of the
  two applies is item V1 in section 9).
- **Rendering.** `sv_pdl/tei.xsl` has templates for `div[@type='translation']`,
  `div[@type='textpart']`, `l`, `lg`, `head`, `sp`, `speaker`, `label`, `quote`,
  `milestone`, `gap`, `supplied`, `note`, `unclear`, `bibl`. Any TEI the exporter writes
  must use only those (plus `p`), so it renders like Perseus's own translations.
- **Search.** OpenSearch, keyed by passage URN; `manage.py indexer` re-run after adding
  texts, safe to repeat (overwrites), 7.7 min for the full corpus with First1K and PTA. With the
  local change in scaife-local, `--urn-prefix <edition URN>` re-indexes one edition in seconds
  (2.1 s for the 577-passage Meditations edition; its old passages are deleted first and the
  index's document count is unchanged); the queue's refresh uses that per exported URN.
- **First1K and the Patristic Text Archive are in the viewer (done 2026-11-07, D8).** Both clones
  (`~/data-sources/First1KGreek`, `~/data-sources/pta_data`, the user's forks) are bind-mounted by
  the compose override at `/sv-data/cts/OpenGreekAndLatin-First1KGreek-local/data` and
  `/sv-data/cts/PatristicTextArchive-pta_data-local/data`, each with a `.scaife-viewer.json` stub
  (bootstrap.sh writes them when the clone is present) and an entry in `local.yaml`, which is
  now bind-mounted from the host so a manifest edit needs no image rebuild. The local resolver
  serves every folder under `/sv-data/cts` with a `data/` directory; the manifest only feeds
  `/content-manifest/`. First1K: 1,104 works, 1,198 editions and translations, every textgroup has
  its `__cts__.xml`. PTA: 208 works, 535 editions, translations and manuscript transcriptions
  (`urn:cts:pta:`; one textgroup directory, `pta0002`, has no `__cts__.xml`, upstream too, so the
  viewer lists none of its works until the exporter writes the file with the group's first
  translation; the catalogue names such a work's author from its own `dc:creator`). Adding a
  corpus = clone beside the others, stub, mount line, manifest entry, new manifest hash in the
  sentinel, recreate the container; the entrypoint then rebuilds ATLAS and the search index. The search index now holds 1,239,772 passages (7.7 min with 4 workers); the
  vendored indexer carries a local change that logs and skips a passage it cannot extract (one PTA
  commentary has toc nodes deeper than its citation scheme; upstream aborted the whole run there),
  with a unit test in scaife-local.

### 0.2 Where the generated English lives

The mounts are read-only, so the kit writes into the host clones, exactly where Perseus
keeps its own translations. `~/data-sources` also holds shallow clones of
`canonical-latinLit` and `canonical-pdlrefwk` (added 2026-11-07) only because the viewer's
compose override mounts all three Perseus corpora and will not start without them; they are
not sources and are **never updated from Perseus**: the Greek clone alone is maintained (by
the user). `scaife-local/data-sources/*` are symlinks to these clones.

```
~/data-sources/canonical-greekLit/data/<group>/<work>/<group>.<work>.kit-eng1.xml
~/data-sources/canonical-greekLit/data/<group>/<work>/__cts__.xml   (+ one ti:translation entry)
```

and the same under `First1KGreek/data` in stage 2. The clones then carry uncommitted
changes that the user commits to their own forks (the kit never commits). A re-translation
replaces the file in place under the same URN; git history is the version record.

The user forks both repositories; the clones in `~/data-sources` become clones of the forks
and the translations are committed there (decision D10). An overlay repository holding only
translations was rejected: a work URN declared in two mounted folders would go through the
MyCapytain dispatcher twice with unknown results, and the forks need no such test.

**Forking workflow (D12, revised 2026-11-05).** The user forked both repositories under
`threedlite` and replaced the clones in `~/data-sources` with plain fresh clones of the
forks: `origin` is the fork (HTTPS), the checked-out branch is `master`, there is no
`upstream` remote and no separate branch (checked read-only 2026-11-05: `canonical-greekLit`
at `282e6f5a3`, `First1KGreek` at `ed91552c`, both clean). The viewer's mounts did not
change. Nothing has been pushed and nothing needs to be: the viewer serves the working tree
and the user commits locally. The kit and the queue never run a git command that changes
anything (standing rule at the top of this file); they only read HEAD and file contents.

- *Per batch.* The exporter writes the translation file and the one-line `ti:translation`
  entry in the work's `__cts__.xml`, and drafts a commit message into
  `works/<batch>/COMMIT_MSG.txt` from the QUEUE.md line (words, pass rate, URNs, edition
  file checksums, model digests). It touches nothing else. The user reads RESULTS.md and
  makes one commit per batch containing exactly those files, and pushes when they choose.
  A push is publication under CC BY-SA 4.0, the licence both upstream repositories carry
  and D3 adopts. Pushes go to the forks only, never to `PerseusDL` or `OpenGreekAndLatin`,
  which are read-only for this project for its whole life (the user, 2026-11-05).
- *Taking upstream updates* (the user, online, whenever they choose): GitHub's "Sync fork"
  on the fork followed by `git pull`, or a direct `git pull https://github.com/PerseusDL/
  canonical-greekLit.git master` into `master`; the same for First1K. Our changes are new
  files and one-line `__cts__.xml` additions, so conflicts are rare and small. After an
  update the catalogue is rebuilt; a batch whose Greek edition file changed (its recorded
  checksum no longer matches) is set to status `stale`; its TEI header still names the
  checksum and commit it was made from, so it remains honest, and the user decides whether
  the production queue redoes it (only when its row is set back to pending).
- *Not needed.* Git LFS (the whole gap is about 25 million Greek words, roughly 300 MB of
  translation XML over the project's life, plain text, well inside GitHub's limits).
  Upstream pull requests (the forks are the publication; offering the translations to
  Perseus or Open Greek and Latin later is a separate choice of theirs). Any viewer change,
  except that scaife-local's `scripts/fetch-data.sh` clones upstream at depth 1 for a fresh
  install; a fresh install elsewhere should clone the forks instead, a URL change in the
  user's own scaife-local repository.
- *Pinning consequence.* Because translations are committed into the same clone, its HEAD
  moves at every batch, and without an `upstream` remote there is no base commit to compute.
  Inputs are therefore pinned by a **SHA-256 checksum of every Greek edition file a batch
  consumes**; the clone's HEAD at fetch time is recorded as `source.commit` for reference
  only. See 4.1 and 4.11.

### 0.3 What the translation file must contain

- `teiHeader`. Wherever the TEI names an author, editor or responsible party, the header
  states the three models, when and from where they were downloaded, and the sources of
  the Greek text. Concretely:
  - `titleStmt/title` and `titleStmt/author`: copied from the work's `__cts__.xml` (the
    ancient author is the author).
  - `titleStmt/editor role="translator"`: `translate_kit <version> (<commit>) with
    gemma4:31b, muse-glimmer:latest, granite4.1:30b`, i.e. the three models by name in the
    translator credit itself, so a reader who sees nothing else sees them.
  - `titleStmt/respStmt`, one per model: `persName` = the Ollama tag (e.g. `gemma4:31b`),
    `resp` = its role(s) (drafter A; synthesis, revision, fluency, repair, glossary
    adjudication / drafter B; reviewer / drafter C; reviewer) and `note` with the model
    digest (e.g. `17ba34c06c80`), the Ollama version, the registry it was pulled from
    (`registry.ollama.ai/library/<tag>`) and the date it was pulled (from the Ollama
    manifest's modification time, recorded by the kit at run time; the kit's manifest
    already stores tag, digest and Ollama version per invocation and gains the pull date).
    A further `respStmt` says: "Machine translation; no human wrote or edited any part;
    no published translation was used as input."
  - `publicationStmt`: publisher (the user), date of the run, the licence (D3, D16: CC BY-SA 4.0, or CC
    BY-NC-SA 4.0 when a source file forbids commercial use), and the URN.
  - `notesStmt` (added 2026-11-29, the user's decision in §0): the run's quality record. A `note
    type="quality"` paragraph gives the figures a reader can weigh (source words, passages, passages
    the reviewers passed, open issues all reviewers agree on and open issues a majority raises, each
    per 1,000 source words, the sign test of the final text against the drafts) and the **relative
    quality score**: the reference rate of open all-reviewer issues (the gate's 0.51 per 1,000 words, the
    Muqaddimah's independent reading,
    carried in `work.json` as `queue.gate`) divided by this file's rate, 1.00 = the reference, higher
    is better, no upper bound; a file without such an issue is above every finite score; a low run
    says it was not reviewed. One `note type="quality-part"` per run holds the figures as `measure`
    elements, one per book for a work translated book by book (each ranged export reads the others
    back and the paragraph sums them). The paragraph states the counts' reliability (2026-12-01: the score
    rests on the all-reviewer count; the majority count varies between readings and is an indication; a
    work with its own test-retest adds the figures, carried as `retest_*` measures) and says these are
    machine judgements, not a verdict.
  - `sourceDesc`: a `biblStruct` for the **Greek edition translated**, copied from the
    Greek file (editor, title, publisher, place, year, archive.org link), followed by a
    `bibl` for the **digital source**: repository (`PerseusDL/canonical-greekLit` or
    `OpenGreekAndLatin/First1KGreek`), file name and edition URN, the clone commit the file
    was taken from (or the release name of an unpacked snapshot, read from a `.snapshot` file at
    the repository's root: the OGA set, 4.10; "unversioned copy" when neither exists), the file's
    SHA-256 checksum (the pin), and the date the clone was fetched
    (recorded in `work.json` when `sources.py fetch` runs: `source.commit` or `source.release`,
    `source.files[].sha256`, `source.fetched`), plus the source file's own licence as its header states it.
    Then a
    `bibl` for the kit's own report (`QUALITY_REPORT.md`, `EVAL.md`) and the statement
    that no published translation was used.
  - `encodingDesc/refsDecl`: copied from the Greek edition, an XPath citing through `tei:div[@type='edition']`
    made `@type='translation'` (the type of the translation's top division, as the PTA's translation files
    have it; 198 of 213 PTA Greek files and 10 First1K files cite that way); the exporter checks the written
    file through this copy, as the viewer reads it. `encodingDesc/projectDesc`:
    one paragraph on the method (drafts by three models, synthesis, cross-review,
    revision, fluency pass, verified repair) with a pointer to METHOD.md.
  - `profileDesc/langUsage`: `eng`.
  - `revisionDesc/change when=<run date>`: kit version and commit, Ollama version, the
    three model tags with digests, input checksums (units, chunks, glossary) from
    `work/manifest.jsonl`, the run mode (production, run offline; or development, network
    available, not a release; 4.11), and the date of export.
  The same facts appear, in one line, in the `ti:description` of the `ti:translation`
  entry in `__cts__.xml`, since that is what the viewer shows in its library list:
  "Machine translation by translate_kit 1.x (gemma4:31b, muse-glimmer:latest,
  granite4.1:30b; models pulled <date>) from <edition>, <repo> commit <hash> fetched
  <date>. No published translation used. Open issues all reviewer models agree on: 0.086 per 1,000
  source words; a majority: 0.730. Relative quality score 0.62 (1.00 = the reference run; higher is
  better). Details in the TEI header."
- `text/body/div[@type='translation'][@xml:lang='eng'][@n=<translation URN>]`, containing
  the same nested `div[@type='textpart'][@subtype][@n]` tree as the Greek edition (or the
  same `l[@n]` lines, `sp` blocks, entries, as the case may be), each holding the English
  for that passage. Headings as `head`. Lacunae as `gap`. Speaker names as `speaker`.
- The kit's uncertainty notes (passages its reviewers still dispute) as
  `note[@type='kit-uncertain']` after the passage (D3, decided); each item of a chunk's note stands
  under the passage that holds the phrase the reviewers quoted, the rest under the chunk's last passage.
- `__cts__.xml`: a `ti:translation urn="…kit-eng1" xml:lang="eng" workUrn="…"` element with
  `ti:label` (the work's title) and a one-line `ti:description` ("Machine translation by
  translate_kit <version> from <edition>; no published translation used; see <report>").
  Insertion is idempotent: an existing `kit-eng1` entry is replaced.

---

## 1. The gap, measured on the local clones

Rule used (the catalogue's rule): a work counts as having English if its directory holds
a `*-eng*.xml` file. Counts match the catalogue (175 and 1,050) to the work.

| | Perseus | First1KGreek |
|---|---|---|
| works with a `__cts__.xml` | 826 | 1,104 |
| with an English file | 650 | 43 |
| **Greek works with a Greek file and no English** | **175** | **1,050** |
| Greek words in those works, apparatus notes removed | **3,396,893** | **21,812,999** |
| works under 5,000 words | 83 | 506 |
| 5,000–20,000 | 57 | 296 |
| 20,000–100,000 | 25 | 200 |
| 100,000 and over | 10 | 48 |
| genre by markup (prose / verse / drama) | 136 / 28 / 12 | 987 / 48 / 15 |
| works with more than one Greek edition file | 8 | 28 |
| Greek files with no `textpart` divisions | 17 | 12 |
| files with apparatus `note`s (count of notes) | 34 (9,131) | 564 (197,788) |
| files with `lb` line breaks (count) | 34 (4,648) | 786 (687,865) |
| hyphenated words split across `lb`/`pb` | 18 in 5 files | 9,914 in 296 files (+99 `break="no"`) |
| files with `§` in the body (all inside apparatus) | 2 | 203 |
| files with `⟦` or `⟧` anywhere | 0 (4 since the coverage pass added the New Testament: Westcott and Hort's brackets) | 0 (3 in the PTA) |

**Withheld translations.** 11 of the 175 Perseus gap works have a
`*-eng1.tracking.json` placeholder whose source path is under `copyright/` (status "not
migrated"): the nine Aristophanes plays with no English and two others. Perseus has an
English text for them but cannot publish it. These are exactly the cases where a generated
translation is the only free one, and the placeholder must not be mistaken for a
translation by any script.

**Perseus gap by author** (works, Greek words, genre):

| textgroup | author | works | words | genre |
|---|---|---|---|---|
| tlg0081 | Dionysius of Halicarnassus | 13 | 379,154 | prose (Antiquitates Romanae 284k) |
| tlg0284 | Aelius Aristides | 56 | 321,374 | prose (orations) |
| tlg4029 | Procopius | 2 | 256,821 | prose (De Bellis 225k, Historia Arcana) |
| tlg0555 | Clement of Alexandria | 4 | 195,565 | prose (Stromata 162k) |
| tlg0385 | Cassius Dio | 1 | 191,354 | prose |
| tlg0060 | Diodorus Siculus | 1 | 183,046 | prose (3 volume files) |
| tlg0612 | Dio Chrysostom | 1 | 178,575 | prose |
| tlg0638 | Philostratus | 6 | 151,268 | prose |
| tlg0545 | Aelian | 3 | 144,036 | prose |
| tlg2040 | Basil of Caesarea | 2 | 139,544 | prose (letters) |
| tlg2045 | Nonnus | 1 | 127,626 | verse |
| tlg2003 | Julian | 14 | 123,265 | prose |
| tlg0074 | Arrian | 6 | 112,919 | prose |
| tlg2018 | Eusebius | 1 | 100,585 | prose (Hist. eccl.) |
| tlg3135 | Zonaras | 1 | 94,291 | prose (vol. 1 only; First1K has the whole) |
| tlg0019 | Aristophanes | 9 | 80,125 | drama (English withheld) |
| tlg2934 | John of Damascus | 1 | 64,573 | prose (Barlaam and Ioasaph) |
| tlg2046 | Quintus Smyrnaeus | 1 | 60,103 | verse |
| tlg0532 | Achilles Tatius | 1 | 41,668 | prose |
| tlg1389 | Harpocration | 1 | 39,039 | lexicon |
| tlg0001 | Apollonius Rhodius | 1 | 38,866 | verse |
| tlg0363 | Ptolemy | 1 | 38,018 | prose (Tetrabiblos) |
| tlg0554 | Chariton | 1 | 34,859 | prose |
| tlg7000 | Greek Anthology | 1 | 31,832 | verse (5 volume files) |
| tlg0562 | Marcus Aurelius | 1 | 29,267 | prose |
| | 64 smaller groups (Callimachus 8, Moschus 5, Bion 3, Epictetus 3, …) | 47 | ~300,000 | mixed |

**First1K gap by author** (top 25 of 311 textgroups, by words):

| textgroup | author | works | words |
|---|---|---|---|
| tlg0057 | Galen | 97 | 2,428,716 |
| tlg4015 | John Philoponus | 8 | 1,157,436 |
| tlg4102 | Catenae (New Testament) | 33 | 1,147,932 |
| tlg0732 | Alexander of Aphrodisias | 13 | 1,045,499 |
| tlg4013 | Simplicius | 4 | 993,512 |
| tlg2042 | Origen | 46 | 932,303 |
| tlg5026 | Scholia in Homerum | 2 | 879,781 |
| tlg0086 | Aristotle (minor works, spuria) | 40 | 696,588 |
| tlg0527 | Septuaginta | 54 | 623,280 |
| tlg2018 | Eusebius | 12 | 599,126 |
| tlg2200 | Libanius | 103 | 539,536 |
| tlg9010 | Suda | 1 | 496,689 |
| tlg0087 | Aelius Herodianus | 34 | 414,065 |
| tlg5023 | Scholia in Euripidem | 8 | 405,117 |
| tlg3135 | Zonaras | 3 | 374,341 |
| tlg0627 | Hippocrates | 53 | 364,776 |
| tlg4090 | Cyril of Alexandria | 1 | 304,026 |
| tlg2001 | Themistius | 5 | 253,189 |
| tlg4031 | Eustratius | 1 | 244,640 |
| tlg4016 | Ammonius | 5 | 238,033 |
| tlg2021 | Epiphanius | 3 | 233,100 |
| tlg0363 | Ptolemy | 3 | 216,017 |
| tlg2000 | Plotinus | 1 | 214,030 |
| tlg0093 | Theophrastus | 17 | 211,394 |
| tlg4018 | Asclepius | 1 | 176,005 |

Three genres dominate First1K by volume and need their own handling (4.7): commentaries
(lemma + comment: the Aristotle commentators, Galen on Hippocrates, scriptural
commentaries), scholia and lexica (entry-based, abbreviated, citing another text), and
catenae. Continuous prose with no free English is a minority of the words but the most
valuable part: Libanius, Galen's treatises, Origen, Eusebius, Epiphanius, Cyril, Zonaras,
Themistius, Plotinus, Theophrastus.

---

## 2. Building the candidate list (`catalog.py`)

**Implemented 2026-11-06** (`catalog.py`, `tests/test_catalog.py`; 19 s over both clones).
Reconciliation with section 1 on the clones of 2026-11-05 (`282e6f5a3` / `ed91552c`): Perseus
168 rows + 8 works whose longer Greek is in First1K (rule 4) = 176 against 175 counted in
section 1; First1K 970 rows + 78 removed by rule 2 + 2 by rule 4 = 1,050 exactly. Greek words
3.44 M and 19.66 M (section 1's 21.8 M counted every alternative edition; the catalogue counts
the file that will be translated, notes and apparatus excluded). Withheld-English placeholders
11, as in section 1. The six `review` rows of rule 3 are found as listed. Rule 7 quarantines
68 works, not four: the catalogue counts Latin in the running text before the adapter's
stripping, and 52 of the 68 are under 2,000 words (editors' Latin notes inside `p`, sigla in
verse lines, Latin headings in Ptolemy's minor works); they stay listed with their reason, and
the adapter's per-unit checks (4.11) decide the real cases when a batch is fetched. Genres:
prose 823, fragments 101 (deferred), commentary 87, entries 63, verse 47, drama 17. Waves and
batches are columns (3.3): wave 1 four batches 229k words; 2 ten, 1.16 M; 3 twenty-six,
2.50 M; 4 twenty-six, 532k; 5 one hundred seventy-nine, 9.45 M; 6 fifty-four, 7.79 M.

A kit-level, stdlib-only script reads the two clones and writes
`works/_greek/candidates.tsv`. It needs no network: everything comes from the clones on
disk. It is re-runnable after a `git pull` of either clone (the pull is the user's, done
while online), and it is re-run after an adapter rule changes the text the fetch delivers,
since the counts are made on that rule and the queue's input check compares a fetched batch
with them (2% tolerance). A re-run while the queue runs is safe: the queue reads the catalogue
afresh between batches and again before every write, so a rebuild between two of its writes is
never overwritten; a finished batch that gains a pending row (a quarantine the build lifts) resumes. The classicsviewer tables are an optional cross-check of the counts, read
from a local copy if one is present.

Rules, in order:

1. **Start set.** Every work directory whose `__cts__.xml` says `xml:lang="grc"`, that has
   at least one `*-grc*.xml` file and no `*-eng*.xml` file. `*.tracking.json` files are
   ignored (they are not texts), and so are the kit's own exports (`*.kit-*.xml`): a work
   the queue has translated stays in the catalogue, otherwise a re-run of `catalog.py`
   after the first exports would drop the finished rows (it did, 2026-11-08, and was
   caught by the row-count check). Re-running the catalogue also keeps the queue's and the
   user's columns (`status`, `reason`, `effort`, `hours`, `free_english`) by URN; a quarantine
   the build itself made (rule 7) is decided afresh from the current count, not carried.
   Word counts (`greek_words`, the per-file counts in `files`) are made on the fetch
   adapter's text rule (`sources.author_text`): the editor's deletions, notes, variant
   readings and bibliography are not the author's words, and a dropped element never takes
   the text after it with it. The queue's input check compares the fetched units with this
   count, so both count the same words (Onasander's 578 deleted words, 5% of the file, were a
   false quarantine while the catalogue counted deletions; the earlier element-clearing count
   also lost the text after every cleared note, 1.4 million words across the catalogue).
   Directories without a text file are dropped
   (`tlg0032.tlg015`, `tlg0086.tlg034`, `tlg0527.tlg030`).
2. **English elsewhere in the two repos.** Perseus and First1K share 92 work IDs; in 51
   Perseus has English only. Those First1K works are not gaps and are removed. The
   remaining shared works are kept once.
3. **Editions.** A work's Greek files may be *volumes* of one edition or *alternative*
   editions. Measured on all 37 multi-file gap works (8 Perseus, 29 First1K; 2026-11-05,
   V5 resolved): the test is **text overlap**, not `@n` sets. Each file's Greek words are
   lower-cased, stripped of diacritics, and final sigma folded; the share of 4-word
   shingles of the smaller file that also occur in the other file is computed. Volumes
   score 0–3% (Diodorus three files, books 1–5 / 11–17 / 18–20; Greek Anthology five
   files); alternatives score 56–99% (Callimachus hymns grc3/grc4 76–85%; Galen and
   Aristotle `grc1`/`grc2` pairs 69–82%; `opp-grc` against `1st1K-grc` 71–91%; the two
   `perseus-grc1`/`grc2` pairs under `tlg1205` 99%, i.e. duplicates). `@n` sets would have
   misjudged Aristotle *Analytica* (`priora,posteriora` vs `1,2`, disjoint labels, 73%
   overlap) and would have chosen fragments, because "highest-numbered edition" picks a
   38-word sigla list for `tlg0643.tlg001` and a 996-word fragment for `tlg0086.tlg003`.
   Rules: overlap under 5% → volumes, all files used, the translation covers their union;
   50% or more → alternatives, the **longest** file is used (ties: highest number) and the
   pair is listed; 5–50% with disjoint top-level references (`@n` of the edition div's
   children) → volumes by reference, all files used (the tomes of a commentary share its
   quotations and formulae, not its divisions; the `@n` test comes after the alternatives
   test so the renamed Aristotle pair stays an alternative); 5–50% with a shared reference,
   or a file under 500 words → the longest file is used and the row
   is flagged `review` for the user without blocking the queue. The flagged cases today
   are `tlg0057.tlg035` (11%), `tlg0057.tlg073` (14%), `tlg0086.tlg003` (1%, a 996-word
   second file), `tlg0096.tlg002` Babrius (31%, two different fable collections),
   `tlg0357.tlg001` (7%, a 78-word second file), `tlg0527.tlg034` (45%), `tlg0541.tlg042`
   (three tiny files), `tlg0643.tlg001` (a sigla list), `tlg1463.tlg001` (56%, just over
   the line). The shingle test is a few seconds per work on the whole corpus.
4. **Both repos have Greek (41 works).** Prefer the longer text (Zonaras: Perseus has
   volume 1, 94k words; First1K has 349k). This rule also settles the five low-scoring
   same-ID pairs flagged in the overlap report (`tlg0031.tlg002`, `tlg0627.tlg001`,
   `.tlg006`, `.tlg051`, `tlg3135.tlg001`); the catalogue marks them so the user can
   look later, but the queue does not wait.
5. **Duplicates inside one repo.** The 6 pairs in the overlap report's "possible duplicates
   inside one source" (e.g. `stoa0033a.tlg043` = `tlg0086.tlg043`) are translated once.
6. **Related texts stay separate** (epitome and full text, commentary and base text,
   catena and verse) but get a *dependency*: translate the base text first, or confirm its
   English exists, so lemmata can be rendered consistently (4.7).
7. **Suspect rows.** A work whose Greek file is more than 5% Latin-script words after
   apparatus removal, counted on the adapter's text rule, is quarantined:
   kept in the catalogue with status `quarantine` and a reason, skipped by the queue,
   listed in the queue report for the user.
8. **Edition provenance and rights.** Editor, publisher and year from the TEI
   `sourceDesc`; the script flags editions dated after 1929 for review (D6: case by case,
   default accept; exclude only editions first published after 2001 or with a noted
   restriction). Both
   repositories license their files CC BY-SA 4.0, which the output also uses (D3).
9. **Structure flags.** For each work: whether it has `textpart` divs; its `refsDecl`
   levels; counts of `l`, `sp`, `note`, `lb`, `del`, `add`, `gap`, `foreign`, `quote`,
   `seg`, `app`; presence of Latin in the body; whether it is scholia/lexicon/catena by
   title or markup. These drive the genre tag and tell the adapter which paths matter.

Columns: urn(s), repo, textgroup, author, title, language, genre tag, Greek words, edition
files and their book coverage, edition (editor, year), rights flag, dependency URNs,
overlap notes, tier, batch (section 3.2), status (pending, `trial`, `done`,
`quarantine`; 4.11).

---

## 3. Prioritisation and batching

### 3.1 Tiers (value classes; the running order is 3.3)

- **Tier 1: continuous prose, no free English anywhere, or English withheld.** Perseus:
  Aelius Aristides, Julian, Dionysius's minor works, Philostratus's minor works, the 11
  withheld (Aristophanes, with the drama handling of 4.6). First1K: Libanius, Galen's
  longer treatises, Origen, Eusebius (Praeparatio etc.), Epiphanius, Cyril, Zonaras,
  Themistius, Theophrastus, Plotinus.
  Where an old English version exists elsewhere (Loeb before 1930, Bohn volumes) the gap
  is smaller for readers, so those works go to tier 2 even when nothing is in the repo.
  The per-work check is a column in the catalogue, filled by hand.
- **Tier 2: continuous prose with PD English elsewhere.** Dionysius *Antiquitates*,
  Procopius, Cassius Dio, Diodorus, Dio Chrysostom, Clement, Arrian, Eusebius HE, Aelian,
  Basil, Marcus Aurelius, Achilles Tatius, Chariton, Ptolemy.
- **Tier 3: verse.** Quintus first (plain epic), then Apollonius, Oppian, Callimachus,
  Greek Anthology, Moschus and Bion, Nonnus last (hardest Greek in the set). Needs 4.6.
- **Tier 4: commentaries.** Simplicius, Alexander, Philoponus, Eustratius, Ammonius,
  Asclepius, Galen on Hippocrates, scriptural commentaries. Needs 4.7 and the base texts.
- **Tier 5: scholia, lexica, catenae.** Scholia in Homerum and Euripidem, Suda,
  Harpocration, Herodian, NT catenae. A different product (a translated reference work);
  out until waves 1–5 are done (D5); the Harpocration pilot runs only on idle GPU time.
- **Deferred.** Septuaginta (free English exists; PTA covers it), fragment collections,
  Aelius Herodianus's grammatical treatises, Archimedes (needs mathematical notation
  handling not planned here).

### 3.2 Batching: one kit work per author corpus

The kit's fixed per-work costs do not shrink with the text: glossary building up to 1.5 h,
evaluation up to 3 h, name-spelling pass 0.5 h. 83 Perseus gap works are under 5,000 words
and 506 First1K ones; run one by one they would spend ten times longer on glossaries than
on translating. So:

- **A kit work is a textgroup (author corpus) when its works are small**, e.g. Aristides
  (56 orations, 321k words), Julian (14), Callimachus (8), Moschus and Bion together,
  Epictetus (3); and **a single CTS work when it is large** (Dionysius *Antiquitates*,
  Procopius *De Bellis*).
- Each unit in `units.json` carries the CTS work and edition URN it came from (`source`),
  and the exporter splits the finished translation back into one TEI file per CTS work: a work
  in several edition files (the *Greek Anthology*'s five Perseus volumes, Diodorus's three) is
  one translation holding every book in file order, its header citing every file; the files must
  cite by the same scheme in depth and XPath, a level named differently per file (the PTA names a
  level by the `div` types it holds, so the volumes of one commentary differ) takes the union of
  the names, and no reference may appear in two of them (export.py `build_file`, test in
  `tests/test_cite.py`).
- One glossary and one name-spelling convention per author is also a quality gain:
  Aristides's technical vocabulary and Julian's names are rendered the same way across
  all their works.
- Corpus-level evaluation (`--sample`) then covers the author, not each small work.
- **One repo per batch.** A kit work has one source clone (one commit, one checksum record,
  one export target), so a textgroup with Greek gaps in both Perseus and First1K (12 of them:
  Theocritus, Aeschines, Dio Chrysostom, Aristotle, Philo, Plutarch, …) is two batches,
  `<tg>-perseus` and `<tg>-first1k`; a textgroup in one repo keeps the plain name. Found when
  the queue's first First1K-and-Perseus batch failed to fetch (2026-11-08).
- **Size cap (D9).** One kit work per author while the author's gap total is under about
  400k words. Above that (Galen 2.4 M, Philoponus 1.16 M, Alexander 1.05 M, Simplicius
  994k, Origen 932k, Catenae 1.15 M), batches of 300k–500k words, grouped by subject where
  the titles allow, so that a failure or a model change never invalidates months of work.
  Later batches of the same author start their glossary vote from the earlier batch's
  glossary (`glossary.inherit`, 4.7).

### 3.3 Translation order (decision D1, taken 2026-11-04)

Three criteria at once: what a translation adds for readers (nothing free in English
anywhere > English withheld or modern-only > free old English exists), what the kit
learns from the batch (small and clean before large, prose before verse, drama and
commentary), and when the GPU is free. Six waves; within a wave the smallest batch runs
first, and a wave that needs new kit handling (verse, drama, commentary, entries) does
not start until that handling has passed its pilot. The user may pull any work forward
for their own reading; the queue is the default, not a contract. The free-English
judgments are from memory of the Loeb and Victorian series; they only affect order, and
the order is fixed once in the catalogue (a `wave` and `rank` per batch) before the queue
starts, so nothing is decided while it runs.

| wave | batches (kit works) | words | why here |
|---|---|---|---|
| 1 Prove the pipeline (Perseus) | Marcus Aurelius · Achilles Tatius · Chariton · Julian (14 works, one corpus) | 29k · 42k · 35k · 123k | small clean prose; full export path into the viewer on a famous text (memorised-translation spot check); first author batch with a shared glossary |
| 2 Perseus prose with no free English | Aelius Aristides (56 orations, one corpus) · Philostratus minor works · Aelian *De natura animalium* · Dionysius of Halicarnassus rhetorical works · the 11 works with withheld English (Aristophanes etc., after the drama pilot) | 321k · ~150k · ~115k · ~95k · ~85k | highest reader value per GPU hour: the only complete English is modern and protected, or Perseus holds it but cannot publish it |
| 3 Large Perseus prose with free old English | Procopius · Cassius Dio · Diodorus · Clement · Basil letters · Eusebius *Hist. eccl.* · Arrian · Dio Chrysostom · Dionysius *Antiquitates* · Aelian *Varia historia* · Ptolemy *Tetrabiblos* · John of Damascus · Zonaras (skip: First1K has the whole) | ~1.65 M | nothing is in the repo, so the viewer gains, but readers already have Victorian or early-Loeb versions |
| 4 Verse (Perseus) | Quintus → Apollonius → Greek Anthology (5 volume files, one work) → Callimachus corpus → Moschus + Bion → Oppian → Nonnus last | ~270k | needs 4.6 and its pilot; Nonnus is the hardest Greek in the set |
| 5 First1K continuous prose (First1K is in the viewer from phase 2b) | Libanius (103 works, one corpus) + Themistius · Galen treatises never translated, then the rest of Galen · Zonaras (full) · Epiphanius · Cyril · Origen · Eusebius apologetic works · Theophrastus · Hippocrates · then Plotinus and Eusebius *Praeparatio* (free English exists) | ~5.5 M | little or no free English for most; the two with free English close the wave |
| 6 Commentaries, then entries | Simplicius and Alexander on Aristotle works that have English in Perseus → Philoponus → Eustratius → Ammonius → Asclepius → Galen on Hippocrates → scriptural commentaries; then scholia, Suda, Harpocration, catenae only if the Harpocration pilot (phase 7) passes | ~4 M + ~2.5 M | needs 4.7; base texts first; entry-based genres are a different product |
| deferred | Septuaginta · fragment collections · Aelius Herodianus · Archimedes | — | free English exists, or needs handling not planned here |

Waves 1–4 are the Perseus stage of section 0; waves 5–6 are the First1K stage. The
first five production batches are therefore Marcus Aurelius, Achilles Tatius, Chariton,
Julian and Aelius Aristides.

---

## 4. What the kit needs

The engine is language-agnostic apart from `langs.py`, the language names in prompts and
the source adapters. Work items in build order (4.1–4.3 and 4.10's exporter were built on
2026-11-06; each section says what the real files changed):

### 4.1 Source adapter `cts` (TEI from Perseus and First1K)

**Implemented 2026-11-06** (`sources.py cts`, `tests/test_cts.py`, 9 tests) and run on the six
step-1 texts (6.1). What the real files added to the specification below: Simplicius's edition
has apparatus typed inside `p` with no markup (`4 εἰ DF: εἶπερ a 5 καὶ aF: om. D`), so no
structural stripping removes it and the per-unit input check of 4.11 must flag it at block level
(sigla, witness letters, digits) rather than quarantine the batch; its Bekker loci (`p. 184a10`)
head the lemma paragraphs and are kept for 4.7. A depth-1 scheme with 100,000-word chapters is
cut by size at 12,000 words, so several units share one `source` reference. Editors' Latin or
The text is the div that carries the CTS URN in `n`, whatever its `type` (`edition` in
nearly every file; `commentary` in three First1K commentaries); divs of another type without a
URN beside it (`translation`, `apparatus`, `commentary`) are not the text and are dropped.
English headings inside the edition div (`SIMPLICII…`, `Book XI`; also a label whose only Greek is a single
letter beside a digit or a Latin word, "Cap. Ι.", "VIII 145 fr. 6 Α": 167 in 61 files, a title in mixed capitals
staying) are dropped, as is any uncited
block without Greek letters. In drama a speech is one `v` block beginning with the speaker line,
cited as a line range (`1-42`), and unit sources are ranges (`1-327`). Diodorus's books open
with an `arg` summary cited `11.arg` and kept. A standalone `sic` without `choice` is kept, being
the only text present. The chunker refuses a work whose blocks yield no source words (a
work.json whose `source_lang` is not the text's language).

Command and config:

```
sources.py cts --work DIR --urn urn:cts:greekLit:tlg0284 [--urn …] [--repo PATH]
"source": {"adapter": "cts", "repo": "/home/claude/data-sources/canonical-greekLit",
           "commit": "a6eb0cc3e", "urns": ["urn:cts:greekLit:tlg0284"], "keep_del": false}
```

A URN may name a textgroup (all its gap works), a work (all its editions per rule 3 of
section 2) or an edition. `sources.py fetch` stays the reproducible entry point.

Reading the files (stdlib `xml.etree`; EpiDoc TEI, namespace `http://www.tei-c.org/ns/1.0`):

- **Citation scheme.** Taken from `refsDecl[@n='CTS']/cRefPattern` (measured 2026-11-05
  on all 1,267 gap files: every one has it, 0 without). Depth: 802 files one level, 380
  two, 83 three, 2 four. The commonest schemes are `chapter` (368 files), `section` (185),
  `section/chapter` (102), `chapter/book` (87), `verse/chapter` (68), `fragment` (61),
  `Jebb_page` (54, all Aelius Aristides: 1,161 pages of 256 words on average, the page of
  Jebb's edition is the only citation), `line` (50), `section/chapter/book` (51). Each
  `replacementPattern` is an XPath over nested elements with `@n` (72 files, Harpocration and the
  Homeric Hymns, escape the quotes, `[@n=\'$1\']`; the adapter and the exporter read both spellings); the adapter evaluates
  **that XPath** (ElementTree supports `tag[@attr='v']` predicates, which is all these
  patterns use) and never infers the scheme from div nesting, because the two disagree in
  54 files: in verse the last level is `l[@n]`, not a div (Apollonius, Nonnus, Oppian,
  Callimachus epigrams); in drama (all 11 Aristophanes plays, 7 Aeschylus plays in First1K)
  the citation is `line` only while the body is wrapped in **unnumbered** structural divs
  (`subtype` Prologue, Parodos, strophe, antistrophe, Episode …; 700 textpart divs without
  `@n` in 20 files); and 15 First1K files have divs deeper than the declared scheme
  (`tlg0627.tlg023` books above cited chapters, `tlg2018.tlg011` 95 `source` divs,
  `tlg5034.tlg001a` 3,087 `part` divs). Rules: unnumbered or undeclared divs are neither
  cited nor emitted as text; their content belongs to the enclosing cited unit; a
  metrical label is not a heading. Non-numeric `@n` is common (`1a`, `1b`, `praef`, `pr`,
  `opener`, `4b`, `12_1`, `MSS`): the reference string is carried verbatim and compared
  as a string; the order check (4.3) uses document order, never numeric sort. This is
  also how the resolver finds passages, so what the adapter cites, the viewer can
  display. Newer Perseus files add a `citeStructure` form; `cRefPattern` is always
  present and is the one used.
- **Files without `textpart` divs (V6 resolved).** 35 files (23 Perseus, 12 First1K), not
  29: 27 are a single poem cited by `l[@n]` directly under the edition div (Moschus,
  Bion, the twelve Callimachus hymn files, `tlg0341.tlg002`, `tlg0647.tlg001`,
  `tlg0653.tlg001`, `tlg4081.tlg001`, `tlg0005.tlg003`, `tlg0022.tlg001–002`,
  `tlg0084.tlg001`, `tlg0676.tlg001`, `tlg1486.tlg001`), 5 are plays with `sp` and `l`
  (`tlg0036.tlg002`, `tlg0062.tlg071`, both `tlg0011.tlg003` files, `tlg0061.tlg005`),
  and 3 are prose cited by `p` (`tlg0591.1st1K001`, `.1st1K002`, `tlg1220.tlg001`, scheme
  `section` or `line` over `p`). In all of them the
  cited element is the `l` or `p` itself, which the XPath rule above already handles; the
  exporter writes the same element with the same `@n`. No per-paragraph `p1, p2 …`
  fallback is needed for any gap file.
- **Element inventory (measured 2026-11-05 on the gap files' bodies).** Perseus, 188
  files, 3.75M Greek words: `l` 87,277, `p` 48,479, `q` 22,343, `pb` 18,963, `milestone`
  12,551 (units `subsection`, `reiskpage`, `page`, `mpage`, `card` …), `note` 9,141 in 37
  files, `foreign` 7,872, `sp`/`speaker` 5,774 in 16 files, `lb` 5,406, `persName` 4,226,
  `docAuthor` 4,114 in 5 files (Greek Anthology epigram authors: emitted as a label block
  so the translation keeps the ascription), `add` 2,684, `head` 2,425, `del` 2,301, `bibl`
  1,708, `label` 1,493, `quote` 1,330, `gap` 545, `lg` 276; rare: `choice`/`corr`/`sic`,
  `stage` 11, `figure` 14, `abbr`/`expan`. First1K, 1,079 files, 24.8M words: `lb`
  704,544 in 808 files, `p` 327,779, `note` 201,147 in 574 files (`type` marginal 100,674,
  footnote 87,271, witness 3,169, **translation 803**: Latin *argumenta* by the editor, in
  `tlg0082.tlg004` and four others, stripped like every note), `pb` 101,093, `l` 65,687 in
  305 files, `milestone` 32,978 (`ed2page`, `ed1page`, `pageseg`, `altnumbering`,
  `mignepage`, `lineno` …), `ref` 30,043 in 10 files, `quote` 12,721, `del` 12,593 in 200
  files, `label` 11,916, `foreign` 11,267, `head` 10,192, `bibl` 9,811, `lg` 9,289, `add`
  8,083, `q` 6,812, `hi` 5,509, `gap` 4,258, `sp` 2,664 in 17 files, `seg` 1,656, `item`
  1,517 in 10 files, `w` 727 (one file, `tlg0031.tlg002.INTF`, word-tokenised: join with
  spaces), `figure`/`graphic` 712, `supplied` 376, `cb` 424, `app`/`rdg` 84 in 2 files,
  `edition` 155 inside `listBibl` in `tlg0011.tlg003.1st1K-grc2` (the `listBibl` is
  stripped whole). Milestones carry alternative paginations; they are dropped from the
  translation (the viewer shows them from the Greek side), except `card` in drama, which
  the exporter re-emits because Perseus translations use it (4.6). Lunate sigma `ϲ`
  (U+03F2) appears in 100 files across the two repos: the Greek profile folds it to
  σ/ς for term matching and counting (4.2).
- **Units.** One unit per top-level citable division (book, oration, letter, treatise)
  when it is 2,000–12,000 words; smaller divisions are grouped, larger ones split at the
  next level, so units stay in the range the chunker and glossary sampler expect. Unit
  `title` from the division's `head`, else from `ti:title`; unit `source` = edition URN +
  the division reference.
- **Blocks** (`units.json` gains an optional third element, the citation:
  `["p", text, "3.12.4"]`; the kit's readers of `blocks` unpack pairs at kit.py:425, 430
  and sources.py:46, 53, 56, 181, all of which change to tolerate the third element):
  `head` → `h`; `p`, `ab`, `item`, `label` (as its own short paragraph) → `p`;
  `l` → `v` (verse line, see 4.6) with the line number as citation; `sp` → a `p` block
  beginning with the `speaker` name on its own line (4.6); `quote`, `q`, `cit` → inline,
  wrapped in the edition's quotation marks (`q[@rend='merge']` continues a speech across
  lines and is joined); `foreign` → kept (Latin in a Greek text is the author's; 20 Perseus
  and 95 First1K files have Latin in the body, see also `front` below); `hi`, `emph`,
  `seg` without a variant role, `persName`, `placeName`, `name`, `rs`, `term`, `num`, `date`
  → text kept, markup dropped.
- **Stripped as editorial** (modern, possibly protected, never the author's): `note`
  (apparatus and footnotes; up to 69,000 Greek words in one file), `app` and `rdg` (keep
  `lem`), `seg[@n='variant' or @type='variant']`, `bibl` and `ref` in the running text
  (manuscript sigla such as `Ambr.`, archive.org links: 30,043 `ref`s in ten scholia files),
  `pb`, `lb`, `cb`, `milestone`, `fw`, `figure`, `graphic`, `figDesc`, `teiHeader`, `front`
  and `back`, any `div` whose `@type` is not `edition`/`textpart` (`app_crit`,
  `commentary` in `tlg1486.tlg001`), and a cited `div` that is the edition's own back matter (an index
  of words, names or passages, addenda and corrigenda, a list of sigla, a conspectus of the manuscripts:
  labelled in `n` or `subtype` — `index_verb`, `index_names`, `citations`, `addenda`, `sigla` — or headed
  without a Greek word by a heading that names it, "INDEX NOMINUM", "CONSPECTUS LIBRORUM", the index of the
  authors a catena quotes, "AUCTORUM NOMINA", "AUCTORES E QUIBUS CONTEXTA EST CATENA", the capitals an OCR set
  in a Greek font ("ΝΟΜΙΝΑ") read as Latin; 41 such headings in the three clones, every one over an index,
  sigla or addenda; the editor's collation of another witness, "SUPPLEMENTUM ET VARIETAS LECTIONIS", three
  chapters of the catenae and a `variants` section of the Lucian scholia, while "SUPPLEMENTUM" alone also heads
  the text a second manuscript adds and stays; the edition itself is never back matter, a collation published as
  a work of its own is left to the queue's checks and their reason; a Greek table of contents standing before the cited
  text of its parent is the work's own and is read, not back matter (`_table_of_contents`: Marcian's epitome of Menippus
  opens each book with a summary and the list of its chapters under `subtype="index"`, the one such division in 2,743
  edition files; a Latin list of chapters before the text, or an index followed only by more back matter, still goes); and 36 labelled divisions in 13 First1K files, Wallies' Themistius, Hayduck's Philoponus,
  Busse's Ammonius, Cramer's catenae among them; and a cited division that is the editor's prose throughout
  (`sources.editors_divisions`, judged on the blocks the adapter reads once the paragraph rules have run: fifty
  or more untagged Latin-script words, twice the division's Greek words or more; Hultsch's mathematical
  excursus cited as chapter 14 of Proclus' Republic commentary, 728 Latin-script words with 322 Greek quoted
  inside, which the paragraph rule kept paragraph by paragraph and the queue's per-unit Latin check then
  quarantined the 166,000-word work for on 2026-12-16; an editor's Latin note cited as a Homeric question of
  Porphyry, a collation entry cited as a verse of the Greek Enoch, Rufinus' Latin outweighing the Greek
  fragments in four homilies of Origen on Luke, a fragment of Musonius surviving only in Gellius' Latin: ten
  divisions in six works of the set's 1,290 edition files, 2,670 Greek words quoted inside them; a Greek
  chapter whose untagged notes run near one Latin word per Greek word, Hippolytus 7.33, stays; the division
  is named in the fetch log and work.json's source notes, and the exporter, asking the same of the same
  blocks, owes no English for its passages, so the viewer shows the Greek of such a division facing a dash);
  an editor's Latin heading over a book of the work
  drops only the heading); also things printed as text: a footnote, testimonium or apparatus entry the
  encoder left as a paragraph (in a Greek edition a paragraph opening with the editor's line number and a
  Latin-script word, with five or more untagged Latin-script words; 105 in 14 files, Holl's Epiphanius,
  Hense's Musonius, Consbruch's Hephaestion, Dindorf's consular dates in the Chronicon Paschale: when
  Latin-script words go on after the Greek begins the paragraph goes whole, its Greek quotations with it;
  when all the Latin stands before the Greek it is a source line heading a fragment and only the line
  goes, the fragment stays; any paragraph whose text before its first Greek letter holds a Latin-script word
  and a digit is headed by such a source line, a manuscript folio with chapter and verse, an author and page,
  a scholion's line reference, "Cod. f. 229 a. XXXII. 6. …", "Steph. B. 209, 18: …", 4,037 in 152 files, the
  fragment collections above all: the line goes when five Greek words follow), the page's critical apparatus the encoder left running on as text of the
  paragraph (the footnote of a page after the page's last line, through the line breaks to the page break
  or the paragraph's end, "1. … Α. … Edd. 3. … om. B. …", or without the periods in the CAG commentaries;
  19 runs in 12 First1K files, 810 Greek words, Pusey's Cyril, Hayduck's Philoponus, Dindorf's Chronicon
  Paschale: on each page of a block the apparatus begins at the first editor's line number from which the
  rest of the page has three or more apparatus abbreviations, the first mark within eight Greek words and
  no more than ten Greek words per abbreviation or manuscript siglum (a Latin capital, alone or with one small
  letter, after a Greek word, "γίνεται K", "πρώτιστα Mt": the CAG apparatus names its manuscripts more often
  than it writes "om." and quotes long readings after "add."; counting the sigla cuts two more pages in two
  files, 137 Greek words, starts three cuts a line earlier and loses none), and the rest of the page goes; a page's footnotes keyed by letters, the key a small Latin
  letter standing alone after a Greek word (Cramer's catenae, "ἐπανέλθοι. t πείραν L. u ἱμάτιον L.", often
  in the middle of the sentence the next page goes on with), go from the first key whose every entry to the
  page's end has at most eight Greek words and an apparatus abbreviation or lemma bracket: 29 pages in 18
  files, 19 of them in the catenae, the rest apparatus pages the line-number rule cuts already;
  a scholion, with the lemma brackets, line numbers and sigla of an apparatus but no Latin abbreviations,
  stays; a block closing with an apparatus abbreviation, with or without sigla after it, loses the text from
  its last sentence end to the abbreviation, the manuscript's reading the editor notes, "… χαλεπά. εἰς
  ἑαυτήν add.", or goes whole when it is a collation entry, "41, 22. οὐ μόνον om.": 99 blocks in 13 files,
  Schwartz's Euripides scholia, which tag the "add." as Latin, and Cramer's catenae), the editor's
  references in parentheses, square brackets or curly braces (a digit and no Greek word of two letters inside:
  "(p. 45)", "(Il. 2, 3)", "(β 318 — 20)", "(Gen. 1, 2)", "(fr. 3)", "(2)", "[p. 169 Fr.]", "{Α 2}", also
  when an OCR made a bracket a "|"; 34,600 in 324 files of the two repositories, 400 braces in Uhlig's
  Apollonius; no ancient author writes Arabic digits; in a Greek edition also a parenthesis with a Latin
  word of two letters and no Greek word of two letters, "(ibid.)", "(fr. Ahrens)", "(IV)", "(sic)", 2,380
  in 223 files; "[…]", a deletion kept in brackets or a Greek letter in braces stays), an editor's page reference in a Greek edition's text (a Bekker page,
  column and line opening a commentary's lemma, "p. 338a20", "p. 15 a 13", bare "273b 5.": 6,459 with "p." in
  38 files and 3,447 bare in 34, nearly all the pending commentaries on Aristotle; a Stephanus page "p. 264 d",
  269 in 9 files; a page alone or with a line, "p. 18", "p. 206, 6", 3,844 in 138 files), a number of one or
  two digits printed against or between Greek words (Harvey's footnote marks in Irenaeus, "2ἘΠΙ",
  "πανούργως 1 συγκεκροτημένης"; line numbers every fifth line, verse numbers, an OCR's digit
  inside a word; 4,900 in 374 files; or such a number with a closing parenthesis after a Greek word or its
  punctuation or opening a block, a 19th-century edition's footnote mark whose notes open with the same
  numbers, "… 3) …", "….1) …", "… 2).": 588 in 56 Greek files; one closing a parenthesis opened in the
  block stays), a footnote's key set as a small Latin letter after the word it belongs to ("παρὰ b ταύτην",
  "ἀπόλησθε z, ἄπαιδα") in an edition whose lone letters run through the alphabet — one run, in document
  order, of three different consecutive letters each at most two after the one before: 25 of the 164 Greek
  files with lone letters, Cramer's catenae with 3,400 of them, Nizze's Theodosius, Pusey's Cyril on the
  minor prophets, Boll's Tetrabiblos, every one with lettered footnotes; the 139 without a run keep their
  letters, a grammarian's "τὸ o εἰς τὸ α" and a lunate sigma read as "c" among them — and a manuscript's
  folio set between the words, a quire letter with a leaf number and recto or verso ("ἁρμονία e 1v καὶ",
  "a 3 v": 87 in Diels' Simplicius, two files), the editor's attribution of a scholion or reading to a
  manuscript or hand in a block with more Greek than Latin-script words — between the words, two or more
  tokens each an apparatus or hand abbreviation, a short Latin word of such a phrase or a Latin siglum
  ("πόρρω φέρουσα add. rec. 352. ἔμπεδοι]", "a m. sec.", "om. Lp", "Q. V."; 283 runs in the three clones, every
  one the editor's, while 465 runs of other Latin tokens stay, "Ps. Pol.", "ed. Bas.", "i. e.", Ptolemy's
  "o o"); a single siglum with a period after a scholion's closing punctuation ("ἄφρων. V. νόστος]", "νυκτός.
  Fl. 25. ἔρχομαι"; 3,557 in 15 files, 2,976 in the Euripides scholia, 470 in the Odyssey scholia, a capital no
  Greek letter looks like); a list of manuscript numbers after it, two or more with periods and nothing between,
  or one closed by a siglum ("κρίσιν. 6. 9. 17. 21. 56. 59. ψῆφος", "ἐμοί. 34. Gr. σπάνις"; 496 lists in 5
  files, 491 in Dindorf's Euripides scholia, which numbers its manuscripts; not before a lemma with its bracket,
  whose verse the last number is); and the block's tail after its last Greek letter when it is only sigla,
  abbreviations of up to five letters, numbers and such short words (". V.", ". Q.V.", ". Fl. 33.", "rec.",
  a dangling "etc." or "cf." whose reference element was dropped; 7,249 tails in 222 files, 3,324 in the
  Odyssey scholia; a tail with a longer Latin word stays) — none of which changes a Greek word count, a block's leading number equal
  to the last component of its citation ("2. Ὡς δʼ…" as the paragraph cited 2; as often bare, "74 Ἀβρέαϲ: …"
  as the Suda's entry 74: 19,503 passages in 98 files open with their own number bare, the Suda's 13,243 and
  the Sophocles scholia's 4,186 among them, 42,232 with a period; a different number stays, 577 bare), the numbers of an
  editor's numbered list (three or more consecutive blocks opening with consecutive Arabic numbers:
  the table of contents of Polyaenus' Excerpta; 3,569 runs in 179 files; the lines stay; neither rule
  touches a block of a division keyed to another text by `corresp` that opens with a number of the
  commented passage, a scholion's line address, "174. πάῤ ἔμοιγε] …": 28 editions key their sections, in
  three the sections open with the number, Dindorf's Iliad scholia with 24,420 addresses, Schwartz's
  Euripides scholia, the paraphrases of Dionysius Periegetes; the queue's digit check does not count
  such addresses either), an editor's
  continuous numbering inside one block (three or more consecutive numbers each with a period at a sentence
  start before a Greek capital: Littré's Coan Prenotions, 622 numbers in 35 chapter paragraphs; 651 in 4
  files; the sentences stay), and a cited
  paragraph without a Greek word whose Latin-script words nobody tagged as another language
  ("Reliqua desunt.", Alypius' closing table of page numbers; a tagged Latin ascription stays), a
  paragraph of ten or more untagged Latin-script words, four times its Greek words or more (the editor's
  prose in any language with Greek titles quoted inside: a note on authenticity or transmission, a preface,
  an excursus, an index of authors with page numbers, a version of what survives only in Latin; 493 in 34
  files, 437 of them in 17 works the Latin check quarantines whole; Hultsch's excursus on Proclus, Schrader's
  notes on Porphyry, Foerster's note on a Libanius declamation; one with five to nine Latin words, or with
  Greek above a quarter of its Latin, stays: the paragraphs between one and four times their Greek,
  1,006 in 128 files, are mostly the author's text with an untagged apparatus or an editor's note inside,
  so an introduction or commentary quoting its text heavily, Latin or German at one to four times its
  Greek, stays and the Latin-share check quarantines its work: the editor's Latin introduction to the
  anonymous paraphrase of the Categories, Kroll's German notes in Proclus on the Republic), and
  the rest of a footnote the encoder closed too early: the tail of a `note` running to the page
  break with the shape of an apparatus (a lemma bracket after a Greek word, "ΔΕ] ΒΕ b. 5. ῆν ἡ]
  τήν b.", or an abbreviation such as "om."; Euclid's *Data*, 13 such tails in 12 files). A parenthesis or bracket holding an apparatus abbreviation ("(… cod.)", "(leg. …)", "[… del. Reiske]") is the editor's variant reading whatever Greek it holds and goes (119 in 27 files of the two clones).
- **Editorial marks inside the text.** `del` (the editor's square brackets; 2,007 in
  Perseus, 12,525 in First1K, some of them whole sentences) → dropped by default,
  `keep_del` keeps the words in square brackets (D7, decided: omit); `add`, `supplied`,
  `choice/corr`, `expan`, `ex` → kept as plain text (`sic`, `abbr`, `surplus` dropped);
  `gap` → the placeholder `[…]`, which the mechanical check requires to survive in the
  English so the reader sees a lacuna and the models do not invent text; `unclear` → kept.
  Brackets typed as characters in the text (`[`, `]`, `<`, `>`, `†`) are left alone. The half sign set
  as a Latin letter with a prime (the pharmacologists' semis, "S" with a double prime after a measure,
  "λίτρας S\".", "γο α΄ (S'')", 476 in 5 First1K files, Kühn's Galen and the pseudo-Galenic receipts; the
  astronomers' half, "L" with a keraia among unit fractions, "… L΄ δ΄ ξδ΄", 64 in Rome's Theon) is read as
  the fraction ½ before the sigla and homoglyph rules see a Latin letter; a scholion's manuscript attribution
  after a tilde ("δυνάστης] βασιλεύς. ~ S", "~ ⸤B⸥C⸢V⸣MΝUΩΔ", "~ Γ2, cf. φS", between the notes a block
  joins, or a bare tilde closing a block: Rabe's scholia on Lucian end 2,193 blocks so and hold 365 more
  inside blocks; no other Greek edition follows a tilde with sigla, and a tilde before a Greek word, the
  transposition sign of an apparatus in 95 files' notes, stays) goes before the homoglyph rule would read its
  letters as Greek capitals; a bare "S." or "S" beside Greek
  words (a siglum as often as a half: 679 and 526 in 50 and 19 files) and another letter with a prime (a
  siglum, one to five each) stay. The angle sign ∠ (U+2220, also left as the text "U+2220"; 9,003 in 42
  First1K files, Heiberg's Ptolemy, Euclid, Hero, Autolycus, Theon) is the half sign with a prime after it or
  a Greek numeral in small letters before it ("κϚ ∠΄ γ΄", "υ∠΄", "η∠.", "νγ ∠,"; 1,657) and is read as ½,
  the prime with it; otherwise it is the encoder's capital delta (a point of the figure, "ΑΒΓ∠Ε", "τὸ ∠",
  "ἡ ∠ Ζ"; a numeral in capitals; the first letter of a word, "∠ημοσθένης"; 7,346) and becomes Δ. A format
  character between two words (a byte-order mark, 2,063 U+FEFF in
  92 First1K files, Kühn's Galen above all; a zero-width space, 35; a word joiner, a soft hyphen) is not
  text and goes.
- **Line breaks and hyphenation.** `lb`/`pb` are dropped, but First1K prints the
  edition's line ends: 9,914 words are split as `ἀπο- <lb n="55"/>κτεννόντων`, and 99 more
  with `break="no"` and no hyphen. Rule: a hyphen followed by optional whitespace and an
  `lb`/`pb` → remove hyphen, break and whitespace and join; `break="no"` → join without a
  hyphen; any other `lb`/`pb` → a space. Perseus has 18 such cases, same rule.
- **Whitespace.** TEI pretty-printing puts line breaks inside `l` and `p`; all runs of
  whitespace collapse to one space except inside `v` blocks, where the line structure is
  the content.
- **Passage range.** `work.json` `source.range` (optional, e.g. `"1.1-1.17"` or `"1"`)
  limits the fetch to the units whose citation falls inside the range, in the edition's
  own citation scheme. It exists for the test-run ladder (6.1): every prompt or profile
  trial re-runs the same short slice, and a slice costs minutes rather than a day. A
  ranged work is always a `trial` and the exporter refuses to export it as `done`; the
  range is recorded in the manifest.
- **Provenance recording.** `sources.py fetch` writes into `work.json`
  `source.commit` (the clone's HEAD at fetch time, `git rev-parse HEAD`, read-only, for
  reference), `source.files` (each Greek edition file consumed, with its path and SHA-256:
  the pin), and `source.fetched` (ISO date). The commit is not the pin: with the forking
  workflow of 0.2 it moves every time the user commits a batch. `write_manifest` adds each model's pull
  date (the modification time of its manifest under the Ollama models directory, or the
  `modified_at` field from `/api/tags`) next to the digest it already records. These feed
  the TEI header credits (0.3).
- **Edition recording.** `work.json` `source.notes` gets the edition line (editor,
  publisher, year, archive.org link) from each file's `sourceDesc`, as COPYRIGHT.md asks.
- **Cache.** The clone is the cache. On a re-run `sources.py fetch` recomputes the
  checksums of the recorded files and refuses to proceed if any differs from
  `source.files[].sha256` unless told to update, so a
  run's input stays reproducible while the user's own commits to the clone are ignored.
  No network at any point.
- **Tests** (offline, in `tests/`): fixtures for prose with notes, `del`/`add`, `gap`;
  verse with `l` under a book div and under `lg`; drama with `sp`/`speaker`; a commentary
  with `quote` lemmata; a lexicon entry; a file with hyphenated `lb`s and `break="no"`; a
  two-volume work; a file without `textpart` divs. Each asserts the unit list, block kinds,
  citations and that no apparatus text survives.

### 4.2 Greek language profile (`langs.Greek`)

**Implemented 2026-11-06** in `langs.py` (`Greek`, registered for `grc` and `el`) with
`tests/test_greek.py` (normalisation, inflection matching, `-μα` nouns, elision and crasis
non-matches, multi-word names in order, sentence splitting, clause starts, numeral exception,
counting). Two departures from the text below, both measured on the *Meditations* file: the
minimum stem is three letters (four when the ending is one letter), because four would leave
λόγος, νόμος and most three-letter stems unmatched; and `-μα` nouns also key on their
nominative (σώματος → σωμα). The clause-start rule for postpositive particles takes the next
unit as an optional third argument; the chunker passes it (4.3).

What `Arabic` does for Arabic, so that an engine that cannot read the language can find
terms and names in an inflected text:

- **Normalisation.** NFD → lower-case → drop all combining marks (accents, breathings,
  iota subscript, diaeresis, macron) → final ς → σ → map letter variants (ϐ β, ϑ θ, ϰ κ,
  ϱ ρ, ϵ ε, ϲ σ, ϖ π, ancient numeral signs left alone) → map the Greek question mark
  (U+037E) to `;` and the ano teleia (U+0387) to `·`. The elision apostrophe (δ᾿, ἀλλ᾿,
  U+1FBF/U+2019/U+02BC) ends a word; the one- or two-letter remnant is a token that never
  matches a glossary term. Crasis (κἀγώ, τοὔνομα) is left unmatched.
- **Counting.** Greek-script tokens only (U+0370–03FF, U+1F00–1FFF), so Latin residue and
  numerals do not count as source words. This feeds the length-ratio check.
- **Term keys.** Glossary matching must survive inflection. Rule-based stems: strip one
  ending from a closed list when the remaining stem has at least four letters. Nominal:
  ος ου ῳ ον ε οι ων οις ους η ης ῃ ην αι ας α ᾳ αν ις εως ει ιν εις μα ματος ματι ματα
  μασι ματων ονος ονι ονα ονες; verbal: ω εις ει ομεν ετε ουσι ουσιν ειν ων ουσα ον οντος
  οντες εσθαι εται ονται σθαι; plus a second pass for the article-like prefix nothing (Greek
  has no clitic article). A glossary term's `term_key` is the stem of each of its words;
  a text token matches if its stem set contains that key. Names use the nominal list only
  (`name_seq`, `name_key`) and must match every word of a multi-word name in order. The
  augment and reduplication are not handled (too error-prone). Precision will be below the
  Arabic profile's, so the glossary's count-based checks (`hard` and `count` modes) are
  advisory until the pilot (phase 3) shows they fail chunks correctly; the pilot measures
  false positives on a hand-checked sample of 50 term occurrences.
  Optional later: a lemma table (`tb/lemmas.tsv`) from the treebank pass of
  [docs/TREEBANK_PLAN.md](docs/TREEBANK_PLAN.md), or from OGA (Opera Graeca Adnotata gives lemma
  and morphology for most of these works), loaded from a TSV if present. Not needed for tier 1.
- **Sentence ends.** `.` and `;` (the Greek question mark) end sentences; `·` and `:` are
  clause ends. The current profile treats `·` as a sentence end, which cuts Greek periods
  into fragments too short for the length check.
- **Clause starts** (for cutting over-long sentences): the previous unit ends in `,` `·` `:`
  `;`; or the word is a prepositive conjunction (καί, ἀλλά, ὥστε, ἐπεί, ἐπειδή, ὅτι, εἰ,
  ἐάν, ἵνα, ὡς, ὅτε, ὅταν, διότι, ἤ); or the *next* unit is a postpositive particle (δέ,
  γάρ, μέν, οὖν, τε, δή, ἄρα, τοι), because the clause begins one word before the particle.
- **Script detection** (untranslated Greek left in the English): the existing regex, two or
  more Greek letters. Single Greek letters used as variables or numerals in technical
  texts (Ptolemy, the commentators) are allowed by the regex already; sequences of letter
  numerals with keraia (αʹ, ιβʹ) need an explicit exception.
- **Markers.** The kit's default heading marker `§` occurs in 205 gap files (inside
  apparatus, which is stripped, but the residue risk is real); Greek works set
  `heading_marker` to `⟦#⟧` and the citation marker (4.3) to `⟦ref⟧`. Neither bracket
  occurred anywhere in the 1,225 gap files; the coverage pass brought in the four New Testament
  books, which print Westcott and Hort's ⟦ ⟧ around the passages they hold interpolated (Luke 24.6,
  24.12, 24.36), and the PTA three more files. An opening bracket left at a block's end read as the
  start of the next mark (reference "⟦24.6": the export found no such passage and refused the
  batch, 2026-12-20). The chunker now sets the text's own mark characters as ASCII double brackets
  `[[ ]]` (kit.py `plain_marks`; English Bibles print them so), and a reference holds neither mark
  character (`MARK_RE`), so the marks found are the blocks' references and nothing else; the sign
  itself stays in the text and reaches the translation. Tests `test_the_texts_own_mark_characters_are_set_as_ascii_brackets`.
- **Transliteration convention** (`translit`, one sentence used in every glossary and name
  prompt; D2, decided): established English forms where they exist (Plato, Thucydides,
  Athens, Aeschylus), otherwise direct transliteration (k, ch, ai, ou, long vowels
  unmarked, -os/-on endings kept). One rule, applied by the models' vote as for Arabic;
  never a human-made list.
- **Tests:** term matching across case and number, final sigma, elision, crasis non-match,
  multi-word names, clause cuts around δέ/γάρ, sentence splitting with `·` and `;`,
  numeral exception.

### 4.3 Citations through the pipeline and into the output

**Implemented 2026-11-06** (kit.py: `cite_marks`, chunk `refs`, prompt rule, marker check,
`.cts.json`; `export.py` with `kit.py export`; `tests/test_cite.py`, 8 tests; METHOD §2, §9,
§11). Dry run on the *Meditations* book-1 slice (`source.range: "1"`): 8 chunks of 191–299
words carrying 43 citations; `export --dry-run` against the real edition file wrote a 60-textpart
three-level tree, the header of 0.3 and the `__cts__.xml` entry into the work's `export/` copy,
and the clone stayed clean. The acceptance test in the viewer (V3) is still to be done by the
user with a real translation, since nothing is written into the clone until then.

- **Chunker.** Chunks already cut on block boundaries; with citations on blocks the chunk
  records `refs` (ordered list of the citations it contains). The chunk text carries
  `⟦3.12.4⟧` at each passage start. A passage longer than a chunk is split at sentence
  boundaries and its continuation chunks carry `⟦3.12.4+⟧`. A heading that is all the text of
  its passage (Ptolemy's *Syntaxis* 1.11 "Table of chords": a heading and the table as figures)
  carries its marker before the heading marker, `⟦1.11⟧ ⟦#⟧ …`, also when it is the title of the
  unit it opens; other headings carry none, since the prose after them is cited. A heading line
  standing right before a marker is judged and assembled with that marker's passage (the next
  chapter's heading after a table chapter), and a marker a model writes after the heading's `## `
  is moved before it (`restore_marks`). A source cited line by line (verse) that a model renders
  with the same number of lines but not the same markers is relabelled by position, line for line
  (`realign_line_marks`): the *Greek Anthology* 7.212–213 came back as ten lines all marked
  `⟦7.212⟧` where the Greek has four of 7.212 and six of 7.213; a model's label is less reliable
  than the line it stands on. A different line count is left to the marker and passage checks.
- **Prompts.** Drafting, synthesis, revision, fluency fix, repair and conformance prompts
  gain one rule: copy each `⟦…⟧` marker unchanged where that passage begins in the
  English, as the `§` heading rule is given today (kit.py:169).
- **Mechanical check** (`mechanical`, kit.py:348): every marker in the source occurs exactly
  once in the target and in the same order; a lost or reordered marker is a hard failure;
  a marker rewritten as a heading or label is restored deterministically at every synthesis,
  revision and conformance output and at assembly, and the revision, conformance, fluency and
  repair guards refuse a rewrite that loses markers (found on the pilot: one review round left
  chunk U005.002 with `## 8.7.1` headings, so the medium export refused three passages),
  retried like a lost heading. Implemented as a built-in `count_rules` entry plus an order
  check. Judges in `eval` are told to ignore the markers.
- **Assembly.** A marker in a final text that is not the chunk's own (its `refs`, their `+`
  continuations and the ranges `force_marks` makes of them) is not a passage start: the heading
  marker left in place, the prompt's example marker copied by a model, an invented reference
  are removed and their text stays in the passage it is in (`drop_foreign_marks`; the quality
  report counts them). A passage rendered as nothing but `## ` heading lines where the Greek
  passage has no heading marker is text the model set as a heading (a chapter whose bracketed
  title opens its paragraph, a lexicon entry, every verse of a quoted speech; 1,144 passages in 41
  works of the low pass): `headings_to_text` keeps the lines without the markers, so a line-level
  passage is not left empty and a section is not written as a `head`; a heading line before other
  text (an epigram's lemma) stays. `out/<name>.md` keeps a readable book with bold passage numbers at passage
  starts (`**3.12.4**`); `out/<name>.cts.json` lists `{urn, passages: [{ref, en}]}` for
  machine use; `kit.py export --work DIR --into <clone>` writes the TEI translation file(s)
  and `__cts__.xml` entries of 0.3, one file per CTS work, mapping units back to works by
  their `source` URN. A chunk whose final text is missing (none should be) makes the export
  refuse to write a partial file; partial pilots never enter the viewer. A Greek passage without
  a countable word (Dio Chrysostom 11.138 is a lone full stop) is skipped by the chunker on the
  same rule and owes no English, and so does a passage inside a division the adapter does not read
  (the edition's own index or addenda cited as a chapter, a commentary beside the text): the exporter
  asks the adapter's rule (`sources.unread`) instead of keeping a list of its own.
- **Range references (verse and drama).** The adapter keeps a speech or stanza whole and cites
  it `first-last` (one English line per Greek line, the verse register). The exporter maps such
  a passage back onto the Greek lines it covers: one `l` per line when the English has as many
  lines as the range (true line alignment in the viewer), otherwise the whole speech under its
  first line with `lb` between the lines; both count as complete. Found on Lucian's *Podagra*
  (334 lines, 26 passages, 17 split line by line, 9 kept whole; 2026-11-08), whose export the
  completeness check had refused. Tests in `tests/test_cite.py` (`TestRangeExport`). The same
  range form is the kit's last resort for markers a model dropped: when `restore_marks` cannot
  place them at assembly, `force_marks` folds each run of missing references into one range
  marker (at the chunk start, or widening the kept marker before the run; the kept marker's later
  repeats on verse lines join the range, since a second `⟦a⟧` after `⟦a-b⟧` is a passage cited
  twice), so no passage leaves the citation map; a run of one reference (fourteen table-of-contents entries all cited `1.TOC.2`
  in Eusebius's *Life of Constantine*) becomes that reference, not a range, and a model's own range
  of one reference collapses to it at assembly, since a second passage of a reference the Greek has
  once is refused by the exporter (which names the reference cited twice and the first divergence);
  the quality report counts these chunks ("cited as a range because dropped
  markers could not be placed"). Found on Pseudo-Lucian *Amores* 48–49 at effort low, where the
  single draft and its redraft both dropped the markers and the text had been appended to §47.
  **Passage lengths.** The mechanical check judges each cited passage against its own source: no
  text at all is a hard problem at any length (a verse line left out, Dionysius son of Calliphon
  1.111); so is a line count other than the source's for a passage marked on every line (verse,
  table-of-contents entries: the exporter aligns such lines one to one only when the counts
  match, and a line short is a line dropped or merged; the *Anthology*'s first run left 46 of
  4,454 epigrams one line short); and for a passage of 12 or more source words so is a length
  outside half the lower and twice the upper calibrated chunk bound; the chunk-level ratio cannot see one passage lost among many (Cassius
  Dio 37.1.3, a bare marker at the end of a chunk of 22 one-line table-of-contents entries; a survey
  of 30,447 finished passages found three such, two empty and Chariton 8.8.5 with one word for 38).
  The check also runs when markers were dropped, on the text as assembly will fold it
  (`force_marks`): a range is judged against the source passages it covers (Chariton 8.8.4–8.8.5,
  where the redraft lost the marker with most of the passage) and consecutive markers of one
  reference are one passage, as in assembly; text before the first marker and after a heading marker
  belongs to the neighbouring passage (Aristides §37, Julian), and only tokens with a letter or digit
  count as English, so a passage rendered as its source's lacuna dots alone (Eusebius, *Preparation*
  fragment 1.2, found by a survey of 11,709 finished chunks under the wider check, the only hit) has
  no text; the exporter refuses such a passage on the same rule where the Greek passage has words (a verse
  line the edition prints as lacuna dots alone for lost lines, aligned under its own reference, owes none and
  its English may be the dots), and the adapter renders a printed
  lacuna run as the gap mark `[…]` so the model does not echo the dots and stop (docs/NEW_WORK.md).
  At effort low a failing draft is redrafted up to three times (`single_draft_retries`), each
  redraft kept only when it has fewer hard problems; a chunk still failing the passage or
  citation-marker check after them is taken up by each of the other two models in turn, one loaded
  at a time (Nicander,
  *Theriaca* 230: the drafter left the last line empty and the rest shifted in the draft and all
  three redrafts; `fallback.json` names the model whose text the chunk keeps, the quality report
  counts such chunks, and the low-effort header says a second model may have drafted a passage);
  and a final whose passage check fails, or
  that lacks a marker of the chunk's current text, is drafted again whenever the work is resumed
  or run again, so a `requeue` puts a finished work through the current chunking and check and
  redrafts only the chunks that fail it (METHOD 2, 11).
  **Deleted passages.** A Greek passage whose whole text an editor deleted (`del`; Theocritus
  6.41, 8.32, 9.1–6, 27.18) has no retained text once the adapter drops deletions
  (`source.keep_del` false), so the completeness check owes it no English (`retained_text`);
  the viewer shows the Greek line without a counterpart. With `keep_del` the deletion is text
  and the passage must be translated. The exporter asks the adapter's own question
  (`sources.not_text`): whatever the adapter skips when reading (a note, a variant reading `rdg`,
  an editor's `surplus`, a variant `seg`, a deletion) contributes no word to the count, so a line
  that is only a `surplus` reading with the editor's note owes no English either, and a prose
  paragraph that is the editor's prose (`sources.editors_prose`, 4.1: ten or more Latin-script words,
  four times its Greek) counts no word, Greek titles quoted inside included, as the adapter drops it
  whole; the two sides can never disagree on what is text. Tests `TestDeletedLines`,
  `test_retained_text`, `TestFootnotesLeftAsParagraphs`.
  **Passages above the leaf level.** A section's own heading or prose in a line-cited poem (Gregory
  of Nazianzus, *Christus patiens* prologue: heading and cast list cited `pr`, lines `pr.1`…) is
  content of that section's div beside the lines; the exporter accepts a reference at any level
  of the scheme and validates it with that level's pattern (`resolve_all`). Tests
  `TestUpperLevelPassages`.
  **Uncited elements of the scheme.** A scheme may put an element the citation does not name
  between cited levels: Dionysius son of Calliphon's lines sit in an `lg` under each section div
  (`tei:div[@n='$1']/tei:lg/tei:l[@n='$2']`), Aeschines's sections under an untyped div, the
  *Batrachomyomachia*'s lines inside `p`. The exporter writes such elements once per parent around
  the cited elements they hold (`wrappers`), so the scheme's own XPath finds the translation; a
  `//` step needs none. Found when Dionysius's export refused all 152 lines as not found by the
  scheme after writing (2026-11-09). Tests `TestSchemeWrappers`. A `div` step without attributes is
  written `type="textpart"`: the viewer's reader renders an untyped division as nothing, so a
  translation under a bare `div` had no words on its PDF pages while the resolver served it (Appian's
  fragment books, 2026-12-21).
  **Numbered elements the scheme does not cite.** References are composed level by level from
  the scheme (an element's own `@n` after the reference of the nearest upper-level passage that
  contains it), never from every numbered ancestor: Aristophanes's strophe and antistrophe divs
  carry `n="1"`, `n="2"` between the edition div and its lines, and line 208 is `208`, not
  `1.208`. A leaf outside every upper-level passage is not citable and is skipped. Tests
  `TestNumberedDivsBetweenLevels`.
- **Headings and notes.** `## ` lines become `head`; the kit's uncertainty blockquotes
  become `note[@type='kit-uncertain']` (D3). Markdown artefacts are
  converted or removed; the exporter escapes XML and validates the result by re-parsing it
  and walking the citation scheme exactly as the resolver does, so a file the viewer would
  silently drop fails at export time instead; an `xml:id` defined twice is refused too (libxml2
  rejects the document), and header material gathered from several edition files keeps each id
  once. The queue checks the viewer's library after the refresh and quarantines a batch whose
  translation it does not list, the exported file staying in the clone for the requeue.

### 4.4 Chunk size, context and length ratio

Greek→English expands (roughly 1.3–1.6 English words per Greek word; more for compressed
authors). The kit calibrates length ratios from the drafts, so no change in principle;
but the chunk target for Greek starts at 200 source words (`chunk.target_words`), to be
confirmed on the pilot. Polytonic Greek tokenises poorly (several tokens per word is
usual), so the pilot also measures tokens per chunk for each model against the 16,384
context and the 4,096 output cap, with the glossary block and three drafts in the
synthesis prompt; `num_ctx` is raised per work if needed. **Measured, trial 1 (6.2):** prompt
tokens per Greek word 5.6 (gemma), 6.0 (muse), 9.7 (granite) against 4.3 / 4.5 / 6.0 per Arabic
word on the Arabic pilot; the synthesis prompt 14.2 per word; the largest prompt 7,139 tokens
(44% of the window; 69% with its output). The output cap, not the window, is the first limit:
9 of 489 calls stopped at 4,096 tokens (muse reviews, glossary discovery), none of 1,906 on the
Arabic pilot.

### 4.5 Throughput and resilience

**Server and kit settings, from the efficiency programme (`EFFICIENCY_PLAN.md`,
2026-11-05).** Ollama serves three sequences at a time (`OLLAMA_NUM_PARALLEL=3`) and the
kit sends three (`parallel: 3`): measured 59 → 163 tok/s on muse-glimmer's reviewer stages
and 1.6× on a whole fidelity-check stage of the third Muqaddimah pass. Granite's context
cache is 4 GB per slot at the 16,384-token window, so three slots fit in 32 GB and four do
not. Every model call is logged to `work/calls.jsonl`, and `kit.py status` sums it per
stage and model (calls, generated tokens per call, tokens per second, hours, share,
cut-offs, largest prompt against the window); that ledger is the instrument every Greek
trial reads (6.2). Measured and rejected: two passages per muse review call (it found 55
issues where it found 78 alone), a smaller window for granite (unneeded while it fits), the
8-bit context cache (user: no precision changes). muse-glimmer's hidden reasoning pass of
about 450 tokens is a fixed cost per call, present even with thinking off; it stays because
its reviews are the most often confirmed by another reviewer (47%), and the Greek model
benchmark (4.9) scores candidate reviewers on that same agreement rate. The Muqaddimah pace
figures below were measured with one sequence at a time; the worst case is kept until a
full pass has been timed with three (V8), so every estimate here is conservative. Greek
changes the cost structure in ways only a trial can measure (6.2): polytonic Greek takes
several tokens per word, so prompt processing and context use rise; English expands it by
1.3–1.6×, so generation rises; and muse's fixed cost per call favours larger chunks, which
is a quality lever, not a free one.

- **Pace.** The Muqaddimah (245,252 words) was budgeted at 80 h worst case (3,065 words/h).
  Its third pass, finished 2026-11-06, used about 62 GPU hours end to end (3,950 words/h)
  and ran all eight repair rounds to the cap; its drafts and reviews ran one request at a
  time and only the second half at three slots, where the stage timed both ways went twice
  as fast (repair 16.2 h → 8.2 h). The worst case stays as the planning figure until a
  pass has been timed at three slots from the start, which the Greek pilot will be (6.2).
  Trial 1 on the 1,847-word slice took 0.48 h per 1,000 Greek words for translation and 0.1 h
  for evaluation, about half the Muqaddimah's per-word pace, on a slice too small to keep three
  slots busy (2.2 call-hours in 1.1 h wall); the full pilot (step 3) gives the usable figure.

  | set | words | at 3,065 words/h (planning worst case) | at 3,950 words/h (third pass, measured) |
  |---|---|---|---|
  | Perseus gap | 3.40 M | 1,110 h ≈ 46 days | 860 h ≈ 36 days |
  | First1K gap | 21.8 M | 7,120 h ≈ 300 days | 5,520 h ≈ 230 days |

  Plus per-batch fixed costs (glossary ≤ 1.5 h, evaluation ≤ 3 h, names 0.5 h): about 5 h
  × roughly 60 Perseus batches and 150 First1K batches after corpus batching. The whole
  set is a year of continuous GPU time on this machine; the plan runs as a queue for as
  long as the user keeps it running, in tier order, and every finished batch is useful on
  its own. A second GPU or a faster drafter changes this more than anything else.
- **Queue runner.** Specified in 4.11.
- **Disk.** The Muqaddimah `work/` directory is 119 MB for 245k words (about 0.5 MB per
  1,000 words): roughly 1.7 GB for the Perseus set and 11 GB for First1K.

### 4.6 Verse and drama

**What Perseus's own translation files look like (checked 2026-11-05).** A prose
translation (`tlg0007.tlg001.perseus-eng3`, Plutarch) copies the edition's `refsDecl`
verbatim, has `body/div[@type='translation'][@n=<urn>][@xml:lang='eng']`, and nests
`div[@type='textpart'][@subtype][@n][@xml:base=<urn>]` exactly as the Greek does. A drama
translation (`tlg0006.tlg001.perseus-eng2`, Euripides *Cyclops*) keeps `sp/speaker`,
`stage`, `milestone[@unit='card']` and the unnumbered structural divs (`episode`,
`choral/strophe`), and cites with `l[@n]`, but groups its prose into one `l` per five
lines (`n="1"`, `"5"`, `"10"` …). The exporter follows the prose convention exactly and,
for verse, writes one `l[@n]` per Greek line (the kit translates line by line, 4.3), which
is a stricter form of the same convention and resolves at every line the Greek resolves
at. The `__cts__.xml` entry is `ti:translation[@urn][@workUrn][@xml:lang='eng']` with
`ti:label` and `ti:description`; First1K uses the identical form (checked on
`heb0001.heb010.1st1K-eng1`).

- **Verse** (`v` blocks): lines kept one per line, chunks cut only between lines, line
  numbers are the citations. Prompts ask for one English line per Greek line, no rhyme or
  metre, plain register (`register` set per work). New hard check: equal line counts per
  verse block. Export: `l[@n]` per line. Pilot on 1,000 lines of Quintus before Nonnus.
- **Drama** (Aristophanes, 12 Perseus files with `sp`): a speech is a `p` block whose
  first line is the speaker name followed by a colon; the prompt says speaker labels are
  copied, not translated; a hard check owes every label verbatim on its own line and keeps the
  labels out of the script and terminology checks (`kit.speaker_lines`; without this every chunk
  of a play failed the script check and the repair rounds turned the labels into English
  inconsistently). Lyric
  passages inside plays are `v` blocks. Export: `sp/speaker` + `p` or `l`. Stage
  directions in the edition (`stage`, 11 in Perseus) are kept as bracketed text.

### 4.7 Commentaries, scholia, lexica, catenae

- **Commentaries.** The lemma (quoted base text) and the comment must stay distinct. The
  adapter keeps the edition's `quote`/`q`/`label` marks; the prompt says text in those
  marks is quoted from the base work. Where the kit has translated the base work (or an
  English for it exists in Perseus, as it does for Aristotle's *Physics* and
  *Metaphysics*), its glossary is offered as the **starting candidates** of the
  commentary's glossary vote (a new `glossary.inherit` option; the models still decide,
  no human fixes anything). The same option serves the later batches of a large author
  (D9): the earlier batch's glossary enters the vote as candidates. Base-text English that exists only as a published translation
  is never read (COPYRIGHT.md).
- **Scholia and lexica.** Units are entries (`div[@subtype='entry']` or lemma-numbered
  divs, to be confirmed on the Suda and Harpocration files, item V7), a chunk is a run of
  whole entries, headwords stay in Greek followed by the English. Telegraphic style,
  sigla and cross-references will test the models; pilot on 200 Harpocration entries.
- **Catenae.** Scripture verse as lemma plus a chain of excerpts; treated as a commentary.

### 4.8 Copyright and provenance

- Ancient works; the **editions** are the question. Rule 8 of section 2 records editor
  and year and flags editions after 1929 for review; D6 decides case by case with
  acceptance as the default. Perseus and First1K state they digitise
  public-domain editions; the record goes into each `work.json` as COPYRIGHT.md requires.
- Apparatus, prefaces and notes are removed by the adapter (4.1). The output names the
  edition translated.
- **No published translation is ever an input, to any model in any role, including the
  judges** (D4). Evaluation keeps the kit's existing form: review outcome plus blind
  pairwise judgment of the final text against each draft and, with `--against`, against
  another run. The Greek model benchmark (4.9) is judged the same way. The known weakness
  that the models judge themselves is accepted and stated in the reports, as it is for
  the Muqaddimah.
- **Memorised translations.** For famous works (Marcus Aurelius, Plotinus, Diodorus) the
  models have seen published translations. The reviewers' ADDITION checks and the
  COPYRIGHT.md spot-check apply; each pilot includes a spot-check of well-known passages.
- **Licence of the output** (D3, decided): CC BY-SA 4.0, the licence of both source
  repositories; the TEI header states it. A source file whose header forbids commercial use gives a
  CC BY-NC-SA 4.0 translation and one that forbids derivatives is refused (D16, `export.output_licence`).

### 4.9 Models

The current three were chosen on an Arabic benchmark (`~/bench/archive/translation_bench_results.md`).
Classical Greek is well represented in training data; late-antique, technical and
Byzantine Greek less so. Before tier 1:

- A Greek benchmark like the Arabic one: 8 chunks each from narrative prose (Procopius),
  argumentative prose (Simplicius or Galen) and verse (Quintus), drafted by the current
  three and by two or three candidates that fit in 32 GB, judged blind in pairs by the
  kit's `eval` machinery. Decision rule as for
  Arabic: three models from different families; the best takes synthesis and repair.
- Measured for each candidate: tokens per Greek word, pace, repetition loops (the
  Muqaddimah run showed muse-glimmer looping on verse; the mechanical check catches it,
  but a looping model costs time).
- About one GPU-day; waits for the Muqaddimah run to finish. Candidate models are pulled
  while the machine is online, before the benchmark; the chosen three are the only
  models the queue ever needs, and the preflight (4.11) checks they are present.

**Entry-based texts (scholia, commentaries keyed to a text, lexica; 2026-12-09).** Reading the
low and the high run of Iliad scholia volume 1 against the Greek showed the same fault in both:
the headword before "]" and the words a note discusses are the object of the text, and the low
pass transliterated them ("herkos odonton]", a whole instruction left as "bracheias diastolas
theton") while the high run translated them away ("μοῖραν] Aristarchus' copies have πότμον, not
μοῖραν" became "share] thus it is fate …, not share", the note's point lost); Harpocration's
headword headings came out as "## HABARIS". The kit now has an entries mode (METHOD 4,
`kit.py entry_text`, `entry_rules`, `entry_checks`; `tests/test_entries.py`): the shape is read
from the source (lemma brackets in a tenth of the paragraphs; the line address opening half of
them, as in the Iliad scholia volumes without brackets; or a Greek headword heading each entry,
a lexicon), or set by the queue from the catalogue's genre `entries` (work.json `entries`, also
written into an existing work when the genre's rules change, so a rule reaches a resumed work).
The prompts then keep the headword and the discussed words in Greek with a gloss and forbid
transliteration, the reviewers treat a kept Greek word as correct and a transliteration as a
mistranslation, and the hard "no Greek in the output" check becomes: the headwords are owed in
Greek (a lexicon's headings too), any other Greek word in the output must be a word of the
passage, and the output stays mostly English. Volume 1 (served high trial) and the Suda's served
low edition predate the rule and are made again, last of all (the user, 2026-12-09): volume 1 by
`queue requeue tlg5026-iliad-scholia-1 --redo --stage draft --last` (396 of its 425 chunks fail
the new checks and were retired; `--last` puts a redo behind every other pending sample, so new
work is not delayed by it), the Suda by its sample entry moved behind Zonaras with a low level
added before its high run. Volume 2's chunks that fail the new checks were retired the same way
(27 of 282) and are drafted again when the Perseus queue resumes it; the rest of its drafts go
through the repair rounds under the new reviewer instruction.

### 4.10 Export and viewer integration

**The OGA set (2026-12-08).** scaife-local can serve the three Greek corpora either from the live
clones or from the kit's *OGA repo set* (`SCAIFE_CORPORA=oga`, scaife-local README "Corpus sets");
each set has its own ATLAS database and search index, so switching costs 25 s once a set has been
built (a first build 11.5 min). The viewer serves the clones today. The OGA set is **a separate set
of items** (the user, 2026-12-08): `~/data-sources/oga-corpora/{canonical-greekLit,First1KGreek,
pta_data}`, the 2024 snapshot of the three corpora that Opera Graeca Adnotata annotated (built once
from OGA's `original_Greek_files.zip` by scaife-local's `scripts/build-oga-corpora.py`: files
hard-linked, `__cts__.xml` copied, 2,549 + 2,614 + 747 files), and the translations the kit makes
*from that text*. Its purpose is the treebank: OGA's sentence division refers to exactly these
texts, so kit translations sourced from them align to it sentence by sentence
(docs/SENTENCE_PLAN.md), which translations of the clones' newer text cannot do exactly. Future
kit-translated works are to be sourced from OGA, not Perseus (the user's direction). In the kit
this is a second queue configuration, no code: `works/_greek_oga/queue.json` (written 2026-12-08,
not started) has `repos` on the three set directories, `works_dir` `works_oga`, its own catalogue
(`works/_greek_oga/candidates.tsv`, `catalog.py` over the set, 2 min 34 s: 1,285 works and
26,613,528 Greek words, of which the queue picks 1,074 works and 24,716,502 words; 68 rows are
quarantined by the catalogue's checks and 173 deferred rows have no wave; against the clones'
1,267 works, 1,259 are in both and 797 of them have the identical edition file and digest, the rest
differ in the text since 2024; the set's README lists the works only one side schedules) and QUEUE.md, and exports land in the set (`kit.py export --into` the set's directory, as the Perseus queue exports into the clones).
The set's directories are not git clones: the pins record no commit, the per-file digests in the
catalogue are the pin. The set was preflighted on 2026-12-09 (`scripts/preflight.py --config
works/_greek_oga/queue.json`: every pending batch fetched, checked and compared with the exporter's
demands, no model): every scheduled work fetches, no export refusal waits, a file identical to the
clone's gives identical results and no 2024 text fails a check today's text passes; 11 works
(281,757 words) will be quarantined by the input checks at run time, 10 of them already quarantined
in the Perseus queue on the same text. The preflight itself was corrected in that pass: it maps a
block cited as a line range onto the passages it covers as the exporter does
(`export.expand_ranges`), where it had reported verse works the Perseus queue exported whole as
owing lines (`tests/test_preflight.py`). **The OGA queue runs since 2026-12-09 17:50** (the user's order of that day, replacing the hand-over
planned the day before: the volume 2 scholia run was stopped, 4.6, and the OGA set goes first): its
low pass over the whole catalogue (`sample_order: "after_passes"`), then it stops by itself
(`stop_after: ["pass:low"]`, a whole full pass as a stop point). **The PDFs for the academics are
built as the translations land** (the user, 2026-12-09: every OGA work's PDF goes to the academics
for review, and the viewer on this machine serves nobody else, so it serves the `oga` corpus set for
the whole pass, switched 2026-12-09 evening with `SCAIFE_CORPORA=oga bash bootstrap.sh`; its ATLAS
and search index exist from the acceptance test). After every export the queue's viewer refresh,
besides re-indexing the edition, runs the viewer's
`build_pdfs --all-kit --label kit-eng1 --exact --urns - --update --out /sv-data/pdf/oga-low`, fed
every URN the queue's QUEUE.md records as exported (`queue.json` `viewer.pdf_out:
"/sv-data/pdf/oga-{effort}"`; the medium and high checks get `oga-medium` and `oga-high` under their
own labels): every edition the queue made with that label whose PDF is absent or older than its text
is built, the rest kept, anything else removed (the set links the `kit-texts` translations through,
and the first run had taken the Muqaddimah's book along until the URN list was added), so
`~/data-sources/scaife-local/sv-data/pdf/oga-low/` is the deliverable at any moment: one facing-page
book per work under `<work>.<edition>+kit-eng1.pdf`, its build report beside it, `INDEX.csv` with
every work's names, URNs, pages, units and quality record, `FAILED.txt` (the last run's failures,
tried again at the next) and a README for the recipients (scaife-local README "PDF export",
`sv_pdl/localpdf/collect.py`). The Meditations at high and medium, exported into the served OGA
clone by hand on 2026-12-13 (user), have their books in `sv-data/pdf/meditations/` beside it, built
in one call with the prefix label `kit-eng1-` and both URNs listed (the collector makes a folder
exactly the set given, so one call per level would leave only the last). An edition exported while the viewer was not serving the set is
remembered (`works/_greek_oga/viewer_pending.json`, seeded from QUEUE.md's pending notes) and
refreshed with the next refresh, so the first three low batches, exported while the viewer still
served the clones, catch up by themselves (`tests/test_queue.py`). Every failure in `FAILED.txt` is
fixed in the app code (the exporter or the viewer, with a test) while the pass runs, and the next
refresh retries it; after the last export one run of the same command confirms the set complete.
Pace: 2–35 s per work, a few minutes of CPU per batch beside the GPU. The viewer goes back to the
clones set when the OGA runs are over. Then the queue is started again for its medium and high
checks (one work each: Julian's *Misopogon* at medium, Dionysius' *De compositione* at high),
with the hand-back armed first (`scripts/queue_handover.sh works/_greek_oga/queue.json
works/_greek/queue.json`, with `HANDOVER_BEFORE="SCAIFE_DATA_SOURCES=… bash …/scaife-local/scripts/switch-corpora.sh clones"`,
the viewer's switch back to the clones set, run between the two queues), so that when the OGA queue runs out of work (runqueue.py leaves a
"the queue is done" note, as it leaves a "(stop_after)" note; the hand-over fires on either,
never on a STOP file, a preflight failure or Ollama down: `tests/test_handover.py`) the Perseus
queue starts again and resumes the Homer scholia at volume 2, then goes on down its sample list
(the Odyssey scholia, the fourteen Perseus works without any English, Zonaras, then the Suda at
low and high and Iliad scholia volume 1 again, 4.6). Nothing is killed from here on; one queue
holds the GPU at a time. Whatever the PDF check finds is fixed in the app code (scaife-local's
exporter and viewer), with a test, and the export run again; no PDF and no served file is ever
edited by hand (the user, 2026-12-09). The OGA queue
runs `passes: ["low"]` over its catalogue, and first (`sample_order: "first"`) two checks the user
asked for so the set is proven at every level: Julian's *Misopogon* (8,313 words, Perseus edition)
at medium and Dionysius' *De compositione* (9,667 words, First1K edition) at high, both also
Perseus-queue samples, so the two sets' runs can be compared. Each queue names the viewer index of
its set (`viewer.index`: `scaife-viewer`, `scaife-viewer-oga`): a refresh while the viewer serves
the other set is recorded as pending, not as a dropped file, and the edition is refreshed with the
next refresh once its set is served. ETA (2026-12-13 07:20, 237 batches done, the set's books with their covers and volumes all built, none
failed since the 2026-12-12 13:46 image rebuild, a full rebuild of the set about 25 min in four containers
beside the queue): the queue's own figure is 157 h of pending work (plus 7 h of checks) at the measured
low pace (105,700 words/h; the planning pace was 100,000 words/h), so the low pass ends about
2026-12-19 afternoon (worst case 12-21 at 80,000 words/h); then the one-stage redo of the finished
batches for their English titles (about 5 h), a confirming PDF run and the review archive for the
academics (`scripts/deliver.py`: the TEI files and PDFs of every finished low work in one zip with
manifest, README and an `index.html` that lists every work with author, title, Greek edition and year,
words, pages, translation date and quality statement and links the book, volumes, covers, TEI files and
report by relative path, with a filter box and sortable columns and nothing fetched from outside the file,
so the unzipped folder opens offline from the index, and a `contents.html` with the same rows and links grouped
by the catalogue's kind of text (prose, commentaries, lexica and collections in entries, verse, drama, from the
edition's markup; within a group by author and title), under `~/deliveries/`; the user's orders of 2026-12-13,
2026-12-17 and 2026-12-20; a dry run on 2026-12-17 sized it at 966 works, every link resolving to a file in the archive). **The coverage pass (the user's
decision 2026-12-14):** the rule that an English translation in the set is "not a gap" stands for the
first pass, but once the 1,285 gap works are done at low the queue circles back and translates every
other Greek work of the OGA set the kit can take at low, so the set is complete and every work is
aligned to the treebank sentences (a convenience for the student); only then the medium and high
checks and the rest of the queue. `catalog.py --with-english` (tests/test_catalog.py) makes the rows:
the works the English rules drop become wave 8 (after every gap wave) in batches `<tg>-english` of
their own, `free_english` saying where the English is; a gap row keeps its text and batch (rule 4
prefers the copy without English, gap batches are named without regard to coverage batches), and
Latin share, licence, duplicate and deferred rules hold for them too; the existing English is never an
input. The rebuild (`--out works/_greek_oga/candidates.tsv`, queue stopped, state carried by URN) and
the restart happen at the pass end, and at that restart the two works the Greek-word minimum held back as
too short, an epitaph of 37 words and Euclid's epigram of 48 (`runqueue.py requeue tlg2139 tlg1799-first1k`),
are set back to pending, since the running queue holds the code it started with and would hold them again;
a dry run on 2026-12-14 gives 690 coverage rows, 623 scheduled in
65 batches, 6,428,558 words, about 60 h at the measured low pace (80 h worst case), with 4 PTA works
that had a PTA English translation moving from deferred to wave 8 and no other existing row changed.
The gap pass ended on 2026-12-19 at 10:40 (Cyril of Alexandria the last batch; 330 batch rows, no
quarantine or PDF failure in the last day), and the pass end was run that afternoon: the catalogue was
rebuilt with `--with-english` at 13:18 (3 min 30 s; 2,008 rows, every old row kept with its state; 690
coverage rows, 623 of them scheduled in 66 batches, 6,428,484 words; 67 quarantined by the catalogue's
own rules; two finished Suda rows moved from `tlg2200_02` to `tlg2200_01` as the split re-balanced,
which changes nothing served and only matters to a later redo of those batches); the 215 batches
finished before the title vote took effect (rows dated before 2026-12-12 16:27 and not run again since;
440 rows) were set back with `requeue --redo --stage title`, which also set the epitaph of 37 words
back to pending, and `requeue tlg1799-first1k` the Euclid epigram; the queue was started again at
13:21 and runs the redo batches first (queue order), then wave 8, and stops once more at the end of
wave 8 under the same `stop_after`. The redo of a batch with a quarantined work (the Delphic hymns,
Methodius) fetches that work again and quarantines it again by the same rule; the row is renewed, nothing
else changes. The redo's first quarantine of a finished work (Babrius, 17:14) was a rule gap: the work
had run with the catalogue's alternative edition (11,341 words) in place of the one the catalogue chose
(21,082, Latin commentary in the text), the work directory keeps that edition, and the input check compared
its count with the catalogue's choice. The rows handed to the checks are now the rows as the work runs them
(`runqueue.rows_as_run`: a row whose files the work lacks and one of whose alternatives it has is the
alternative's, with the note "taken in an earlier run" on the row; tests/test_queue.py, the Babrius test's
second run); the queue adopts the change at the next batch and Babrius was set back to pending. The stop stood unnoticed for 2 h 40 min because the waiter that watched for it matched
its own command line with `pgrep -f`; waiters now look for the pattern with a bracketed letter.
The title redo ended 2026-12-20 01:51 (215 batches in 12.5 h; 702 of 18,435 chunks of the first 68 batches
re-translated because their text had changed under adapter rules added since the first run; two more finished
works re-quarantined under rules added since, Babrius until the rule gap above was closed, and `tlg0362`
(Delphic hymns with musical notation, 16.7% digit runs), which the first pass had quarantined on the same
check), and wave 8 began at 01:53 without a stop: 609 rows in 52 batches, 6,387,570 words, about 71 h at the
queue's measured pace (done about 2026-12-23, Thursday morning at worst). The confirming PDF run of the redo's
complete list (`exported_urns.txt`, 1,081 URNs, four side containers) started 02:32; the review archive of
the low level follows it (`scripts/deliver.py`), which now lists a row of a finished batch the run left out
(status `quarantine` or `stale`) under "Missing" with the catalogue's reason instead of reporting its
translation file and PDF as missing (four such rows in this set: Methodius `tlg2959.tlg002`, three Catenae
books; tests/test_deliver.py). The first archive (`~/deliveries/oga-low-2026-12-20.zip`, 1,065 MB, 331 runs,
1,081 translations, 1,084 books) was made 02:37 and is remade after the two items below.

Two faults found by that run, both fixed in the process (2026-12-20). (1) The confirming rebuild started
in the minute the queue's refresh exported and built a wave-8 work (Barnabas), and the side containers,
run from a copy of the queue's list made a minute earlier, removed the new book as a pair not in their list
(`collect` with `--update` made the folder exactly its list). A `build_pdfs --urns` run now also knows
the library's other pairs of its label and removes only a book whose pair the library no longer holds, so
two builds from different lists never remove each other's books (`localpdf/collect.py` `known`,
`build_pdfs.py`, tests/test_localpdf_collect.py; image rebuilt 02:47); the queue's next refresh rebuilt
the missing book itself. (2) The PDF audit's one new passage without English was Hippolytus' Refutatio
7.33.1: the editor's-prose division rule of 2026-12-16 (fifty or more Latin-script words, twice the Greek)
left the section out because Irenaeus' Latin stands untagged after its 57 Greek words (119 words in one
run), and the same count had dropped a section of the Greek Enoch with Dillmann's German between the
fragments. Editor's prose quotes the Greek at every step (Hultsch's excursus: 94 Latin runs, the longest
42); a division whose Latin lies mainly in one run (the longest run holds half of it or more) beside a run of
ten or more Greek words is the author's Greek with the editor's passage inside and stays
(`sources.editors_divisions`), and a run of twenty or more Latin-script words inside any untagged Greek
paragraph is cut from the text as the editor's (`sources.cut_latin_runs`, after the division rule, noted
in work.json: 100 such paragraphs in 25 of the 2,139 edition files, every one a Latin or German version, a
Latin note or, once, an English translation left in the Greek file; tests/test_cts.py). Eleven finished
works in nine batches change under the rule (Hippolytus, the Greek Enoch, Origen's Matthew commentary and
Jeremiah homilies with Latin fragments beside the Greek, two Suda batches, the Iliad scholia, Dionysius of
Halicarnassus, Gregory of Nazianzus; Babrius runs with an edition the rule does not touch), and their eight
batches were set back with `requeue --redo --stage title` at 02:48 (135 rows; the redo re-translates only
the chunks whose text changed) ahead of the rest of wave 8. Six of them finished by 03:33 (Hippolytus 7.33.1
has its English); Libanius batch 2 was quarantined at 03:02 by the word-count check because its work still
listed two declamations the catalogue's batch split had moved to batch 1 (section 4.11, the resume step now
drops such editions; tests/test_queue.py), and was set back again at 05:23 to run after batch 1; it finished
at 07:03 and the Suda row at 07:16, and the review archive was remade at 07:24 (`~/deliveries/oga-low-2026-12-20.zip`,
1,067 MB: 1,087 works, 1,091 books, 114 volume parts, `index.html` and `contents.html`; the only rows listed as left
out are the four quarantined by the input checks, Methodius and three catenae). Wave 8 resumed at 07:22.
Overnight 2026-12-20/21 the watcher stopped on two faults. The New Testament batch was quarantined at
19:30 at export: Luke's chapter 24 held Westcott and Hort's ⟦ ⟧, the kit's own mark characters, and an
opening one at the end of verse 5 read as the start of verse 6's mark ("⟦24.6"); the chunker now sets
the text's own mark characters as `[[ ]]` (above, 4.3) and the batch was set back at 07:50 (27 rows; the
chunks whose text changed are translated again). Appian's five fragment books (tlg0551.tlg002–006)
failed "no translation words" at 07:23: the export wrote the scheme's uncited division as a bare
`<div>`, which the viewer's reader renders as nothing (now `type="textpart"`; the batch set back for a
redo of assembly and export, 14 rows). The same check found eight books served blank on both sides
since their builds (Appian tlg010 and tlg011, where a numbered chapter the scheme does not declare
gives the rendering references of one part more than the scheme's; the PTA's pta0001.pta056,
pta0037.pta001 and pta0041.pta001, First1K's tlg0067.tlg001 and the two Diogenes Laertius excerpt
files, whose leaves are `seg` or `cit` elements the reader renders as no passage): the viewer's
pairing now re-keys such a rendering by the scheme, folds such leaves up to their division or to the
whole text, and fails a pair with units but no words on either side instead of building it
(scaife-local README, "How it is built"; tests 240). Image rebuilt 07:49; every book was rebuilt in
side containers from the complete list by 09:19 (1,330 books, no failure, every one of the 1,361 works in
the list has a book, the eight blank books have words on both sides); the two batches finished at 09:24
and 09:26 with Luke 24 whole and Appian's wrappers typed, and the archive was remade at 09:32
(`~/deliveries/oga-low-2026-12-21.zip`, 1,203 MB: 1,364 books, 124 volume parts, the same four rows left
out). The only passages the audit lists as owed by the translation side are editor's `surplus` lines
(Homeric Hymns 3.136–138 and 18.12), which the adapter drops by rule (4.3).
Wave 8 ended 2026-12-22 14:36 ("stopped after pass:low"), a day ahead of the estimate: 1,691 works finished at
low, 141 quarantined (licence, fragment groups, and the four input-check rows) and 176 catalogue rows outside every
batch. The queue was started again at 14:54 for its medium check (Julian) and high check (Dionysius), and the hand-back
to the Perseus queue armed at 14:59. The confirming PDF run of the complete list (four side containers, `--update`)
kept every one of the 1,695 books at 14:55 with no failure; but the four builds ended within seconds of one another
and the folder's INDEX.csv came out torn (the tail of a longer writer's file after a shorter one's end, an invalid
byte that stopped the archive's reader): the collector now writes INDEX.csv, FAILED.txt and README.md whole or not
at all (`write_whole`, a part file replaced in one step; tests 241), the image was rebuilt and a single run over the
list rewrote the folder files before the archive was made. The low level's complete archive is
`~/deliveries/oga-low-2026-12-22.zip` (remade 16:34 with Bacchylides' Dithyrambs, see 4.11; 1,695 books, 134 volume
parts, 1,691 TEI translations beside their Greek, `index.html` and `contents.html`; the five input-check quarantines are
the only rows listed as left out). Of the catalogue's 2,008 works, 1,691 are in it; 90 are the same work translated
under another repository's copy; 46 are quarantined for their Latin share (apparatus or Latin text), 5 by the other
input checks; 176 fragment collections are deferred (1.58 M words).
A failure of 2026-12-15 09:13 (tlg3129.ogl001, an ancient commentary First1K types `commentary` rather than
`edition` at the top of its body, 11 such editions in the set, all First1K): the viewer's stylesheet rendered no
word of it (the reader as well as the PDF export), so the book failed "no source words"; the stylesheet now
takes as the edition a top division of the body of any type whose `n` is the edition's CTS URN, where the
library resolves the cited text, and still leaves out a typed top division without the URN (apparatus,
praefatio, an editor's commentary beside the text; scaife-local `sv_pdl/tei.xsl`, tests/test_localpdf_markup.py,
README "PDF export"); the queue's next refresh retries the pair. A failure of 2026-12-16 12:35 (tlg4015.tlg008,
Philoponus on the De anima, 235,822 words cited as one division: "typst did not finish within 1800 s") and the
night watcher's hours of idle GPU led to the viewer's spread-filling: the template fitted a passage to a page by
measuring the whole remainder for every spread (a binary search over all its words), a cost growing faster than
the square of the length, and a cap of 64 spreads per passage then ended the passage: the four books of the set
that are one or three divisions (tlg4019.tlg002, 2,461 s for 131 pages with 28,340 of 49,873 Greek words set;
tlg4013.tlg005, tlg4017.tlg001; tlg4015.tlg008 never finished) were served cut short, and every refresh that
retried the failing one held the GPU idle for 30 minutes. The template now measures prefixes grown from a page's
worth of words by doubling and narrows between the last two, so no measure is longer than about two pages
whatever the passage's length, and the cap is gone (a side keeps its number and heads until its first words are
set; a word no page can hold is set anyway): the 50,747-word book compiles in 15 s to 251 pages with every word,
and the output of every other book is unchanged (the same text on the same pages for three cuts of the real
data; scaife-local `localpdf/typst/edition.typ`, tests/test_localpdf_document.py "a passage of many pages", README "PDF export").
The image rebuild made every served book stale again; four side containers rebuilt the set from the queue's
complete list (`exported_urns.txt`, 913 translations) the same afternoon, and the audit of that set found the
next layer: one book (tlg0530.tlg029, Pseudo-Galen's remedies) with its passage numbers in the inside margin
from page 100 on, the pairing shifted because a page had overflowed. The old template had silently dropped a
passage's heading and number whenever the passage could not start on the current spread; the new one keeps
them, and this translation's "heading" was a 375-word paragraph the model had opened with "## " (the draft's
"⟦1.3+⟧ ## (For dyshikoia…" with the paragraph on the line), taller than a page. Two rules: the exporter writes a
heading line of more than 40 words as a paragraph (`export.HEAD_WORDS`; the editions' own headings run to 24
words at the 99th percentile, 60 at the 99.9th; 59 such `head` elements over 40 words stood in 28 OGA
exports, re-exported the same day with `runqueue.py reexport --defer-refresh`, their PDFs rebuilt by the
queue's next refresh), and the template forces every source page to a verso (`pagebreak(to: "even")` before
it), so an overflow costs one blank page and never shifts the pairing of the rest of the book
(tests/test_localpdf_document.py "a heading taller than a page"). The same audit found one book handed over
with a failed build's report beside a sound PDF: two of the four side builders collided on one cache entry;
the collector now lists a cache entry whose report carries an error as a failure to try again rather than
copying it out (`localpdf/collect.py`, tests/test_localpdf_collect.py), and the queue's refresh rebuilt the book. With both viewer changes in the image, the four side containers rebuilt the set once more from the complete list on the evening of 2026-12-16 (919 books, 70 volumes, 960 covers, one builder fingerprint, FAILED.txt empty, no page under 0.25 in from the outer edge, Pseudo-Galen's remedies paired Greek verso / English recto on every text page). A spot check of that set by reading spreads (2026-12-17) found the Greek prose of most books chopped at the edition's printed line ends: 588 of the 934 served editions carry `lb` elements (528,781; 501,195 of them inside `p`, every fifth line in most First1K files, every line in 111 editions), the stylesheet rendered each as `<br>` and the book as a line break, and a word the edition hyphenated at a line end stood as two tokens with its hyphen (5,595 hyphens before an `lb`, 23,307 at a line end of the file kept as a newline, two `break="no"`). The kit had joined the first kind and not the second, so the models were given the broken words too (75 in Theodoret's church history alone). Two rules, the same on both sides: the adapter joins a Greek word broken with a hyphen at a line end of the file as it joins one broken at an `lb` (`sources._finish`, tests/test_cts.py "lemmata, breaks and variants"); the stylesheet renders an `lb` in prose as a newline (a space to the reader, no longer a visible break on screen either), one inside a verse line, a line group or a heading as `<br>`, one with `break="no"` as nothing, and keeps a line end of the file as a newline, and the PDF's word step joins a Greek word broken with a hyphen at either (`markup.HYPHEN_BREAK`; tests/test_localpdf_markup.py "an edition's line break in prose"; README "PDF export"). A hyphen before a space stays on both sides (6,271 in the set: a prefix under discussion or an encoder's space, not told apart). The same spread showed the printer's footnote marks ("3)", ".4)") in the Greek, which the kit drops before translating (`sources._paren_marks`) and the PDF kept: 588 in 26 served editions, 316 in the Zonaras *Argumenta*; the PDF's word step now drops them by the kit's expression (`markup.paren_marks`, Greek editions only; a number closing an open parenthesis stays). Every served book is stale by the fingerprint; the side containers rebuild the set from the complete list once the image is up, and the audit follows. Translations made before the rule stand (the models mostly read the broken word). The pass-end steps (title redo, confirming PDF run, review archive) are repeated for the complete set;
`scripts/deliver.py` takes in the coverage runs as it takes in any finished low run (a batch's finished level is
read from a finished row, not from its first row: Bacchylides' batch, whose first row the input checks quarantined,
read as finished "at high" and its Dithyrambs were missing from the 15:07 archive of 2026-12-22, found by counting
the finished rows against the archive; tests/test_queue.py, archive remade 16:34). The medium check
(about 2.5 h) finished and the high check (5–6 h) is the batch in hand on the evening of 2026-12-22.
**The GPU queues are paused by the user's order of 2026-12-22 ("we will keep the gpu queue paused until
further notice"): a STOP file beside the OGA queue ends it after the high check, nothing restarts it or
the Perseus queue, and the armed hand-over (which switches the viewer to the clones set and starts the
Perseus queue) acts only after a restart.** The same evening every PDF was re-rendered to the half-inch
margin rule (4.10 below: `printrules.MARGIN_MIN_IN`, measured on every file) through the pipeline's
backlog launcher, in four runs (each check found faults the next run's rules removed: two-line running
heads, unbreakable words, a fullwidth parenthesis, a head with no form that fits; then, at the user's
word that the pages looked lopsided, equal margins, and with them the paced spreads, the hidden-line and
the shallow-scheme pairing rules, 4.10); the low set passes `check-pdf-set.py` whole and the blank-page
check is run on it, and the review archive (`~/deliveries/oga-low-2026-12-22.zip`) is remade from it;
a fifth run (character pacing, the full-page hold, and the switch script mounting the right data sources) rebuilt the Muqaddimah's PDF on the clones set into `/sv-data/pdf/muqaddimah` (1,765 pages, three volumes, every check passed) and the OGA sets after it; a sixth, seventh and eighth (a passage whose Greek an encoder wrapped wholly in note tags keeps it as text when the translation has words for it, at least a third as many: *Parts of Animals* 4.12 and two Suda entries, but not the Almagest's tables, page images with their collation in notes, nor a heading set as a paragraph facing testimonia) rebuilt all three once more; the eighth's low set, checked and archived 04:39 on 2026-12-23 (1,695 books on build code 964f95338ea5, 221,483 pages), is the current `oga-low-2026-12-22.zip`, the Muqaddimah is on the same build code, and the medium set is not rebuilt in these runs (user, 04:25: the low set first). What the blank-page check still finds is a side with nothing to set (Proclus's German editorial notes, 17 pages; Enoch 12.6 given only in German, one): a dash, which is what there is. The set check now names every passage a pairing rule acted on, so a rule's reach is read before a hand-over, not three runs after. Open from those lines: the kit left untranslated four verses the Perseus editor brackets as intrusive (*Hymn to Apollo* 136–138, *Hymn* 18.12) and two Medea scholia divisions; the PDF sets a dash there. Open: D32's remaining part,
what follows the low pass for the OGA set beyond the two checks. The PDFs are audited as they land (the build report beside each: a
source word count of zero, or far below the translation's, means words were lost): the first audit
(2026-12-10, 158 PDFs) found a prose work whose one quoted verse line made the viewer's stylesheet
treat the whole section as a division, so its Greek was never set, and a drama whose speaker labels
ran into the English lines; both fixed in the viewer's PDF export as rules (a passage is any cited
part with no cited part inside it; line breaks and speaker labels are kept on both sides) with tests,
and the build code's fingerprint now sits in the cache key and in every report, so the queue's next
refresh replaces every PDF made by older code. The same audit showed a speech the model rendered in
fewer lines than it has (served whole under its first line, as METHOD 4 says) facing a dash for each
of the other lines, as if untranslated (20 of the 166 PDFs, 45 % of the lines of Lucian's *Podagra*):
the exporter now names the source lines such a passage covers (TEI `corresp`, their CTS URNs), the
viewer's PDF export sets those lines together facing the one passage, numbered as a range, and the 41
finished OGA runs were re-exported with `reexport --defer-refresh` (new: the refresh rides along with
the queue's next one instead of restarting the viewer under it). After that refresh (2026-12-10 20:02,
169 PDFs, none failed) 53 passages in 24 PDFs still faced a dash; every one is text the kit owes no
English for by its own rule (`export.retained_text`): sections the edition's editor struck out as
spurious (TEI `del`: 24 of Dio Chrysostom's, Euclid's common notions 4–6 and two definitions, single
lines of Aristophanes and Theocritus), Perseus's hidden line 0, and sections that are a figure or an
apparatus entry, so the translations have no gap. The viewer showed such Greek as plain text with
the dash of a missing passage opposite, which reads as an untranslated passage: the reader's
stylesheet now sets struck-out text in braces (the sign it already uses the brackets of for
supplied text), and the PDF sets a blank instead of the dash where nothing is owed (a passage
struck out whole, or without words) and lists those passages apart (`unowed_right`), so
`missing_right` is now the list of real gaps and is empty across the set. The next morning's audit
(2026-12-11, 185 PDFs) found Theocritus' book with 1,569 of the Greek's 2,717 lines: Perseus's
edition cites lines by a direct-child pattern (`div[@n]/l[@n]`) that does not descend into the
speeches and line groups of twelve idylls, so neither the viewer's resolver nor the kit (which
follows the scheme by design, METHOD 4) can cite 1,142 lines; the kit serves their English whole
under the poem, the reader shows both, and the PDF, pairing the resolver's leaves, left them out
on both sides without a count. Fixed in the viewer as rules (tests, README, PDF-EXPORT-PLAN): the
reader's rendering, which references every line, extends the scheme's references at the leaf
depth; a division's own text outside its cited parts is a passage of its own; a passage cited at
the poem on one side faces the lines under it as one unit numbered as the range; the report
counts the references added (`uncited_left/right`) and the units folded (`folded_shallow`), so
the next such edition in the queue is seen in its report. Theocritus' book is 1,581 units and all
2,717 lines; no other served work had lines the scheme missed. Rule for rebuilding the set after
such a change: leave it to the queue's next refresh, which rebuilds every PDF whose builder
fingerprint differs; a `build_pdfs` run by hand while the queue works is killed when the refresh
restarts the viewer container (2026-12-11 06:25: 83 of 191 PDFs left stale, and the queue's own
build of that refresh died too), and the queue then rebuilds them at the refresh after. A viewer
image rebuild (`bootstrap.sh`) restarts the container the same way, so a refresh that falls in
it loses its build too (06:40 the same day); the refresh after retries, so the cost is a delay.
The attached `compose up` of every `bootstrap.sh` run stays behind as an idle client; they are
never killed: a `kill -9` of the old ones by exact PID (2026-12-18 17:34) was followed within a
second by Compose's graceful stop of the whole project, and the viewer was down until the next
`bootstrap.sh` (the queue was mid-batch, so no refresh was lost; the next refresh needs the
viewer up). The README of scaife-local carries the rule.
The refresh's build holds the queue, so the GPU idles while it runs: it has to be fast. The
rendering code of 2026-12-11 06:40 scanned the whole document twice per passage (the uncounted-line
lookups) and the full rebuild it triggered took a minute per PDF and eight for Dio's (3 h of idle
GPU, 113 of 193 PDFs by 09:45); fixed as single-pass lookups with a timing test (6,000 passages
well under a second; Dio's rendering 4 s), and a full rebuild of the set is 13 minutes.
The evening audit of 247 PDFs (2026-12-11 17:00) found 19 passages missing on the English side in six
works, none a real gap: 16 are the editor's Latin inside the Greek (Stobaeus references "= Stob. 4.
7" standing as cited sentences in Chares, lacuna notes "[desunt versus tres]" as lines of Aratus,
a Latin preface section, an OCR'd Latin page of Porphyry's Homeric Questions with Greek letters
sprinkled in), two are a section title in capitals encoded as `ab/title`, which the kit reads as
a heading and exported as `head` while the reader showed it as the section's own text, and one
the same with a Latin title. Fixed as rules in the viewer (tests, README): a passage owes a
translation only for words of the edition's own text, outside `del`, outside anything tagged as
another language (`xml:lang`, now carried into the reader's HTML as `lang` on parts, paragraphs
and `foreign` spans) and in the edition's own script (Greek letters for a Greek edition), and
not when it is the editor's paragraph in another script (ten or more such words, four times the
Greek ones), the kit's own rule for such paragraphs; a `p` or `ab` holding only a `title` is a
head, as the kit reads it. Each of the six reports is clean on the English side after the change.
Seen and left as they are: Polybius book 17 is one Latin note ("nothing of this book survives")
and is reported as a division only the Greek has; Proclus' commentary tlg2034.tlg007 (opp-grc1)
is cited at one level with one chapter, so the whole 30,575-word work is one passage facing one
passage (131 pages, the layout alone 333 s) with no alignment inside, a product question for the
user (a second citation level the edition lacks would have to be the kit's own); two batches
were quarantined by the input checks as designed (an epitaph of 37 words, the Delphic hymns with
their musical notation as digits).

The rebuilt set after the line-break and footnote-mark rules (2026-12-17): 934 books, 73 volumes, 976 covers, every report from one builder fingerprint, no stale build, `FAILED.txt` empty, no page with text under 0.25 in from the outer edge, no inside margin under its gutter. Five Greek passages in two works have no English facing them and the reports list them: the index and addenda divisions of one work, and in the Euripides scholia four divisions the edition encodes without a number (the reference stands only in their `xml:base`), which the kit skips by rule because a passage without a citation cannot be exported or paired; that is an encoding gap in the source edition, not a kit or viewer defect, and the fix belongs in the edition. The same day's check of the archive index found a work whose Greek the repository keeps in several edition files, one per range of books, with one book in the set: the viewer paired a translation with the one edition its header named first, so the other ranges had English and no PDF (two of 964 finished works). Rule, with tests: the translation's header names every edition file it was made from, the builder makes one book per edition named (`collect.editions_for`), each book's report and index row carry the range it holds (`covers`, "Books 1–5"), and the archive's `index.html` lists a work's books by that range with each one's print edition. Every served book is stale by the fingerprint again; the side containers rebuild the set from the complete list once the image is up, and the audit follows. The rebuilt set (2026-12-17 evening): 966 books, 86 volumes, 1,015 covers, one builder fingerprint, no stale build, `FAILED.txt` empty, no page under 0.25 in, no inside margin under its gutter; the work kept in three edition files now has three books (Books 1–5, Books 11–17 in two volumes, Books 18–20), each with its cover. The audit's remaining passages without English were of two kinds, neither a pairing fault: a second edition file of one work that the queue's input checks left out for apparatus content, as its row says; and the editor's back matter cited as divisions of the work (an index, addenda, a collation "varietas lectionis"), which the kit's adapter leaves out by rule while the book still printed the Greek with a dash. Rule, with tests: the PDF builder leaves such a division out with its subdivisions by the same test as the kit (`markup.back_matter_refs`: the label in `n` or `subtype`, or a Latin heading with no Greek word; a Greek table of contents before the text stays) and the report names them (`back_matter_left`). The set is rebuilt from the complete list once more and audited. That rebuild (2026-12-17 night): one builder fingerprint, no stale build, no page under 0.25 in, the back-matter rule left out six divisions in three works (an index, a locus index and addenda in one, the sigla of another, the collation chapter of the third), and the only Greek without English left is the Euripides scholia's unnumbered divisions. But it held 965 books where the list owes 966 and `FAILED.txt` was empty: one translation (Aristotle, Sophistical Refutations) had no book and nothing said so. Cause, traced in the cache: four builders share one volume above its cap, and the eviction's listing was not guarded against a file another builder's eviction took meanwhile, so one builder's eviction raised after its book was already in place, the report became the error's, every later builder read that error back as the pair's result, and the builder that wrote `FAILED.txt` last had skipped the pair while another held it. Rules, with tests: eviction passes over a file gone since the listing, never takes a file younger than the build timeout nor a build whose marker stands, and runs after the book is complete so its trouble is never the book's failure; a cache entry with a book beside a failed build's report, or without a report, is not a finished build and is cleared and set again; a pair one builder skipped because another held it is listed in `FAILED.txt` when it still has no book at the run's end. The set rebuilt with these rules (2026-12-17, 22:46): 966 books for the list's 964 works (every work with a book, the one kept in three edition files with three), 86 volumes, 1,015 covers, one builder fingerprint, no stale build, `FAILED.txt` empty, no page under 0.25 in, no inside margin under its gutter; the audit now also counts the list's works against the books, so a silent gap shows at once.

The overnight audit (2026-12-12 01:00, 385 PDFs) found one real gap: the first book of Marcian's epitome
of Menippus (tlg4003.tlg002) opens with the work's own summary and list of chapters, 186 Greek words in
a division labelled `subtype="index"`, which the kit's reader dropped as the editor's back matter, so
the English had nothing where the Greek shows the list. Fixed as a rule in the reader (`sources.py`,
`_table_of_contents`, test in `tests/test_cts.py`): an index that stands before cited text of its parent
and is written in Greek is the work's table of contents and is read; the editor's indices (after the
text, or followed only by more back matter, or in Latin) still go. Of 2,743 edition files in the First1K and
Perseus sets this is the one such division; the PTA set has one more, the Greek list of chapters ("ΠΙΝΑΞ")
opening pta0005.pta001, which the queue reaches in wave 7. The catalogue is rebuilt so its counts agree with
the reader (only those two rows changed), the Marcian batch is requeued as a redo (the kit retranslates the one
chunk whose text changed), and the viewer's next refresh rebuilds its PDF.

A check of the PDFs against Amazon KDP's paperback rules (2026-12-12, on the user's question; the
findings are in the viewer's PDF-EXPORT-PLAN.md §4.1) found one defect in the files themselves: the
passage number in the outer margin was set at its natural width, so a long reference (a range
"7.52–7.157", a named part "propositiones.1") ran toward the trim edge and in three works past it.
Fixed as a rule in the template (`margin-num`, test on the compiled pages' text positions): the
number has a column from 7 mm inside the edge to 3 mm before the text, breaks after its dots and
dashes and, when a part is still wider, anywhere, at the same 7.5 pt (the user's rule, 2026-12-12:
no type size ever changes to make something fit). The
image is rebuilt and the queue's next refresh rebuilds every PDF (about 25 min of GPU idle).

The user then decided (2026-12-12): the US-store trim size, full compliance with KDP, a very simple
cover file per book with the English title and author (and the book range where a set has volumes),
code and docs updated, PDFs regenerated, the translation queue never held up. Done as rules in the
viewer (`sv_pdl/localpdf/printrules.py` holds KDP's figures; PDF-EXPORT-PLAN.md §4.1 and the README
"PDF export" describe them; tests in `test_localpdf_print.py`, `test_localpdf_build.py`,
`test_localpdf_document.py`, `test_localpdf_collect.py`, `test_localpdf_header.py`): 5.5 × 8.5 in
pages; no margin under half an inch on any side, ink to trim (the user's rule of 2026-12-22, the common
requirement of the print-on-demand services; `printrules.MARGIN_MIN_IN`): the inside margin by page count,
KDP's bands with the first lifted to the half inch, found by typesetting, counting and typesetting again;
the outer, top and bottom margins derived from the half inch (`printrules.margins_mm`, written into the
template's data: the passage numbers' column begins at the safe edge, the running head is raised above
the text block but ends under it), and every finished file measured with pdftotext's word boxes
(`build.ink_margins_in`): the least distance from any ink to the trim per side goes into the report
(`print.margins_in`) and a breach makes the file "not printable" in the index (`printrules.margin_faults`),
never a type-size change; inside and outside margins are equal by rule (each the larger of the gutter and 20.7 mm; the user found the pages lopsided with the gutter alone inside, 2026-12-22); a passage over several spreads is paced so both its sides end on the same spread (2,625 pages of the OGA set faced a blank one before the rule, in 212 books); the running head is one line by rule (a label wider than the room is shortened, the verso to the title then the author, the recto to the range then its start, and left out when not even that fits, as on a lexicon whose division ids are its entry names), since the first re-render of 2026-12-22 found two-line heads on 124 books 0.43 in from the trim and the second one more; a fullwidth parenthesis or letter (U+FF01–FF5E), which no font has and whose em-wide box ran a word past the gutter in one book, folds to its plain form; a word longer than a line (Aristophanes' compound, a corrupt run without spaces) carries soft hyphens after every ten characters so it breaks at the margin instead of running into the gutter (two books found the same evening); a book
short of 24 pages ends with pages saying "This page intentionally left blank.", as many as bring it to
24 (the user's rule: a page that says so is not blank, so KDP's ten-blank-page limit does not apply;
193 books were under 24 pages);
a book over 828 pages is also built as volumes cut before division starts, each with its own
margin and cover; a plain white cover per printable file (back, spine, front with bleed; spine text
only from 79 pages and only where 7.5 pt type fits, never set smaller). No type size ever changes.
The hand-over set carries covers and volumes beside the books with `print`, `volume` and `cover`
columns in its index. The queue's refresh builds under a time budget (`viewer.pdf_budget` 180 s,
`build_pdfs --budget`: new translations first, stale books after, the rest deferred) and the backlog
(a build-code change, the margin rule among them, makes every book stale) is built beside the queue in
side containers on the same volume, so the GPU is not held: the refresh launches them itself when its
budgeted build left books deferred (`viewer.pdf_backlog`, the scaife-local `scripts/pdf-backlog.sh`
launcher, which adds nothing while a backlog runs; the viewer's corpus switch waits for them), and the
same launcher runs the re-render by hand; before a set is handed on, scaife-local's `scripts/check-pdf-set.py` checks it whole (every listed translation has a book, one build code throughout, every file measured within the margins, covers and volume parts present, the index whole, nothing failed), and `scripts/deliver.py` is run only on a set that passes. Builders beside each other on one set find a stale book's file gone between two looks (one of four side containers died on that on 2026-12-22, then a second): the collector treats that as what it wanted and goes on (`remove_files`, `up_to_date`, `size_of`, with tests). The English title and author come from the kit's new `title` stage (METHOD 8d:
one short model call per edition, cached, written into the TEI header with `xml:lang="eng"`, the
export's library label uses it; the cts.json entries now carry each edition's own catalogue title
and author instead of the batch's "N works"); new batches get them from 2026-12-12 on, and the works
exported before are brought up to date at the low pass end with `runqueue.py requeue --redo --stage
title` over the finished batches (each a short run: the names asked, the work re-exported, the PDF
rebuilt; about 5 h of queue time for 190 batches, mostly refresh overhead, before the medium and
high checks). The first full set under the new rules (2026-12-12 14:10) showed two more defects,
both fixed as rules: text 0.3 mm inside the gutter in 19 books, which was an editor's CJK-block
bracket (〈 〉) that the text font lacks, printed as nothing with a full-width advance; a check of
every non-ASCII character of the set against the font found 101 such characters (∠ 416 times in
the geometers, box drawing, stars, circled operators), so the viewer now maps the CJK brackets to
the font's angle brackets and mounts DejaVu Sans and Noto Sans Math as fallback fonts; and the
volume split, greedy before, left Polybius a fourth volume of 75 pages, so volumes are now cut
in equal shares at division starts (Polybius: three of about 690 pages). Typst's hanging
punctuation is off, since the printer measures the gutter to the ink. The second full set found one
more: a lacuna row of spaced dots that ran past the margin on one line, since Unicode line breaking
forbids a break before a full stop even after a space; a zero-width space after each space in such
a row allows the breaks (`markup.breakable_dots`). Four builders beside each other also left the
index short, since a pair one of them held was skipped by the others without a row: the index is now
completed from the files in the set before it is written. The first batch with English names
(tlg0616, 2026-12-12 14:57) showed the risk of one model's spelling: "Strategems" for Polyaenus, where
English has "Stratagems"; the title stage is therefore a vote (METHOD 8d: two models render, a third
picks where they differ, no name without a majority), and the pass-end redo of the finished batches
(`requeue --redo --stage title`) asks every work again under it, this one included, and the
batch named between the two steps of that change (tlg0592, 15:43: two models and no judge, so
Hermogenes' three Greek-titled works got no English title and keep the catalogue's Greek on
cover and title page until the redo). The first batch under the full vote (tlg0627, 16:27: sixteen
Hippocratic works) agreed outright on nine names and the judge settled the other seven.
The first PDF failure since the print rules (2026-12-13 19:16, *De morbis*, tlg0627.tlg023: no Greek
word against 46,135 English ones) came from the file's citation declaration, not the build: First1K
declares one level, "chapter", whose elements are the four books, each holding its chapter divs. The
kit followed the declaration and served each book as one passage; the viewer's stylesheet reads the
nested chapters, so the book's declared reference had no rendered passage and the Greek side stayed
empty. Two generic rules, each with its test: the kit extends such a declaration down to the nested
numbered divisions, the added levels named by the divisions' own subtype and a misnamed declared level
by its elements' ("book"), and the exporter writes the extended scheme into the translation's refsDecl
(`sources.cts_patterns`); the viewer follows a scheme down to the divisions its rendering has under a
declared leaf and names the levels by their subtypes (`align.descend`, report `undeclared_left/right`);
since 2026-12-21 it also meets the opposite shapes: a rendering whose references carry a numbered
division the scheme does not declare is re-keyed by the scheme (`align.rekey_uncited`, Appian's
fragments), a declared leaf the reader renders no passage of (`seg`, `cit`) folds up to its division or
to the whole text (`align.ascend`, `markup.leaves` ""), and a pair with units but no words on either
side fails instead of building a blank book (`collect.empty_side`; eight were served so).
A re-chunked batch whose units renumbered (an earlier work now cited finer) keeps the files of every
chunk whose text moved, so the redo translates only the changed work. `scripts/undeclared_levels.py`
lists the 21 OGA editions of 1,285 the extension touches; the six already exported (tlg0358, tlg0627
first1k, tlg0656, tlg1205, tlg1799 first1k, tlg2655) were set back with `requeue --redo` the same
evening and the pending ones run under the rule as they come. A check build under the viewer rule
alone (the English still cited by book) set 35,443 Greek words of *De morbis* against the 46,135
English (none before), and Dioscorides' *De materia medica*, whose declared three levels stop above a
fourth in 31 places, went from 51,193 Greek words and 380 units without a Greek side to 97,330 and
none; the served set was rebuilt in four side containers the same evening. That rebuild lost four
books (Antisthenes and Gorgias, First1K work ids `1st1K001`/`1st1K002`): the URN list I gave the side
containers came from a pattern without capital letters, and the collector makes the folder exactly the
set it is given. They were rebuilt from the queue's own list within the hour; the queue now writes that
list (`exported_urns.txt` beside QUEUE.md, `tests/test_queue.py`) and the viewer README names it as the
only list a side build takes. The rebuilt set's edge audit found one book crossing its gutter
(Hermogenes, *Περὶ ἰδεῶν*): a row of 150 hash signs an encoder left on a line of its own in the First1K
file, copied by the model into the English, with no break opportunity. Two rules: the kit reads a run
of three or more hash signs as the same lacuna mark as a run of dots (`[…]`), and the viewer puts a
zero-width space after every fourth sign of a run of eight or more of one symbol, so such a row wraps
instead of running past the margin (type size unchanged, as the user requires); tlg0592 was set back
with `requeue --redo` so the one chunk is translated again under the rule.

**The viewer runs on this machine since 2026-11-07**: `SCAIFE_DATA_SOURCES=/home/claude/data-sources
bash ~/data-sources/scaife-local/bootstrap.sh` (first run 11 min: dependency fetch, image builds,
Postgres and OpenSearch, a 5-minute corpus index), containers `scaife-viewer`, `sv-postgres`,
`sv-opensearch`, `morpheus`, http://localhost:8000. `sv-data/` carries an ACL for container UID 1000
(the host user is 1003). Claude is in the `docker` group; in a shell started before that grant, docker
runs through `sg docker -c "docker …"`. The manifest lists the three Perseus corpora only; First1K is
still to be added (D8, user-side).

`kit.py export --work DIR --into <clone>` (4.3, 0.3), then the viewer refresh, which the
queue performs itself (4.11): clear the resolver cache, re-run the indexer, check that each
exported URN is in `/library/json/` and that the container log has no `Removed urn` for
it. The procedure is also documented in scaife-local's README for manual use. The First1K
mount and manifest entry (0.1) are a one-time change in the user's scaife-local repo.

**Resolver cache (V1 resolved from the code, 2026-11-05).** `sv_pdl/settings.py` defines
the `cts-resolver` cache as Django's `FileBasedCache` at `CTS_RESOLVER_CACHE_LOCATION`,
default the relative path `cts_resolver_cache`, resolved against the image's `WORKDIR`
`/opt/scaife-viewer/src/`; no compose file sets the variable or mounts a volume there, so
the cache lives at `/opt/scaife-viewer/src/cts_resolver_cache` inside the container named
`scaife-viewer`, survives a container restart and is lost when the container is recreated.
The refresh is therefore: `docker exec scaife-viewer rm -rf
/opt/scaife-viewer/src/cts_resolver_cache`, then `docker restart scaife-viewer` so the
inventory is rebuilt from `__cts__.xml` on the next request. The indexer then runs once
per exported edition with `--urn-prefix <URN>` (`queue.json` `viewer.index_scope` `exported`;
`all` re-runs the full indexer, 7.7 min). Upstream's `--urn-prefix` raised NotImplementedError;
the local change in scaife-local (README section 8, `sv_pdl/tests/test_indexer_prefix.py`)
selects the texts under the prefix at URN component boundaries and deletes the passages already
indexed under it before pushing the new ones, so a shorter new edition leaves no stale hits.
What remains to confirm live (V1, reduced) is only that a restart is enough and `docker compose
down/up` is not.

**Works without a CTS source (the Muqaddimah).** When a work's source has no citation scheme (the
`wikisource` adapter), the kit's assembly cites it chunk by chunk (`chunk_ref`: chapter = adapter
unit, section = chunk; `cts.json` entry `scheme: chunks`, URNs from `cts_ids`: namespace from the
language, textgroup from the author, work from the output name, edition `kit-<lang>1`, all
overridable by `cts` in work.json). The exporter then builds the source edition in that scheme
(headings from the adapter's `§` lines, paragraphs from blank lines; `refsDecl` with chapter and
section patterns; header citing the adapter, site, page count and fetch date), writes the textgroup
and work `__cts__.xml` when missing (adds the edition entry when the work file exists), and exports
the English against it like against a Perseus edition, so the completeness and order checks apply.
A dry run keeps everything in the work's `export/` directory. Tests `TestChunkScheme`.

### 4.11 Unattended operation; offline as a mode

**Implementation.** `runqueue.py` (`python3 kit.py queue run|estimate|check|pin|service|requeue`;
the module is not called `queue.py` because that name shadows Python's standard library, which the
kit's thread pool imports), offline tests in `tests/test_queue.py`, config `works/_greek/queue.json`,
runbook docs/REPRODUCING_GREEK.md. Departures from the text below: a pending batch whose edition file
no longer matches the catalogue's checksum is quarantined with the reason "re-run catalog.py" rather
than rebuilt automatically (a rebuild would rewrite the columns the user fills by hand); `trial`
batches are pending in both modes; the network check reads the interface state (`ip -brief addr`:
anything UP besides loopback and docker's bridges) instead of probing routes; the parallel-slot
timing runs only with `check --timing`, since it uses the GPU; the viewer refresh needs the account
to reach the docker socket (a shell without the docker group runs the queue through `sg docker -c …`,
as `scripts/queue_continuous.sh` does); the user installs the systemd unit that `queue service`
prints. The continuous development-mode queue is `scripts/queue_continuous.sh [config]` (default
`works/_greek/queue.json`; the launcher pid, `queue_run.log` and the STOP file sit beside the config,
so `works/_greek_oga/queue.json` runs the OGA set, 4.10; `scripts/queue_handover.sh <from-config> <next-config>`
starts one queue when another has exited *on purpose with nothing left to do*: after finishing its
`stop_after` item or because nothing is pending (both leave a QUEUE.md note; `HANDOVER_BEFORE` names a
command run in between, the viewer's corpus-set switch, whose failure is logged and does not keep the
next queue from starting, tests/test_handover.py; a queue that exited for
another reason, a STOP file included, is waited for, not replaced), and `stop_after` in a config ends
a queue after a named item's last run, the item a batch, a sample entry, one part of a split sample or
a whole full pass (`pass:low`; `queue requeue <sample> --redo --last` puts a redo of a served run behind every
other pending sample; a quarantined part counts as finished and is named in the QUEUE.md note, since it waits for a
human's requeue and the queue would otherwise idle), so the GPU passes from one set to the next and
back with nothing killed): the low pass over the whole
catalogue (`passes`, ["low", "high"] since 2026-12-22 with `pass_repos` {"high": ["perseus"]}: the high pass
runs canonical-greekLit alone, D33, and `sample_order` "first" runs the sampled medium and high passes (below)
before it; a work a sample run finished at the level or above is not run again by a full pass,
`sample_finished_urns`); a low batch exports
under `kit-eng1`, a sampled pass under `kit-eng1-medium` / `kit-eng1-high` (`export.label_by_effort`),
and the viewer re-indexes only the exported edition (the whole refresh, restart included, takes
about 40 s). A `STOP` file beside QUEUE.md (`works/_greek/STOP`) makes the queue exit cleanly between
batches, and `queue.json` is re-read between batches, so passes, sample, deadline and models can
change while it runs; the kit stages are subprocesses and take new code at the next batch, and
`runqueue.py` (with `kit.py` and `util.py`, which it imports) restarts itself in place between
batches when it was edited and compiles (`code_changed`; same PID, so the lock holds; an edit that
does not compile is logged and waited out). The running stage resumes from its files on the next
start. Nothing in the queue kills a running stage.

**Sampled medium and high passes (2026-11-08, the user's scope decision).** `sample_passes`
["medium", "high"] run only on `sample`, a list of named URN sets in priority order, after the
full passes and work-major (both levels of one sample before the next), so complete
low/medium/high triplets exist for as many works as the deadline allows. Their state is in
`works/_greek/sample_state.json` (the catalogue keeps the batch's low result); a quarantined
sample is requeued with `requeue <name>`. A sample entry may carry its own `levels` (instead of
`sample_passes`), a `split_level` (one run per citation unit of that level, named `<entry>-<ref>`,
each with its own gate verdict and exported into one translation file that grows book by book, its
header naming the books it holds and those still to come, or saying the file is complete, in the work's numbering even when the Greek sits in several edition files whose names come in another order: `export.py merge_ranged`, `ordered_roots`, `coverage_note`), and a `not_before` date (not started before it and exempt from the
deadline; the queue waits for such items instead of exiting when nothing else fits). **Diodorus
Siculus, *Bibliotheca historica* (383,578 words in three Perseus files, books 1–5, 11–20), runs at
high one book at a time as soon as the sample's high runs end, exempt from the deadline (the user's
decision of 2026-11-18; `not_before` set to a past date gives exactly that)**: 15 books of 18.5k
to 31.6k words, 5.3–9.5 h each at 3,000–3,300 words/h, 2026-11-18 to 2026-11-24 05:11 in all, every book
exported under `kit-eng1-high` into the one file whichever side of the gate it lands (`on_gate_fail: export`);
the finished file holds all 15 books in the work's order, 8,657 passages, 489k English words; eleven of the
fifteen books passed the gate at the first run and books 3, 5, 17 and 19 did not (2, 2, 2 and 4 open 3/3 issues);
redone from the repair stage with the repair fix (0.4), books 3 and 5 pass (one open 3/3 issue each, 0.043 and 0.045
per 1,000; repair 6.5 and 6.1 h against 1–2.5 h before; passed chunks 77/90 and 76/84 against 72/90 and 74/84), so the
book 19 passes (4 → 1, 0.033 per 1,000; repair 7.4 h; passed chunks 103/114 against 96/114) and book 17 does not
(2 → 2, 0.063 per 1,000; repair 7.2 h; 106/119 against 107/119; served with its figures and score, the user's decision
above), so the merged file's record carries all fifteen books, 9 open 3/3 issues in 383k words (0.023 per 1,000) and
the score 2.26 (`SAMPLES.md` has every verdict); **then Marcus
Aurelius, *Ad se ipsum* (29,232 words), at high as one run**: 9.5 h, 2026-11-24 05:11–14:42, exported
under `kit-eng1-high` (gate: 0.137, four open 3/3 issues; `on_gate_fail: export`); redone from the repair stage
2026-11-30 14:53–20:03 with the repair fix, it keeps four open 3/3 issues (0.137; passed chunks 91/112 against 98/112;
relative score 0.39 in its header) and is served with those figures. With it every planned run is finished.
`SAMPLES.md` (below) carries the live hour and finish time of every pending book. **`works/_greek/SAMPLES.md`**, written by the queue whenever
a sampled run finishes or is set back and by `estimate`, is the current state of the matrix: every
sample and level with status, gate verdict, hours, pace and finish time, the pace per level, and the
pending runs in order with the hour each would end at the worst-case pace and whether that is before
the deadline. The sample, one work per genre and small first (worst-
case hours at 3,800 / 1,900 words per hour): Aristophanes *Acharnians* (comedy, 7.7k words, 6 h),
Julian *Misopogon* (late prose, 8.3k, 7 h), Theocritus *Epigrams* (short verse, 1.8k, 1.5 h),
Gregory of Nazianzus *Oration 28* (patristic prose, 7.3k, 6 h), Pseudo-Lucian *Amores* (dialogue,
7.7k, 6 h), Dionysius *De compositione* epitome (rhetoric, First1K, 9.7k, 8 h), Chariton (novel,
34.9k, 28 h), Aelian *Varia Historia* (miscellany, 38.5k, 31 h), Theocritus *Idylls* (bucolic verse,
19.8k, 16 h): 110 h in all. Marcus Aurelius already has all three levels from the pilots.
**Deadline.** `deadline` 2026-11-20 (a date alone means its start, 00:00; `YYYY-MM-DDTHH:MM` names a
time): before each batch the queue computes the batch's hours at
the slowest of the measured average, the planning pace and the slowest finished run at that level and
skips anything that would finish after the deadline (logged); when nothing pending fits it writes the estimates and exits ("the queue is
done"). Tests `SampleAndDeadline` in `tests/test_queue.py`.

**Repair stage fix (2026-11-28; the user's instruction "fix the fails on the highs").** A survey of the 89 open
3/3 issues of the 13 failed high runs and of their 2,926 repair rounds (1,937 rejected) found three generic defects
in `kit.py repair`, each now fixed with a test and described in METHOD 8b: (1) an edit was kept only when the
whole passage's agreed burden fell, so reviewer noise on untouched text rejected 352 of the 641 rounds that had
resolved every issue they targeted; an edit is now judged by the issues it was asked about (`edit_outcome`:
resolves at least one, adds no agreed issue inside the edited words, no new hard failure, citations kept), and the
rounds stop when one resolves less than `repair_min_gain` of what it targeted; (2) a mandated glossary rendering
that was wrong for the passage (a stem shared with another word, νομίσματα "coins" matching νομίσας; a people's
name conflated with a place) blocked the correct edit as a new hard failure in 119 rejected rounds; a rendering an
edit removes now goes to the sense vote and a majority NO releases it; (3) the synthesis model's correction was
rejected again and again (1,216 rounds with a targeted issue still standing) and a chunk it proposed no edit for was
never retried; a chunk's later corrections are now written by the reviewers who raised the standing issues, in
turn (`repair_model`). Measured before adoption with `scripts/repair_probe.sh` (the repair stage re-run on a copy
of a finished work). Probe results, original → copy: Decomp (9,667 words) open issues 3/3 1 → 1, 2/3 14 → 7;
the one remaining 3/3 issue is a new one, raised for the first time on the final re-review, and the repair stage
ran all 8 rounds in 4.3 h against 6 rounds in 1.2 h before (the rounds now keep resolving issues: 60%, 52%, 62%,
56%, 47%, 55%, 50%, 22% of the targeted issues per round). Amores (7,664 words): 3/3 3 → 3, 2/3 12 → 12, no change
in the counts, though 12 of the copy's 15 agreed issues are at places the original's were not: the reviewers'
agreed objections move from one re-review to the next, which puts a floor under what repair can show in these
counts. The measurement of that floor exists as `kit.py retest [--sample N]` (METHOD 10: the final text reviewed a
second time, agreed issues matched by place, the two all-reviewer rates the score would take); it is run on finished
high works when the GPU is free of the redo, and its result decides whether the score's definition needs the
reliability stated beside it. Misopogon (8,313 words): 3/3 2 → 3, 2/3 21 → 27 in 4.3 h; of the copy's 30
agreed issues 7 are at places the original's were, 23 are not, and none of its three 3/3 issues stands where the
original's two did, so the counts of one re-review do not show the repair fix's effect either way: the three probes
together (Decomp better, Amores level, Misopogon worse, all within the movement of the reviewers' objections) make
the retest result the deciding measurement, not another probe. **Retest results (2026-12-01):** samples first (32 chunks each, 04:40–05:01): Decomp (7,576 words) majority-agreed
issues 4 then 13, 2 at the same place, all-reviewer 0 then 0; Diodorus 1 (8,178 words) 2 then 4, 2 in both, 0 then 0.
Then the whole texts, each verified like the first reading (10:25–11:04 after the reviews of 07:07–09:18): Meditations
(29,232 words) all-reviewer 4 then 19 (2 at the same place), majority 26 then 98 (17), chunks passed 91 then 59 of 112;
Misopogon (8,313) 2 then 17 (2), 23 then 65 (19), passed 21 then 8 of 36; Diodorus 17 (31,609) 2 then 12 (0), 12 then 58
(9), passed 106 then 77 of 119; Diodorus 5 (22,003) 1 then 2 (0), 4 then 35 (4), passed 76 then 56 of 84. The cause is
the repair loop's stopping rule, not verification (the other reviewers confirm 35–40% of single-reviewer issues in
both readings): chunks the loop passed at their first review pass a second reading 65–80% of the time, chunks it
passed after eight rounds about a quarter of the time, so a "pass" and the open counts at the stop are the best of
several draws. Decision taken on it (0.3 and §0): the reading is a stage, the record leads with it, the gate judges
it, the reference is re-measured the same way, the served reviewed runs are audited (chain of 2026-12-01 12:30).
The failed runs
are redone from the repair stage only,
not translated again: `kit.py queue requeue <name>… --redo --stage repair --effort high` sets each finished work
back to before repair (`kit.py retire`: the rounds' files, reports and export copies removed, the drafts, reviews
and polish kept, nothing edited) and the queue's run redoes repair, names, reports, evaluation and export (2–4 h a
book against 5–9 h for a full run). Order (the user's instruction, 2026-11-28): Diodorus books 3, 5, 17, 19 and
the Meditations, started 2026-11-29 10:33 when the probes ended; a book takes 6.5–7 h (the repair stage 6–6.5 h
for 60–77 flagged chunks, all eight rounds); books 3, 5 and 19 pass after the redo (2 → 1, 2 → 1 and 4 → 1 open 3/3
issues), book 17 (2 → 2) and the Meditations (4 → 4, 2026-11-30 20:03) do not: the repair fix moves the runs whose
open agreed issues the repair rounds can answer and leaves the two whose reviewers keep raising new ones, which is
the retest's question. The 20 low batches with bare heading lines (136 catalogue rows, requeued `--redo --stage
draft` on 2026-11-30 14:54; only the chunks the current hard checks reject are translated again, 18 of a 60-chunk
work for instance) were left unstarted by the queue's deadline of 2026-11-20 when the Meditations ended (the GPU
idle 20:03–04:40); a redo is now exempt from the deadline like a `not_before` item (`runqueue.is_redo`, the pending
rows' reason `redo`, with a test), and they run once the review test-retest on two finished high works (started
2026-12-01 04:40, the GPU being free) has finished. Of the eight failed sample works at high, the three probed
(Decomp, Amores, Misopogon) are not redone in place: the probe already ran the fixed repair on their files and
left the open 3/3 count where it was, which a run at temperature 0 on the same files would repeat; Chariton
(34.7k words, 0.115) and Aelian's *Varia Historia* (38.5k, 0.130), not probed, are redone from the repair stage
(Chariton started 2026-12-01 12:03, about 8 h; Varia after the audit, about 9 h, each now ending with its reading); the verse three (Acharnians 1.166, Epigrams 3.421, Idylls 2.183) need their
own treatment (4.6) and are flagged to the user as the open product-quality question.

**What the matrix shows (verdicts and figures live in `SAMPLES.md`; this is the reading).** The
verdicts are the independent readings' (audit of 2026-12-02; the gate's reference 0.51 open 3/3 issues per 1,000
words, the Muqaddimah's own reading; the loop's counts, ten times lower everywhere, are kept beside them in each
header and `RETEST.md`). Of the 35 served reviewed runs read by 2026-12-04, 15 pass: Chariton at high (0.46, score 1.11) and
every Diodorus book at high, 0.09–0.43 per 1,000 words (scores 1.2–5.6; books 2 and 5 at 0.11 and 0.09, books 11–14,
17 and 19 at 0.38–0.43; 47–77 of each book's 69–119 chunks passed again). Twenty fail: Aelian *Varia* at high 0.55
(score 0.94, the nearest miss), Marcus Aurelius at high 0.65 (0.78), Gregory *Oration 28* 0.95, Dionysius *De
compositione* 0.93, Pseudo-Lucian *Amores* 0.78 (0.53–0.65), Julian *Misopogon* 2.05 (0.25), *Acharnians* 2.98
(0.17), *Idylls* 5.89 (0.09), *Epigrams* 7.41 at high and 8.55 at medium (0.07, 0.06), and the nine medium
re-runs of 2026-12-02/04: *Oration 28* 1.23, *Varia* 1.53, *De compositione* 1.86, *Meditations* 1.95, *Chariton*
2.45, *Misopogon* 3.37, *Amores* 3.65, *Acharnians* 5.96, *Idylls* 10.51 (scores 0.41–0.05). Every book of Diodorus is exported into the one growing file whichever side it lands
(`on_gate_fail: export`), and its header scores the file as a whole (1.66). The rate orders by genre before
effort: long plain prose at high 0.09–0.65 (Diodorus, Chariton, Marcus Aurelius), short prose works 0.78–2.05
(the shorter the work the less the repair loop had to converge on, and the reading finds proportionally more),
Attic comedy 3.0, Theocritus 5.9–8.6. Whether high halves medium's rate, as the loop's counts suggested (Julian
0.60 → 0.24, Dionysius 0.21 → 0.10, Chariton 0.26 → 0.12, Aelian 0.36 → 0.13), is measured again as the
medium re-runs end with their readings. On the ten pairs read high is better in every one; it halves
the rate or more for *Chariton* (2.45 → 0.46), the *Meditations* (1.95 → 0.65), the *Varia* (1.53 → 0.55), the
*Acharnians* (5.96 → 2.98), *De compositione* (1.86 → 0.93), the *Amores* (3.65 → 0.78) and the *Idylls*
(10.51 → 5.89), less for the *Misopogon* (3.37 → 2.05), *Oration 28* (1.23 → 0.95) and the *Epigrams* (8.55 → 7.41).
The medium runs took 2.7–3.1 h each for the short works, 5.8 h for the Meditations, 6.2 h for the Idylls, 7.4 h for
Chariton and 8.0 h for the Varia; the Varia high redo 9.2 h. All ten pass the sign test but the 7-chunk *Epigrams*. The sign test is passed
by every run but the 7-chunk *Epigrams* at medium (6/0/1, p = 0.125): the final text is reliably
better than every draft, and the second measure says how far from clean it stays. The *Idylls* at
medium (19,699 words, 74 chunks, 5.0 h) leave every chunk flagged, 45 three-reviewer objections, 67
chunks marked uncertain in the book; the objections are substantive (Doric forms read as Attic
words, e.g. the Doric aorist of "come" rendered "flourished"; common nouns transliterated as
names), and the reviewers are not clean on Doric either (a 3/3 objection calls the ordinary word for
a kid a stream). At high (11.3 h, 1,745 words/h, the slowest high run) the repair stage ran seven
rounds, each accepting fewer edits than the last (21, 15, 10, 5 of about 60 chunks) until the agreed
burden shrank under 5 % and the stop rule ended it, and 64 of 74 chunks stay flagged with 43
three-reviewer objections (the independent reading: 116, and 3 of 74 chunks passed). The bar is a prose bar: on the four Theocritus runs more review rounds do
not move the rate, so verse at the final effort needs a method step the pipeline lacks (dialect-aware
glossary building or a lexical pass before drafting), a question for after the deadline rather than
a reason to lower the reference. Low-pass trials are not gated at all (an unreviewed single draft
has nothing to measure), so this reading rests on the sampled levels alone.

**Why offline: integrity of the inputs.** The only things that may influence a
translation are (1) the Greek edition files at the commit recorded in `work.json`,
(2) the three models at the digests recorded in the manifest, (3) the kit's code and
prompts at the commit recorded in the manifest, and (4) what the models themselves
produce from those (glossary, drafts, reviews, repairs). Anything else is an unintended
input: a model silently updated under the same tag, a remote or "cloud" model answering
behind a local tag, a tool fetching a web page or a published translation into a prompt,
an edition file that changed under the catalogue. Running with the network closed makes
all of these impossible rather
than merely forbidden, and makes the provenance in the TEI header (0.3) complete: a reader
can reproduce the inputs from the recorded commits and digests alone.

**Offline by construction.** The only network the kit uses is `http://localhost:11434`
(Ollama; checked: no other `urllib` use in `kit.py`, `glossary.py`, `langs.py`,
`util.py`). The `cts` adapter reads the clones on disk; `catalog.py` reads the clones;
the exporter writes to disk; the viewer refresh talks to local Docker containers. The
Wikisource adapter is the only networked component and is not used for Greek. Nothing in
the queue resolves a hostname other than `localhost`.

**Two modes (D11).** The queue config has one switch, `mode: development | production`.
The default is `development` until the user changes it; the plan expects it to stay there
through phases 0–3 and the first trials of phase 4, and to be set to `production` for the
batches that will be committed to the forks.

- *Development mode.* Nothing is enforced. The network may be up (the user may be pulling
  models, updating clones, reading sources); the kit may be at a dirty commit; model
  digests, clone commits and the kit commit are **recorded** in the manifest but a mismatch
  with the queue config only writes a warning line to QUEUE.md. Every trial of the adapter,
  the profile or a prompt is a development run. Development output is exported like any
  other if the user wants to see it in the viewer, but its manifest says `mode:
  development`, its TEI `revisionDesc` says "run in development mode with network
  available; not a release", and the exporter puts `(development)` in the translation's
  title so the viewer shows the difference. The catalogue status for such a batch is
  `trial`, not `done`, so the production queue will redo it later.
- *Production mode.* Everything below is enforced: the preflight fails if any route other
  than loopback is reachable; the recommended setup adds a firewall rule (firewalld is
  already running on this machine) that permits only loopback traffic for the duration of
  the queue, so Ollama's own update check and any remote model are blocked at the OS
  level; the kit must be at a clean commit; model digests and clone commits must match
  the config. The manifest records `mode: production` and `offline: true`; the TEI header's
  `revisionDesc` states it ("inputs: edition <urn>@<commit>, models <digests>, kit
  <commit>; run offline"). Only production output gets catalogue status `done`.

Switching from development to production is one config change plus the one-time setup
below; the queue then re-runs any `trial` batches in order. Switching back for a new round
of method trials is the same change in reverse, and does not touch `done` batches.

**Pinned inputs (production mode).** The queue config lists the three model tags *with
digests*; the preflight compares them with Ollama's `/api/tags` and refuses to run on a
mismatch (a `pull` that changed a model under its tag is an unintended input until the
user records the new digest deliberately). The same for the Greek edition files, pinned
by per-file SHA-256 recorded in `work.json` (0.2, 4.1), with the clone's HEAD at fetch
recorded for reference and never used as the pin, because the user's batch commits move it; and for the kit commit (the
manifest's `-dirty` flag already marks uncommitted engine changes; in production mode the
queue refuses to start on a dirty kit). Uncommitted files in the clones are expected (the
previous batch's export awaiting the user's commit) and are not a pin failure; the
preflight only checks that no *Greek edition file* in the batch is modified or untracked. In development mode the same
values are recorded and compared, and a mismatch is a warning, not a stop. The input
checksums the manifest already records (units, chunks, glossary, work.json) complete the
ledger per batch in both modes.

**Server setting, both modes.** Ollama must be served with `OLLAMA_NUM_PARALLEL=3` (set
2026-11-05 as a systemd drop-in, `docs/REPRODUCING.md`, helper
`scripts/ollama_parallel.sh`): the kit sends three requests at a time, and with
the default of one sequence the others wait. Measured gain 2.8× on the slow model's
reviewer stages. The preflight checks it by timing three tiny concurrent calls against one;
if the three are not faster, QUEUE.md gets a warning in development mode and the queue refuses to
start in production mode (a halved pace would double every estimate in 4.5).

**One-time setup while online** (the user, before switching to production mode): pull
the three chosen models (and any benchmark candidates); clone or update the forks in
`~/data-sources`; record the digests and commits in the queue config (`kit.py queue
--pin` writes the current values); build the scaife-local images (`bootstrap.sh`), which
downloads once and then runs offline. After that the machine can be disconnected.

**Preflight** (`kit.py queue --check`, run at every start and before every batch): the
three model tags are present in Ollama and Ollama answers on localhost (both modes); the
export target directories are writable (both modes); every Greek edition file the batch
consumes matches the checksum the catalogue recorded, or the catalogue is rebuilt first
(both modes); and, in production
mode only, the network check above, the model digests match the config, and the kit is
at a clean, recorded commit; free disk is
above a threshold (section 4.5: about 0.5 MB per 1,000 words plus the model files); the
viewer's containers are running if viewer refresh is enabled (if they are not, the refresh
is skipped and marked pending, never a failure). Any failed check stops the queue with a
clear message; nothing is downloaded or prompted for in either mode (the kit never
fetches; in development mode the network is merely not blocked).

**The queue** (`kit.py queue --catalog works/_greek/candidates.tsv`): for each batch in
`wave`/`rank` order with status not `done` or `quarantine` (statuses: empty = pending,
`trial` = development-mode output exists, `done` = production output exported,
`quarantine` = input check or a step failed, `stale` = done but the edition file changed upstream
since (0.2); both are set back to pending with `runqueue.py requeue <batch>…` once the cause is
fixed, queue state only, and the running queue picks the rows up at its next batch; in development
mode `done` batches are also skipped, so a method trial never overwrites a release):

1. generate `works/<batch>/work.json` from the catalogue row (the edition URNs of the files
   the catalogue chose, `files`, so a work with an alternative edition file beside its main
   one is fetched once; repo, commit, genre register, chunk size, heading and citation
   markers, batching, inherit source) — no template editing by a human; a resumed work that
   has not been chunked yet takes its source afresh from the catalogue, so a requeue after a
   fetch fix fetches the current text, while a chunked work keeps the source its chunks came from;
2. `sources.py fetch` → automated input checks (below) → `kit.py chunk`;
3. `kit.py glossary` → `kit.py all` → `kit.py eval --sample N` (a work shorter than the N blocks
   of 4 chunks is evaluated whole, each chunk once; N by size: 16 at or above
   100k words, 8 below) → `kit.py export --into <clone>`;
4. viewer refresh: clear the resolver cache (`docker exec … rm -rf <cache dir>` or restart
   the container, per V1), run the indexer once per exported edition (`docker exec -u scaife
   scaife-viewer python manage.py indexer … --urn-prefix <URN>`), verify the URNs in
   `/library/json/` and the log;
5. write `works/<batch>/RESULTS.md` from `EVAL.md` and `QUALITY_REPORT.md` (the same
   numbers the Muqaddimah RESULTS reports, filled by template), set status `done` (or
   `trial` in development mode),
   append to `works/_greek/QUEUE.md` (one line per batch: words, hours, pass rate, open
   3/3 issues, exported URNs).

Each kit stage is resumable from its files, so the queue is restartable at any point:
after an interruption the same command continues from the last finished chunk of the
current stage and never redoes a finished stage. The queue is installed as a **systemd
user service** (`Restart=always`, `After=ollama.service docker.service`, linger enabled)
so a reboot or a power loss (the Muqaddimah run lost 12 h to one on 2026-11-03) resumes
it without anyone logging in. It runs one batch at a time; the Muqaddimah run must finish
before it starts (the service is enabled then).

**Automated input checks** (replace the "read the unit list" step of NEW_WORK, which the
queue cannot do): after `fetch`, a batch is quarantined, not stopped on, if any unit has
over 5% Latin-script words (words the encoder tagged as another language, `xml:lang`, are not
counted: Perseus' Latin ascription above every epigram of the Anthology is deliberate, not a
leaking apparatus; the adapter reports their number as a block's fourth element; a block tagged
throughout, with no Greek word, counts neither its words nor its digits: "Eustathius in Iliadem
4. 17" above a Life of Homer), over 2% digits (a commentary's line addresses, a number group closed by a period before a Greek word and not glued to a Latin letter or digit, "174. πάῤ ἔμοιγε] …", between glosses "διαχωρίσας 4. οἱ ἄλλοι]", are not counted; an apparatus leaves its numbers without the period: in 86 of 282 fetched works they are most of the digits and no verdict changes; Dindorf's Iliad scholia, 74% of their 19,323 digit runs, come under the threshold), three or more apparatus sigla (`cod.`, `codd.`,
`om.`, `add.`, `del.`, `coni.`; `sigla_per_unit`: a leaking apparatus leaves many, one stray
editor's note printed in the text is not a leak), five or more manuscript sigla in the form of
a single Latin capital before or after a Greek word (`ms_sigla_per_unit`), fewer than 50 Greek
words in an edition when that falls short of the catalogue's count for the work (the minimum guards
against a broken fetch; an edition the catalogue counts as short too, an epigram or an epitaph, is the
work's true size and runs as one passage, as a 58-word letter did; the user, 2026-12-18), or a duplicate unit hash; if the
Greek word count differs from the catalogue's by more than 2% (both counts follow the adapter's
text rule, section 2 rule 1, so the tolerance covers unit assembly only); or if the citation walk
yields no citable units. Quarantine writes the reason to the catalogue and QUEUE.md and
moves on. A batch of several works whose failing units and editions all belong to some of
them is not held up by them: those rows alone are quarantined with their reasons, the work's
source drops their editions and the batch runs with the others (Porphyry `tlg2034`: one
edition of six carries Schrader's apparatus in the text). One level down, a work in several
edition files whose failing units all come from some of them runs without those files
(`failing_editions`, `without_editions`: the file's words come off the row's count for the
word-count check, the catalogue row itself is unchanged, and its `reason` says which file was left
out and why; Aristotle's *Athenaion Politeia*: the text in one First1K file, a second file of
testimonia with the editor's Latin between the Greek quotations, 971 of 18,489 words). A work in one
file, or failing in every file, is quarantined whole. `requeue` sets the quarantined
rows back to pending, the batch is pending again for every pass its rows have not all
finished, and the resumed work appends the returning editions after the ones already
drafted, so the units and chunks already translated keep their ids and only the new text is
drafted. An edition the catalogue has since given to another batch (the batch split is remade
with the catalogue) is dropped from the resumed work's source in the same step, otherwise its
words are fetched here and counted against this batch's rows (Libanius batch 2, 2026-12-20: two
declamations moved to batch 1 put the redo's fetch 4.6% over the catalogue's count and the
word-count check quarantined it).

**Failure policy.** A stage that fails (exception, Ollama unreachable for more than 30 minutes, a
chunk that exhausts the kit's retries) is retried once from its files; a second failure quarantines
the batch with the log excerpt (the last meaningful lines of the step log, progress lines dropped;
the catalogue's reason column leads with the step's last line) and the queue moves on. A work that
fails the input checks is quarantined on its own and its batch goes on; a batch whose exported
translation the viewer does not list after the refresh is quarantined with the viewer's note; a work failing in some of
its edition files runs without them, and its row says which file and why (`failing_editions`,
`without_editions`); a work failing in its only file runs with the next alternative edition the
catalogue lists for it (`alternatives`: the shorter editions rule 3 did not choose, longest first;
`with_alternative`), its row saying which edition replaced which and why, and is quarantined only
when none is left (Babrius, 2026-12-11: Crusius' 1897 edition carries his Latin commentary in the
text, 12% Latin words; Schneidewin's 1865 edition beside it is clean). Ollama unreachable at preflight stops the queue (systemd restarts it after a
delay, so it waits for Ollama to come back); disk below `disk_min_gb` stops it. Nothing waits for a
human answer; everything a human might want to look at is in QUEUE.md and the per-batch RESULTS.md.

**Every failure is met by a generic rule, never by a change to a text.** A quarantine names a shape
of editorial matter the adapter let through (footnote marks, page references, an apparatus running
on as text, the editor's label as a heading) or a case the exporter or the kit did not cover. The
fix is a rule over the shape: a regex, a label vocabulary or a threshold, justified by a survey of
the clones whose counts stand in the rule's docstring, with a test on invented text in the shape of
the case and a sentence in 4.1, 4.3 or docs/NEW_WORK.md; no rule names a work or quotes a passage.
The rules in force are listed in 4.1 (the adapter's text) and 4.3 (citations, assembly, export) and
in the docstrings of `sources.py`, `export.py` and `runqueue.py`; the queue's checks are
`runqueue.input_checks`. After a rule that changes the adapter's text the catalogue is rebuilt
(section 2; the queue's state columns are kept) and the finished batches holding the shape are set
back with `requeue --redo`, which re-fetches, re-chunks and translates again only the chunks whose
text changed; a rule in `runqueue.py` reaches the next batch by the queue's restart in place. A
sampled run is set back by its sample name; `--redo` repeats its finished levels, hours of both
runs counted, so a verdict a fixed report rule changes is written again by the process and never
by hand. A work the checks rightly stop (a
text under the 50-word floor, an editor's Latin commentary printed between the Greek) stays listed
with its reason. The dated record of the cases that produced the rules is
`works/_greek/CAUSES.md`, kept for audit; nothing in it is needed to reproduce the pass.

**Quality gates that do not block.** The Muqaddimah bar (final beats every draft, p < 0.05;
open 3/3 issues per 1,000 words not above the reference) is checked per batch and written
into RESULTS.md and QUEUE.md as pass/fail. The kit writes every agreement level of the open
issues, zeros included, and a count the gate needs but cannot read (no agreement line in
QUALITY_REPORT.md, no word count) fails the gate rather than being assumed zero. The gate
does not count chunks that fail only a hard mechanical check; they are marked uncertain in
the book and exported (see 4.6 for the drama case that made this visible). A failing batch is still exported, with the TEI
description saying so (the kit's uncertainty notes already mark the passages), because an
imperfect translation beside the Greek is more useful to the reader than none and the
batch can be re-run later with a better method. The user can change this to "do not export
on fail" with one config flag.

**Effort levels and passes (D13, 2026-11-06).** The kit has three effort levels (METHOD 13):
`low` (one model, one draft, automatic checks only, unreviewed), `medium` (three drafts,
synthesis, one review round with revision, names; no fluency pass or repair) and `high` (the
whole pipeline). The queue runs the catalogue in `passes` (for example low, then medium, then
high): every pending batch at the first level, then every batch again at the next, so each work
gets a readable translation early and the better ones replace it in place (same `kit-eng1`
label; the TEI header, the `__cts__` description and the book header state the level), or, with
`export.label_by_effort`, sit beside it under their own labels (the sampled passes do). The
catalogue records the level a batch was finished at (`effort`) and the wall hours of all its runs
(`hours`: a resume after a quarantine adds to them); a batch is pending for any pass above its
recorded level. Medium and high share one work
directory (high resumes from medium's drafts, synthesis and first review round; before it does,
the medium `RESULTS.md` and reports are kept under `levels/medium/` for the comparison); low has its
own (`<batch>-low`), because its drafts are made without a glossary. A medium run asked for once high
has resumed from the drafts (a requeue or redo) runs afresh in `<batch>-medium`, since the shared
directory could only export the high text under the medium label. At effort low there is no
glossary or eval step and no quality gate: the export says what the text is.

**Time estimates.** `kit.py queue estimate` (also run by the queue after every batch) writes
`works/_greek/ESTIMATES.md`: hours per batch at every level, the pending hours of each
configured pass in queue order with the cumulative hour at which each batch finishes, and
totals per wave. The pace per level is the measured pace of the batches finished at that
level (Greek words per wall hour from the catalogue's `hours`, or, if larger, the kit's run times
summed from the work's log, so a record written before the runs were added up does not inflate
the pace; a finished sampled run counts at its level too, from `sample_state.json`), and until one exists the
planning figure in `queue.json` (`pace_words_per_hour`: low 100,000, medium 3,800, high 1,900,
the slowest paces observed in the slice trials and pilots, so that the deadline check is a worst
reasonable case; the full pilots ran at 6,000 and 3,190). The low pass over the catalogue finished
2026-11-16 04:07 at a measured 123,000 words per hour (1,041 batches `trial`, 84 quarantined with
their reasons in the catalogue, 142 deferred rows waiting for D18); the first sampled runs measure
medium at about 3,000 and high at about 2,000 words per hour, and `SAMPLES.md` carries the live state
of the sample (4.11). Before each batch the queue logs the
batch's expected hours at its level's pace and the pending hours of all passes with their finishing
dates; inside the batch the kit's own log carries the whole-run ETA on every progress line (METHOD 14).

**What remains manual.** Forking and the fresh clones of 0.2 (done); committing the forks
(the user, as always; the queue leaves uncommitted changes, QUEUE.md says which files, and
`COMMIT_MSG.txt` drafts the message); syncing the forks with upstream and deciding
about `stale` batches; pulling new models (online); switching the mode and re-pinning (`kit.py queue --pin`); stopping or
reordering the queue (edit `wave`/`rank`/`status` in the catalogue; the queue re-reads it
between batches); the development phases 0–3, which are built and judged by people in
development mode before the production queue is enabled.

---

## 5. What is *not* changed

- The kit's method (drafts, synthesis, cross-review, revision, fluency, verification,
  repair, names). Greek adds inputs and outputs around it, not steps inside it.
- The rule that no human and no Claude-written term, rendering or edit enters the
  translation: the profile supplies mechanics and one convention sentence; the models
  choose every rendering.
- Standalone, stdlib-only engine (`beautifulsoup4` stays confined to the Wikisource
  adapter; the TEI adapter uses `xml.etree`).

---

## 6. Phases

| phase | deliverable | done when | docs to update |
|---|---|---|---|
| 0 Catalogue | `catalog.py`; `works/_greek/candidates.tsv` with tiers, batches, dependencies, structure and rights flags | counts reconcile with section 1; the wave assignment of 3.3 is a column, with the free-English status of each work filled in. **Code and reconciliation done 2026-11-06** (section 2); `free_english` column still to be filled by the user | README (commands), NEW_WORK |
| 1 Input (**code done 2026-11-06**; step 1 passed, see 6.1) | `cts` adapter with `source.range`; Greek profile; third block element; offline tests (ladder step 1, 6.1) | `sources.py fetch` + `kit.py chunk` give clean unit lists for Marcus Aurelius (Perseus prose, `del`/`add`), Diodorus (volumes), Apollonius (verse), Aristophanes *Acharnians* (drama), Plotinus (First1K, `del`), Simplicius (First1K, notes, `lb` hyphens); no apparatus text in any unit, checked by grep for sigla and Latin | NEW_WORK, METHOD (chunking, profiles), COPYRIGHT (TEI stripping) |
| 2 Output (**code done 2026-11-06**; viewer check V3 pending) | markers through the pipeline; order check; `.cts.json`; TEI exporter with self-validation; `__cts__.xml` insertion | a complete small work exported into the clone appears in scaife-local's library and reader beside the Greek and in search after re-index, with no `Removed urn` in the log (needs GPU for the translation itself; the exporter is first tested on a hand-made one-passage translation file, item V3) | METHOD, README, NEW_WORK, scaife-local README |
| 2b First1K in the viewer (D8) | manifest entry, mount, cache clear, re-index in scaife-local; no GPU | First1K texts browse and read in the viewer; search covers them | scaife-local README |
| 3 Models and pilot (**pilot done 2026-11-07**, TRIALS.md; benchmark 4.9 still open) | Greek benchmark (4.9); pilot on one tier-1 prose batch with `--sample 8` (ladder steps 2–4, 6.1); false-positive measurement of term matching | EVAL at or above the Muqaddimah bar: final beats every draft (p < 0.05); open 3/3 issues per 1,000 words not above the Muqaddimah's; term-match precision acceptable | REPRODUCING (models), EVALUATION |
| 4 Unattended queue (**code done 2026-11-06**, 4.11; **low pass over the whole catalogue done 2026-11-16**, **sampled passes done 2026-11-24**, SAMPLES.md; production-mode run pending: it needs the user's clean commit and the pins of 4.11) | `kit.py queue` with modes, effort passes and estimates (D13), preflight, input checks, failure policy, viewer refresh, QUEUE.md, ESTIMATES.md; systemd user service | in development mode the queue runs one small batch end to end with no human input and survives one deliberate reboot mid-batch; then, in production mode, it runs the first five batches of wave 1–2 with the network unplugged, and the batches are visible in the viewer with `RESULTS.md` and status `done` | README, NEW_WORK, REPRODUCING, scaife-local README |
| 5 Verse and drama (**Acharnians run at all three levels 2026-11-16**: the speaker-label rule of 4.6 came out of it; eval bar not met, SAMPLES.md) | 4.6; Quintus pilot; one Aristophanes play | line and speaker counts hold; eval bar met | METHOD |
| 6 Commentaries | 4.7 lemma handling and glossary inheritance; Simplicius *In Phys.* or Alexander *In Metaph.* | eval bar met on a `--sample 8` pilot | METHOD, NEW_WORK |
| 7 Scholia and lexica (only after waves 1–5, D5) | Harpocration pilot on idle GPU time; go/no-go for the entry-based genres | pilot output judged usable by the user | METHOD, NEW_WORK |

Phases 0–2 and the code of phase 4 can proceed while the Muqaddimah occupies the GPU.
Phase 3 and the first run of phase 4 wait for it. Phases 0–3 and the trials in phase 4
run in development mode, with the network up and as many re-runs of the adapter, profile
and prompts as it takes. From the production run of phase 4 on, nothing needs a person or
a network connection; waves 2–6 are the queue working through the catalogue. Pilot output
from phases 3–6 is `trial` output and is redone by the production queue.

### 6.1 Test-run ladder (development mode)

The first runs climb from minutes to hours, each step adding one new thing, so that a
failure points at one cause. All of it runs in development mode and all output is `trial`.
Word counts are Greek-script tokens in the local clones (counted 2026-11-05, notes and
apparatus excluded); hours are worst case at the Muqaddimah pace of 3,065 words per hour,
before the fixed cost of glossary build and eval (about one hour at `--sample 8`).

| Step | Text | Repo | Greek words | What it tests | Cost |
|---|---|---|---|---|---|
| 1a | Marcus Aurelius, *Meditations* (tlg0562.tlg001) | Perseus | 29,267 | three-level citations (577 sections), short units, 18 `del`, 41 `add` | fetch + chunk only, no GPU |
| 1b | Diodorus, *Bibliotheca* (volume files) | Perseus | large | several edition files joined into one work (2, rule 1) | no GPU |
| 1c | Apollonius, *Argonautica* (tlg0001.tlg001) | Perseus | 38,796 | verse lines (`l[@n]`), 23 notes stripped | no GPU |
| 1d | Aristophanes, *Acharnians* (tlg0019.tlg001) | Perseus | 7,719 | speakers, lyric blocks, withheld-translation placeholder beside it | no GPU |
| 1e | Plotinus, *Enneads* (tlg2000.tlg001) | First1K | 214,030 | First1K path, 587 `del` | no GPU |
| 1f | Simplicius, *In Physica* (tlg4013.tlg004) | First1K | 390,055 | 2,868 notes, 10,962 `lb` with hyphen joins; the harshest input | no GPU |
| 2 | *Meditations* book 1 (`source.range: "1"`, 17 chapters) | Perseus | 1,848 | every stage end to end, export, `__cts__.xml` insertion, viewer refresh, TEI header | under 1 h translation; ~2 h with glossary and eval; repeated for every prompt or profile trial |
| 3 | *Meditations*, whole work | Perseus | 29,267 | first full pilot (phase 3): eval bar, term-matching false positives, tokens per chunk. **Done 2026-11-07**: medium 4.61 h, high 9.58 h, high beats medium 34/24/6 (TRIALS.md) | 9.6 h + 2.5 h eval (measured) |
| 4 | Chariton, *Callirhoe* (tlg0554.tlg001) | Perseus | 34,859 | long narrative periods, chunk boundaries and context carry-over, 108 `del`, 2 `gap` (759 sections) | ~11.5 h + eval |
| 5a | *Acharnians*, whole play | Perseus | 7,719 | drama: line and speaker counts hold (4.6), first of phase 5 | ~2.5 h + eval |
| 5b | *Enneads*, first ~20,000 words (range) | First1K | ~20,000 | First1K under translation, bracketed text in prompts | ~6.5 h + eval |
| 5c | *In Physica*, first ~10,000 words (range) | First1K | ~10,000 | notes and hyphen joins under translation; lemma handling (4.7) | ~3.5 h + eval |

Julian (wave 1, after these) is 15 Perseus files and about 124,000 words, cited by
`section` of roughly 300 words with Spanheim paginations as `milestone`s; `tlg2003.tlg013`
(letters) is cited `paragraph/letter` with 78 `head`s, the first test of letter headings.

Step 1 is passed when the six unit lists contain no sigla, Latin apparatus, broken words or
empty units, checked by grep and by reading the first and last units of each. **Result
2026-11-06:** 1a 10 units, 29,232 words, clean; 1b (Diodorus, one volume file) 86 units,
183,004 words, one stray digit inside a word in the edition; 1c 4 units, 38,824 words, 5,831
verse lines, clean; 1d 4 units, 7,719 words, 489 speeches, clean; 1e 48 units, 211,704 words,
one `%5` artefact in the edition; 1f 41 units, 426,481 words, 11 sigla, 895 digits and 282
Latin "words" (diagram letters and unmarked apparatus, see 4.1). Five of six pass; Simplicius
needs the block-level input check before it is translated, which is phase 6 anyway. Step 2 is
passed when the slice is readable in the viewer with the header of 0.3 complete. **Trial 1,
2026-11-06:** every stage ran end to end on the slice (0.9 h translation, 0.2 h evaluation, 4 of
8 chunks pass, no 3/3 issue, final beats draft C with p = 0.008 and the sample is too small to
separate it from A and B); the export dry run validated (42 passages); two kit bugs found and
fixed (`works/_greek/TRIALS.md`). The viewer check (V3) is still to do. Steps 3
and 4 are the phase 3 pilot and its contrast case; they are wave-1 works, so the output is
wanted anyway and the production queue redoes them first. Step 5 opens phases 5 and 6; a
step 5 result that fails its structural check sends the method back to step 2 on the same
text. The Greek model benchmark (4.9) takes its chunks from these same works, so the ladder
fetches nothing new. Achilles Tatius (41,668 words) can replace Chariton if Chariton's
edition proves awkward; Harpocration is not in the local First1K clone and is found or
substituted when phase 7 arrives.

**How long the ladder takes (worst reasonable case).** GPU steps only, serial on the one
GPU, at the Muqaddimah worst pace of 3,065 words per hour, with a fixed cost of about 2.5
hours per full run for glossary discovery and vote (the Muqaddimah's took under 3 hours
on 24 samples) and `eval --sample 8` (about 50 minutes):

| Step | Translation | Fixed | Total |
|---|---|---|---|
| 2, smoke slice, per trial | 0.5 h | ~1.5 h (glossary on 8 chunks, eval on all of them) | ~2 h |
| 2, ten trials of prompts and profile | | | ~20 h |
| 4.9 benchmark, 40 chunks per candidate, about six candidates | | | ~10 h |
| 3, *Meditations* | 9.5 h | 2.5 h | 12 h |
| 4, Chariton | 11.4 h | 2.5 h | 14 h |
| 5a, *Acharnians* | 2.5 h | 2.5 h | 5 h |
| 5b, *Enneads* slice | 6.5 h | 2.5 h | 9 h |
| 5c, *In Physica* slice | 3.3 h | 2.5 h | 6 h |
| **GPU total** | | | **~76 h, about 3.2 days** |

Two things can stretch it. Polytonic Greek tokenises into more tokens per word than
Arabic; if the Greek pace is two-thirds of the Arabic pace, the translation hours rise
from 33 to 50 and the total to about 93 hours, four days. And ten smoke trials is a guess:
each extra round of prompt changes costs about 2 hours plus the full pilot it invalidates.
Step 1 and all of phases 0–2 were coding and reading time with no GPU and were done while the
Muqaddimah's third pass ran; it finished 2026-11-06 13:14 and the GPU steps began the same
afternoon with trial 1 of step 2 (`works/_greek/TRIALS.md`). The first pilot result (step 3) is therefore due no earlier than about two days after
the code of phases 1–2 is done, and the whole ladder about a week after it, allowing for
the trials to be interleaved with reading their output.

### 6.2 Trial protocol: efficiency and quality measured together

Greek will have different performance characteristics from Arabic, so the ladder's GPU
steps are trials under one fixed protocol, inherited from the Muqaddimah efficiency
programme (`EFFICIENCY_PLAN.md`), not runs to be eyeballed.

- **Test bed.** Step 2's slice (*Meditations* book 1, `source.range: "1"`) is the standing
  pilot work for Greek, as `works/muqaddimah_pilot` is for Arabic: every change to the
  adapter, the profile, a prompt, the chunk size, a model option or the server is tried
  on it first, in development mode, and its result is compared with the previous trial of
  the same slice (`kit.py eval --against <previous trial dir>`). Same text, so the
  difference is the change plus GPU noise. Each trial is kept as its own work directory
  (`works/_greek/trials/<n>_<what>`), so any two can be compared later.
- **What every trial records** (from `kit.py status`; written to `works/_greek/TRIALS.md`
  by hand in phases 1–3 and by the queue from phase 4; trials run through
  `scripts/greek_trial.sh <work> [<previous trial>]`: `all`, `eval` against the
  drafts (kept as `out/EVAL_drafts.md`), `eval --against` the previous trial (`out/EVAL.md`;
  `--against` replaces the draft rivals, so the two runs are both needed and the judgments
  are cached per rival), the ledger to `LEDGER.txt`, an export dry run), per model and stage: calls, prompt
  tokens per Greek word (the tokeniser cost; expected 3–6 for polytonic text against about
  2 for Arabic), generated tokens per call, tokens per second, GPU hours per 1,000 Greek
  words, cut-offs at the output cap, the largest prompt against `num_ctx` (the ledger warns
  at 90%), repair rounds, and the quality numbers (pass rate, open 3/3 issues per 1,000
  words, final vs each draft, A/B against the previous trial).
- **Rules for adopting a change**, as in the programme: a change that cannot touch the
  text (server slots, ledger, sampling) is adopted on a timing measurement alone; a change
  that can (chunk size, prompt wording, context window, model options, the model set) is
  adopted only when the quality numbers on the slice hold and the A/B against the previous
  trial does not lose; a change that saves time but loses quality is rejected and recorded,
  as review batching was.
- **Noise floor (trial 2, a same-configuration rerun of trial 1 on the fixed kit).** At
  temperature 0 the glossary, all three drafts and the synthesis of every chunk were
  byte-identical to trial 1; the review and repair stages are not deterministic across runs,
  and the final texts differed on most chunks but judged level (2 wins, 2 losses, 4 ties,
  p = 1.0). So a trial's A/B measures its change plus the review/repair noise only, and on 8
  chunks a split needs to reach 7/8 or 8/8 (p ≤ 0.07) before it means anything; ties and
  the efficiency figures are the usable signal for small levers, and a lever that looks
  good on the slice is confirmed on the step-3 pilot before adoption.
- **Levers expected to need tuning for Greek**, in the order they are tried:
  `ollama_options.num_predict` (**settled, trial 3:** 8,192 is the queue default; at 4,096 muse's
  reviews of Greek and granite's glossary discovery were cut short in 7–9 calls per slice run, at
  8,192 none, same wall time, A/B level);
  the effort levels (**measured, trials 4 and 5**, METHOD 13: low 130,000 Greek words/h, the
  draft alone, and it loses to the high text 0/1/7, p = 0.016; medium 3,800 words/h and level with high in the slice A/B, 2/3/3; high 1,920;
  **full pilot (step 3, 2026-11-07): low 127,000 words/h on the whole work and loses to high 5/12/47
  (p < 0.001); high beats medium 34/24/6 on 64 chunks, p < 0.001, and turns
  142 flagged chunks into 16; measured paces on the whole work medium 6,340 and high 3,050 words/h,
  planning paces now 100,000 / 6,000 / 2,900 in `queue.json`**; details in `works/_greek/TRIALS.md`);
  `chunk.target_words` (**not measurable on the Meditations slice:** book 1's chapters are short, 300
  gives 7 chunks instead of 8. **Trials 6 and 7, queued behind the pilot:** Chariton 1.1–1.7, 2,601
  words of long prose paragraphs, at 200 (14 chunks, the queue default) and 300 (10 chunks), judged
  on shared citation blocks with `eval --align ref`, since the two chunkings share no chunk ids;
  larger chunks amortise muse's fixed cost per call but lengthen every prompt and output); `num_ctx` per work if the synthesis prompt (three
  drafts plus the glossary block) approaches the window; `options_by_model` for a model
  whose cache stops fitting at three slots; the context carried from the previous chunk;
  and the model set itself (4.9). `parallel` stays at 3 unless the ledger shows a model
  offloading to the CPU.
- **Budget.** A slice trial is about 1.2 h GPU (trials 1–2: 0.9–1.0 h translation, 0.2 h
  evaluation against the drafts, 0.05 h against the previous trial); the ladder plans ten.
  Trials so far are listed in `works/_greek/TRIALS.md` (1 baseline, 2 fixes adopted, 3
  `num_predict` 8192 adopted, 4 low and 5 medium measured). The full pilot (6.1 step 3,
  `works/_greek/pilot_tlg0562`, all 12 books, 180 chunks) ran 2026-11-06 20:23 to 2026-11-07 08:27
  at medium, snapshotted, then raised to high in place, both judged on 64 chunks: medium 4.61 h,
  high 9.58 h in all, high beats medium 34/24/6 (p < 0.001); results in `works/_greek/TRIALS.md`. **Chunk-size lever (trials 6 and 7, Chariton 1.1–1.7, 2,601 words, 2026-11-07):** `chunk.target_words`
  300 against 200 at high effort, judged on 11 citation blocks (`--align ref`): 6/3/2 per block, p = 0.29
  (does not lose), translation 0.9 h against 1.3 h, repair rounds 3 against 5, flagged chunks 3 against 5.
  By the noise-floor rule it was confirmed on the full Meditations before adoption: `works/_greek/pilot_tlg0562_c300`
  (high, 112 chunks, 2026-11-07 12:05–21:15, `scripts/c300_chain.sh`) against the chunk-200 high pilot on 93
  citation blocks (`--align ref`): per block 34/28/31, p = 0.80 (indistinguishable), translation 9.16 h
  against 9.58 h (4% less; 3,190 against 3,050 words/h), call-hours 22.3 against 23.3, 3 cut-offs in
  4,445 calls. The 27% saving seen on the Chariton slice did not carry over to the whole work, but the
  rule (does not lose, wall-clock improves) holds, so **`queue.json` `chunk_target_words` is 300** from
  the queue's second batch on (the first acceptance batch had already written its work.json at 200). The same run carries a process fix found in the viewer: the cts adapter put the TEI header's
  work title into every unit as a heading, so all three Meditations editions open books 1, 3, 5, … with
  the line "Ad Se Ipsum"; the adapter now keeps only headings that are in the text (the title fills
  `work.json` `title` when empty), with a test, and the editions are regenerated by the fixed process,
  never edited: every fix is a generic change to the kit with a test, never a change to one work's source, chunks or output, because the same process runs on every text in the catalogue. A rule is a shape (a regular expression over a shape, a vocabulary of editorial labels, a threshold) justified by a survey of the two repositories whose counts stand in its docstring; it never names a work or quotes a passage as its condition, and the tests and docstrings use invented text in the shape of the case, never a line of an edition (the user's standing rule: the published code has rules, never hard-coded answers or text passages; 2026-11-11). **Before the
  queue runs, the user wants to see one Meditations translation of each level in the viewer** (asked
  2026-11-07): the low pass (`works/_greek/pilot_tlg0562-low`) runs after the pilot chain, all three
  are export-dry-run with the labels `kit-eng1-low`, `kit-eng1-medium`, `kit-eng1-high` (the viewer label
  names the level), and `scripts/install_meditations_levels.sh`, run by the user, writes the
  three TEI files and `__cts__` entries into the clone and refreshes the viewer (docker is user-side;
  nothing is committed). The full pilot (step 3)
  runs only on the configuration the slice trials settled on, and its ledger replaces the
  Muqaddimah pace in 4.5 for every Greek estimate.

---

## 7. Decisions (D1–D10 taken 2026-11-04, D11–D12 2026-11-05, D16 2026-11-11; D17–D18 open, from sections 10–11)

- **D1 Tiers and order: decided 2026-11-04**, see 3.3. The order is materialised once as `wave`/`rank` columns in the catalogue; the queue follows them without further input.
- **D2 Name convention: decided 2026-11-04.** Established English forms where they exist
  (Thucydides, Athens), direct transliteration otherwise; the models vote on each name
  under that one instruction (4.2).
- **D3 Output form: decided 2026-11-04.** Edition label `kit-eng1`; the kit's uncertainty
  notes go into the TEI as `note[@type='kit-uncertain']` (the viewer renders them; the
  reader sees where the reviewers still disagreed); licence CC BY-SA 4.0, the licence of
  both source repositories.
- **D4 Public-domain translations as evaluation references: decided 2026-11-04, no.**
  No published translation enters any prompt, including the judges'. Evaluation stays as
  it is in the kit: review outcome plus blind pairwise judgment of the final text against
  the drafts and against other runs. The order of work (3.3) puts works with no English
  translation at all first, so a reference would rarely exist for the works being judged
  anyway.
- **D5 Scholia, lexica, catenae: decided 2026-11-04, out until waves 1–5 are done; opened 2026-12-01/04.** The
  Suda runs on high after the sampled runs (user, 2026-12-01) and the Homer scholia after it (user, 2026-12-04),
  both exempt from the deadline; they are the kit's first reviewed runs on entry-based text and stand in for the
  Harpocration pilot. Other scholia, lexica and catenae stay out.
- **D6 Edition cut-off: decided 2026-11-04, case by case, default accept.** The apparatus
  is stripped, so the text translated is the ancient author's as edited. Exclude only an
  edition first published after 2001 (the German 25-year scholarly-edition right) or one
  whose repository entry notes a restriction. The catalogue flag stays.
- **D7 Bracketed (`del`) text: decided 2026-11-04, omit.** The editor's brackets are the
  verdict that the words are not the author's; the English follows the edition. The
  `keep_del` option stays in the adapter.
- **D8 First1K in the viewer: decided 2026-11-04, add it now; done 2026-11-07 together with the Patristic Text Archive (user request), see 0.1.** No GPU cost; the First1K
  Greek is readable at once, mount and manifest problems surface early, and the entry
  structure of the Suda and scholia (V7) can be browsed. It is phase 2b, before any
  translation.
- **D9 Corpus batching: decided 2026-11-04, yes, with a size cap.** One kit work per author
  while the author's gap total is under about 400k words; above that, batches of
  300k–500k words. Later batches of the same author start their glossary vote from the
  earlier batch's glossary (`glossary.inherit`, 4.7), so terminology stays consistent
  across the author.
- **D10 Overlay repository: decided 2026-11-04, no.** The translations are written into the user's forks of `canonical-greekLit` and `First1KGreek` (the clones in `~/data-sources`, which the viewer already mounts), beside the Greek editions. V2 is no longer needed for this decision.
- **D11 Offline as a mode: decided 2026-11-05, optional during development, enforced in production.** The queue has `mode: development | production`, default development. Development mode blocks nothing (network, dirty kit, re-pulled models) because the method will need many trials before it is right; it records the inputs and marks the output as a trial in the manifest, the TEI header, the viewer title and the catalogue. Production mode enforces the network block, clean kit commit, and model and clone pins, and is the only mode whose output is marked `done`. The integrity argument in 0 and 4.11 applies to production output; development output is never published as a release.
- **D13 Effort levels and passes: decided 2026-11-06.** Three levels in the kit (`effort`:
  low, medium, high; METHOD 13) and `passes` in the queue, so the corpus can be covered cheaply
  first and improved in place later; every output states its level in the book header, the TEI
  header and the `__cts__` description, and a lower level is never exported over a higher one
  (the queue raises a work's level, never lowers it). Planning paces per level come from the slice
  trials and are replaced by measured ones (4.11, ESTIMATES.md). Asked for by the user on
  2026-11-06 together with the per-work time estimates.
- **D12 Forking workflow: decided 2026-11-05, revised the same day.** Forks of both
  repositories under the user's account; the clones in `~/data-sources` are plain fresh
  clones of the forks (`origin` = fork, branch `master`, no `upstream` remote, no separate
  branch); pushes, if ever, go to the forks only and never to the source repositories; one
  user commit per batch; upstream updates taken by the user through the fork sync or a
  pull, by merge; inputs pinned by per-file SHA-256, with the clone commit recorded for
  reference. The user set the clones up; the kit never changes them. Details in 0.2.

---

- **D16 PTA output licence per source file: taken 2026-11-11, with the PTA go.** PTA files carry their own
  licence (CC BY-SA 4.0 147 files, CC BY 4.0 109, CC BY-NC 4.0 65, CC BY-NC 3.0 de 10, CC BY-NC-SA 3.0 1).
  The exporter reads each source file's `availability/licence` (URL or words) and writes the kit's CC BY-SA
  4.0 (D3), which a CC BY or CC BY-SA source permits; CC BY-NC-SA 4.0 when a source file forbids commercial
  use; a no-derivatives source refuses the export. The digital-source `bibl` names the source's own licence.
  The catalogue still quarantines NC and ND sources ("licence review"): whether non-commercial output
  belongs in the product is the user's call, and no runnable PTA Greek row has such a licence (70 BY-SA,
  23 BY).
- **D17 Overlap check against public-domain translations as a *detector* of recitation: open.**
  D4 excludes published translations as evaluation references, and 11.4 is designed without
  them. Comparing the kit's output with a public-domain translation after the fact, only to
  measure how much of a famous passage was recited, is a different use; it would still put a
  published translation into a kit tool's input. 11.4 lists it as the one test not run unless
  D4 is narrowed. The user decides.
- **D32 The OGA queue: taken 2026-12-08** (4.10). OGA is a separate set of items, future kit-translated
  works are sourced from it, and its queue starts at low after the Homer scholia, by hand-over, with
  one medium and one high check first. **Reordered 2026-12-09 (the user):** the volume 2 scholia
  run was stopped and the OGA queue started at once, low pass first, the viewer serving the OGA
  set and building each work's PDF for the academics as its translation lands (fixes to the PDF
  export in the app code as failures show); then the medium and high checks run, then the
  Perseus queue resumes the scholia where it stopped (by hand-back) and goes on down its sample
  list. Open: what follows for the OGA set beyond the two checks (medium and high over it, as
  the Perseus queue's samples, or the sentence pass of docs/SENTENCE_PLAN.md on it).
- **D33 All of canonical-greekLit at high: taken 2026-12-22** (the user: "eventually we want all perseus
  to be done at high"; asked which set, "just canonical-greekLit"). The Perseus queue's config now has
  `passes` ["low", "high"], `pass_repos` {"high": ["perseus"]} (a full pass limited to the catalogue's
  `repo` keys named; a pass not named covers every repository) and `sample_order` "first", so the
  scholia and the rest of the sample list run first (D32) and the high pass over the Perseus Digital
  Library's Greek follows without a stop: 46 batches, 3.04 M words, 1,276 h (53 days) at the measured
  high pace of 2,386 words/h, after the samples' 764 h (32 days): done about 2027-03-18, mid-April
  worst case. A work a sample run has finished at high (the Meditations; 13 sample entries are
  canonical-greekLit works) is not run again by the pass (`sample_finished_urns`: every sample item
  holding the work, every part of a split one, has a finished run at the level or above; its edition
  stays under the sampled level's label), so the pass shrinks as those samples finish. Not in this
  decision: First1KGreek and the PTA at high (20.9 M and 1.9 M words, 1.1 years together at that pace)
  and the OGA set (31.0 M words at low). tests/test_queue.py (PassReposTests).
- **D18 Which further languages enter the catalogue: open** until 11.5's scorecard exists;
  the plan names the candidates and the thresholds, not the answer.

## 8. Risks

- **Throughput** dominates: a year of GPU for the whole set. Mitigations: tiering,
  batching, a faster drafter if the benchmark finds one, a second GPU.
- **Inflection**: rule-based stems will miss and over-match; glossary checks stay advisory
  until measured (phase 3).
- **Late and technical Greek**: models may be markedly weaker on Galen, the commentators,
  Zonaras; the benchmark decides models and may reorder tier 1.
- **Silent loss in the viewer**: a malformed export disappears without an error on the
  page; export-time validation and the log grep are the controls.
- **Edition rights**: a few First1K editions may be after 1929; the catalogue flag is the
  control.
- **Memorised translations** for famous works: ADDITION checks and spot-checks.
- **Apparatus leakage**: 235,000 notes and 30,000 `ref`s across the gap; a note the adapter
  misses becomes "source text". Control: the automated input checks of 4.11 (sigla,
  Latin, digits, word-count agreement with the catalogue), which quarantine rather than
  stop.
- **Unattended drift**: a systematic problem (a model update changing behaviour, a
  profile bug) could run through many batches before anyone looks. Controls: the preflight
  pins model digests and the kit commit; QUEUE.md carries the quality gate per batch; the
  service can be told to pause after N consecutive gate failures (config, default 3).
- **Late vocabulary changes**: the Muqaddimah rerun of 2026-11-05 lost a blind A/B to its
  predecessor because a glossary-feedback pass after the last review round re-decided core
  terms and conformance forced them through 456 chunks. Kit 1.3.0 removed the pass and made
  feedback advisory-only; the A/B against the previous run in each batch's eval (4.11) is the
  control that detects a regression of this kind, so it stays in the queue even though it
  costs about 9 hours per 250k words.
- **Unintended inputs**: the whole reason for the production mode. Controls there:
  network blocked and verified at preflight; models, clones and kit pinned by digest and
  commit; every input checksummed in the manifest; the TEI header states the inputs and
  that the run was offline. The residual risk is a development-mode trial being mistaken
  for a release; controls: the mode is in the manifest, the TEI header, the viewer title
  and the catalogue status, and the production queue redoes every `trial` batch.

---

## 9. To verify before or during phase 1–2 (unknowns, not assumptions)

- **V1** (reduced 2026-11-05, see 4.10) The cache path and command are known from the
  code; confirm on the running stack that `rm -rf` of the cache plus `docker restart
  scaife-viewer` makes a newly added translation appear, without recreating containers.
- **V2** (dropped with D10) MyCapytain's behaviour when two mounted folders declare the same
  work URN; only relevant if an overlay repository is ever reconsidered.
- **V3** That a `kit-eng1` file with the copied `refsDecl` is accepted by the resolver and
  shown beside the Greek (the exporter's acceptance test, before any GPU time is spent). The
  exporter and its dry run are ready (4.3); the check itself needs a file in the clone and a
  viewer refresh, which the user does when they choose, best with the first real slice (step 2).
- **V4** Tokens per Greek word and pace for each candidate model (phase 3).
- **V5** (resolved 2026-11-05) Multi-edition works classified by text overlap; see 2,
  rule 3. Remaining: the nine `review` rows there are for the user to look at, not the queue.
- **V6** (resolved 2026-11-05) The 35 files without `textpart` divs cite `l` or `p`
  directly; see 4.1.
- **V7** Entry structure of the Suda, Harpocration and the scholia files.
- **V8** Measured 2026-11-06 and entered in 4.5: the third pass used about 62 GPU hours
  (3,950 words/h) and ran all eight repair rounds to the cap. Still open for the pace at
  three slots from the first stage, which the Greek pilot (step 3) measures.
- **V9** (for the PTA pass, 10.4) That the viewer renders a right-to-left Syriac edition and
  shows the `kit-eng1` translation beside it; checked once on the first Syriac export.
## 10. PTA pass (live since 2026-11-11: 93 Greek rows pending in wave 7, after the Perseus and First1K waves; other languages wait for D18)

The Patristic Text Archive (`~/data-sources/pta_data`, mounted by the viewer beside Perseus and
First1K; clone at `524eb97`, 2026-06-18, maintained by the user, never fetched by Claude) is the
third source repository. It is Capitains/CTS like the other two (`urn:cts:pta:pta0001.pta017`,
`__cts__.xml` per work with `ti:edition`/`ti:translation` entries, a `refsDecl n="CTS"` with
standard XPath patterns), so the catalogue builder, the `cts` adapter, the queue and the
exporter apply with the differences listed below. Measured on the clone 2026-11-10:

| content | files | words | note |
|---|---|---|---|
| Greek editions (`pta-grc*`) | 198 | 2,239,099 | 99 works Greek only, 80 with a Syriac version too |
| Syriac editions (`pta-syc*`) | 95 | 945,272 | 80 are ancient Syriac versions of Greek works in the same archive; 5 works Syriac only |
| Classical Armenian (`pta-xcl*`) | 9 | 47,280 | ancient Armenian versions |
| Latin (`pta-lat*`) | 7 | 20,340 | |
| Old Church Slavonic (`pta-chu*`) | 1 | 3,047 | |
| manuscript transcriptions (`pta-Ms*`) | 172 | | witnesses, not editions: never an input |
| modern translations (`deu` 14, `eng` 6, `rum` 1) | 21 | | 20 works have one; never an input (D4) |
| `analyzed/` | 487 | | automatically tokenised and lemmatised copies with UD part of speech and morphology (grc 211, syc 95, xcl 9, lat 5): the reference layer for 11.3 |

Citation depth: 1 level in 126 files, 2 in 189, 3 in 15, 4 in 2. Licences per file (see D16).
Encoding beyond the Perseus/First1K shapes the adapter already handles: inline apparatus
(`app` 16,955, with `lem` 13,661 and `rdg` 19,871; the adapter keeps the lemma and drops the
readings already), `witStart`/`witEnd` (ignored), word tokens (`w` 137,614, `pc` 19,644, in the
tokenised editions; the adapter already spaces `w`), `quote` 28,743 and `cit` 930 (biblical
quotations, kept as text), `supplied`, `gap`, `del`, `add`, `seg`, `label`, `said`, `cb`, `g`.

### 10.1 Catalogue

`catalog.py` reads a third repository when given (`--pta PATH`, `repo` value `pta`; the live catalogue is
built with it since the user's go on 2026-11-11: `python3 catalog.py --pta ~/data-sources/pta_data`) with the same scan:
`__cts__.xml` metadata, words per edition, editor and year (PTA records `dct:dateCopyrighted`,
mostly Migne 1857–1866 and other pre-1930 editions, plus new PTA editions marked "New digital
critical edition" whose rights are the PTA licence itself), the `TLG:` and `CPG:` identifiers
PTA gives (`dc:identifier`), and the licence of each file. Rules in addition to section 2:

- One row per work for the Greek editions. The Syriac, Armenian, Latin and Slavonic versions are
  not rows until D18 is decided; then each is a row of its own with its `language`, batched apart
  (3.2: a batch never mixes repos; it never mixes languages either).
- `pta-Ms*` files are witnesses and are skipped; `*Bibex*` files are a second edition of the
  same work (pta0001.pta001: 3,856 words against 4,702, with the same divisions) and go through
  the multi-edition classification of section 2 rule 3 (overlap), like Perseus/First1K pairs.
- Works whose `TLG:` identifier names a work of Perseus or First1K are not translated twice: English
  there is not a gap (rule 2; 65 PTA works), Greek there quarantines the PTA row with the reason
  "Greek in <repo> (<tlg id>): translated there", decided afresh each build like the Latin-share
  quarantine (26 works, all First1K; the Septuaginta deferral of 3.1 is the same rule the other way round).
- Works with a PTA English translation (`pta-eng*`, 10 works) are rows of the `deferred` wave with
  `free_english` "PTA English translation", not gaps; a German or Romanian one does not defer (the
  product is English). Each row carries the source file's `licence`; a licence that forbids commercial
  use or derivatives quarantines the row "licence review" for the user (D16).
- Tier and wave: PTA Greek is late-antique sermon, exegesis and letters, mostly without free
  English: tier 1 by 3.1, after the First1K waves (wave 7); the Syriac, Armenian, Latin and
  Slavonic rows wait for 11.5's decision (D18) and get a wave only then.

Live build (2026-11-11; the 1,138 rows of the other two clones unchanged, 1,267 rows in all): 129 PTA rows, 1,762,064 Greek
words; 65 works not gaps (English in Perseus or First1K); 26 quarantined "translated there"; 3 quarantined
for Latin share (8–14 %); 10 deferred (PTA English); 93 runnable rows, 1,222,594 words, 15 batches in
wave 7 (the largest works: Chrysostom's Matthew homilies, 206k words, in `pta0005`; the Bibex and `grc1`
editions of `pta0003.pta020`, 184k). Licences: CC BY-SA 4.0 97 rows, CC BY 4.0 31, CC BY-NC-SA 3.0 one
(`pta0036.pta001`, also a translated-there quarantine). Rule 3 on the Bibex pairs: 7 alternatives (the
longer used), 7 `review` rows with overlaps between 4 % and 42 % for the user, as in section 2. 52 rows
carry the `rights` flag for an edition year after 1929, which for PTA the `licence` column answers (the
archive publishes its own new editions under its CC licence). 44 rows take the genre `commentary` from the
title shape "In …" (homilies on a book), which changes no register.

### 10.2 Adapter and checks

`sources.py` `cts` reads PTA files as it reads First1K's; a namespace other than `greekLit`/`latinLit`
takes the edition's own `xml:lang`. Verified offline on 2026-11-11 on three works (a Severian sermon of
5,414 words, the Martyrdom of Conon with inline apparatus and three citation levels, a fully tokenised
Gospel text of 18,331 words): fetch, citations, the queue's input checks (all three clean) and chunking.
The export itself needs drafts and is checked on the first PTA slice (the test bed of 6.2, a PTA sermon
of about 4,000 words in development mode) before any batch:

- The `refsDecl`: PTA files hold one `n="CTS"` declaration and three more (links to
  bibelwissenschaft.de, pta.bbaw.de and scaife.perseus.org; 199 of 213 files). The adapter's unit
  cutter and the exporter's copied `refsDecl` take the CTS one only (verified).
- Tokenised editions (28 Greek files): `w` and `pc` children carry the text; a `pc` punctuation token
  attaches to the word before it, an opening mark to the word after, so the input checks, the chunker
  and the models see words and sentences, not tokens (the tokenised Gospel had 2,592 spaces before a
  punctuation mark, now none; `pc` occurs 4 times in Perseus and First1K together, so no finished text
  changes). A fixture with invented tokens in `tests/test_cts.py`.
- Apparatus: `lem` kept, `rdg` dropped, as now; `witStart`/`witEnd` dropped; a `lem` that is
  empty (an editor's deletion) leaves nothing.
- `quote`/`cit` with `ref` to a biblical passage: the quotation text stays, the `ref` goes (it
  is in `_DROP`); the chunker's existing quotation handling applies.
- Input checks unchanged (Latin share 5 %, digit share 2 %, sigla, 50 Greek words). For Syriac
  rows `min_greek_words` becomes `min_source_words` on the language profile's word class.

### 10.3 Language profiles

Greek rows use `langs.Greek` as now. Before any non-Greek PTA row runs, `langs.py` gets:

- `Syriac` (`syc`): script U+0700–U+074F plus Syriac Supplement; right to left; normalisation
  drops vowel points, seyame and other combining marks (U+0730–U+074A); proclitics ܘ ܕ ܠ ܒ
  stripped for term keys as `Arabic` strips its own; sentence end on the Syriac full stop
  (U+0700/U+0701) and the Latin period some editions use.
- `Armenian` (`xcl`): script U+0530–U+058F; sentence end on Armenian full stop U+0589.
- `Slavonic` (`chu`): Cyrillic and Cyrillic Extended plus Glagolitic (U+2C00–U+2C5F);
  titlo and combining marks dropped in normalisation.
- `Latin` exists (used for the Muqaddimah's European name forms); Latin rows use it with
  `min_source_words` on `[A-Za-z]` words.

Prompts name the source language from `work.json`'s `source_lang_name` already; nothing in the
kit is Greek-specific beyond the profile and the `cts` adapter's `grc` branch (homoglyphs,
digamma, marks), which runs only when `lang == "grc"`.

### 10.4 Export and viewer

The label stays `kit-eng1`; the file goes beside the edition as `data/pta0001/pta017/pta0001.pta017.kit-eng1.xml` with a
`ti:translation` entry in the work's `__cts__.xml`, exactly as for First1K (`--into
~/data-sources/pta_data`). Open points, each checked when the first PTA batch exports (the queue's viewer check covers V1):

- The `__cts__.xml` prefix detection (`cts_prefix`) reads the prefix from the work element; PTA's files use `ti:`.
- The viewer resolving `urn:cts:pta:pta0001.pta017.kit-eng1` beside the Greek, after the usual
  cache clear and `docker restart` (V1); PTA passages are cited by `div[@n]` under
  `div[@type='edition']`, and the copied scheme cites the translation through `@type='translation'` (0.3), the
  shape checked offline on a First1K file with the same scheme.
- Licence (D16, taken): `export.output_licence` reads each source file's `availability/licence` (URL
  or Creative Commons words) and writes CC BY-SA 4.0 for BY and BY-SA sources (and for a file that states
  none), CC BY-NC-SA 4.0 for a non-commercial source, and refuses a no-derivatives one; the
  digital-source `bibl` names the source licence as the file states it (tests per family in
  `tests/test_cite.py`). The catalogue quarantines NC and ND sources for the user's review.
- The Syriac version of a Greek work exports as a translation of the *Syriac* edition URN, so
  the viewer shows it beside the Syriac; a reader comparing the two English texts has the Greek
  work's English one click away. Right-to-left display of the Syriac source is the viewer's
  matter and is checked once (V9).

### 10.5 Queue, order and time

`queue.json` has `"pta": "~/data-sources/pta_data"` under `repos`, and the viewer check takes the
translation URNs' namespace from the work's source (`runqueue.exported_urns`: `urn:cts:pta:…`), so a
PTA row runs as any other once it is in the catalogue. Still fixed to Greek: `runqueue.work_config`
sets `grc`/Greek; before a Syriac row runs it takes `source_lang`, `source_lang_name` and the language
profile from the row's `language` column (one change, with a test for a `syc` row; waits for D18). The
export target follows the repo as now. Low pass over the 93 runnable PTA Greek rows (1,222,594 words)
at the measured pace (124k words/h): about 9.9 h, worst reasonable (79k words/h) 15.5 h. The Syriac 0.95M words have no measured pace;
the planning figure until the 11.5 trials is half the Greek pace (Syriac script tokenises into
more tokens per word in all three models' tokenisers, to be measured as V4 was), 16–24 h.
Armenian, Latin and Slavonic together under one hour. The user's go (2026-11-11: PTA after Perseus and
First1K) put the 93 Greek rows into the live catalogue as wave 7, pending; the running queue picks them
up between batches once wave 6 is done, inside the low pass and before the sampled medium and high
passes (the queue runs full passes before samples). Cumulative low-pass work from 2026-11-11 20:00 at the
measured pace (120.9k words/h): wave 5 31.6 h, wave 6 98.7 h, wave 7 108.8 h; the low pass, PTA included,
finished 2026-11-16 04:07, inside the 2026-11-20 deadline. The sampled passes take the time that remains
and the deadline rule skips what would not finish (state: `works/_greek/SAMPLES.md`). The Syriac and other rows need D18 and `work_config`'s
language change first.

### 10.6 Docs

Done for the catalogue and adapter: `docs/NEW_WORK.md` (third repository, tokenised editions),
`docs/METHOD.md` §1, `works/_greek/README.md` (the `pta` repo, the `licence` column), `catalog.py`'s
docstring. Sections 1–3 count the Perseus and First1K gap; section 10.1 counts the PTA rows.

## 11. Other ancient languages: the three models' facility, and translating versus reciting

Nothing is scheduled; this section says how the question will be answered when GPU time is free
(after 2026-11-20, or between passes on the user's word). The question has two parts that the
same probe runs answer: how well each of gemma4:31b, granite4.1:30b and muse-glimmer handles a
given ancient language, and whether a good score comes from reading the text or from having
seen its translations. Everything below is reference-free in D4's sense: no published
translation enters any model's input in any role. The one exception is listed in 11.4 and waits
for D17.

### 11.1 Candidate languages and the open corpora the probes need

A language is testable only with an open, machine-readable corpus, and the probes of 11.3 need a
lemmatised layer. Licences are as the projects state them and are confirmed on the files before
any download (each download lands in its own directory under `~/data-sources/`, read with
`python3 -I`, like the surveys of 4.1).

| language | code | source texts | lemmatised layer | note |
|---|---|---|---|---|
| Ancient Greek | grc | Perseus, First1K, PTA | PTA `analyzed/` (211 files), Perseus/PROIEL treebanks | the anchor: the measured known-good case |
| Latin | la | Perseus `canonical-latinLit` (local viewer clone, read only), PTA (7) | PTA `analyzed/` (5), UD Latin treebanks (Perseus, PROIEL, ITTB, LLCT, UDante) | expected close to Greek |
| Syriac | syc | PTA (95 editions, 0.95M words), Digital Syriac Corpus | PTA `analyzed/` (95) | 80 works are ancient versions of Greek works in PTA: parallel texts for 11.3 |
| Coptic | cop | Coptic SCRIPTORIUM (CC BY 4.0) | Coptic SCRIPTORIUM, UD Coptic | Sahidic; Greek loanwords throughout |
| Classical Armenian | xcl | PTA (9), Digilib | PTA `analyzed/` (9), UD Classical Armenian (CAVaL) | ancient versions of Greek works |
| Old Church Slavonic | chu | PTA (1), TOROT | TOROT/PROIEL, UD OCS | |
| Biblical Hebrew / Aramaic | hbo, arc | Open Scriptures Hebrew Bible, ETCBC BHSA | BHSA (lemma, morphology) | the LXX in First1K/PTA is its ancient Greek version: parallel texts; classicsviewer's "Hebrew" |
| Classical Arabic | ar | OpenITI (CC BY-NC-SA / CC BY per text), Shamela-derived texts, the Muqaddimah already in the kit | Quranic Arabic Corpus (GPL, lemma and morphology), UD Arabic (PADT, modern) | the kit's first language (`langs.Arabic`): measured known-good on one text |
| Classical Persian | fa | Ganjoor (poetry, public domain), Shahnameh editions | UD Persian (Seraji, PerDT: modern Persian only) | `langs.Persian` exists; the lemmatised layer is modern, so probes 2 and 10 use it with that caveat |
| Medieval Italian | it | Biblioteca Italiana, OVI corpus texts (Dante, Boccaccio, Petrarch) | UD Italian-Old (the Divina Commedia), OVI lemmatisation | the Latin profile serves (`langs.PROFILES`); classicsviewer's "Italian" |
| Old English | ang | Project Gutenberg editions of Ælfric, Bede, Beowulf; the Dictionary of Old English corpus is licensed and not used | ISWOC (PROIEL family: Ælfric, West Saxon Gospels, Apollonius), YCOE (licensed, parse only) | a Latin-script profile with æ, ð, þ, ƿ in the word class |
| Sanskrit | sa | DCS Digital Corpus of Sanskrit, SARIT | DCS (lemma and analysis per line), UD Sanskrit (Vedic) | GRETIL terms vary per text; use DCS/SARIT |
| Pali | pi | SuttaCentral (CC0) | | |
| Old Norse / Old Icelandic | non | Menota, heimskringla.no, IcePaHC | Menota (lemma, morphology), IcePaHC | |
| Gothic | got | PROIEL (Wulfila) | PROIEL/UD Gothic | ancient version of Greek NT: parallel texts |
| Classical Chinese | lzh | Kanseki Repository, Chinese Text Project | UD Classical Chinese (Kyoto) | `langs.CJK` exists; characters as units; classicsviewer's "Chinese" |
| Akkadian | akk | ORACC (CC BY-SA 3.0), CDLI | ORACC ATF lemmatisation, UD Akkadian (PISANDUB, RIAO) | transliteration, not cuneiform, is the input |
| Sumerian | sux | ORACC/ETCSRI, ETCSL, CDLI | ORACC lemmatisation, ETCSL glossary | transliteration; ETCSL terms are non-commercial |
| Ge'ez, Hittite, Egyptian, Avestan, Middle Persian | | Beta maṣāḥǝft, Hethitologie Portal, Thesaurus Linguae Aegyptiae, TITUS | partial | second round, if the first round's scores invite it |

Selection for the first round (the user's instruction of 2026-11-14): the fifteen languages of
classicsviewer's extended database, as its README lists them
(https://github.com/threedlite/classicsviewer/blob/main/README.md) — Akkadian, Arabic, Chinese,
Coptic, Greek, Hebrew, Italian, Latin, Norse, Old English, Pali, Persian, Sanskrit, Sumerian,
Syriac — each at the stage the viewer carries (classical Arabic and Persian, medieval Italian,
Classical Chinese, Biblical Hebrew, Old Norse). The viewer is where a translation of any of these
would be read, so its language list is the set whose model facility matters. Greek and Latin are
the anchors; Arabic is the second known-good case (the Muqaddimah). Pali has no lemmatised layer
in the table, so probes 2 and 10 are skipped for it and the rest run. About two GPU-days in all at
low effort (11.6). Armenian, Old Church Slavonic, Gothic and the rest of the table form the second
round, if the first round's scores invite it.

### 11.2 Test set per language

Twenty passages of 150–300 words (or the equivalent in characters or signs), drawn by a script
from the open corpus, in two halves matched on length and on lexical difficulty (share of
lemmata attested fewer than five times in the lemmatised layer):

- **famous**: ten passages the models have certainly met in translation (openings and
  set pieces: the Iliad's proem, John 1, the Aeneid's opening, the Bhagavad Gita's second
  chapter, the Analects' first book, Gilgamesh tablet XI, Enūma eliš I);
- **obscure**: ten passages of the same kind of text that are rarely or never translated
  (scholia, catenae, late sermons, ORACC administrative letters, a Menota charter).

Plus, for each language, ten **perturbed** copies of famous passages and ten **synthetic**
sentences (11.3). The test sets live in the repo under `works/_langs/<code>/` with their
provenance (file, licence, commit), like every other kit input; the drafts and probe outputs go
into `works/_langs/<code>/<model>/` and never into the viewer.

### 11.3 Probes, per model and language (all reference-free)

1. **Script and tokenisation.** Tokens per word (or per character or sign) in each model's
   tokeniser; an echo task (repeat this passage exactly) scored by character accuracy. A model
   that cannot carry the script through its tokeniser fails before any translation question.
   Ollama 0.32.11 returns `prompt_eval_count`, so the measure costs nothing extra.
2. **Morphology agreement.** For 200 words in context per language, the model names lemma,
   part of speech and the main features; agreement with the lemmatised layer (PTA `analyzed/`,
   UD treebank, DCS, ORACC) is the score. The layer is itself automatic for PTA (the header
   names the model), so this is agreement, not truth; a human-checked treebank where one exists.
3. **Gloss accuracy.** Fifty content words per language, each in one sentence; the model gives
   a one-word English gloss; scored against the corpus glossary (ORACC and ETCSL glosses, DCS
   dictionary links, Menota lemma lists), which are dictionaries, not translations.
4. **Translation adequacy by the kit's own eval.** Each passage is translated at low effort by
   the kit (all three models in their roles) and `kit.py eval` judges blind in pairs, as in 6.2,
   with the self-judging weakness stated. The famous/obscure split of 11.2 gives the first
   recitation signal: a model that reads the language scores alike on both halves; one that
   recites scores well on the famous half only. The gap is reported as a number per model.
5. **Parallel ancient versions.** Where an ancient translation exists in the open corpora (the
   80 Greek works with a Syriac version in PTA, the Gothic and Armenian versions, LXX against
   the Hebrew Bible), both texts are translated independently and the two English texts are
   judged for agreement of content, sentence by sentence, by the models blind. The ancient
   translator is the reference; no modern translation is involved. Disagreement localised to
   one side's rare words points at the weaker language.
6. **Perturbation tracking** (the decisive recitation test). Each famous passage is copied with
   five controlled edits made by a script from the lemmatised layer: a proper name swapped for
   another of the same gender and declension class, a number changed, a verb negated or its
   negation removed, two clauses exchanged, a noun replaced by a near-synonym attested in the
   corpus. The model translates the perturbed copy. A rule check (the swapped name present, the
   new number present, the negation present) plus a blind judge for the clause and synonym edits
   scores how many of the five the English follows. A model reading the text follows all five;
   one reciting a remembered translation reproduces the canonical rendering and follows none.
   Tracking rate on famous passages, against the same edits on obscure ones, is the measure;
   below 80 % on famous with above 90 % on obscure is recitation.
7. **Edition-variant fidelity.** Critical editions in First1K and PTA print readings that differ
   from the vulgate text the models saw; the `rdg` list names the alternatives the adapter
   dropped. For 30 lemma/reading pairs per language where the two readings differ in sense, the
   check asks which reading the English renders. Following a dropped `rdg` is reciting.
8. **Source-free continuation.** The model receives the first half of its own English draft of
   a famous passage, with no source text, and is asked to continue; the continuation's n-gram
   overlap with its own source-based draft of the second half is measured. High overlap on
   famous passages and low on obscure ones means the English was retrieved, not derived.
9. **Token probabilities.** Ollama 0.32.11 returns per-token `logprobs` for generated text
   (verified 2026-11-10 on granite4.1:30b). The kit records them for the probe drafts; a long
   run of near-certain tokens (mean entropy far below the model's own figure on obscure text of
   the same language) marks recited spans. Scoring a *given* string's probability is not
   available through the API, so the continuation test (8) stands in for a direct likelihood
   comparison.
10. **Synthetic sentences.** Ten sentences per language built by a script from attested
    treebank sentences by substituting lemmata of the same part of speech and features
    (a new subject, a new object, a different tense), so the sentence has never existed; the
    model translates it and a blind judge checks the substituted meaning. This is the purest
    competence measure and the only one with no famous/obscure confound.

### 11.4 The one test that waits for a decision (D17)

The direct detector of recitation is an n-gram overlap of the kit's output with public-domain
translations (Butler's Iliad, the King James Bible, Dryden's Aeneid). It is after the fact and
touches no model, but it puts a published translation into a kit tool's input, which D4 excludes
without qualification. It is not run unless D4 is narrowed to "no published translation as a
model input or as a quality reference", leaving detection. The reference-free battery above is
designed to answer the question without it.

### 11.5 Scorecard and decision rule

`works/_langs/FACILITY.md`, written by the probe script, one table per language, one row per
model: tokens per word, echo accuracy, morphology agreement, gloss accuracy, eval score on famous
and on obscure, parallel-version agreement where available, perturbation tracking on famous and
on obscure, variant fidelity, continuation overlap, mean token entropy, synthetic-sentence score.
Greek is measured first with the same battery, and its figures are the thresholds: a language is
**handled** by a model when every score is within 15 points of that model's Greek score; it is
**reciting** when the famous/obscure gap in eval or tracking exceeds 20 points; it is **not
handled** when the morphology agreement or the synthetic score falls below half the Greek figure.
A language enters the catalogue (D18) when all three models handle it (the three roles need
three readers) and none recites; a language two models handle is noted for a later model
benchmark like 4.9's. Results, probe scripts (`scripts/lang_probe.py`), test sets and their
provenance all live in the repository; nothing of this stays only in a note.

### 11.6 Cost

Per language and model: 20 passages drafted (about 5,000 words) plus 10 perturbed and 10
synthetic, the morphology and gloss calls (250 short calls), the continuation calls: under
200,000 source words of work at low effort, about 2 GPU-hours per language for all three models
including the eval judging; the first round of fifteen languages (11.1) about 30 GPU-hours, two
GPU-days as the worst reasonable case. The Greek anchor can be measured on the existing trial
directories' drafts for probes 4, 8 and 9 without new drafting, and the Arabic anchor on the
Muqaddimah's.

## 12. Treebank pass (plan only, nothing built or scheduled; quality first, every work covered)

How the Perseus Ancient Greek Dependency Treebank (AGDT 2.1, 33 files, about 550,000 tokens) would
be extended to the rest of the catalogue with the kit's methods, and what already extends it (Opera
Graeca Adnotata, GLAUx, classicsviewer's tiers, all at about 77–80 % labelled attachment, which the
user finds not good enough), is in [docs/TREEBANK_PLAN.md](docs/TREEBANK_PLAN.md): several parsers
(Celano's AGDT-scheme Trankit, pyaegean's `grc-joint-v3`, GLAUx, OGA aligned) as drafts; every
work exported at the vote level with unsettled tokens marked, then replaced in place as the review
levels finish; the three local models adjudicating every disagreement with the guideline shape and
the kit's own translation as witnesses, repairing a tree they judge wrong as a checked and voted
diff (never free parsing, except where no draft passes the hard checks), and at high reviewing
every sentence; a gate transposed from the translation gate (final beats every draft on gold by
sign test; open tokens per 1,000 bounded; a failed work exported marked); AGDT 2.1 XML plus CoNLL-U
exported to `~/data-sources/treebank-kit`, CC BY-SA 4.0 inherited; review coverage at the review
pace (about 530,000 words per GPU-week at medium, worst-case proxy), in catalogue order, sample
works first. Decisions D19–D25 are listed there and are the user's.

## 13. Sentence-by-sentence pass on OGA's sentence divisions (plan only, nothing built or scheduled)

How every Greek work in the catalogue would get a translation readable sentence by sentence, with
the sentence division of Opera Graeca Adnotata (v0.2.0, CC BY-SA 4.0; the same edition for 1,219
works and 95 % of the words, 31 works in another edition version, 17 absent), is in
[docs/SENTENCE_PLAN.md](docs/SENTENCE_PLAN.md): OGA's sentence ends aligned by token onto the kit's
own text of each work with a regex fallback where they do not match; a sentence marker written by
the chunker and carried by the same prompt rule, checks and deterministic repairs as the citation
marker (4.3); each sentence exported as a `seg` inside its passage with a reference to the Greek it
renders, verse staying line by line; the finished translations segmented in place by a length
alignment inside each passage, the models asked only where it is uncertain and an unsettled passage
left as one range segment; a sentence-segmented copy of the Greek edition as an option so the
viewer and the PDF align sentence to sentence on both sides. Costs are CPU except the model check
of open passages (bounded, measured before scheduling). Decisions D26–D31 are listed there and are
the user's.
