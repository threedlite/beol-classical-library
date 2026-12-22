#!/usr/bin/env bash
# Re-run the repair stage of a finished work on a copy, to measure a change to kit.py's repair logic.
#   scripts/repair_probe.sh works/<work> works/_greek/probes/repairfix/<work>
# The copy is set back to before repair by `kit.py retire --stage repair` (everything the stages before
# repair produced is kept: drafts, reviews, polish, the first sense check and the verification of the final
# text; what the repair rounds wrote and the reports are removed), then `kit.py repair` redoes the rounds with
# the current code and assembles the reports. The last lines print the gate's line of the original and of the
# copy ("Open issues by reviewer agreement: 3/3: n, 2/3: n, 1/3: n") for comparison. The copy is a probe: the
# work itself is re-run through the queue once the change is adopted (`kit.py queue requeue <name> --redo
# --stage repair`). Needs the models (Ollama) like any stage.
set -euo pipefail
src=${1:?work directory}; dst=${2:?destination (must not exist)}
[ -d "$src/work" ] || { echo "$src has no work/ directory" >&2; exit 2; }
[ -e "$dst" ] && { echo "$dst exists" >&2; exit 2; }
mkdir -p "$(dirname "$dst")"; cp -r "$src" "$dst"
echo "repair_probe: copied $src to $dst"
python3 kit.py retire --work "$dst" --stage repair
python3 kit.py repair --work "$dst"
echo "repair_probe: gate lines (original, then the copy)"
grep -h "Open issues by reviewer agreement" "$src/out/QUALITY_REPORT.md" "$dst/out/QUALITY_REPORT.md"
