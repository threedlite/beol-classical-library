# Plan: extending the Ancient Greek Dependency Treebank to the rest of the catalogue

Status: a plan, not built. Nothing here runs, and nothing is scheduled before the translation
deadline (2026-11-20) unless the user says so. It describes what exists today (measured or quoted,
with the source named), what the kit would add, how the kit's methods carry over, what it would
cost, and the decisions only the user can take. Written so that someone else can start from it
with the same or newer models.

**The goal is quality, and every work is covered** (the user, 2026-11-17: the GLAUx trees are not
good; and every work must be covered). The
automatic extension of the treebank to the whole open Greek corpus already exists twice (Opera
Graeca Adnotata and GLAUx, both CC BY-SA 4.0, both on the AGDT scheme), and the user's own viewer
(classicsviewer) already consumes both plus a Stanza fallback. Their quality is the problem: about
77–80 % labelled attachment on the AGDT scheme by their own figures, and the viewer's notes record
the kind of error (long-range coordination misattached, lemma conflicts across editions). A third
parser-only layer would be more of the same. What does not exist is a treebank built the way the
kit builds translations: on our pinned editions, offline, reproducible with other models, several
annotators as *drafts*, the local models adjudicating every disagreement and reviewing every
sentence, a quality gate measured against gold with a sign test, quarantine instead of silent
fallback, and a provenance header on every file. A single parser's output is a draft, kept for the
record, never exported on its own. **Every work is exported at the vote level** (all drafts voting,
hard checks applied, every unsettled token marked), which already beats any single parser, and is
then **replaced in place** as the review levels finish, work by work in catalogue order, exactly as
the translation labels `kit-eng1`, `-medium`, `-high` replace one another. Coverage is complete
from the first pass; quality rises at the pace the review stage allows. Where the models judge a
tree wrong they may propose a corrected one (section 4a), under hard checks and a vote, never
unchecked. It is a `treebank` pass beside the translation passes, sharing the catalogue, the
adapter, the chunks, the queue, the estimates and the export path.

---

## 1. What the Perseus treebank is

The Ancient Greek Dependency Treebank (AGDT), release 2.1, lives in
https://github.com/PerseusDL/treebank_data under `v2.1/Greek/` (`README.MD`, `TAGSETS.xml`,
`texts/`). Licence: CC BY-SA 3.0 US (the repository README). Contents as the release README lists
them: 15 authors, 32 works, in 33 files; about 550,000 tokens by a secondary count (the arXiv
valency-lexicon paper cites 548,782 tokens; count the files to confirm). The works: Aesop (Fables
1.1–1.50), Aeschylus (all seven plays), Athenaeus 12–13, Diodorus 11, Herodotus 1, Hesiod (three
poems), Homer (both epics), Lysias 1, 14, 15, 23, Plato *Euthyphro*, Plutarch *Alcibiades* and
*Lycurgus*, Polybius 1, Pseudo-Apollodorus 1.1.1–1.4.1, the *Hymn to Demeter*, Sophocles (five
plays), Thucydides 1.

**File naming.** `<urn without namespace>.tb.xml`, e.g. `tlg0059.tlg001.perseus-grc1.tb.xml`; a
partial text carries its range, `tlg0008.tlg001.perseus-grc1.12.tb.xml`,
`tlg0548.tlg001.perseus-grc1.1.1.1-1.4.1.tb.xml`. The edition is the Perseus `canonical-greekLit`
edition, named in the URN, so the treebank's `cite` attributes resolve in the same CTS scheme the
kit already uses.

**Format** (read from `tlg0059.tlg001.perseus-grc1.tb.xml`, 426 sentences, 6,349 words):

```xml
<treebank version="2.1" xml:lang="grc" cts="urn:cts:greekLit:tlg0059.tlg001.perseus-grc1.tb">
  <header> … <annotationScheme>Guidelines for the syntactic annotation of the Ancient Greek dependency treebank 1.1</annotationScheme>
    <fileDesc><editionStmt><respStmt>…</respStmt></editionStmt><biblStruct>…</biblStruct></fileDesc>
    <encodingDesc xml:space="preserve">…</encodingDesc> …</header>
  <body>
    <sentence subdoc="1" id="2857962" document_id="urn:cts:greekLit:tlg0059.tlg001.perseus-grc1">
      <annotator>celano</annotator>
      <word id="1" form="οὐ" lemma="οὐ" postag="d--------" head="10" relation="AuxZ" cite="urn:cts:greekLit:tlg0059.tlg001:1"/>
      <word id="7" form="δίκη" lemma="δίκη" postag="n-s---fn-" head="10" relation="SBJ" cite="…:1"/>
      <word id="10" form="τυγχάνει" lemma="τυγχάνω" postag="v3spia---" head="0" relation="PRED" cite="…:1"/>
      …
```

One `word` per token with `form`, `lemma`, a nine-position `postag` (part of speech, person,
number, tense, mood, voice, gender, case, degree; `-` for not applicable; `u--------` for
punctuation), `head` (the id of the governing word, `0` for the root), `relation` (the Prague-style
analytical function: PRED, SBJ, OBJ, ATR, ADV, PNOM, OCOMP, ATV/AtvV, APOS, COORD, ExD, AuxP, AuxC,
AuxZ, AuxY, AuxX, AuxK, …, with `_CO` and `_AP` suffixes for members of coordination and
apposition), `cite` (the passage). Elliptical nodes carry `artificial="elliptic"` and an
`insertion_id`. `TAGSETS.xml` is the vocabulary; two guideline documents apply (GSAAGDT 1.1 and
GAGDT 2.0, the latter stricter, each file naming its own). Annotation was manual with automatic
consistency corrections; morphology was pre-tagged with Morpheus.

**The treebank family on the same scheme** (the training data every current AGDT-scheme parser
uses; licences to be confirmed on the files before any download, each landing in its own directory
under `~/data-sources/`, read with `python3 -I`):

| resource | tokens | licence | URL |
|---|---|---|---|
| AGDT 2.1 (Perseus) | ~550,000 | CC BY-SA 3.0 US | https://github.com/PerseusDL/treebank_data |
| Gorman trees (Vanessa Gorman: oratory, history, Lucian, Athenaeus, …) | to count on the files | to confirm | https://github.com/vgorman1/Greek-Dependency-Trees |
| Pedalion trees (Leuven) | | to confirm | https://github.com/perseids-publications/pedalion-trees |
| Harrington trees, Aphthonius *Progymnasmata* (GLAUx README names them) | small | to confirm | via https://github.com/alekkeersmaekers/glaux |
| **AGDT-scheme total used by Celano (2025)** | **1,260,863 after normalisation** (1,277,310 before) | | Table 1 of the paper |

