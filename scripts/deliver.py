"""One zip of a finished level for the reviewers: the TEI files and the PDFs of every work the queue
finished at that level, with a manifest and a README. The user's order (2026-12-13): when the OGA low
pass is done, the academics receive the TEI files and PDFs of all of it in one archive.

    python3 scripts/deliver.py --config works/_greek_oga/queue.json --effort low \\
        --pdf-dir ~/data-sources/scaife-local/sv-data/pdf/oga-low --out ~/deliveries/oga-low-<date>.zip [--dry-run]

Contents: `index.html` (one row per work, author, title, Greek edition and its year, words, pages,
translation date, the quality statement, and relative links to the book PDF (one per source edition file
when the work's Greek comes in several, each named by the books it holds), its volumes and covers, the
TEI files (translation, Greek edition, the work's `__cts__.xml`) and the build report, so the archive unzipped anywhere opens from `index.html` offline; the user's
order of 2026-12-17), `contents.html` (the same works and columns grouped by the kind of text, the catalogue's genre tag: prose, commentaries,
lexica and collections in entries, verse, drama; the user's order of 2026-12-20), `README.md` (what the archive is, counts, how the files relate, the quality statement),
`MANIFEST.tsv` (every file with kind, work, author, title, bytes, sha256), `tei/<repo>/data/<tg>/<wk>/`
(the translation file under the level's label, the Greek edition file(s) the catalogue row names, the
work's `__cts__.xml`, all as the served clone has them) and `pdf/` (the work's book, cover, volume parts
and build report from the PDF folder, with the folder's INDEX.csv and README.md). A finished work whose
translation or PDF is missing is listed in the README under "Missing", never silently left out; a row of a finished
batch the run left out (status `quarantine` or `stale`, with the catalogue's reason) is listed there too and no file of
it is expected. Nothing is
built or changed: the archive is made from the files as they are, so it is run after the confirming PDF
run. `--dry-run` prints the counts and the missing list and writes nothing."""
import argparse, csv, datetime, glob, hashlib, html, io, os, re, sys, urllib.parse, zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import runqueue as Q

KINDS = (("cover", re.compile(r"\.cover\.pdf$")), ("volume", re.compile(r"\.vol\d+\.pdf$")), ("report", re.compile(r"\.json$")), ("book", re.compile(r"\.pdf$")))


def pdf_kind(name):
    return next((k for k, rx in KINDS if rx.search(name)), "other")


def entries(cfg, runs, effort, pdf_dir):
    """[(archive path, source path, kind, row)] for the finished `runs` ([(name, effort, rows)]) at
    `effort`, and the missing [(what, row)]: a translation file or a book PDF a finished work lacks, or the row the
    batch's run left out (a stop status: quarantined by the input checks, stale) with the catalogue's reason."""
    label = Q.export_label(cfg, effort); out, missing, seen = [], [], set()
    def add(arc, src, kind, row):
        if arc in seen: return
        seen.add(arc); out.append((arc, src, kind, row))
    for name, e, rows in runs:
        if e != effort: continue
        for r in rows:
            if r.get("status") in Q.STOP_STATUSES:
                missing.append((f"left out of the run ({r['status']}: {r.get('reason', '')})", r)); continue
            repo = Q.expand(cfg["repos"][r["repo"]])
            tg, wk = r["urn"].split(":")[-1].split(".")[:2]
            d = f"{repo}/data/{tg}/{wk}"; base = f"tei/{r['repo']}/data/{tg}/{wk}"
            t = f"{d}/{tg}.{wk}.{label}.xml"
            if os.path.exists(t): add(f"{base}/{os.path.basename(t)}", t, "translation", r)
            else: missing.append(("translation file", r))
            for spec in (r.get("files") or "").split(";"):
                fn = spec.split(":")[0].strip()
                if fn and os.path.exists(f"{d}/{fn}"): add(f"{base}/{fn}", f"{d}/{fn}", "source", r)
            if os.path.exists(f"{d}/__cts__.xml"): add(f"{base}/__cts__.xml", f"{d}/__cts__.xml", "cts", r)
            pdfs = sorted(glob.glob(os.path.join(pdf_dir, f"{tg}.{wk}.*+{label}.*")))
            if not any(pdf_kind(os.path.basename(p)) == "book" for p in pdfs): missing.append(("book PDF", r))
            for p in pdfs: add(f"pdf/{os.path.basename(p)}", p, pdf_kind(os.path.basename(p)), r)
    for extra in ("INDEX.csv", "README.md"):
        p = os.path.join(pdf_dir, extra)
        if os.path.exists(p): add(f"pdf/{extra}", p, "index", None)
    return out, missing


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""): h.update(b)
    return h.hexdigest()


