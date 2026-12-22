#!/bin/bash
# After pilot_chain.sh (GREEK_PLAN.md 6.1-6.2): the low pass of the whole Meditations judged against the
# high text, export dry runs of the three levels, then the chunk-size trials 6 (Chariton 1.1-1.7, chunk 200)
# and 7 (chunk 300, judged against 6 on citation blocks). Results in works/_greek/TRIALS.md.
set -u
cd "$(dirname "$0")/.."
CLONE=${CLONE:-$HOME/data-sources/canonical-greekLit}
G=works/_greek; T=$G/trials
log(){ echo "$(date '+%F %T') [chain2] $*"; }
log "low: all"; python3 kit.py all --work $G/pilot_tlg0562-low > $G/pilot_tlg0562-low/full.log 2>&1
log "low: eval vs high (16 blocks)"; python3 kit.py eval --work $G/pilot_tlg0562-low --sample 16 --against $G/pilot_tlg0562 >> $G/pilot_tlg0562-low/full.log 2>&1
python3 kit.py status --work $G/pilot_tlg0562-low > $G/pilot_tlg0562-low/LEDGER.txt 2>&1
log "export dry runs"
python3 kit.py export --work $G/pilot_tlg0562-low --into "$CLONE" --label kit-eng1-low --dry-run 2>&1 | tail -2
python3 kit.py export --work $G/pilot_tlg0562_medium --into "$CLONE" --label kit-eng1-medium --dry-run 2>&1 | tail -2
python3 kit.py export --work $G/pilot_tlg0562 --into "$CLONE" --label kit-eng1-high --dry-run 2>&1 | tail -2
log "trial 6"; bash scripts/greek_trial.sh $T/6_chunk200 > $T/6_chunk200/full.log 2>&1
log "trial 7"; ALIGN=ref bash scripts/greek_trial.sh $T/7_chunk300 $T/6_chunk200 > $T/7_chunk300/full.log 2>&1
log "done"; grep "^- vs" $T/7_chunk300/out/EVAL.md | grep "sign test"
