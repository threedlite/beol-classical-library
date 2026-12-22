# Pilot: 40-chunk test bed for kit changes

Same source, chunks, glossary and calibration as `works/muqaddimah` (copied, not rebuilt),
run with `--sample 10` (10 blocks of 4 consecutive chunks spread over the book). Every kit
change is tried here first and judged against the same chunks of the reference run
(`kit.py eval --work works/muqaddimah_pilot --sample 10 --against ../snapshots/muqaddimah_r1`)
and against the previous pilot. See `../../EFFICIENCY_PLAN.md`. Not a published work.
