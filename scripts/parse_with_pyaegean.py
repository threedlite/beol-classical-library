"""Parse the token streams of AGDT-shaped treebank files with pyaegean's neural pipeline (`grc-joint`)
and write one CoNLL-U file per input, so the parse can be scored against the gold by
`scripts/probe_treebank_questions.py` (`--compare pyaegean=DIR`, `--agree`).

    ~/.venvs/pyaegean/bin/python3 -I scripts/parse_with_pyaegean.py --out ~/data-sources/pyaegean_parses FILES...

Runs in pyaegean's own venv (`python3 -m venv ~/.venvs/pyaegean && ~/.venvs/pyaegean/bin/pip install
'pyaegean[neural]'`); the model is fetched to pyaegean's cache on first use and its receipt (model id,
asset digest, package and runtime versions) is written as a comment at the top of every output file.
Input is pre-tokenised: the gold's real tokens, in order, with elliptical nodes left out, so the two
token streams align one to one. Output columns: ID FORM LEMMA UPOS XPOS(the AGDT 9-character postag)
FEATS HEAD DEPREL(UD label) DEPS MISC(`t_N`); `# sent_id` is the gold sentence id. The probe converts
the UD heads and labels to the AGDT shape on reading (`scripts/ud_to_agdt.py`). Long sentences are
analysed in windows (`long_input="windowed"`), which pyaegean reconciles into one tree. CPU only:
about 170 words/s measured on this host; no GPU is touched, so it runs beside the translation queue.
"""
import argparse, os, sys, time, unicodedata
import xml.etree.ElementTree as ET


def nfc(s): return unicodedata.normalize("NFC", s or "")


def gold_sentences(path):
    """(sentence id, forms) for every sentence of an AGDT 2.1 file, real tokens only."""
    for s in ET.parse(path).getroot().iter("sentence"):
        forms = [nfc(w.get("form", "")) for w in s.findall("word") if not (w.get("artificial") or w.get("insertion_id") is not None)]
        if forms: yield s.get("id"), forms


def conllu_block(sid, forms, lemmas, upos, xpos, feats, heads, deprels):
    """One CoNLL-U sentence block (no trailing blank line)."""
    rows = [f"# sent_id = {sid}", "# text = " + " ".join(forms)]
    for i, f in enumerate(forms):
        rows.append("\t".join([str(i + 1), f, lemmas[i] or "_", upos[i] or "_", xpos[i] or "_", (feats[i] if feats else "") or "_",
                               str(heads[i]), deprels[i] or "_", "_", f"t_{i + 1}"]))
    return "\n".join(rows)


def conllu_document(header, blocks):
    """The whole file: header comment lines, then the sentence blocks separated by blank lines."""
    return "\n".join(header) + "\n" + "\n\n".join(blocks) + "\n\n"


def receipt_lines(receipt):
    keep = ("model_id", "dataset", "asset_sha256", "package_version", "python_version", "execution_providers", "runtime_versions", "annotation_profile")
    return ["# pyaegean " + " ".join(f"{k}={getattr(receipt, k, None)!r}" for k in keep)]


def parse_file(path, out_dir, greek, batch):
    sids, sents = zip(*gold_sentences(path))
    t = time.time(); blocks = []; receipt = None; words = 0
    for sid, forms, sa in zip(sids, sents, greek.iter_analyze_sentences(sents, batch_size=batch, long_input="windowed")):
        receipt = receipt or sa.receipt; words += len(forms)
        blocks.append(conllu_block(sid, list(sa.tokens), list(sa.lemma), list(sa.upos), list(sa.xpos), list(sa.feats) if getattr(sa, "feats", None) else None,
                                   list(sa.head), list(sa.deprel)))
    base = os.path.basename(path).replace(".tb.xml", "").replace(".xml", "")
    out = os.path.join(out_dir, base + ".pyaegean.conllu")
    with open(out, "w", encoding="utf-8") as f: f.write(conllu_document(receipt_lines(receipt), blocks))
    secs = time.time() - t
    print(f"{base}: {len(blocks)} sentences, {words} tokens, {secs:.0f} s, {words / max(secs, 1e-9):.0f} words/s -> {out}", flush=True)
    return words, secs


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("files", nargs="+"); ap.add_argument("--out", required=True); ap.add_argument("--batch", type=int, default=16)
    ap.add_argument("--skip-done", action="store_true", help="leave files that already have an output alone")
    a = ap.parse_args(argv)
    os.makedirs(a.out, exist_ok=True)
    import aegean.greek as greek
    greek.use_neural_pipeline(); print(greek.neural_backend_info(), flush=True)
    tw = ts = 0.0
    for p in a.files:
        base = os.path.basename(p).replace(".tb.xml", "").replace(".xml", "")
        if a.skip_done and os.path.exists(os.path.join(a.out, base + ".pyaegean.conllu")): continue
        w, s = parse_file(p, a.out, greek, a.batch); tw += w; ts += s
    print(f"total {tw:.0f} tokens in {ts / 60:.1f} min, {tw / max(ts, 1e-9):.0f} words/s")
    return 0


if __name__ == "__main__": sys.exit(main())
