#!/bin/bash
# Chunk-size confirmation on the full pilot (GREEK_PLAN.md 6.2, 2026-11-07): Meditations at high effort with
# chunk.target_words 300 (works/_greek/pilot_tlg0562_c300), judged against its drafts and, citation-aligned,
# against the chunk-200 high pilot on 16 blocks. Its export is the served kit-eng1-high (install_meditations_levels.sh).
set -u
cd "$(dirname "$0")/.."
CLONE=${CLONE:-$HOME/data-sources/canonical-greekLit}
echo $$ > works/_greek/c300_chain.pid
W=works/_greek/pilot_tlg0562_c300; PREV=works/_greek/pilot_tlg0562
log(){ echo "$(date '+%F %T') [c300] $*"; }
log "start" && python3 kit.py all --work $W && \
log "eval vs drafts (16 blocks)" && python3 kit.py eval --work $W --sample 16 && cp $W/out/EVAL.md $W/out/EVAL_drafts.md && \
log "eval vs $PREV (align ref, 16 blocks)" && python3 kit.py eval --work $W --sample 16 --against $PREV --align ref && \
log "ledger" && python3 kit.py status --work $W > $W/LEDGER.txt && \
log "export dry run" && python3 kit.py export --work $W --into "$CLONE" --dry-run
log "done rc=$?"
