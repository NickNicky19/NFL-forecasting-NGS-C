# Historical exact-offer probability results

**Receptions, the primary comparison.** On 485 known outcomes across 56 games, full-strength calibration reduced Brier loss from 0.268894 to 0.259951. The paired change was −0.008943 (95% game-cluster interval −0.013219 to −0.004277). Log loss fell from 0.744450 to 0.720247. A constant 0.50 forecast scored 0.250000 Brier and 0.693147 log loss. The reception direct threshold control scored 0.265057 and 0.730382. All four weekly Brier changes favored calibration. These games were exposed historical development evidence.

On known reception offers, mean full-strength Over probability fell from 62.73% to 57.44%. Overs occurred 50.52% of the time. Direction improved by one correct decision, from 266 to 267 out of 485. The calibrated product won 178 of 329 Over decisions and 89 of 156 Under decisions. Its game-cluster hit-rate difference interval spans −2.14 to +2.33 percentage points. Output was available on 582 of 583 offers, including 96 unresolved and one DNP. The remaining offer had insufficient fallback-history support and an unknown outcome. Allowing either resolution on every paired unknown gives a Brier-difference range of −0.018217 to −0.000980.

## Probability scores on external offers

Each cell gives raw → complete-system Brier. The full-system log column gives raw → complete-system natural-log loss. A repeated value in a raw-fallback category follows the frozen calibration rule. All 2,303 external half-points were unclassified by line tier, across 753 player-games and 56 games. The frame contains 2,201 DK and 102 Sleeper rows. Each strength returned 2,301 estimates. There were 1,960 decided cases, 341 unknowns, two DNPs and zero pushes. Two of the unknowns had unavailable residual forecasts.

| Category | Offers / available / decided | None | Half | Full | Full log loss | Full own Over W–L | Full own Under W–L | W8 treatment |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| pass_yd | 112 / 112 / 110 | 0.2767 → 0.2767 | 0.2808 → 0.2808 | 0.2920 → 0.2920 | 0.8011 → 0.8011 | 39–40 | 16–15 | raw fallback |
| pass_td | 112 / 112 / 80 | 0.2460 → 0.2460 | 0.2567 → 0.2567 | 0.2637 → 0.2637 | 0.7363 → 0.7363 | 22–17 | 24–17 | raw fallback |
| pass_cmp | 111 / 111 / 109 | 0.2784 → 0.2784 | 0.2811 → 0.2811 | 0.2872 → 0.2872 | 0.7876 → 0.7876 | 44–49 | 10–6 | raw fallback |
| pass_att | 111 / 111 / 109 | 0.2677 → 0.2677 | 0.2688 → 0.2688 | 0.2749 → 0.2749 | 0.7670 → 0.7670 | 31–39 | 22–17 | raw fallback |
| pass_int | 101 / 101 / 67 | 0.1693 → 0.1693 | 0.1702 → 0.1702 | 0.1742 → 0.1742 | 0.5386 → 0.5386 | 57–8 | 1–1 | raw fallback |
| rush_yd | 290 / 290 / 262 | 0.2761 → 0.2855 | 0.2790 → 0.2895 | 0.2830 → 0.2941 | 0.7757 → 0.7950 | 36–40 | 83–103 | intercept |
| rush_att | 162 / 162 / 156 | 0.2813 → 0.2813 | 0.2815 → 0.2815 | 0.2809 → 0.2809 | 0.7620 → 0.7620 | 31–48 | 43–34 | raw fallback |
| rec | 583 / 582 / 485 | 0.2678 → 0.2557 | 0.2679 → 0.2569 | 0.2689 → 0.2600 | 0.7445 → 0.7202 | 178–151 | 89–67 | intercept |
| rec_yd | 587 / 586 / 483 | 0.2607 → 0.2548 | 0.2598 → 0.2549 | 0.2626 → 0.2592 | 0.7338 → 0.7225 | 219–160 | 54–50 | intercept |
| rush_rec_yd | 134 / 134 / 99 | 0.2641 → 0.2641 | 0.2632 → 0.2632 | 0.2676 → 0.2676 | 0.7538 → 0.7538 | 51–34 | 8–6 | raw fallback |
| Inherited anytime TD | — | — | — | — | — | — | — | Separate YES event |
| Exact chart PPR | — | — | — | — | — | — | — | Missing qualified offer contract |

W6–7 furnished 30 supported category/source/strength residual banks out of 60. Reception provider history contained 375 player-games in 28 games; the reception history-fallback bank had seven player-games. W8 supported nine of 30 intercepts, covering receptions, receiving yards and rushing yards at each strength. Per strength, 1,458 evaluation forecasts used a fitted intercept and 843 returned the raw probability. The full reception intercept was −0.247299 on 105 W8 cases in 14 games (59 Overs, 46 Unders). Calibration made rushing-yard Brier and log loss worse at all three strengths. No H1 raw endpoint contradicted a known outcome. [All strengths, weeks, scores, own decisions and reliability bins](H1-scores.json.gz) · [Source, book and calibration contribution](H1-strata.json.gz) · [Interpretable bin estimates and residual banks](fit.json.gz)

Each forecast record includes the exact book, threshold, player, game, role, input version, three point centers and all available Under/push/Over triples. Raw, half-count smoothing only, calibrated-with-fallback, direct reception and neutral are separately typed. The direct table used all-bin fallback in its sparsest interval. Exact W8 supports and the bound on each missing estimate are retained in the fitted bank records. [Frozen case probabilities](probabilities.json.gz) · [Paired differences, intervals, unknown bounds and leave-one-week-out](H1-paired.json.gz) · [Outcome states](outcomes.json.gz)