Universal Dependencies carries two Ancient Greek treebanks converted from these: UD Ancient Greek
Perseus (a conversion of selected AGDT passages, 13,919 sentences, ~203,000 tokens) and UD Ancient
Greek PROIEL (~213,000 tokens, a different native scheme). Both are **CC BY-NC-SA**: usable to
evaluate, never as an input to anything the kit publishes (section 7).

## 2. What already extends it

The whole open corpus has been parsed automatically twice, and the user's viewer already uses both.

| | Opera Graeca Adnotata (OGA) v0.2.0 | GLAUx | classicsviewer (the user's viewer) | PTA `analyzed/` |
|---|---|---|---|---|
| what | 1,999 texts, 40,105,221 tokens; seven layers (tokens, sentences, lemma, morphology, head, relation, CTS); experimental IPA | ~20 M tokens, 8th c. BC–4th c. AD; lemma, morphology, syntax, animacy, word sense; parts manual | lemma, morphology and interlinear dependency trees for ~2,048 Greek works, built from the tiers at right | 211 Greek files tokenised and lemmatised with UD part of speech and morphology by the PTA's own pipeline |
| sources | canonical-greekLit, First1KGreek, PatristicTextArchive, each pinned to a release: **our three corpora** | Perseus, First1KGreek, Wikisource, other sites; `metadata.txt` gives source and licence per text | tier 1 Perseus treebank (gold), tier 2 GLAUx (licence-filtered loader), tier 3 Wiktionary (4.7 M forms), fallback Stanza `perseus_nocharlm` via CLTK 2.4.0; OGA lemmas inserted at assembly | PTA editions |
| scheme | AGDT (COMBO/Trankit parser trained on >1.2 M AGDT-scheme tokens) | AGDT 2.0 syntax, AGDT morphology tag set | AGDT where a treebank covers the work, UD from Stanza otherwise | UD |
| format | PAULA / LAULA standoff XML; ANNIS 4 for queries; one 8.6 GB zip (Zenodo 10.5281/zenodo.14206061) | `<treebank version="2">` XML per work, `xml/0059-001.xml` (TLG author-work number), `word` with `lemma postag head relation` plus `speaker`, `div_*` citation attributes, `animacy`, `sense`; NFD | SQLite tables `words`, `lemma_map`, `morphology`; interlinear XML per work | TEI `w` elements with `norm` and analysis attributes |
| reported accuracy | POS 96.41, XPOS 91.90, Feats 94.77, UAS 82.60, LAS 77.10, lemma 91.41 (Celano 2025, Table 3, AGDT-scheme held-out) | morphology 97.2 %, lemma 98.8 %, syntax ~80 % (README, "rough guide") | not measured as a whole; Stanza trees misattach long-distance coordination (viewer note of 2025-01-20); 14.4 % of 336,130 OGA lemma entries conflict with other sources, 280,240 kept after majority vote (viewer note) | not stated |
| licence | CC BY-SA 4.0 | CC BY-SA 4.0 generally; per-text exceptions in `metadata.txt` (some CC BY-NC) | per source | CC BY-SA 4.0 |

The local Scaife viewer (`scaife-local`) shows no treebank. It has Morpheus in-cluster (form →
lemma and morphology on demand; not an input to this plan, the user's decision) and a dictionary
app; a treebank file is not something it reads.
The consumer of a treebank file today is classicsviewer's tier-1 loader, which reads Perseus
treebank XML by work. A file in the AGDT 2.1 layout and naming is therefore a drop-in for the
viewer; nothing in the viewer has to change for the viewer to use it, and its licence filter
already handles CC BY-SA sources.

What this means for the plan: **a parser-only pass adds nothing OGA does not already give**, and
its quality is the quality the user finds wanting. The value the kit can add is the same it adds to
translation: several drafts, adjudication of every disagreement, review of every sentence, a gate
measured on gold, and provenance. OGA and GLAUx become **drafts** where they cover a work (two more
opinions, aligned to our tokens), never the product and never a fallback: a sentence the review
cannot settle stays marked open in the export rather than taking the strongest draft's guess.

Where the quality can come from, each a lever the pilot measures on gold before it earns a place
(section 6), in the order of expected gain:

1. **Diverse drafts.** Parsers trained on different data and architectures (an AGDT-native Trankit,
   pyaegean's GreBerta joint model, GLAUx's pipeline, OGA's output) err differently; token-level
   voting over diverse parsers typically gains a few LAS points over the best single one, and the
   disagreement set it produces is where nearly all the remaining errors live.
2. **Adjudication by the local models with the guideline shape in hand.** An attachment or relation
   choice between two candidates is a question a strong reader of Greek can answer with the
   sentence and the guideline rule for that relation in front of it; the three models answer
   independently and a 3/3 agreement is adopted. This is the translation's review stage with a
   closed answer set, which is easier than free review.
3. **The kit's own translation as a witness.** For a work the kit has translated, the English of
   the sentence (the kit's, so no licence problem) encodes a reading of who does what to whom: an
   attachment the translation contradicts is a disagreement even when every parser agrees. The
   judge sees the Greek, the candidates and the kit's English, never a published translation (D4).
4. **Morphology as an attested-or-voted constraint.** Morpheus is not used (the user, 2026-11-17).
   The admissible lemma and postag pairs for a form are those the gold treebanks attest for it
   (a lexicon the pilot builds from the 1.26 M AGDT-scheme tokens: form → the set of lemma and
   postag pairs seen, with counts; a data file derived from the inputs, not code) plus those any
   draft produced. A pair outside that set is a disagreement before any model is asked, and a model
   may propose one only with the attested pattern it follows named, subject to the 3/3 vote.
   GLAUx and OGA report 97–99 % on morphology and lemma, so the gain is on the tail, but the
   lexicon is cheap, deterministic and reproducible from the same inputs.
   **Extension to unattested forms, to be measured:** pyaegean's inflection synthesis and lexicon
   registries (LSJ and Middle Liddell entries, CC BY-SA 4.0) can generate the paradigm of every
   lemma in the lexicon, giving a form → analyses table of the kind Morpheus is underneath. Its
   recall is unknown; the pilot measures it as the share of gold-attested lemma and postag pairs
   the synthesised table contains, by period and genre (late and dialectal forms are where such
   tables fail), and the table joins the admissible set only where that recall is high. pyaegean's
   neural analysis of a token is a separate thing: one contextual answer, a draft like the others,
   not an enumeration of what the form admits.
5. **Full review at high.** Every sentence, settled ones included, read by the three models with
   the question "is anything wrong here", then a second round on what changed: the translation's
   `final` beating every draft is the analogue, and the sign test is the measure.
6. **Fine-tuning a parser on the full 1.26 M-token AGDT-scheme set with the best encoder**, and a
   second round with the gated output as silver data, is a lever too, but it is what Celano and
   pyaegean already did and its ceiling is their numbers; it is listed last and the pilot tries it
   only if the levers above leave a measured gap to the gate.

## 3. The annotators available

Every tool below runs locally. Scores are the tools' own, each on its own test data; the
AGDT-scheme cross-validation of Celano and the UD Perseus test fold of pyaegean are **not
comparable** (different label sets, and the UD data is less than half the size; Celano's own Table
2 shows the same Trankit at LAS 78.56 on UD Perseus and 76.67 on the AGDT data).

| annotator | scheme out | lemma | trained on | reported scores | runtime | licence | notes |
|---|---|---|---|---|---|---|---|
| **pyaegean** `grc-joint-v3` (https://github.com/ryanpavlicek/pyaegean, v0.61.0 beta, 2026-10-11) | UD-family (UPOS, UFeats, dependency labels), "treebank-specific" XPOS; CoNLL-U out | yes (edit-script head) | AGDT + Gorman + Pedalion, ~1.41 M tokens, leakage-audited against UD Perseus dev/test | UD Perseus test: UPOS 97.02, XPOS 93.47, UFeats 96.03, lemma 94.27, UAS 90.24, LAS 85.65 (95 % CI 84.94–86.29); PROIEL out of domain LAS 63.50; tragedy (735 tokens) LAS 73.33; PapyGreek LAS 79.57 | onnxruntime ≥ 1.23, no PyTorch; int8 bundle 173 MB; **66–73 words/s measured on this host's CPU** (int8, 24 threads), ~300 words/s fp32 (`grc-joint-v2`, 518 MB); CUDA provider untested here; installed in `~/.venvs/pyaegean`, run by `scripts/parse_with_pyaegean.py` | code Apache-2.0; **model CC BY-SA 4.0** (ShareAlike inherited from training data) | one GreBerta encoder, biaffine parser, Chu-Liu/Edmonds single root; known defect: bare apposition labelled `cc` (old conversion); test fold is prose only; Python ≥ 3.10; `greek.load_work("tlg0012.tlg001")` fetches Perseus/First1K texts (we use our own adapter instead); confidence records per token (ECE, Brier) and `review_recommended` flags |
| **Celano's OGA models**: `morphosyntactic_parser_for_oga` (Trankit fine-tune), `lemmatizer_for_oga` (GreTa), `ellipsis_Ancient_Greek` (adds AGDT elliptical nodes), `combo_for_ancient_greek` (the v0.1.0 parser) at https://git.informatik.uni-leipzig.de/celano/ | **AGDT** (postag, relations, `[0]`-style elliptical nodes) | GreTa 91.41 | the 1.26 M-token AGDT-scheme set (Table 1) | POS 96.41, XPOS 91.90, Feats 94.77, AllTags 91.56, UAS 82.60, LAS 77.10 (Table 3) | PyTorch, GPU | to confirm on the repositories | the only released parser that emits the AGDT scheme directly; what OGA is made of, so running it on our editions reproduces OGA without the alignment problem |
| **GLAUx** pipeline (`glaux-nlp`) | AGDT 2.0 | yes | AGDT, PROIEL, Pedalion, Gorman, Harrington, Aphthonius | morphology 97.2, lemma 98.8, syntax ~80 (README) | transformer; details in the code repository | to confirm | PROIEL is in its training data: a PROIEL-trained voter is fine as long as PROIEL *data* is not an input |
| Stanza `grc_perseus` / odyCy / greCy (spaCy) | UD | yes | UD Perseus (and PROIEL for the joint models) | odyCy joint on UD Perseus: UAS 78.80, LAS 73.09; Stanza 78.69/71.82 | PyTorch/spaCy, GPU | models trained on CC BY-NC-SA data: see section 7 | what classicsviewer falls back to today; weakest voters |

The three local LLMs (gemma4:31b, granite4.1:30b, muse-glimmer) are not parsers. They are the
**reviewers and judges**, as in translation: given a sentence and two or more candidate analyses
of a token, they choose and justify; they never produce a tree from nothing in the gated path.

## 4. The treebank pass: the kit's methods carried over

Everything below mirrors the translation pass and reuses its code paths; what is new is named.

**Stages per work** (`kit.py treebank --work …`, a new command beside `all`; each stage resumable
and cached like the rest):

1. **fetch, chunk** — unchanged. The treebank pass works on the same `chunks.json` as the
   translation, so every token has the chunk's `source` URN and `refs`, which become the `cite`
   attribute. The language profile's sentence ends (`langs.Greek`) give the sentence split; a
   sentence is never cut at a chunk boundary (chunks end on sentence ends already).
2. **tokenise** — new, but a shape rule, not a model: the AGDT tokenisation conventions (elision
   keeps the apostrophe on the token; crasis is one token; `οὐδέ`/`εἴτε` are split in Celano's
   normalisation and not in AGDT 2.1 — the pass follows AGDT 2.1 and records the choice in the
   header; punctuation is a token with `postag="u--------"`). Shapes and their counts go in the
   docstring after a survey of the 33 gold files, as every rule in `sources.py` does.
3. **annotate** — each enabled annotator runs over the work and writes one CoNLL-U-like record per
   sentence into `tb/<annotator>/`. Annotators are adapters behind one interface (`tokens in →
   lemma, postag, head, relation, confidence out`), so a newer model is a new adapter and a config
   line, never a code change elsewhere. UD output (pyaegean, Stanza) is mapped to AGDT with a
   deterministic table (UD Perseus was derived from AGDT by conversion, so the reverse table is
   well defined for most labels; the ones that are not — `cc`/`conj` versus COORD with `_CO`
   members, `obl` versus ADV/AuxP structures, `nmod` versus ATR — are listed, and a token whose
   mapping is ambiguous is a disagreement, never a guess). Where OGA or GLAUx covers the work,
   their annotation is aligned to our tokens (form match after NFC normalisation, within a
   window, like the viewer's proposal; an unmatched token simply has one voter fewer) and counts
   as a voter.
4. **agree** — per token and per field (lemma, postag, head, relation): the number of voters that
   agree, like the "reviewer agreement" of the translation quality report. A sentence is
   *settled* when every field of every token has full agreement; otherwise it is *open*.
5. **review** — the local models adjudicate the open tokens only: the sentence, the candidates
   with each voter's confidence, the AGDT guideline shape for the relation at issue, and the
   question "which analysis, and why", one call per model per open sentence, parallel on the
   GPU as `eval` is today. A choice all three models make is adopted; a split is kept open and
   the file records it (section 5). The models see Greek and the candidates only: no translation,
   no dictionary gloss, nothing under a non-commercial licence (section 7).
6. **check** — hard checks, the analogue of the translation's AUTOMATIC lines: one root per
   sentence, no cycles, every `head` an existing id, `postag` nine positions from `TAGSETS.xml`,
   `relation` from the vocabulary, every lemma and postag pair attested for the form in the gold
   lexicon or produced by a draft (lever 4) or else marked open, elliptical nodes only where the guidelines allow them (added
   by Celano's ellipsis model when it is enabled; otherwise none, and the header says so).
7. **report, gate** — `TREEBANK_REPORT.md` with the agreement counts by level (written with zeros,
   never missing), open tokens per 1,000, hard-check failures by sentence, and, where gold
   exists, the scores of section 6. The gate decides `trial` versus `done`, as `runqueue.gate`
   does; a failure is recorded and the work is exported anyway with its marks (`on_gate_fail:
   export`, as for translation), because coverage is required; the header never states the
   verdict, the report and the queue state do (D24).
8. **export** — section 5.

**Effort levels.** A single parser's tree is never exported on its own; the lowest exported level
is the vote over all drafts, so that every work is covered at once and no exported tree is worse
than the best parser's.

| level | drafts | review | exported | what it is |
|---|---|---|---|---|
| draft (internal) | every enabled parser; OGA and GLAUx aligned where present | none | never on its own | kept in `tb/<annotator>/` for the record and the gold comparison |
| low | all drafts voting per token, the attested-or-voted morphology constraint, the hard checks | none; every token without full agreement is marked open with its alternatives | yes, every work, label `kit-tb1` | the coverage pass: beats any single parser by the vote alone (measured, section 6), and says where it is unsure |
| medium | all drafts | the three models adjudicate every open token, with the guideline shape and, where it exists, the kit's translation; a model that judges the whole tree wrong may propose a repair (4a); a split stays open and is marked | yes, replaces `kit-tb1` with `kit-tb1-medium` | the first review level |
| high | medium + the ellipsis model | medium, then a full review of every sentence (settled ones too) by the three models, then a second round on what changed | yes, replaces in place as `kit-tb1-high` | the best the process can do without a human annotator |

The catalogue order (3.3 of the plan) decides which works get medium and then high as GPU time
allows; the sample works go first because their translations exist for lever 3 and because their
treebank quality can be compared with their translations' quality.

### 4a. When a model judges the tree wrong: repair, not free parsing

The question "can the model come up with a tree itself" has a measured answer in the literature and
a design answer here. Measured: every published Ancient Greek parsing result in section 3 comes from a
parser fine-tuned on treebanks; no generative model prompted to parse from nothing has a reported
score near them, and the pilot's step 5 measures our three models on the clean gold exactly so
that this is a number and not an assumption. A free-form tree is also the hardest output to
validate. Design: the model is never asked to parse from nothing in the gated path; it
is asked to **repair**, which is a much smaller problem and one the kit can check.

1. **The unit of repair is a sentence with its current best tree** (the vote's) and the tokens the
   vote left open. The model receives the Greek, the tree as a numbered list of `token → head
   (relation)`, the guideline shape for the relations in question, the admissible lemma and postag
   pairs for the open tokens (lever 4), and, where it exists, the kit's translation. It is asked whether the tree
   is right and, if not, to output the **changed lines only**: `token id → new head id (new
   relation)`, optionally a new lemma or postag from the admissible set. It may change any token,
   not only the open ones, so a tree every parser got wrong the same way can still be fixed.
2. **The repair is a candidate, not a result.** It passes the hard checks first (one root, no
   cycle, heads exist, relation in the vocabulary, postag admissible), or it is discarded and
   logged. Then the other two models judge the repaired tree against the original, blind to who
   proposed it, with the same material. Adopted at 3/3 (proposer plus two judges); at 2/3 the
   sentence stays open with both trees recorded; a repair no judge prefers is dropped.
3. **A full re-parse by a model is allowed in one case only:** no draft produced a tree that passes
   the hard checks (every parser cycled or multi-rooted the sentence, which happens on long or
   corrupt sentences). Then each of the three models produces a complete tree in the same
   numbered-list format, the hard checks filter, and the vote and judging above apply; a sentence
   with no surviving tree is exported with every token marked open and `head="0"`, which is what
   the gold does for a sentence it cannot analyse. The report counts these.
4. **Everything above is measured on gold before it is trusted** (pilot step 5): LAS before and
   after repair on the clean gold sentences, broken down by whether the repaired token was open or
   settled, and by relation. A repair mode that lowers LAS on gold is switched off by config and
   the file says so; the kit never assumes a model's judgement helps.
5. **Rules.** The prompt carries guideline shapes (what a PRED, SBJ, ATR, AuxP, COORD look like, from
   the published guidelines) and never an answer for a specific sentence; the output format is a
   diff the hard checks can parse; a repair that mentions a token outside the sentence fails. The
   three models keep their roles: no model judges its own repair.

**Rules in force, unchanged.** Process-only changes: never an edit to a tree, a lemma or a file;
a wrong analysis is fixed by a generic rule or a better voter and the work is re-run. Rules are
shapes with corpus counts in the docstring, never a work's name or a passage. No copyrighted or
non-commercial input anywhere (section 7). Offline production mode. The queue starts nothing that
would overrun the deadline at the queue's worst-case pace (the slowest of the measured average, the planning pace and the slowest finished run at that level). Quarantine with the reason
listed, never a silent fallback to a weaker voter: a work one voter cannot parse runs with the
rest and the report says which voter was missing. Nothing is committed by the kit.

**Queue.** `runqueue.py` gains a `treebank` pass with its own planning pace, estimate rows, and
`SAMPLES.md`/`QUEUE.md` lines, in the same catalogue order (3.3 of the plan). The draft stage can
run on the CPU beside a GPU translation batch where the parser is a CPU one; the review stages
queue on the GPU like any other batch and are what sets the pace.

## 5. Output: format, provenance, destination

**Primary format: AGDT 2.1 XML**, one file per work, named as the Perseus files are with the kit's
own edition label: `tlg0081.tlg013.1st1K-grc1.kit-tb1.tb.xml` (the URN of the edition parsed, plus
`kit-tb1`; `-medium`/`-high` suffixes like the translation labels). `treebank/@cts` is the URN;
`header` carries the kit's `respStmt` block (which models and annotators, with versions and the
model digests; which guideline shape; the tokenisation choice; the pass level), `biblStruct` from
the edition's TEI header, and a `note` with the agreement summary. Every `word` has `form`,
`lemma`, `postag`, `head`, `relation`, `cite` (from the chunk's refs). An open token keeps the
adopted analysis in the standard attributes and the alternatives in an `alt` attribute
(`lemma|postag|head|relation` of each disagreeing voter) with `agreement="2/5"`, so a viewer that
reads only the standard attributes sees a valid treebank and a tool that wants the uncertainty
has it. The header, like the TEI header of the translations, **never states the gate verdict**
(that lives in `TREEBANK_REPORT.md` and the queue state).

**Secondary format: CoNLL-U** (`tb/<work>.conllu`), the UD columns with the AGDT postag in XPOS,
the AGDT relation in MISC (`AGDT=SBJ`) and the UD relation in DEPREL where the mapping is
unambiguous, `_` otherwise. This is what pyaegean, Stanza and the UD tools read, and the
interchange format for anyone who wants to retrain on the kit's output (which the CC BY-SA chain
permits).

**Side products.** A lemma table per work (`tb/lemmas.tsv`: form, lemma, postag, count) that the
kit's glossary (plan 4.2, where "a lemma table from OGA" is listed as optional) reads when present,
so the Greek term matcher stops guessing stems. Later, when a translation of the work exists: a
token-to-translation alignment produced by the same review stage (the models given the tree and
the kit's English, asked which English words render which Greek token), which is what
classicsviewer's interlinear glosses are; this is a third phase and its own plan.

**Destination.** Every work is exported at low (the vote) and replaced in place as medium and high
finish; a single draft is never exported. `kit.py export --tb --into ~/data-sources/treebank-kit`
writes the AGDT layout
(`v2.1/Greek/texts/<name>.tb.xml` plus a `README.MD` the exporter generates with the sources,
licences and counts) — a new corpus directory beside the others, never into `treebank_data` or any
clone the kit does not own. classicsviewer reads it as a tier between the Perseus gold and GLAUx
(its loader keys files by work; the viewer's own `GLAUX_INTEGRATION_PROPOSAL.md` describes the
alignment and licence filter it applies). The Scaife viewer has nothing to show it in; a
treebank view there would be viewer work, not kit work.

## 6. Evaluation and the gate

**Gold.** The 33 AGDT 2.1 files are the only gold on our editions and the kit never parses them
"for real": they are the test. But every AGDT-scheme voter trained on them, so a score on them is
an in-training upper bound for those voters, as pyaegean's benchmark page says of its own baseline.
The clean subset is the set of AGDT sentences that the UD Perseus dev and test folds identify
(2,443 sentences), which pyaegean's audit excludes from training by form-sequence identity. The
sentences themselves come from `treebank_data` (CC BY-SA), the fold membership from UD (its
licence covers the conversion, which the kit does not use; the kit uses only the list of which
sentences are held out — to confirm with the UD licence terms before use; if in doubt, hold out
whole gold works instead and accept that only pyaegean is clean on them). For Celano's and GLAUx's
models no held-out gold exists on our side; their scores on gold are labelled "in training" in
every report, and the gate is defined so this does not matter (next paragraph).

**The gate is the translation gate transposed**, with the same statistics module:

1. the *final* (voting plus review) beats *every single voter* on the clean gold sentences, token
   by token on LAS and on lemma accuracy, sign test p < 0.05 with more wins than losses — this is
   "final beats every draft"; it is fair to in-training voters because beating a voter on its own
   training data is harder, not easier;
2. open tokens after review (no three-way LLM agreement) at most a threshold per 1,000 tokens,
   fixed in `queue.json` after the pilot, as `open_33_per_1000_words` is; a missing count fails
   the gate;
3. hard-check failures: zero sentences without a single root or with a cycle; the rest reported,
   not gated (the same design point as the translation's AUTOMATIC lines, open for the user).

Scored with the CoNLL 2018 evaluator (the one every paper above uses), vendored by exact version
with its hash recorded, so the kit's numbers are comparable with the tools' own.

**What is not measurable here.** Agreement with a human annotator on works with no gold. The kit
reports agreement between voters and after review; it never calls that accuracy. A sample for an
expert to check is produced the way the translation's `--sample 8` is, but the checking is the
user's.

## 7. Inputs and licences

- **Inputs allowed:** the editions at their recorded commits (as for translation); the AGDT-scheme
  treebanks and models whose licence is CC BY, CC BY-SA or more permissive, each confirmed on the
  file before download and listed in `works/_greek/INPUTS.md` with URL, commit or DOI, licence and
  hash; OGA (CC BY-SA 4.0); GLAUx texts the `metadata.txt` marks CC BY-SA or public domain (its
  NC entries excluded by the same filter the viewer applies); pyaegean's model (CC BY-SA 4.0).
- **Never an input, in any role:** the UD Perseus and PROIEL treebanks (CC BY-NC-SA), published
  translations (D4), dictionaries under NC terms. A *model trained on* NC data (Stanza, odyCy)
  is a licence question the user decides (D19 below); until then it is not a voter in the exported
  path, only a comparison row in the report.
- **Output licence:** CC BY-SA 4.0, inherited; the generated `README.MD` and every file header
  name the attribution chain (Perseus AGDT, Gorman, Pedalion, GLAUx, OGA, pyaegean, the models).
- The kit reads downloads with `python3 -I` and keeps each in its own directory (the standing
  rule); the model files are fetched once in development mode, their digests recorded, and
  production mode runs offline with them.

## 8. Cost, worst reasonable case

The catalogue (`works/_greek/candidates.tsv`, 2026-11-17): 1,267 works, 26,350,461 Greek words
(1,041 trial 24.1 M, 84 quarantine 1.1 M, 142 deferred 1.15 M). At 15–25 words a sentence that is
1–2 million sentences. GPU: RTX 5090, 32 GB.

| stage | what runs | pace used | whole catalogue | the 9-work sample (~110,000 words) |
|---|---|---|---|---|
| drafts, pyaegean int8 on CPU | one parser | **70 words/s measured** here (24 cores, beside the GPU queue) | 105 h (4.4 days), no GPU | 26 min |
| drafts, pyaegean fp32 on CPU | one parser | 300 words/s (its figure; not measured here) | 24 h, no GPU | 6 min |
| drafts, Trankit on GPU | one parser | **not measured**; the pilot measures it | hours to a few days | minutes |
| medium | all drafts + the three models on every open sentence | the translation's measured medium pace, 3,164 words/h, as the worst case (every sentence reviewed by three models) | 8,300 h; with review only on open sentences (say 30–50 %) still months | 35 h worst case; 12–18 h with review on open sentences only |
| high | medium + ellipsis + full review twice | ≥ 2 × medium | not feasible | ~70 h |

Coverage of every work at low (the vote) is the parsers' time: days at most, and it can run on the
CPU beside the translation queue if the parsers chosen are CPU ones. Quality beyond the vote is the
review pace, and that is the whole cost: at the worst-case pace one GPU-week of review covers about
530,000 words at medium and about 250,000 at high, so the whole catalogue at medium is of the order
of a GPU-year at that pace. The pace in the table is a proxy from translation (three full drafts, a
review and a synthesis per chunk); a per-sentence adjudication call is a fraction of that work, and
only open sentences are called at medium, so the real figure should be several times better. The
first thing the pilot measures is the real review pace; until then the plan promises coverage at
low for every work and quality rising in catalogue order, not a date for medium everywhere. Disk: OGA's zip is 8.6 GB (21 GB unpacked with ANNIS); GLAUx's XML about 2 GB;
our output about the size of the gold files per token (Euthyphro: 916 KB for 6,349 words → ~4 GB
for the catalogue).

## 9. Pilot, in order (development mode; nothing of this is built)

1. **Survey the gold.** A script over the 33 files: tokenisation shapes and their counts
   (elision, crasis, punctuation, elliptical nodes), the postag and relation vocabularies, sentence
   lengths. The counts become the docstrings of the tokeniser rules and the hard checks.
2. **Install and measure the annotators**, each in its own venv, offline after the first fetch.
   Done for pyaegean: `~/.venvs/pyaegean` (v0.61.0, onnxruntime 1.32.0 on Python 3.14, CPU provider
   only; the model `grc-joint-v3`, sha256 `f646d34a…`, CC BY-SA 4.0, fetched to its cache on first
   use); **66–73 words/s** on the 24-core CPU with the int8 bundle, measured on Euthyphro
   (6,097 tokens, 85 s) while the GPU queue ran. Still to do: Celano's Trankit parser and GreTa
   lemmatiser; the GLAUx pipeline; a GPU provider for pyaegean. These numbers replace the bounds in
   section 8.
3. **Run every annotator on the gold works** and score against gold with the CoNLL 2018
   evaluator, on the clean subset and on the whole, labelled. The UD→AGDT conversion exists as
   `scripts/ud_to_agdt.py` (five structural rules and a label table, tested on invented sentences in
   the shape of each rule; step 5 uses it); its own loss is still to be measured on a UD/AGDT manual
   pair that is not NC-licensed (the table is a shape rule; its test is the round trip on gold, not
   a list of answers).
4. **Build the pass** (`kit.py treebank`, the adapters, `agree`, `review`, `check`, the report,
   the gate, the exporter) with tests on invented sentences in the shape of each case, as every
   other test in `tests/` is written.
5. **Probe the models' grammar first** (scripted, runs between queue batches on the user's word):
   `scripts/probe_treebank_questions.py` asks each of the three models five questions per sampled
   gold sentence (main finite verb, part of speech, case, lemma, head of a token) and scores them
   against the Perseus treebank; the gold clone is `~/data-sources/treebank_data` (sparse, `v2.1/Greek`,
   commit `bf4334f0`), results in `works/_greek/probes/treebank_questions/RESULTS.md` (every run) and
   `raw.jsonl` (every call). This is the number behind "can the model tell what the verb is": it
   bounds what adjudication (lever 2) and repair (4a) can be expected to give before either is built.
   The same table carries **OGA's answers to the same questions** (`--compare`, its annotation aligned
   to the gold tokens; an in-training upper bound, since OGA's parser trained on the gold works), and a
   second table gives the **agreement between OGA and GLAUx** on the sample works GLAUx parsed
   automatically (Epigrams, De compositione verborum, Varia Historia; `--agree`), read against a
   convention floor measured first: the gold against GLAUx's own copy of the same manual trees agrees
   96.9 % on lemma, 86.3 % on part of speech, 93.8 % on head and 92.0 % on relation (Euthyphro, 5,136
   content tokens), so disagreement below that floor is scheme and tokenisation, not error.
   **GLAUx on gold** is almost unmeasurable: its files for all 33 gold works come from manual
   treebanks (21 from Perseus, 11 from Gorman's trees, Herodotus from PROIEL; `metadata.txt`), and
   every sentence is marked `analysis="manual"` or `"auto"`. The Gorman-sourced gold sentences are the
   same trees in both collections (heads agree 97.7–99.0 % on Thucydides, Athenaeus, Diodorus,
   Polybius). The only gold GLAUx parsed itself is the part of Herodotus book 1 that PROIEL did not
   annotate: `--only analysis=auto` scores it on 2,719 content tokens at lemma 93.2 %, part of speech
   83.6 % (the floor), head 75.2 %, relation 81.3 %. Its floor there is lower than Euthyphro's:
   PROIEL's manual Herodotus trees, as GLAUx converted them, agree with the Perseus manual trees on
   83.3 % of heads (26,203 tokens: two independent annotations plus a scheme conversion), so GLAUx's
   parser sits about 8 points under its own floor, the same gap as OGA's below.
   Inputs: `~/data-sources/glaux` (commit `b077d8f6`: `xml/` holds the three automatic sample works,
   Euthyphro and the 11 Gorman/PROIEL-sourced gold works; `gold_works/` links the matching gold files)
   and `~/data-sources/oga` (the v0.2.0 Zenodo zip, 8.6 GB, md5 `d4117ae5…`; its `workspace/conllu.zip`
   unpacked for the gold and sample works into `conllu/`). **Measured 2026-11-17** (the file holds the
   full rows): OGA against the 33 gold works, 403,321 content tokens, in training: lemma 96.4 %, part
   of speech 96.7 %, head 86.0 %, relation 90.2 %, so its heads are 8 points under the convention
   floor on its own training data; OGA against GLAUx on the three automatic sample works: head
   agreement 72.1 % (Epigrams, 1,740 tokens), 67.5 % (De compositione, 8,479), 82.0 % (Varia, 38,182),
   relation 77.5–88.1 %, part of speech 83.8–85.6 % (at the floor, so convention), lemma 90.3–95.7 %.
   Where two parsers agree on only two heads in three, at least one in six heads is wrong and, if
   their errors are independent, each is wrong on roughly one in five. That is the measured basis for
   the user's judgement that the existing trees are not good enough on heads, and it says where the
   kit's levers must act: attachment and relation, not lemma or part of speech.
   **pyaegean in the same table**: `scripts/parse_with_pyaegean.py` parses the gold token streams with
   `grc-joint-v3` (installed in `~/.venvs/pyaegean`, `pip install 'pyaegean[neural]'`; output in
   `~/data-sources/pyaegean_parses/`, one CoNLL-U per gold file with the model receipt in its header),
   and the probe converts its Universal Dependencies heads and labels to the AGDT shape on reading
   (`scripts/ud_to_agdt.py`: prepositions, conjunctions, copulas and subordinators change places with
   their dependants, labels are renamed; `--raw-ud` measures without it). **All 33 gold works, 454,972
   content tokens, in training** (parsed in 148 min at 61 words/s): lemma 98.2 %, part of speech
   99.0 %, full postag 96.7 %, head 79.9 % after conversion (54.5 % raw), relation 76.7 %. The
   conversion's own loss is not measured yet (there is no UD/AGDT manual pair on hand that is not
   NC-licensed), so the head and relation figures are floors on the parser. On the one gold work where
   all three systems can be read side by side, Herodotus book 1 (about 29,000 tokens): heads OGA 87.0 %,
   pyaegean 83.5 %, GLAUx's own parser 75.2 % (its 2,719 automatic tokens only); lemma OGA 94.7 %,
   pyaegean 97.0 %, GLAUx 93.2 %. So for morphology and lemma pyaegean is the strongest draft, for
   attachment OGA's Trankit model, and GLAUx the weakest, all under the gold's own 93.8 % floor: the
   plan's drafts must be voted and repaired, none can be taken as it is.
   **The models on the question sample** (20 gold sentences of 8–40 content tokens, seed 1, 100
   questions per system, one short call each at temperature 0; run between queue batches, `RESULTS.md`
   run 2026-11-18 22:28, the file's current run): main verb / part of speech / case / lemma / head
   (lenient): muse-glimmer 20, 20, 20, 16, 17 (18) of 20, 3.6 s a call; gemma4:31b 19, 19, 19, 16, 11
   (13), 0.6 s; granite4.1:30b 19, 17, 15, 14, 11 (12), 0.2 s; OGA's annotation read off mechanically
   17, 19, 19, 17, 18; pyaegean's 16, 17, 17, 17, 15. So all three models name the finite verb and the
   part of speech as well as the trained parsers; muse-glimmer attaches one head under OGA and two over
   pyaegean's parser, while gemma and granite attach at about half, 30 points under OGA; lemma is the
   models' weakest field (16/20 at best, with the parsers at 17). muse-glimmer spends hidden tokens
   before its visible answer (a one-number reply was 77 generated tokens with one visible), so the probe
   asks again at four times its 512-token cap when a reply reaches the cap with nothing visible: 7 of
   muse-glimmer's 100 replies needed the retry and all 7 then answered (the earlier cap of 48 had
   returned 100 empty replies; a reply still empty after the retry counts in the `cut off` column, not
   as wrong). For the plan this reads: morphology adjudication by any of the three is credible; head
   repair and adjudication should lean on muse-glimmer, with gemma and granite as the cheaper voters
   whose heads need a check.
6. **Measure each quality lever on gold**, one at a time, on the clean gold sentences of
   section 6: voting over the drafts versus the best single draft (**measured 2026-11-18**, `--vote`,
   rows in `RESULTS.md`: OGA and pyaegean on all 33 gold works, both in training, 452,000 content
   tokens both annotate: they agree on 77.0 % of heads and the agreed head is right 95.4 % of the
   time; the best single system, OGA, has 86.2 %, the oracle, some system right, 93.3 %, which is
   the gold's own convention floor of 93.8 %. Relation: agreed 74.9 %, right 96.7 %, best single
   90.2 %, oracle 95.0 %. Lemma, part of speech and postag agree on 93–97 % of tokens at 98.5–99.4 %
   precision, so morphology is nearly settled by the vote alone. Reading: the two parsers' agreement
   is a reliable confidence signal, and the open 23 % of heads, where they differ, hold almost all the
   recoverable error: one of the two is right there 86 % of the time, so adjudication between two
   named candidates, not free parsing, is the task for the models, which the probe shows they can do
   on morphology and muse-glimmer on heads. A third voter adds little: on Herodotus book 1 with GLAUx
   as the third system, OGA, pyaegean and GLAUx reach a head majority on 95.5 % of tokens that is
   right 91.3 % of the time, 87.2 % overall against OGA's 87.0 % alone; GLAUx's Herodotus is mostly
   PROIEL's manual trees as converted, so that row measures a scheme conversion as a voter, not a
   third parser); **adjudication by the three models** on the open tokens, in the form the pass would
   use (`scripts/probe_adjudicate.py`: one call per sentence, every open token with its two candidate
   heads, scored against the gold beside the always-OGA and always-pyaegean baselines and the share no
   choice can win; **measured 2026-11-19 10:30**, 100 sentences, 279 open tokens, strict (lenient): always-OGA 120
   (129), always-pyaegean 131 (166), neither candidate right on 28, so the oracle is 251 (90 %);
   gemma4:31b 137 (165) at 1.0 s a call, muse-glimmer 134 (160) at 14.8 s with 68 of 100 replies
   needing the retry and 4 still empty, granite 126 (158) at 0.5 s; answers naming neither candidate,
   counted wrong: gemma 21, muse 24, granite 2. Reading: shown only the sentence and the two
   candidates, the models choose about as well as always taking pyaegean (49 % against 47 % strict,
   59 % against 59 % lenient) and far under the oracle's 90 %, so a bare choice is not a lever; the
   fifth of their answers that name neither candidate is also a cost, since a pass must then fall back
   to a system's head anyway. Leniency lifts pyaegean by 35 tokens and OGA by 9, which measures the
   UD-to-AGDT conversion's attachment of prepositions and conjunctions rather than the parser. **The
   guideline shape in the prompt, measured 2026-11-20 00:03** on the same 279 tokens
   (`probe_adjudicate.py --guidelines`: the scheme's head conventions as a rule block in the system
   prompt, surveyed on the gold; the docstring has the counts): gemma 147 strict (170 lenient) against
   137 (165) bare, 31 tokens won and 21 lost, sign test p = 0.21; granite 133 (162) against 126 (158),
   21 won and 14 lost, p = 0.31; muse 128 (143) against 134 (160), 33 won and 39 lost, p = 0.56, with the
   longer system prompt pushing its hidden reasoning past the cap more often (15 replies cut off after
   the retry against 4, 76 invalid against 24, 18.5 s a call). Reading: the rule block moves the two
   fast models a few tokens in the right direction and muse backwards, none of it significant on 279
   tokens, and the best figure (53 % strict) is still far under the oracle's 90 %, so the guideline
   shape is not the lever either; what the models lack is not the scheme but the sentence's meaning.
   **The kit's translation as a witness, measured 2026-11-20 08:18–09:10** (`probe_adjudicate.py
   --witness <clone>`: the kit's own low-pass translation of the passage holding the sentence, read
   from the exported file by the gold sentence's `subdoc`; never a published translation, D4) on the
   only gold work the catalogue has translated, Diodorus book 11 (306 eligible witnessed sentences;
   100 sampled, 280 open tokens, oracle 260, always-OGA 124, always-pyaegean 136), against a bare row
   on the same tokens (`--witness-pool`): gemma 133 strict (169 lenient) with the witness against 125
   (159) bare, 17 tokens won and 9 lost, p = 0.17; granite 108 (140) against 120 (152), 7 won and 19
   lost, p = 0.03, the one significant effect and in the wrong direction; muse 131 (160) against 136
   (168), 20 won and 25 lost, p = 0.55. Reading: a passage-level English paraphrase does not tell a
   model which of two Greek tokens heads a third, and for the smallest model it is a distraction; the
   witness is not the lever. Across the three levers no prompt shape lifts a bare choice clearly above
   the better single system, so adjudication by choice is left out of the pass as planned (a lever
   that gains nothing measurable is left out); what the pass keeps from step 6 is the vote and the
   agreed-head statistics, and the open tokens stay open for review by the kit's reviewer method
   (4a), which the pilot's step 7 measures. The rows are in `RESULTS.md`); the kit's translation as a witness (the gold works that
   have a kit translation at low effort already: those of the 33 that are in the catalogue); the
   attested-or-voted morphology constraint, then the pyaegean-synthesised paradigm table as its
   extension (recall on gold-attested pairs first, then the gain on open tokens); full review. Each lever's LAS and lemma gain and its GPU cost go in this
   file's section 8 and a lever that gains nothing measurable is left out of the process.
7. **Run medium on one sample work** (Decomp, 9,667 words: prose, First1K edition, translations at
   every level exist for lever 3), then high, and compare agreement rates and open-token rates with
   the gold runs of step 5 to set the gate thresholds in `queue.json`.
8. **Decide** (section 10), then queue medium in catalogue order after the translation deadline,
   sample works first, high as GPU time allows.

Docs that change when this is built: this file (current state, not history), `docs/METHOD.md`
(the stages), `docs/REPRODUCING_GREEK.md` (the runbook), `docs/NEW_WORK.md` (adding an annotator
adapter), `GREEK_PLAN.md` section 12, `README.md` (command list), `works/_greek/INPUTS.md`.

## 10. Decisions for the user (not taken)

- **D19 — NC-trained voters.** Whether a model trained on CC BY-NC-SA data (Stanza, odyCy, greCy)
  may vote in a CC BY-SA output. Default until decided: no; comparison rows only.
- **D20 — scheme of record.** AGDT 2.1 XML as primary with CoNLL-U secondary (this plan's
  default, because the gold, OGA, GLAUx and the viewer's tier 1 are AGDT), or UD primary.
- **D21 — drafts from our own parsers versus imported.** Run the parsers on our pinned editions
  (reproducible, no alignment loss) and align OGA and GLAUx to them as two more drafts (default
  here), or use only the imported ones (free, but two opinions of the same quality class, and the
  viewer's 14.4 % lemma-conflict rate across editions shows what alignment costs).
- **D22 — which parsers are drafts.** Celano's Trankit (AGDT native, LAS 77.10 on its own scheme)
  and pyaegean (LAS 85.65 on UD labels, CPU only, needs the mapping table) are the first two; the
  pilot's step 3 ranks them on the same gold with the same evaluator and step 5 says what each adds
  to the vote; this plan does not prejudge it.
- **D23 — hard-check gating** (the same open point as for translation): whether a sentence
  failing only a hard check should fail the gate.
- **D24 — the quality bar.** What the gate demands beyond "beats every draft": a minimum LAS on
  the clean gold, or a maximum open-token rate, set from the pilot's numbers. A work that fails is
  exported marked, as translations are, because every work must be covered; the question is only
  what the bar is and whether the viewer should hide trees of sentences left open.
- **D25 — repair by the models.** Whether a model may change settled tokens (this plan's default:
  yes, under 4a's checks and vote) or only open ones; and whether the full re-parse of 4a.3 is
  allowed at all.
- **When.** Nothing runs before 2026-11-20 unless the user says so; the pilot's steps 1–3 are
  CPU and disk work that could run beside the translation queue without touching the GPU.

## 11. Sources read for this plan (2026-11-17)

- AGDT 2.1: https://github.com/PerseusDL/treebank_data (`v2.1/Greek/README.MD`, `TAGSETS.xml`, `texts/`); UD Ancient Greek Perseus: https://universaldependencies.org/treebanks/grc_perseus
- OGA: https://github.com/OperaGraecaAdnotata/OGA; Zenodo https://doi.org/10.5281/zenodo.14206061; the v0.1.0 paper https://arxiv.org/abs/2404.00739; the parser paper Celano 2025, "A State-of-the-Art Morphosyntactic Parser and Lemmatizer for Ancient Greek", LM4DH 2025, https://aclanthology.org/anthology-files/pdf/lm4dh/2025.lm4dh-1.5.pdf (also https://arxiv.org/abs/2410.12055); models at https://git.informatik.uni-leipzig.de/celano/
- GLAUx: https://github.com/alekkeersmaekers/glaux (README, `xml/0059-001.xml`); Keersmaekers 2021, LChange, https://aclanthology.org/2021.lchange-1.6
- pyaegean: https://github.com/ryanpavlicek/pyaegean (README, `docs/benchmarks.md`, `docs/methodology.md`, `docs/interoperability.md`, `review/MODEL_CARD.md`, `review/DATA_CARD.md`); https://pypi.org/project/pyaegean/
- GreBERTa/GreTa: Riemenschneider & Frank 2023 (ACL), as cited in the two benchmark sources above; odyCy: Kostkan et al. 2023 (LaTeCH-CLfL)
- classicsviewer: https://github.com/threedlite/classicsviewer (README, `BUILD.md`, `GLAUX_INTEGRATION_PROPOSAL.md`, `STANZA_DEPENDENCY_PARSING_LIMITATIONS.md`, `SOPHRON_LEMMA_ANALYSIS.md`, `GREEK_LATIN_MODULE_ANALYSIS.md`, `treebank/`); its README says its `.md` files were mostly generated and may be out of date, so its numbers are quoted as what the files say
- local: `~/data-sources/scaife-local/README.md`, `~/data-sources/pta_data/analyzed/`, `works/_greek/candidates.tsv`