def manifest(ents):
    buf = io.StringIO(); w = csv.writer(buf, delimiter="\t", lineterminator="\n")
    w.writerow(["path", "kind", "work", "author", "title", "bytes", "sha256"])
    for arc, src, kind, r in ents:
        w.writerow([arc, kind, (r or {}).get("urn", ""), (r or {}).get("author", ""), (r or {}).get("title", ""), os.path.getsize(src), sha256(src)])
    return buf.getvalue()


def readme(cfg, effort, ents, missing, today):
    label = Q.export_label(cfg, effort)
    works = {r["urn"] for _, _, _, r in ents if r}
    n = lambda k: sum(1 for e in ents if e[2] == k)
    lines = [f"# Translations for review: {os.path.basename(os.path.dirname(cfg.get('catalog', 'queue')))} at effort {effort}", "",
             f"Made {today} from the files as the viewer serves them. {len(works)} works; {n('translation')} translation files "
             f"(label `{label}`), {n('source')} Greek edition files, {n('book')} books as PDF with {n('cover')} covers and {n('volume')} volume parts, "
             f"{n('report')} build reports.", "",
             "## Layout", "",
             "- `tei/<repository>/data/<textgroup>/<work>/`: the English translation (`*.{label}.xml`), the Greek edition it".replace("{label}", label) +
             " translates (the file(s) the catalogue row names) and the work's `__cts__.xml` (its editions and titles), as CTS/EpiDoc TEI.",
             "- `pdf/`: one facing-page book per work (`<greek edition>+<translation>.pdf`), its cover (`.cover.pdf`), the volume parts of a long work (`.vol<n>.pdf`), "
             "and the build report (`.json`: page count, units, missing passages, print rules). `pdf/INDEX.csv` and `pdf/README.md` are the PDF folder's own index and notes.",
             "- `MANIFEST.tsv`: every file with its kind, work URN, author, title, size and SHA-256.",
             "- `index.html`: every work in one table (author, title, Greek edition and year, words, pages, translation date, quality) with links to its files; open it in a browser.",
             "- `contents.html`: the same table grouped by the kind of text (prose, commentaries, lexica and collections in entries, verse, drama), the catalogue's genre by the edition's markup.", "",
             "## Quality", "",
             "Each translation's TEI header carries the kit's figures for that run (models, rounds, checks, a relative quality score among the kit's runs). "
             "It is a figure for comparison, not a verdict; the header and the PDF's front matter state the effort level. "
             "The English was produced by local models from the Greek alone; no published translation was an input.", "",
             "## Missing", ""]
    if missing: lines += [f"- {what}: {r['urn']} ({r.get('author', '')}, {r.get('title', '')})" for what, r in missing]
    else: lines.append("Nothing: every finished work has its translation file and its book PDF.")
    return "\n".join(lines) + "\n"


def pdf_index(pdf_dir):
    """The PDF folder's INDEX.csv by file name ({} when there is none): pages, translation date, quality
    statement, translator, print edition and volume label of every book file."""
    p = os.path.join(pdf_dir, "INDEX.csv")
    if not os.path.exists(p): return {}
    with open(p, encoding="utf-8", newline="") as f: return {r["file"]: r for r in csv.DictReader(f)}


