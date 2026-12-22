#!/bin/bash
# Full Meditations pilot as run on 2026-11-06/07 (GREEK_PLAN.md 6.1 step 3; results in works/_greek/TRIALS.md):
# medium effort over all 12 books, judged against its drafts on 16 citation blocks, snapshotted to
# pilot_tlg0562_medium, then raised to high in place (high resumes from medium's files) and judged against
# the drafts and against the medium snapshot. Nothing is exported (see install_meditations_levels.sh).
set -u
cd "$(dirname "$0")/.."
CLONE=${CLONE:-$HOME/data-sources/canonical-greekLit}
P=works/_greek/pilot_tlg0562; M=${P}_medium
log(){ echo "$(date '+%F %T') [pilot] $*"; }
log "medium: all" && python3 kit.py all --work $P && \
log "medium: eval vs drafts (16 blocks)" && python3 kit.py eval --work $P --sample 16 && \
python3 kit.py status --work $P > $P/LEDGER_medium.txt && \
log "snapshot -> $M" && rm -rf $M && cp -r $P $M && \
python3 - <<'PY'
import json; p='works/_greek/pilot_tlg0562/work.json'; w=json.load(open(p)); w['effort']='high'; json.dump(w,open(p,'w'),ensure_ascii=False,indent=1)
PY
log "high: all (resumes from medium's files)" && python3 kit.py all --work $P && \
log "high: eval vs drafts" && python3 kit.py eval --work $P --sample 16 && cp $P/out/EVAL.md $P/out/EVAL_drafts.md && \
log "high: eval vs medium snapshot" && python3 kit.py eval --work $P --sample 16 --against $M && \
python3 kit.py status --work $P > $P/LEDGER.txt && \
log "export dry run" && python3 kit.py export --work $P --into "$CLONE" --dry-run
log "done rc=$?"
