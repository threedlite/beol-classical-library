# Probe: grammar questions to the local models, scored against the Perseus treebank

Written by `scripts/probe_treebank_questions.py` (docstring: what is asked and how it is scored). `head` is strict (the AGDT head) and lenient (the head's own head accepted when the gold head is an Aux*, COORD or APOS node). A row marked *in training* is a system whose parser trained on the gold works; its figure is an upper bound.

## Run 2026-11-18 22:28

gold: 33 file(s), 8732 eligible sentences, 20 asked, seed 1, 8–40 content tokens; one call per question, temperature 0.

| model | main_verb | pos | case | lemma | head | head lenient | cut off | s/call |
|---|---|---|---|---|---|---|---|---|
| OGA (in training) | 17/20 (85%) | 19/20 (95%) | 19/20 (95%) | 17/20 (85%) | 18/20 (90%) | 18/20 (90%) | 0 | 0.0 |
| pyaegean (in training) | 16/20 (80%) | 17/20 (85%) | 17/20 (85%) | 17/20 (85%) | 15/20 (75%) | 15/20 (75%) | 0 | 0.0 |
| gemma4:31b | 19/20 (95%) | 19/20 (95%) | 19/20 (95%) | 16/20 (80%) | 11/20 (55%) | 13/20 (65%) | 0 | 0.6 |
| muse-glimmer:latest | 20/20 (100%) | 20/20 (100%) | 20/20 (100%) | 16/20 (80%) | 17/20 (85%) | 18/20 (90%) | 0 (7 retried) | 3.6 |
| granite4.1:30b | 19/20 (95%) | 17/20 (85%) | 15/20 (75%) | 14/20 (70%) | 11/20 (55%) | 12/20 (60%) | 0 | 0.2 |

## Agreement between two systems (no gold; disagreement is a lower bound on error)

Read against the convention floor: the row comparing the Perseus gold with GLAUx's own copy of the same manual trees measures scheme and tokenisation convention, not error. `pos` folds GLAUx's `b` into `c`; `relation` ignores the `_CO`/`_AP` suffix; elliptical nodes are left out; a token only one side has is not compared.

| systems | what | tokens | aligned | lemma | pos | postag | head | relation | measured |
|---|---|---|---|---|---|---|---|---|---|
| AGDT gold vs GLAUx manual copy | tlg0059.tlg001.perseus-grc1.tb.xml / 0059-001.xml | 6097 / 6151 | 6044 | 4979/5136 (96.9%) | 4430/5136 (86.3%) | 3549/5136 (69.1%) | 4815/5136 (93.8%) | 4726/5136 (92.0%) | 2026-11-17 18:46 |
| AGDT gold vs OGA (in training) | 33 works | 548781 / 2050888 | 461434 | 388615/403321 (96.4%) | 389972/403321 (96.7%) | 377973/403321 (93.7%) | 346798/403321 (86.0%) | 363641/403321 (90.2%) | 2026-11-17 18:48 |
| OGA vs GLAUx | tlg0005.tlg002.perseus-grc2 / 0005-002.xml | 2041 / 2055 | 2008 | 1572/1740 (90.3%) | 1468/1740 (84.4%) | 1211/1740 (69.6%) | 1255/1740 (72.1%) | 1348/1740 (77.5%) | 2026-11-17 18:48 |
| OGA vs GLAUx | tlg0081.tlg013.1st1K-grc1 / 0081-012.xml | 11043 / 23402 | 9312 | 8114/8479 (95.7%) | 7108/8479 (83.8%) | 6247/8479 (73.7%) | 5722/8479 (67.5%) | 7006/8479 (82.6%) | 2026-11-17 18:48 |
| OGA vs GLAUx | tlg0545.tlg002.perseus-grc2 / 0545-002.xml | 43745 / 44160 | 42997 | 36482/38182 (95.5%) | 32702/38182 (85.6%) | 30064/38182 (78.7%) | 31304/38182 (82.0%) | 33653/38182 (88.1%) | 2026-11-17 18:48 |
| AGDT gold vs GLAUx | 12 works, GLAUx analysis=manual sentences only | 185085 / 1801566 | 183734 | 155180/161598 (96.0%) | 142602/161598 (88.2%) | 122577/161598 (75.9%) | 154955/161598 (95.9%) | 155022/161598 (95.9%) | 2026-11-17 20:42 |
| AGDT gold vs GLAUx | tlg0016.tlg001.perseus-grc1.1.tb.xml / 0016-001.xml, GLAUx analysis=auto sentences only | 32752 / 209843 | 32546 | 2534/2719 (93.2%) | 2272/2719 (83.6%) | 1957/2719 (72.0%) | 2044/2719 (75.2%) | 2211/2719 (81.3%) | 2026-11-17 20:46 |
| AGDT gold vs GLAUx (PROIEL import) | tlg0016.tlg001.perseus-grc1.1.tb.xml / 0016-001.xml, GLAUx (PROIEL import) analysis=manual sentences only | 32752 / 209843 | 32546 | 24529/26203 (93.6%) | 22421/26203 (85.6%) | 18080/26203 (69.0%) | 21824/26203 (83.3%) | 22560/26203 (86.1%) | 2026-11-17 20:46 |
| AGDT gold vs pyaegean (in training) | tlg0059.tlg001.perseus-grc1.tb.xml / tlg0059.tlg001.perseus-grc1.pyaegean.conllu | 6097 / 6097 | 6097 | 5100/5172 (98.6%) | 4939/5172 (95.5%) | 4759/5172 (92.0%) | 3760/5172 (72.7%) | 3438/5172 (66.5%) | 2026-11-17 20:56 |
| AGDT gold vs pyaegean raw UD heads (in training) | tlg0059.tlg001.perseus-grc1.tb.xml / tlg0059.tlg001.perseus-grc1.pyaegean.conllu | 6097 / 6097 | 6097 | 5100/5172 (98.6%) | 4939/5172 (95.5%) | 4759/5172 (92.0%) | 2405/5172 (46.5%) | 0/5172 (0.0%) | 2026-11-17 20:56 |
| AGDT gold vs pyaegean (in training) | 33 works | 548781 / 543884 | 524069 | 446619/454972 (98.2%) | 450477/454972 (99.0%) | 439761/454972 (96.7%) | 363406/454972 (79.9%) | 348934/454972 (76.7%) | 2026-11-17 23:26 |
| AGDT gold vs pyaegean raw UD heads (in training) | 33 works | 548781 / 543884 | 524069 | 446619/454972 (98.2%) | 450477/454972 (99.0%) | 439761/454972 (96.7%) | 248187/454972 (54.5%) | 0/454972 (0.0%) | 2026-11-17 23:26 |
| AGDT gold vs pyaegean (in training) | tlg0016.tlg001.perseus-grc1.1.tb.xml / tlg0016.tlg001.perseus-grc1.1.pyaegean.conllu | 32752 / 32752 | 32752 | 28179/29065 (97.0%) | 28917/29065 (99.5%) | 27909/29065 (96.0%) | 24271/29065 (83.5%) | 23247/29065 (80.0%) | 2026-11-17 23:26 |
| AGDT gold vs OGA (in training) | tlg0016.tlg001.perseus-grc1.1.tb.xml / conllu | 32752 / 208528 | 32471 | 27325/28852 (94.7%) | 28003/28852 (97.1%) | 27177/28852 (94.2%) | 25094/28852 (87.0%) | 26260/28852 (91.0%) | 2026-11-17 23:26 |

## Voting between systems on gold (step 6, lever 1)

On the content tokens every listed system annotates: *agreed* is the share where a majority (both, for two) give one value and *right* how often that value is the gold's; *best single* is the best system alone on the same tokens; *oracle* the share where some system is right. The rest, 100 − agreed, is what adjudication must decide. Systems marked *in training* saw the gold.

| systems | what | tokens | field | agreed | right when agreed | best single | oracle | measured |
|---|---|---|---|---|---|---|---|---|
| OGA (in training) + pyaegean (in training) | 33 works | 382239 | lemma | 97.4% | 98.6% | pyaegean 98.2% | 98.5% | 2026-11-18 17:46 |
| OGA (in training) + pyaegean (in training) | 33 works | 382239 | pos | 97.0% | 99.4% | pyaegean 99.0% | 99.3% | 2026-11-18 17:46 |
| OGA (in training) + pyaegean (in training) | 33 works | 382239 | postag | 93.5% | 98.5% | pyaegean 96.6% | 98.3% | 2026-11-18 17:46 |
| OGA (in training) + pyaegean (in training) | 33 works | 382239 | head | 77.0% | 95.4% | OGA 86.2% | 93.3% | 2026-11-18 17:46 |
| OGA (in training) + pyaegean (in training) | 33 works | 382239 | relation | 74.9% | 96.7% | OGA 90.2% | 95.0% | 2026-11-18 17:46 |
| OGA (in training) + pyaegean (in training) + GLAUx | tlg0016.tlg001.perseus-grc1.1.tb.xml | 28842 | lemma | 99.7% | 96.5% | pyaegean 96.9% | 97.5% | 2026-11-18 17:47 |
| OGA (in training) + pyaegean (in training) + GLAUx | tlg0016.tlg001.perseus-grc1.1.tb.xml | 28842 | pos | 99.7% | 98.6% | pyaegean 99.5% | 99.7% | 2026-11-18 17:47 |
| OGA (in training) + pyaegean (in training) + GLAUx | tlg0016.tlg001.perseus-grc1.1.tb.xml | 28842 | postag | 98.1% | 95.9% | pyaegean 96.0% | 98.3% | 2026-11-18 17:47 |
| OGA (in training) + pyaegean (in training) + GLAUx | tlg0016.tlg001.perseus-grc1.1.tb.xml | 28842 | head | 95.5% | 91.3% | OGA 87.0% | 95.9% | 2026-11-18 17:47 |
| OGA (in training) + pyaegean (in training) + GLAUx | tlg0016.tlg001.perseus-grc1.1.tb.xml | 28842 | relation | 96.9% | 93.9% | OGA 91.0% | 96.9% | 2026-11-18 17:47 |

## Adjudication between two parsers' heads (step 6, lever 2; `scripts/probe_adjudicate.py`)

Sampled gold sentences with at least one token the two systems attach differently; one call per sentence shows every such token with its two candidate heads and asks for a choice. *right* is the gold head, *lenient* accepts the head's own head when the gold head is an Aux*, COORD or APOS node; *first*/*second* are the mechanical baselines of always taking that system, strict and lenient alike; *neither* the tokens no choice can win; *invalid* an answer that names neither candidate; *prompt* is `bare` (sentence and candidates only) or `guidelines` (the scheme's head conventions added to the system prompt), `+witness` when the kit's own translation of the passage is shown; *pool* is `all` gold sentences or the `witnessed` ones (those whose work has a kit translation in the clone).

