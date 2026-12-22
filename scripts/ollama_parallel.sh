#!/bin/bash
# Set Ollama's concurrent-sequence count (OLLAMA_NUM_PARALLEL) through a systemd drop-in and restart the
# service (docs/REPRODUCING.md; GREEK_PLAN.md 4.5). The kit sends three requests at a time, so N=3.
# Needs root; the user runs it:  sudo bash scripts/ollama_parallel.sh 3
set -e
N=${1:?usage: ollama_parallel.sh N}
mkdir -p /etc/systemd/system/ollama.service.d
printf '[Service]\nEnvironment="OLLAMA_NUM_PARALLEL=%s"\n' "$N" > /etc/systemd/system/ollama.service.d/parallel.conf
systemctl daemon-reload
systemctl restart ollama
systemctl --no-pager show ollama -p Environment
