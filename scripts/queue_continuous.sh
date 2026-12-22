#!/bin/bash
# Continuous Greek queue in development mode (GREEK_PLAN.md 4.11): `runqueue.py run` under `sg docker`
# so the viewer refresh step can reach the container when the login shell predates the docker group grant.
#   bash scripts/queue_continuous.sh [CONFIG]      CONFIG defaults to works/_greek/queue.json; the pid file
#                                                  and logs sit beside the config (works/_greek_oga/queue.json
#                                                  runs the OGA set, GREEK_PLAN.md 4.10).
#   setsid nohup bash scripts/queue_continuous.sh >> works/_greek/queue_continuous.log 2>&1 &
# The queue re-reads its config between batches and exits cleanly on a STOP file beside it, or after the
# last run of a `stop_after` item. Stop between batches: touch <dir>/STOP. Never kill a running batch to
# adopt a code change: kit stages run as subprocesses and pick up new code at the next batch; runqueue.py
# restarts itself in place between batches when it (or kit.py, util.py) was edited and compiles.
# The body is one compound command so bash parses the whole file before running it: an edit to this
# file while the queue runs does not reach the running copy (bash otherwise reads a script as it goes).
{
set -u
cd "$(dirname "$0")/.."
CONFIG="${1:-works/_greek/queue.json}"
DIR="$(dirname "$CONFIG")"
echo $$ > "$DIR/queue_continuous.pid"
echo "$(date '+%F %T') [queue-continuous] start ($CONFIG)"
sg docker -c "python3 runqueue.py run --config '$CONFIG'" >> "$DIR/queue_run.log" 2>&1
rc=$?
echo "$(date '+%F %T') [queue-continuous] queue exited rc=$rc"
exit
}
