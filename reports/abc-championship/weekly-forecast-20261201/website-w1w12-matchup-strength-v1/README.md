# Website matchup strength, 2026 Weeks 1–12

On the four W9–12 pre-slate boards, full strength led the Top Under lists with **36 wins and 9 losses on 45 decided picks (80%), plus three unresolved**. No adjustment selected the most winning Overs. Every arm had one all-hit first-six week, W12. These were arm-specific, exposed historical selections under the presence-strict-v2 control. All alternatives remain SHADOW. Website’s live v3 full-strength baseline continues.

| Extra strength | Top Overs W–L | Over unknown / DNP | Top Unders W–L | Under unknown | First-six leg W–L | All-hit weeks |
|---|---:|---:|---:|---:|---:|---:|
| None | 27–20 | 0 / 1 | 31–14 | 3 | 18–6 | 1/4 |
| Half | 23–20 | 4 / 1 | 34–11 | 3 | 19–5 | 1/4 |
| Full | 24–18 | 5 / 1 | 36–9 | 3 | 19–5 | 1/4 |

Each arm selected 48 per side. There were no pushes in these lists. Four weeks and overlapping bets limit inference. The final report retains each week’s losses, list overlaps and week-level uncertainty. [Weekly selections](https://github.com/NickNicky19/nicks-expert-nfl-picks/blob/13a63adf9630b4d0f4b83bdcbfcb061771a87861/reports/matchup-strength-2026-w1-w12-v1/native/WEEKLY_SELECTIONS.csv) · [Paired week comparisons](https://github.com/NickNicky19/nicks-expert-nfl-picks/blob/13a63adf9630b4d0f4b83bdcbfcb061771a87861/reports/matchup-strength-2026-w1-w12-v1/native/PAIRED_WEEK_SELECTIONS.json)

## Native numerical points, strict directions and ordinary margins

On W9–12, no adjustment had the lowest observed MAE in nine of ten numerical categories. Passing attempts favored full strength among provider-based cases and half strength after including exact saved history fallbacks. Across W6–12 the 100-game board contained 8,664 provider-based points (4,925 known, three DNP, 3,736 unknown) and 1,853 fallbacks (100 known, 1,753 unknown). Ordinary-margin and strict crossing use different decision rules. On the provider panel half strength had the highest observed W9–12 ordinary-margin accuracy in eight categories. Half and full made identical calls on the 1,107 offers both decided. [Full category, own-side and fallback results](NATIVE_STATUS.json) · [Website numerical report](https://github.com/NickNicky19/nicks-expert-nfl-picks/blob/13a63adf9630b4d0f4b83bdcbfcb061771a87861/reports/matchup-strength-2026-w1-w12-v1/native/RESULTS.md)

## Provider-only category comparison

The first two columns give the strength with the lowest observed MAE within each earlier control period. The W9–12 columns give known numerical outcomes, MAE and each arm’s own strict wins–losses. Triples are ordered zero, half, full. The machine-readable record includes separate Over and Under counts, abstentions, unknowns, ordinary-margin decisions and paired intervals. W6–7 has an unknown model tag, W8 uses the field-goal identity version, and W9–12 uses the presence-strict v2 control. All results are retrospective. [Category and product detail](PROVIDER_STATUS.json)

| Category | W6–7 lowest MAE α | W8 lowest MAE α | W9–12 known | W9–12 MAE, zero / half / full | W9–12 strict W–L, zero / half / full |
|---|---|---|---:|---|---|
| pass_yd | 0 | 0 | 112 | 54.827 / 56.578 / 59.359 | 58–52 / 55–55 / 56–54 |
| pass_td | 0 | 0.5 | 81 | 0.808 / 0.834 / 0.866 | 46–34 / 43–37 / 42–37 |
| pass_cmp | 1 | 1 | 112 | 4.347 / 4.370 / 4.466 | 55–54 / 51–58 / 54–55 |
| pass_att | 0.5 | 0 | 112 | 6.665 / 6.597 / 6.585 | 51–58 / 50–58 / 55–53 |
| pass_int | 1 | 1 | 72 | 0.732 / 0.738 / 0.744 | 41–25 / 42–25 / 44–23 |
| rush_yd | 0.5 | 1 | 343 | 19.137 / 19.429 / 19.818 | 145–117 / 136–126 / 131–130 |
| rush_att | 0 | 0.5 and 1 | 248 | 3.593 / 3.599 / 3.652 | 78–78 / 78–78 / 74–82 |
| rec | 0.5 | 0 | 786 | 1.337 / 1.343 / 1.356 | 261–219 / 266–213 / 268–214 |
| rec_yd | 0.5 | 0 | 778 | 18.915 / 19.055 / 19.299 | 280–203 / 277–206 / 279–204 |
| rush_rec_yd | 0 | 1 | 215 | 28.412 / 28.744 / 29.250 | 54–45 / 55–44 / 53–46 |
| Anytime TD | Factor bypass | Factor bypass | — | Separate event product | — |
| Exact chart PPR | Unsupported | Unsupported | — | Exact inherited contract unavailable | — |

On W9–12 passing yards, zero adjustment reduced MAE by 4.53 yards on 112 known cases from 58 games. The descriptive game-bootstrap interval was −7.24 to −1.86 yards. On 110 jointly decided external offers from 56 games, the strict accuracy difference was +1.82 percentage points, with an interval of −6.31 to +9.26. Passing attempts favored full strength for MAE. Historical best columns remain exploratory.

## Evidence and review

W1–3 have no recovered common forecast board. W4 has later partial evidence. W5’s retained pre-slate board exceeded the 24-hour limit. W6–7 share a build with an unverified model tag, W8 used the field-goal identity version, and W9–12 used presence-strict-v2. Later-corrected inputs use a W13 vintage and the historical board roster as a membership proxy. Original-time v3 membership, historical quote clocks and commercial settlement remain unverified. Anytime TD retains its separate factor-bypass grades. Exact chart PPR remains unsupported. [All 144 week/category states](https://github.com/NickNicky19/nicks-expert-nfl-picks/blob/13a63adf9630b4d0f4b83bdcbfcb061771a87861/reports/matchup-strength-2026-w1-w12-v1/native/coverage.json) · [All historical lanes and weekly metrics](https://github.com/NickNicky19/nicks-expert-nfl-picks/blob/13a63adf9630b4d0f4b83bdcbfcb061771a87861/reports/matchup-strength-2026-w1-w12-v1/native/metrics.json.gz)

Website completed the hosted run. C reopened the run and artifact metadata, all 22 files in the final native publication, and B’s five provider/native review files. C verified Git object identities and the final manifest. The hosted ZIP download was unavailable on C’s route. B reopened that ZIP, independently checked 25,992 provider arm values, the original 134 frozen list histories and the supported sequential prefixes. B reported no discrepancies within scope. Website subsequently retained all 134 lists unchanged and added six W6 corrected-proxy side lists. C verified their final published bodies. B’s earlier receipt covers the original 134. [Hosted run](https://github.com/NickNicky19/nicks-expert-nfl-picks/actions/runs/46937095569) · [Final native bindings](https://github.com/NickNicky19/nicks-expert-nfl-picks/blob/13a63adf9630b4d0f4b83bdcbfcb061771a87861/reports/matchup-strength-2026-w1-w12-v1/native/BINDINGS.json) · [Independent review](https://github.com/NickNicky19/NFL-forecasting-V2/blob/0cca3ab3b330489fba671c765f330d7e541c4738/reports/website-w1w12-strength-review-20261202/B/provider-v1/README.md)

Sequential replay covered 44 retained updates. W7 lacked its first batch. W8 covered 14 retained pointer changes. W9–12 stopped after 9, 11, 4 and 6 updates respectively when a previously started player disappeared. First-six outcomes above use one frozen pre-slate list per arm and week. Archived original selections and the W12 original six keep their separate issuance and grader receipts. [Weekly coverage](WEEK_COVERAGE.json) · [Intake and measured costs](RECEIPTS.json)

The separately registered QB passing-yards successor has its own roster, origin and primary endpoint. Prospective strength retains the passing-INT primary. [Opportunity successor](../website-context-opportunity-shadow-v1/README.md) · [Weekly readiness](../owner-binding-v2/W13_READINESS_20261202.json)
