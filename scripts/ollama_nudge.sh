#!/bin/bash
# Watchdog for a wedged ollama scheduler: when a client is waiting on ollama, a model is loaded, and the GPU has
# done nothing for three minutes, unload the loaded model(s) with `ollama stop`; ollama then serves the waiting
# requests and reloads the model, and the kit's runs go on by themselves (their requests wait up to 30 minutes
# and are retried). Seen 2026-11-30 after a second kit command had been run against the same ollama while the
# queue worked and then stopped: from then on every granite load served a few requests and stalled with the
# runner idle; the stall is in the server (a tiny direct request hangs too), so the real cure is restarting the
# ollama service, which needs root; this keeps the queue moving until then. Never touches a kit process.
#   setsid nohup bash scripts/ollama_nudge.sh >> works/_greek/ollama_nudge.log 2>&1 &
# Conditions, all three for 9 samples 20 s apart: GPU utilisation 0%, an established connection to port
# 11434, `ollama ps` not empty. A model loading from disk shows the same for a minute or two, hence the three
# minutes; stopping a model mid-load only makes it load again.
HOST=${OLLAMA_HOST:-localhost:11434}
idle=0
while true; do
  util=$(nvidia-smi --query-gpu=utilization.gpu --format=csv,noheader,nounits 2>/dev/null | head -1 | tr -d ' ')
  waiting=$(ss -tn 2>/dev/null | grep -c ":11434 ")
  loaded=$(curl -s -m 5 "http://$HOST/api/ps" | python3 -c 'import json,sys; print(" ".join(m["name"] for m in json.load(sys.stdin).get("models",[])))' 2>/dev/null)
  if [ "${util:-1}" = "0" ] && [ "${waiting:-0}" -gt 0 ] && [ -n "$loaded" ]; then idle=$((idle+1)); else idle=0; fi
  if [ "$idle" -ge 9 ]; then
    echo "$(date '+%F %T') wedged for 3 min (waiting connections $waiting, loaded: $loaded); ollama stop"
    for m in $loaded; do timeout 120 ollama stop "$m" >/dev/null 2>&1; echo "  stop $m rc=$?"; done
    idle=0; sleep 60
  fi
  sleep 20
done