def works_table(ents, pdf_dir):
    """One record per work from the archive entries, in author/title order: the catalogue row, its books
    (one per source edition the translation was made from, each with its cover, volumes with their labels
    and covers, report and the PDF index's figures) and the TEI files. A file belongs to the book whose
    name it extends (`.vol<n>`, `.cover`, `.json`)."""
    idx = pdf_index(pdf_dir); by = {}
    for arc, src, kind, r in ents:
        if not r: continue
        w = by.setdefault(r["urn"], {"row": r, "books": {}, "translation": "", "sources": [], "cts": ""})
        name = os.path.basename(arc)
        if kind in ("book", "cover", "volume", "report"):
            base = re.sub(r"(\.vol\d+)?(\.cover)?\.(pdf|json)$", "", name)
            b = w["books"].setdefault(base, {"book": "", "cover": "", "volumes": [], "report": "", "pdf": {}})
            if kind == "book": b["book"] = arc; b["pdf"] = idx.get(name, {})
            elif kind == "cover" and not re.search(r"\.vol\d+\.cover\.pdf$", name): b["cover"] = arc
            elif kind == "volume":
                i = idx.get(name, {}); cov = i.get("cover", "")
                b["volumes"].append((arc, i.get("volume", "") or name, i.get("pages", ""), f"pdf/{cov}" if cov else ""))
            elif kind == "report": b["report"] = arc
        elif kind == "translation": w["translation"] = arc
        elif kind == "source": w["sources"].append(arc)
        elif kind == "cts": w["cts"] = arc
    for w in by.values():
        for b in w["books"].values(): b["volumes"].sort(key=lambda v: int(re.search(r"\.vol(\d+)\.", v[0]).group(1)))
        w["books"] = sorted(w["books"].values(), key=lambda b: _first_number(b["pdf"].get("covers", "")))   # by the range each book holds, else by name
    return sorted(by.values(), key=lambda w: ((w["row"].get("author") or "").lower(), (w["row"].get("title") or "").lower(), w["row"]["urn"]))


def _first_number(label):
    m = re.search(r"\d+", label or "")
    return (0, int(m.group(0))) if m else (1, 0)


def _a(arc, text):
    return f'<a href="{urllib.parse.quote(arc, safe="/+.-_~()")}">{html.escape(text)}</a>' if arc else ""


GENRES = (("prose", "Prose"), ("commentary", "Commentaries"), ("entries", "Lexica and collections in entries"), ("verse", "Verse"), ("drama", "Drama"))   # the catalogue's genre tags (catalog.py `genre`, by the edition's markup), in the contents page's order
COLUMNS = "<tr><th>Author</th><th>Title</th><th>Greek edition (year)</th><th class=\"n\">Greek words</th><th class=\"n\">Pages</th><th>Translated</th><th>Book</th><th>Volumes</th><th>TEI</th><th>Report</th><th>Quality</th></tr>"


def _edition(p, r):
    """The print edition as the book's title page states it (the PDF index's `source`), else the catalogue's edition string; the year when the statement has none."""
    ed = p.get("source") or r.get("edition", ""); yr = r.get("edition_year", "")
    if yr and not re.search(r"\b1[5-9]\d\d\b|\b20\d\d\b", ed): ed = f"{ed} ({yr})" if ed else yr
    return ed


def _row(w):
    """One table row of a work (works_table record): author, title, edition(s) and year, words, pages, translation date,
    the book(s) with covers, the volumes by their labels, the TEI files, the report(s), the quality statement folded after its first sentence."""
    e = html.escape; r, books = w["row"], w["books"]; several = len(books) > 1
    p = books[0]["pdf"] if books else {}
    lines, vols, eds, reps = [], [], [], []
    for b in books:
        name = b["pdf"].get("covers", "") if several else "book"          # several books: each by the range it holds
        lines.append(_a(b["book"], name or os.path.basename(b["book"])) + (f" ({e(b['pdf']['pages'])} pp.)" if several and b["pdf"].get("pages") else "") + (" " + _a(b["cover"], "cover") if b["cover"] else ""))
        vols += [(f"{e(name)}: " if several else "") + _a(v[0], v[1]) + (f" ({e(v[2])} pp.)" if v[2] else "") + (" " + _a(v[3], "cover") if v[3] else "") for v in b["volumes"]]
        ed = _edition(b["pdf"], r)
        if ed and ed not in eds: eds.append(ed)
        if b["report"]: reps.append(_a(b["report"], name if several else "report"))
    tei = " ".join(x for x in [_a(w["translation"], "English"), *(_a(s_, "Greek") for s_ in w["sources"]), _a(w["cts"], "catalogue")] if x)
    words = r.get("greek_words", ""); words = f"{int(words):,}" if str(words).isdigit() else e(str(words))
    pages = sum(int(b["pdf"]["pages"]) for b in books if str(b["pdf"].get("pages", "")).isdigit()) if books else ""
    q = p.get("quality", ""); m = re.match(r"(.*?[.!?])\s+(.+)$", q, re.S)   # the statement's first sentence open, the rest folded
    q = f"<details><summary>{e(m.group(1))}</summary>{e(m.group(2))}</details>" if m else e(q)
    return "<tr>" + "".join(f"<td>{c}</td>" for c in (
        e(r.get("author", "")), e(r.get("title", "")), "<br>".join(e(x) for x in (eds or [_edition({}, r)])), words, e(str(pages)), e(p.get("date", "")),
        "<br>".join(lines), "<br>".join(vols), tei, " ".join(reps), q)) + "</tr>"


