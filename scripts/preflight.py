#!/usr/bin/env python3
"""Preflight a wave before the queue reaches it: fetch every pending batch of a repository (or the
batches named) with the current adapter, run the queue's input checks, and for each edition compare
the passages the exporter will demand English for against the passages the adapter's units carry.

    python3 scripts/preflight.py --repo pta            # all pending PTA batches
    python3 scripts/preflight.py --batch pta0003_02    # one batch
    python3 scripts/preflight.py --repo first1k --out /tmp/first1k.txt

Nothing is translated and nothing in the queue changes: the work directories go under the directory
`--dir` gives (default: a temporary one). Three findings are refusals waiting to happen and are
marked in capitals: OWED-NOT-IN-UNITS (a Greek passage with words that the adapter produced no block
for: the export refuses the file as a partial translation), UNRESOLVED (a block reference the
edition's own citation scheme does not resolve at any level: the export refuses the written file),
INPUT CHECKS (the queue quarantines the work). A block cited above the scheme's leaf level (a
chapter's own heading, a psalm's commentary head) is normal and is counted, not flagged. A block cited
as a range (`423-424`: a speech or stanza the adapter keeps whole) covers the leaf passages between its
ends, as the exporter maps it (`export.expand_ranges`); a range whose ends the scheme does not resolve
is UNRESOLVED.

Runs against any queue configuration (`--config works/_greek_oga/queue.json`: every pending batch of
the OGA set), without the model: a repository set is proven to the adapter, the checks and the exporter's
demands before its queue starts.
"""
import argparse, csv, json, os, subprocess, sys, collections, tempfile
import xml.etree.ElementTree as ET
K = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, K); os.chdir(K)
import runqueue, export, sources, langs

def edition_check(root, refs, L, keep_del=False):
    """One edition against the references its units carry: the exporter's own scheme functions decide
    what is owed (a leaf passage with retained Greek words outside an unread division), what the units
    cover (a reference as it stands, or the leaf passages a range `a-b` spans, as `export.expand_ranges`
    maps it at export time) and what no level of the scheme resolves.
    Returns {"leaf", "owed", "missing", "unresolved", "above"}; raises SystemExit when the file has no scheme."""
    levels, pats = export.scheme(root); leaf = export.resolve(root, pats); every = export.resolve_all(root, pats)
    parent = {c: p for p in root.iter() for c in p}
    def unread(el):
        while el is not None:
            if sources.unread(el): return True
            el = parent.get(el)
        return False
    owed = [r for r in leaf if not unread(leaf[r]) and L.count(export.retained_text(leaf[r], keep_del))]
    expanded = export.expand_ranges([{"ref": r, "text": "", "kind": "v"} for r in refs], list(leaf))
    covered = {r for p in expanded for r in p.get("covers") or [p["ref"]]}
    return {"levels": levels, "leaf": len(leaf), "owed": len(owed),
            "missing": [r for r in owed if r not in covered],
            "unresolved": [p["ref"] for p in expanded if p["ref"] not in every],
            "above": sum(1 for p in expanded if p["ref"] in every and p["ref"] not in leaf)}


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--repo"); ap.add_argument("--batch", nargs="*", default=[])
    ap.add_argument("--config", default="works/_greek/queue.json"); ap.add_argument("--dir"); ap.add_argument("--out")
    a = ap.parse_args()
    cfg = runqueue.load_config(a.config)                 # the queue's own defaults under the file's settings
    rows = [r for r in csv.DictReader(open(os.path.expanduser(cfg["catalog"])), delimiter="\t")
            if not (r["status"] or "").strip() and (r["wave"] or "").isdigit()
            and (not a.repo or r["repo"] == a.repo) and (not a.batch or r["batch"] in a.batch)]
    by_batch = collections.OrderedDict()
    for r in rows: by_batch.setdefault(r["batch"], []).append(r)
    base = a.dir or tempfile.mkdtemp(prefix="preflight-")
    out = open(a.out, "w") if a.out else sys.stdout
    def say(*x): print(*x, file=out, flush=True)
    L = langs.get("grc")
    tot = collections.Counter(); problems = []
    for batch, rs in by_batch.items():
        d = f"{base}/{batch}"; os.makedirs(d, exist_ok=True)
        json.dump(runqueue.work_config(batch, rs, cfg, "low"), open(f"{d}/work.json", "w"))
        p = subprocess.run([sys.executable, "sources.py", "fetch", "--work", d, "--update"], capture_output=True, text=True)
        if p.returncode:
            say(f"## {batch}: FETCH FAILED rc {p.returncode}: {(p.stderr or p.stdout).strip().splitlines()[-1][:300]}"); tot["fetch_fail"] += 1; continue
        left = [l.strip() for l in (p.stdout + p.stderr).splitlines() if "left out" in l]
        units = json.load(open(f"{d}/src/units.json"))
        reasons = runqueue.input_checks(units, rs, cfg)
        say(f"## {batch}: {len(rs)} work(s), {len(units)} units, {sum(len(u['blocks']) for u in units)} blocks" + (f"; left out: {left}" if left else ""))
        if reasons: say("   INPUT CHECKS:", str(reasons)[:400]); tot["input_check_batches"] += 1
        repo = os.path.expanduser(cfg["repos"][rs[0]["repo"]])
        by_ed = collections.defaultdict(set)
        for u in units:
            ed = u["source"].rsplit(":", 1)[0]
            for b in u["blocks"]:
                if b[2]: by_ed[ed].add(b[2])          # the title head before the first cited division has no reference
        for ed, refs in by_ed.items():
            tg, wk, e = ed.split(":")[-1].split(".", 2)
            path = f"{repo}/data/{tg}/{wk}/{tg}.{wk}.{e}.xml"
            if not os.path.exists(path): say(f"   {ed}: FILE NOT FOUND {path}"); tot["no_file"] += 1; continue
            root = ET.parse(path).getroot()
            try: c = edition_check(root, refs, L)
            except SystemExit as ex: say(f"   {ed}: SCHEME: {ex}"); tot["scheme_fail"] += 1; continue
            missing, unresolved, above = c["missing"], c["unresolved"], c["above"]
            flag = ""
            if missing: flag += f" OWED-NOT-IN-UNITS {len(missing)} e.g. {missing[:4]}"; tot["missing"] += len(missing)
            if unresolved: flag += f" UNRESOLVED {len(unresolved)} e.g. {unresolved[:4]}"; tot["unresolved"] += len(unresolved)
            say(f"   {ed}: scheme {[l[0] for l in c['levels']]}, leaf passages {c['leaf']}, owed {c['owed']}, unit references {len(refs)}" + (f", {above} above the leaf" if above else "") + flag)
            if flag: problems.append((batch, ed, flag.strip()))
            tot["editions"] += 1
    say("\n=== TOTALS", dict(tot), "| work directories under", base)
    for pr in problems: say("PROBLEM", *pr)
    return 1 if problems or tot["fetch_fail"] or tot["scheme_fail"] or tot["input_check_batches"] else 0

if __name__ == "__main__": sys.exit(main())
