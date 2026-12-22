"""Editions whose CTS declaration stops above their text: numbered textpart divisions nested under the
declared leaf elements that the refsDecl does not cite. The kit cites such a file by the extended scheme
(sources.cts_patterns) and the viewer's PDF export follows a scheme down to its divisions, so this is a
report, not a fix: it says which works the extension touches, with their batch and whether a translation
is already exported (a finished batch is brought up to date with `runqueue.py requeue --redo`).

    python3 scripts/undeclared_levels.py works/_greek_oga/candidates.tsv

Prints one line per edition file: file, declared levels, levels added, their names, batch, wave, exported.
Reads the candidates table and the queue's repositories (works/_greek_oga/queue.json); no model is run."""
import csv, glob, json, os, sys
import xml.etree.ElementTree as ET

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import sources


def repos(cfg_path):
    cfg = json.load(open(cfg_path, encoding="utf-8"))
    return {k: os.path.expanduser(v) for k, v in cfg["repos"].items()}


def files_of(repo, urn):
    parts = urn.split(":")[-1].split("."); tg, wk = parts[:2]; ed = parts[2] if len(parts) > 2 else ""
    return sorted(f for f in glob.glob(f"{repo}/data/{tg}/{wk}/{tg}.{wk}.{ed}*.xml") if "kit-eng" not in f)


def declared_count(root):
    TEI = f"{{{sources.TEI}}}"
    for decl in root.iter(f"{TEI}refsDecl"):
        if decl.get("n") in (None, "CTS"):
            n = sum(1 for c in decl.iter(f"{TEI}cRefPattern") if sources._et_path(c.get("replacementPattern")))
            if n: return n
    return 0


def rows_with_added_levels(candidates, repo_map):
    """[(file name, declared, added names, row)] for every edition file the extension touches."""
    out = []
    for r in csv.DictReader(open(candidates, encoding="utf-8"), delimiter="\t"):
        repo = repo_map.get(r["repo"])
        if not repo: continue
        for f in files_of(repo, r["urn"]):
            try: root = ET.parse(f).getroot()
            except ET.ParseError: continue
            pats = sources.cts_patterns(root); d = declared_count(root)
            if len(pats) > d: out.append((os.path.basename(f)[:-4], d, [c.get("n") for c in pats[d:]], r, bool(glob.glob(os.path.dirname(f) + "/*.kit-eng*.xml"))))
    return out


if __name__ == "__main__":
    cand = sys.argv[1] if len(sys.argv) > 1 else "works/_greek_oga/candidates.tsv"
    cfg = sys.argv[2] if len(sys.argv) > 2 else os.path.join(os.path.dirname(cand), "queue.json")
    hits = rows_with_added_levels(cand, repos(cfg))
    for name, d, added, r, exported in hits:
        print(f"{name}\tdeclared {d}\tadded {len(added)} ({', '.join(added)})\tbatch {r.get('batch', '')}\twave {r.get('wave', '')}\texported {exported}\t{r['author'][:30]} / {r['title'][:40]}")
    print(f"{len(hits)} edition file(s) whose declaration stops above the text")