| model | systems | prompt | pool | sentences | open tokens | right | lenient | first right | first lenient | second right | second lenient | neither | invalid | cut off | s/call | measured |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| gemma4:31b | OGA / pyaegean | bare | all | 100 | 279 | 137/279 (49%) | 165/279 (59%) | 120/279 (43%) | 129/279 (46%) | 131/279 (47%) | 166/279 (59%) | 28/279 (10%) | 21 | 0 | 1.0 | 2026-11-19 10:06 |
| muse-glimmer:latest | OGA / pyaegean | bare | all | 100 | 279 | 134/279 (48%) | 160/279 (57%) | 120/279 (43%) | 129/279 (46%) | 131/279 (47%) | 166/279 (59%) | 28/279 (10%) | 24 | 4 (68 retried) | 14.8 | 2026-11-19 10:06 |
| granite4.1:30b | OGA / pyaegean | bare | all | 100 | 279 | 126/279 (45%) | 158/279 (57%) | 120/279 (43%) | 129/279 (46%) | 131/279 (47%) | 166/279 (59%) | 28/279 (10%) | 2 | 0 | 0.5 | 2026-11-19 10:06 |
| gemma4:31b | OGA / pyaegean | guidelines | all | 100 | 279 | 147/279 (53%) | 170/279 (61%) | 120/279 (43%) | 129/279 (46%) | 131/279 (47%) | 166/279 (59%) | 28/279 (10%) | 20 | 0 | 1.1 | 2026-11-20 00:03 |
| granite4.1:30b | OGA / pyaegean | guidelines | all | 100 | 279 | 133/279 (48%) | 162/279 (58%) | 120/279 (43%) | 129/279 (46%) | 131/279 (47%) | 166/279 (59%) | 28/279 (10%) | 7 | 0 | 0.5 | 2026-11-20 00:03 |
| muse-glimmer:latest | OGA / pyaegean | guidelines | all | 100 | 279 | 128/279 (46%) | 143/279 (51%) | 120/279 (43%) | 129/279 (46%) | 131/279 (47%) | 166/279 (59%) | 28/279 (10%) | 76 | 15 (81 retried) | 18.5 | 2026-11-20 00:03 |
| gemma4:31b | OGA / pyaegean | bare | witnessed | 100 | 280 | 125/280 (45%) | 159/280 (57%) | 124/280 (44%) | 141/280 (50%) | 136/280 (49%) | 169/280 (60%) | 20/280 (7%) | 32 | 0 | 1.1 | 2026-11-20 08:18 |
| granite4.1:30b | OGA / pyaegean | bare | witnessed | 100 | 280 | 120/280 (43%) | 152/280 (54%) | 124/280 (44%) | 141/280 (50%) | 136/280 (49%) | 169/280 (60%) | 20/280 (7%) | 1 | 0 | 0.5 | 2026-11-20 08:18 |
| muse-glimmer:latest | OGA / pyaegean | bare | witnessed | 100 | 280 | 136/280 (49%) | 168/280 (60%) | 124/280 (44%) | 141/280 (50%) | 136/280 (49%) | 169/280 (60%) | 20/280 (7%) | 7 | 1 (52 retried) | 12.8 | 2026-11-20 08:18 |
| gemma4:31b | OGA / pyaegean | bare+witness | witnessed | 100 | 280 | 133/280 (48%) | 169/280 (60%) | 124/280 (44%) | 141/280 (50%) | 136/280 (49%) | 169/280 (60%) | 20/280 (7%) | 26 | 0 | 1.2 | 2026-11-20 08:45 |
| granite4.1:30b | OGA / pyaegean | bare+witness | witnessed | 100 | 280 | 108/280 (39%) | 140/280 (50%) | 124/280 (44%) | 141/280 (50%) | 136/280 (49%) | 169/280 (60%) | 20/280 (7%) | 24 | 0 | 0.6 | 2026-11-20 08:45 |
| muse-glimmer:latest | OGA / pyaegean | bare+witness | witnessed | 100 | 280 | 131/280 (47%) | 160/280 (57%) | 124/280 (44%) | 141/280 (50%) | 136/280 (49%) | 169/280 (60%) | 20/280 (7%) | 22 | 3 (58 retried) | 13.5 | 2026-11-20 08:45 |
