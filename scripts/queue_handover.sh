#!/bin/bash
# Hand the GPU from one queue to another: wait until the running continuous queue (its pid file) has
# exited *on purpose and with nothing left to do* — after finishing its `stop_after` item, or because
# nothing is pending in any of its passes — then start the continuous queue of the next config
# (GREEK_PLAN.md 4.10: the OGA set after the running Homer scholia volume, then the Perseus queue again).
#   setsid nohup bash scripts/queue_handover.sh works/_greek/queue.json works/_greek_oga/queue.json \
#       >> works/_greek_oga/queue_continuous.log 2>&1 &
#   setsid nohup bash scripts/queue_handover.sh works/_greek_oga/queue.json works/_greek/queue.json \
#       >> works/_greek/queue_continuous.log 2>&1 &            # the hand-back, armed before the OGA queue even starts
# Nothing is killed: the script only waits, checking once a minute (HANDOVER_POLL seconds; the tests set it
# short). The previous queue is "gone" when its pid file names no live queue_continuous.sh process, or
# does not exist yet. It counts as finished only when its QUEUE.md has gained a "(stop_after)" note or a
# "the queue is done" note since this script started (runqueue.py writes the first when the named item's
# last run ends, the second when nothing is pending or the deadline leaves nothing to start); a queue that
# exited for another reason (Ollama down, a preflight failure, a STOP file) is logged and waited for, so
# that the next queue never takes the GPU over unfinished work: restart the previous queue and this script
# goes on waiting. A STOP file is a plain stop, not a hand-over: it leaves the GPU idle on purpose.
# QUEUE_CONTINUOUS names the launcher (the tests pass a stub); the default is scripts/queue_continuous.sh.
# HANDOVER_BEFORE, if set, is a command run once the previous queue has finished and before the next one
# starts (the viewer's switch back to the clones set when the OGA queue hands the GPU back to the Perseus
# queue: `HANDOVER_BEFORE="bash ~/data-sources/scaife-local/scripts/switch-corpora.sh clones"`); its
# failure is logged and the next queue starts all the same, so the GPU never idles over a viewer fault.
# The body is one compound command so bash parses the whole file before running it: an edit does not
# reach a running copy.
{
set -u
cd "$(dirname "$0")/.."
FROM="$1"; NEXT="$2"
POLL="${HANDOVER_POLL:-60}"; LAUNCHER="${QUEUE_CONTINUOUS:-scripts/queue_continuous.sh}"
FROM_DIR="$(dirname "$FROM")"; PIDFILE="$FROM_DIR/queue_continuous.pid"; QUEUE_MD="$FROM_DIR/QUEUE.md"
notes() { grep -c -e "(stop_after)" -e "the queue is done" "$QUEUE_MD" 2>/dev/null || true; }
NOTES_AT_START=$(notes); NOTES_AT_START=${NOTES_AT_START:-0}
alive() { [ -f "$PIDFILE" ] && p="$(cat "$PIDFILE" 2>/dev/null)" && [ -n "$p" ] && ps -o args= -p "$p" 2>/dev/null | grep -q queue_continuous; }
finished() { n=$(notes); [ "${n:-0}" -gt "$NOTES_AT_START" ]; }
echo "$(date '+%F %T') [handover] waiting for the queue of $FROM to finish (its stop_after item, or nothing pending) and exit, then starting $NEXT"
warned=0
while :; do
  if alive; then warned=0; sleep "$POLL"; continue; fi
  if finished && ! alive; then break; fi      # alive again: a pid file written between the two checks (a restart)
  if [ "$warned" -eq 0 ]; then
    if [ -f "$PIDFILE" ]; then echo "$(date '+%F %T') [handover] the queue of $FROM is not running and has not finished; waiting for it to be restarted (not starting $NEXT)"
    else echo "$(date '+%F %T') [handover] the queue of $FROM has not started yet (no pid file); waiting"; fi
    warned=1
  fi
  sleep "$POLL"
done
if [ -n "${HANDOVER_BEFORE:-}" ]; then
  echo "$(date '+%F %T') [handover] the queue of $FROM finished and exited; running first: $HANDOVER_BEFORE"
  if bash -c "$HANDOVER_BEFORE"; then echo "$(date '+%F %T') [handover] done: $HANDOVER_BEFORE"
  else rc=$?; echo "$(date '+%F %T') [handover] FAILED (rc=$rc): $HANDOVER_BEFORE; the next queue starts all the same"; fi
fi
echo "$(date '+%F %T') [handover] the queue of $FROM finished and exited; starting $NEXT"
exec bash "$LAUNCHER" "$NEXT"
}
