#!/bin/bash
# Slice trials 1-5 on Meditations book 1 as run on 2026-11-06 (GREEK_PLAN.md 6.2; results in
# works/_greek/TRIALS.md). Each trial directory holds its work.json (the one setting that changed);
# trials 2 and 3 were first run with --against only and judged against their drafts afterwards, which
# this script does in order. Re-running recomputes every result from the current kit and models.
set -u
cd "$(dirname "$0")/.."
T=works/_greek/trials
bash scripts/greek_trial.sh $T/1_baseline                      > $T/1_baseline/full.log 2>&1
bash scripts/greek_trial.sh $T/2_fixes        $T/1_baseline    > $T/2_fixes/full.log 2>&1
bash scripts/greek_trial.sh $T/3_predict8192  $T/2_fixes       > $T/3_predict8192/full.log 2>&1
bash scripts/greek_trial.sh $T/4_low          $T/3_predict8192 > $T/4_low/full.log 2>&1
bash scripts/greek_trial.sh $T/5_medium       $T/3_predict8192 > $T/5_medium/full.log 2>&1
