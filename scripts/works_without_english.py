"""The Markdown list of the catalogue's Greek works that have no English translation in the corpora the
project holds (`python3 scripts/works_without_english.py [candidates.tsv] [out.md]`; defaults: the OGA
catalogue and works/_greek_oga/WORKS_WITHOUT_ENGLISH.md). The criterion is the catalogue's (GREEK_PLAN
section 2, catalog.py): a work whose metadata says Greek, with a Greek edition file and no English file in
the local Perseus, First1K and PTA clones, and not a First1K work whose Perseus copy has English. A row the
catalogue marks `withheld_english` (Perseus lists an English translation it withholds) or `free_english` (the
PTA has one) is left out of the list and counted apart. Nothing here says whether a translation was
published elsewhere, in print or online: that is beyond the corpora, and the list says so."""
import csv
import os
import sys
import time


def rows_of(path):
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f, delimiter="\t"))


def render(rows, source):
    """The Markdown text for the catalogue rows: a header with the criterion and the counts, then the works
    by author, each with its title, CTS work URN, corpus, word count and the queue's state for it."""
    kept = [r for r in rows if not r.get("withheld_english") and not r.get("free_english")]
    out_w = [r for r in rows if r.get("withheld_english")]
    out_f = [r for r in rows if r.get("free_english")]
    repo = {"first1k": "First1K", "perseus": "Perseus", "pta": "PTA"}
    state = lambda r: {"trial": "translated by the kit (low)", "quarantine": "quarantined: " + (r.get("reason") or "")[:60]}.get(r.get("status") or "", "pending in the queue")
    by_author = {}
    for r in kept:
        by_author.setdefault(r["author"] or "(no author)", []).append(r)
    words = sum(int(r["greek_words"] or 0) for r in kept)
    lines = [
        "# Greek works of the OGA corpora without an English translation in them",
        "",
        f"Made {time.strftime('%Y-%m-%d')} from `{source}` by `scripts/works_without_english.py`. {len(kept)} works,",
        f"{words:,} Greek words, by {len(by_author)} authors. The criterion is the catalogue's: the work's metadata says",
        "Greek, it has a Greek edition file and no English file in the local Perseus, First1K and PTA clones, and it",
        "is not a First1K work whose Perseus copy has English (GREEK_PLAN.md section 2). Left out and counted here:",
        f"{len(out_w)} works whose Perseus entry lists an English translation it withholds, {len(out_f)} with a PTA English",
        "translation. **Whether a work was ever translated into English elsewhere, in print or online, is not known",
        "to this project: the list says what the corpora hold, nothing more.** The state column is the kit's queue:",
        "translated by the kit (a low-effort machine translation, served in the viewer), pending, or quarantined.",
        "",
        "| works | words | authors |", "|---|---|---|", f"| {len(kept)} | {words:,} | {len(by_author)} |", "",
    ]
    for author in sorted(by_author, key=str.casefold):
        rs = sorted(by_author[author], key=lambda r: (r["title"] or "").casefold())
        lines.append(f"## {author}")
        lines.append("")
        for r in rs:
            urn = r["urn"]
            lines.append(f"- *{r['title'] or '(no title)'}* — `{urn}`, {repo.get(r['repo'], r['repo'])}, {int(r['greek_words'] or 0):,} words — {state(r)}")
        lines.append("")
    if out_w or out_f:
        lines.append("## Left out: an English translation exists in the corpora")
        lines.append("")
        for r in sorted(out_w + out_f, key=lambda r: ((r["author"] or "").casefold(), (r["title"] or "").casefold())):
            why = "Perseus lists an English translation it withholds" if r.get("withheld_english") else (r.get("free_english") or "English translation in the corpora")
            lines.append(f"- *{r['title']}* — `{r['urn']}`: {why}")
        lines.append("")
    return "\n".join(lines)


def main(argv):
    src = argv[1] if len(argv) > 1 else "works/_greek_oga/candidates.tsv"
    dst = argv[2] if len(argv) > 2 else "works/_greek_oga/WORKS_WITHOUT_ENGLISH.md"
    text = render(rows_of(src), os.path.relpath(src))
    with open(dst, "w", encoding="utf-8") as f:
        f.write(text)
    print(f"{dst}: {text.count(chr(10))} lines")


if __name__ == "__main__":
    main(sys.argv)
