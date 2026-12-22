#!/bin/bash
# One Greek slice trial (GREEK_PLAN.md 6.2, ledger works/_greek/TRIALS.md): kit.py all, eval against the
# drafts (kept as out/EVAL_drafts.md), eval --against the previous trial if given (out/EVAL.md), the
# ledger (LEDGER.txt) and an export dry run. Judgments are cached per rival, so the second eval re-judges nothing.
#   [ALIGN=ref] [CLONE=path] bash scripts/greek_trial.sh <workdir> [<previous trial dir>]
# ALIGN=ref: citation-aligned A/B when the two trials chunk differently (trials 6 vs 7).
set -u
cd "$(dirname "$0")/.."
CLONE=${CLONE:-$HOME/data-sources/canonical-greekLit}
W=$1; PREV=${2:-}
log(){ echo "$(date '+%F %T') [greek-trial] $*"; }
log "start $W" && python3 kit.py all --work "$W" && \
log "eval vs drafts" && python3 kit.py eval --work "$W" && cp "$W/out/EVAL.md" "$W/out/EVAL_drafts.md" && \
{ [ -z "$PREV" ] || { log "eval vs $PREV${ALIGN:+ (align $ALIGN)}" && python3 kit.py eval --work "$W" --against "$PREV" ${ALIGN:+--align $ALIGN}; }; } && \
log "ledger" && python3 kit.py status --work "$W" > "$W/LEDGER.txt" && \
log "export dry run" && python3 kit.py export --work "$W" --into "$CLONE" --dry-run
log "done rc=$?"
