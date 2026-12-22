#!/bin/bash
# Export the three Meditations translations (low, medium, high effort) into the local Perseus clone under
# their own edition labels and refresh the Scaife viewer, so the levels show side by side under
# tlg0562.tlg001 (GREEK_PLAN.md 4.10, 6.1). The high text is the chunk-300 confirmation run. Each export
# replaces or adds its own <ti:translation> in the clone's __cts__.xml, so the script is idempotent;
# nothing is committed. Docker runs through `sg docker` when the shell lacks the docker group.
#   [CLONE=path] bash scripts/install_meditations_levels.sh
set -u
cd "$(dirname "$0")/.."
G=works/_greek; CLONE=${CLONE:-$HOME/data-sources/canonical-greekLit}
D() { if docker ps >/dev/null 2>&1; then docker "$@"; else sg docker -c "docker $*"; fi; }
for pair in "pilot_tlg0562-low kit-eng1-low" "pilot_tlg0562_medium kit-eng1-medium" "pilot_tlg0562_c300 kit-eng1-high"; do
  set -- $pair
  if [ ! -s "$G/$1/out/meditations_en.cts.json" ]; then echo "skip $1: not assembled yet"; continue; fi
  echo "== export $1 as $2"
  python3 kit.py export --work "$G/$1" --into "$CLONE" --label "$2" || echo "   export of $1 failed (rc $?)"
done
echo "== clone status (nothing is committed):"; git -C "$CLONE" status --short
echo "== viewer refresh"
D exec scaife-viewer rm -rf /opt/scaife-viewer/src/cts_resolver_cache
D restart scaife-viewer && sleep 25
D exec -u scaife scaife-viewer python manage.py indexer --max-workers=4 | tail -2
echo "== served editions:"; curl -s http://localhost:8000/library/json/ | grep -o 'tlg0562.tlg001.kit-eng1-[a-z]*' | sort -u
echo "open http://localhost:8000/library/urn:cts:greekLit:tlg0562.tlg001/"