## Pre-slate selection policies

Each procedure selected 12 Overs and 12 Unders in every week. Counts give wins–losses and separate unresolved and void selections. The Website reference reproduced all 96 original ordered replay pick records. Probability lists use the registered calibrated estimate with raw fallback. The rank-only diagnostic keeps Website-eligible same-side opportunities before reordering them.

| Ranking | Over W–L | Unknown / void | Under W–L | Unknown / void | First six Under all-hit weeks |
|---|---:|---:|---:|---:|---:|
| Website full scaled gap | 24–18 | 5 / 1 | 36–9 | 3 / 0 | 1/4 |
| No adjustment probability | 27–15 | 5 / 1 | 30–18 | 0 / 0 | 1/4 |
| Half adjustment probability | 25–15 | 7 / 1 | 33–14 | 1 / 0 | 1/4 |
| Full adjustment probability | 24–17 | 6 / 1 | 30–17 | 1 / 0 | 0/4 |
| No adjustment rank only | 26–15 | 6 / 1 | 31–16 | 1 / 0 | 1/4 |
| Half adjustment rank only | 25–16 | 6 / 1 | 33–14 | 1 / 0 | 1/4 |
| Full adjustment rank only | 24–17 | 6 / 1 | 29–18 | 1 / 0 | 0/4 |

Full-strength probability ranking produced 58.54% decided Over wins against the Website’s 57.14%, and 63.83% Under wins against 80.00%. At equal capacity the week-cluster intervals for the differences were −11.26 to +15.39 percentage points for Overs and −28.44 to −3.36 for Unders. Four weeks give limited precision. Full probability and Website shared 28 of 48 Over slots and 29 of 48 Under slots. Website margin abstained once on the full-probability Under lists. Both directions on each selected mask, unmatched legs, weekly capacity and eligibility appear in the list grades.

| Week | No adjustment O / U | Half O / U | Full O / U | Website O / U | All-hit first-six Under policies |
|---|---|---|---|---|---|
| 9 | 5–6 / 9–3 | 6–4 / 10–1 | 5–4 / 10–1 | 5–5 / 10–1 | — |
| 10 | 8–1 / 5–7 | 5–3 / 7–5 | 5–4 / 7–5 | 7–4 / 7–4 | — |
| 11 | 6–5 / 5–7 | 6–5 / 5–7 | 6–6 / 5–7 | 7–4 / 8–4 | — |
| 12 | 8–3 / 11–1 | 8–3 / 11–1 | 8–3 / 8–4 | 5–5 / 11–0 | none, half, Website |

All first-six Under tickets in these four replay weeks resolved statistically as all-hit or failed; every failed ticket included a known loss. Leg probabilities are conditional on the individual player’s appearance. A joint probability for six legs, including participation, remains unidentified. [Exact weekly ordered players, offers, probabilities and settlements](WEEKLY_MEMBERSHIPS.csv) · [Pregrade ordered ordinals](ordered-lists.json.gz) · [Weekly list grades, overlaps, side reliability and first six](list-grades.json.gz) · [Cumulative policy results and whole-week intervals](list-summary.json)

## Saved native distributions and markets

On its W4–9 archive, C’s M3-0 reception Leaf law scored 0.248943 Brier and 0.693959 log loss on 578 settled rows. C’s direct HGB scored 0.258256 and 0.714178 on its 442 W4–7 rows. On 332 shared decisive cases the Leaf-minus-HGB Brier difference was −0.009987 (game-cluster interval −0.016342 to −0.004140). On 146 shared completion cases B’s saved FTN B2 law scored 0.270290 and 0.737009; the direct count GLM scored 0.324559 and 1.680673. The paired Brier difference was −0.054269 (−0.098993 to −0.008319). B’s horizon is kickoff-left-limit. Neither native archive supplied a certified same-origin H1 comparator. A’s published Leaf evidence retains its own W1–7 panel. A’s protected joins stay closed. Neither same-book nor independent-book prices passed the exact-line, time and price-contract requirements. [Native weekly availability, proper scores, uncertainty and paired cases](H2-saved-comparisons.json.gz) · [Registered candidates and prior evidence](../CANDIDATES.json)

## Interpretation and review

W6–7 training used an unidentified earlier model version, W8 calibration used the field-goal identity model, and W9–12 used presence-strict-v2. Previously adjudicated outcomes have later-vintage limitations. The historical boards qualify for common pre-slate development replay. Original quote and early training-label publication times are unverified; the authenticated as-of evaluation has no established cases. W1–3 lack recovered boards, W4 is partial, and W5 is stale. Week-cluster list intervals and game-within-week score intervals describe these exposed samples. Multiple descriptive comparisons cannot confirm a future category or strength winner.

C published and reopened the exact probabilities, fitted state and ordered selections at 121de616 before evaluation. B is assigned the independent C estimator, score, chronology and list check. Website owns unchanged-selector parity and independent verification of the B-origin offer binding and arithmetic. Author readback establishes body identity; each reviewer records its own receipt and review scope. [Pregrade hosted readback](PRE_GRADE_READBACK.json) · [Review and reproduction index](REVIEW.json)

All probability, ranking and ticket products remain SHADOW. The planned W14–18 confirmation has no original probability observations in this historical package. Full-strength v3 retains its live Website role. The separate Lab reports receipt of the six handoff files and 26-section specification; no new Lab features entered the estimators. Weekly A/B/C forecasts and Website O0/O1 continue on their owner schedules and accounts. For the separate KC–LA Thursday origin the input cutoff is December 4 at 00:45 UTC and immutable issuance is due at 01:00 UTC.