def _table(works, id_=""):
    rows = "\n".join(_row(w) for w in works)
    return f'<table class="w"{f" id=\"{id_}\"" if id_ else ""}><thead>{COLUMNS}</thead>\n<tbody>\n{rows}\n</tbody></table>'


def _page(cfg, effort, ents, missing, today, title, intro, body):
    """A page of the archive: the shared head and style, the title, the intro, a filter box that needs nothing outside
    the file, the body's table(s), the missing list, and the script (filter over every table's rows; a column header
    sorts its own table). Links are relative to the archive root, so the page works from any folder the archive is
    unzipped into, offline."""
    e = html.escape
    miss = "".join(f"<li>{e(what)}: {e(r['urn'])} ({e(r.get('author', ''))}, {e(r.get('title', ''))})</li>" for what, r in missing) or "<li>Nothing: every work has its translation file and its book PDF.</li>"
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><title>{e(title)}</title>
<style>
body{{font-family:Georgia,serif;margin:1.5em;max-width:100em}} table{{border-collapse:collapse;width:100%}} th,td{{border-bottom:1px solid #ccc;padding:.3em .5em;vertical-align:top;text-align:left}}
th{{position:sticky;top:0;background:#fff;cursor:pointer}} td.q{{font-size:.85em;color:#444}} input{{font-size:1em;padding:.3em;width:24em}} .n{{text-align:right}} h2{{margin-top:1.5em}}
</style></head><body>
<h1>{e(title)}</h1>
{intro}
<p>Each translation's TEI header carries the kit's figures for that run and a relative quality score among the kit's runs: a figure for comparison, not a verdict.
The English was produced by local models from the Greek alone; no published translation was an input.</p>
<p><input id="f" type="search" placeholder="Filter by author, title or edition" oninput="flt()"> <span id="c"></span></p>
{body}
<h2>Missing</h2><ul>{miss}</ul>
<script>
function flt(){{var q=document.getElementById('f').value.toLowerCase(),n=0,t=0;for(var tr of document.querySelectorAll('table.w tbody tr')){{var s=(tr.cells[0].textContent+' '+tr.cells[1].textContent+' '+tr.cells[2].textContent).toLowerCase();var on=!q||s.indexOf(q)>=0;tr.style.display=on?'':'none';t++;if(on)n++;}}document.getElementById('c').textContent=n+' of '+t+' works shown';}}
for(var th of document.querySelectorAll('table.w th'))th.addEventListener('click',function(){{var i=[...this.parentNode.children].indexOf(this),tb=this.closest('table').tBodies[0],rs=[...tb.rows],num=this.classList.contains('n');
var asc=this.dataset.asc!=='1';this.dataset.asc=asc?'1':'0';rs.sort(function(a,b){{var x=a.cells[i].textContent,y=b.cells[i].textContent;if(num){{x=parseFloat(x.replace(/,/g,''))||0;y=parseFloat(y.replace(/,/g,''))||0;return asc?x-y:y-x;}}return asc?x.localeCompare(y):y.localeCompare(x);}});for(var r of rs)tb.appendChild(r);}});
flt();
</script>
</body></html>
"""


def _name(cfg): return os.path.basename(os.path.dirname(cfg.get("catalog", "queue")))


def index_html(cfg, effort, ents, missing, today, pdf_dir):
    """The archive's `index.html`: one table of every work in author and title order, with author, title, Greek edition
    and year, words, pages, translation date and quality statement, and relative links to its book, volumes, covers,
    TEI files and report; a column header sorts the table, the filter box narrows it (`_page`)."""
    e = html.escape; label = Q.export_label(cfg, effort); works = works_table(ents, pdf_dir)
    folder = ", ".join(_a(arc, arc) for arc, _, kind, _ in ents if kind == "index")
    folder = f" The PDF folder's own index and notes: {folder}." if folder else ""
    intro = f"""<p>Made {e(today)} from the files as the viewer serves them: {len(works)} works, translation label <code>{e(label)}</code>. Each work has a facing-page book as PDF
(Greek on the left-hand page, English facing it), a long work also as volumes, each with a plain cover; the TEI files of the English translation and the Greek edition;
and the PDF's build report. Click a link to open the file; the links are relative, so the folder works wherever it is unzipped. <code>README.md</code> explains the layout,
<code>MANIFEST.tsv</code> lists every file with its checksum, <a href="contents.html">contents.html</a> has the same table grouped by the kind of text.{folder}</p>"""
    return _page(cfg, effort, ents, missing, today, f"Translations for review: {_name(cfg)} at effort {effort}", intro, _table(works, "t"))


def _genre_label(tag): return dict(GENRES).get(tag) or (tag.capitalize() if tag else "Other")


def contents_html(cfg, effort, ents, missing, today, pdf_dir):
    """The archive's `contents.html`: the works of `index.html` with the same columns and links, grouped by the kind of text
    the catalogue assigns to each work from its edition's markup (the `genre` column: prose, commentaries, lexica and
    other collections in entries, verse, drama; a group heading gives the count and the Greek words), the groups in
    `GENRES` order and any other tag after them, the works of a group in author and title order, with a list of the
    groups at the top (the user's order, 2026-12-20). The filter box narrows every group; a column header sorts its group."""
    e = html.escape; works = works_table(ents, pdf_dir)
    order = {t: i for i, (t, _) in enumerate(GENRES)}
    groups = {}
    for w in works: groups.setdefault((w["row"].get("genre") or "").strip(), []).append(w)
    tags = sorted(groups, key=lambda t: (order.get(t, len(order)), t))
    def wc(ws): return sum(int(w["row"]["greek_words"]) for w in ws if str(w["row"].get("greek_words", "")).isdigit())
    toc = "".join(f'<li><a href="#g-{e(t or "other")}">{e(_genre_label(t))}</a>: {len(groups[t])} work(s), {wc(groups[t]):,} Greek words</li>' for t in tags)
    intro = f"""<p>Made {e(today)}: the {len(works)} works of <a href="index.html">index.html</a>, with the same columns and links, grouped by the kind of text the catalogue
assigns to each work from the markup of its Greek edition. Within a group the works stand in author and title order.</p>
<ul>{toc}</ul>"""
    body = "\n".join(f'<h2 id="g-{e(t or "other")}">{e(_genre_label(t))} ({len(groups[t])} work(s), {wc(groups[t]):,} Greek words)</h2>\n{_table(groups[t])}' for t in tags)
    return _page(cfg, effort, ents, missing, today, f"Contents by kind of text: {_name(cfg)} at effort {effort}", intro, body)


def write(out, ents, readme_text, manifest_text, index_text="", contents_text=""):
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        if index_text: z.writestr("index.html", index_text)
        if contents_text: z.writestr("contents.html", contents_text)
        z.writestr("README.md", readme_text); z.writestr("MANIFEST.tsv", manifest_text)
        for arc, src, _, _ in ents: z.write(src, arc)
    return os.path.getsize(out)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--config", default="works/_greek_oga/queue.json"); ap.add_argument("--effort", default="low")
    ap.add_argument("--pdf-dir", required=True); ap.add_argument("--out"); ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    cfg = Q.load_config(a.config); rows = Q.read_catalog(Q.expand(cfg["catalog"]))
    runs = Q.finished_runs(cfg, rows, effort=a.effort)
    ents, missing = entries(cfg, runs, a.effort, os.path.expanduser(a.pdf_dir))
    today = datetime.date.today().isoformat()
    kinds = {}
    for e in ents: kinds[e[2]] = kinds.get(e[2], 0) + 1
    print(f"{len(runs)} finished run(s) at {a.effort}; {len(ents)} file(s): " + ", ".join(f"{k} {v}" for k, v in sorted(kinds.items())) + f"; {sum(os.path.getsize(e[1]) for e in ents) / 1e6:.0f} MB")
    for what, r in missing: print(f"  missing {what}: {r['urn']} ({r.get('author', '')})")
    if a.dry_run: return
    out = os.path.expanduser(a.out or f"~/deliveries/{os.path.basename(os.path.dirname(a.config))}-{a.effort}-{today}.zip")
    pdf_dir = os.path.expanduser(a.pdf_dir)
    size = write(out, ents, readme(cfg, a.effort, ents, missing, today), manifest(ents), index_html(cfg, a.effort, ents, missing, today, pdf_dir), contents_html(cfg, a.effort, ents, missing, today, pdf_dir))
    print(f"{out}: {size / 1e6:.0f} MB")


if __name__ == "__main__":
    main()
