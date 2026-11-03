# Source accuracy report (read-only)
- database: C:\Projects\nfl_tracker\db\tracker.db
- canonical actuals source: ESPN; weeks with actuals: [1, 2, 3, 4, 5, 6, 7, 8]
- sources compared: ESPN, The Athletic, Yahoo (Yahoo and The Athletic both derive from Rotowire; not independent)

## Coverage (comparable player-weeks per source, any overlap)
- ESPN: 1988 comparable, 243 with complete projections
- The Athletic: 1432 comparable, 238 with complete projections
- Yahoo: 1768 comparable, 1327 with complete projections

## Missing scorable stats per source (counted over that source's comparable player-weeks)
A missing stat is scored as 0 in the error numbers below. A stat missing for every row of a
position is a systematic adapter/source gap, not noise. ESPN weekly projections for Weeks 2-6
have no receptions (mapped from Week 7 on, see ingestion/espn_weekly_stat_map.py); those rows are
locked and stay receptions-less.
- ESPN QB (n=244): interceptions 1/244, pass_tds 1/244, pass_yards 1/244
- ESPN RB (n=527): fumbles_lost 527/527, receiving_tds 8/527, receiving_yards 8/527, receptions 419/527, rush_tds 5/527, rush_yards 5/527
- ESPN WR (n=784): fumbles_lost 784/784, receiving_tds 5/784, receiving_yards 3/784, receptions 617/784, rush_tds 477/784, rush_yards 477/784
- ESPN TE (n=433): fumbles_lost 433/433, receiving_tds 1/433, receptions 331/433
- The Athletic QB (n=238): none
- The Athletic RB (n=446): fumbles_lost 446/446
- The Athletic WR (n=546): fumbles_lost 546/546
- The Athletic TE (n=202): fumbles_lost 202/202
- Yahoo QB (n=205): interceptions 3/205, pass_tds 3/205, pass_yards 3/205, rush_tds 2/205
- Yahoo RB (n=492): fumbles_lost 89/492, receiving_tds 2/492, rush_tds 1/492, rush_yards 1/492
- Yahoo WR (n=692): fumbles_lost 118/692, rush_tds 212/692, rush_yards 127/692
- Yahoo TE (n=379): fumbles_lost 56/379, receiving_tds 1/379

## All sources comparable (headline)
Same player-weeks for every source shown: n = 1194

| Source | MAE | Bias (actual - projected) | Complete projections |
|---|---|---|---|
| ESPN | 5.65 | +2.07 | 195/1194 (16%) |
| The Athletic | 5.39 | +0.44 | 195/1194 (16%) |
| Yahoo | 5.39 | +0.28 | 946/1194 (79%) |

## Shared stats: receptions removed from projected AND actual points
Fair three-way view for Weeks 2-6. Same basis as the 2026-10-07 baseline (Weeks 2-4: ESPN 4.62,
Yahoo 4.49, Athletic 4.52). Bias is actual - projected on the receptions-free score, so it is
not comparable to the PPR bias above. The complete columns still count receptions as a stat.

## Shared stats, all sources comparable
Same player-weeks for every source shown: n = 1194

| Source | MAE | Bias (actual - projected) | Complete projections |
|---|---|---|---|
| ESPN | 4.66 | -0.02 | 195/1194 (16%) |
| The Athletic | 4.58 | +0.16 | 195/1194 (16%) |
| Yahoo | 4.59 | +0.08 | 946/1194 (79%) |

## Shared stats, position QB
Same player-weeks for every source shown: n = 195

| Source | MAE | Bias (actual - projected) | Complete projections |
|---|---|---|---|
| ESPN | 5.81 | -0.56 | 195/195 (100%) |
| The Athletic | 5.79 | -0.04 | 195/195 (100%) |
| Yahoo | 5.96 | -0.65 | 194/195 (99%) |

## Shared stats, position RB
Same player-weeks for every source shown: n = 372

| Source | MAE | Bias (actual - projected) | Complete projections |
|---|---|---|---|
| ESPN | 4.89 | -0.24 | 0/372 (0%) |
| The Athletic | 4.77 | +0.01 | 0/372 (0%) |
| Yahoo | 4.69 | +0.29 | 311/372 (84%) |

## Shared stats, position WR
Same player-weeks for every source shown: n = 453

| Source | MAE | Bias (actual - projected) | Complete projections |
|---|---|---|---|
| ESPN | 4.23 | +0.15 | 0/453 (0%) |
| The Athletic | 4.15 | +0.26 | 0/453 (0%) |
| Yahoo | 4.16 | +0.12 | 295/453 (65%) |

## Shared stats, position TE
Same player-weeks for every source shown: n = 174

| Source | MAE | Bias (actual - projected) | Complete projections |
|---|---|---|---|
| ESPN | 3.98 | +0.59 | 0/174 (0%) |
| The Athletic | 3.94 | +0.43 | 0/174 (0%) |
| Yahoo | 3.95 | +0.36 | 146/174 (84%) |

### Shared stats: MAE by week
| Week | n | ESPN | The Athletic | Yahoo |
|---|---|---|---|---|
| 1 | 0 | - | - | - |
| 2 | 190 | 4.74 | 4.63 | 4.57 |
| 3 | 194 | 4.58 | 4.34 | 4.42 |
| 4 | 189 | 4.53 | 4.59 | 4.45 |
| 5 | 147 | 4.88 | 4.73 | 4.82 |
| 6 | 162 | 4.09 | 4.16 | 4.14 |
| 7 | 156 | 4.84 | 4.69 | 4.83 |
| 8 | 156 | 5.02 | 4.99 | 4.95 |

Weeks 2-4 only (to line up with the Oct 7 baseline):
n = 573; ESPN 4.62; The Athletic 4.52; Yahoo 4.48

## Complete projections only, all sources
Same player-weeks for every source shown: n = 194

| Source | MAE | Bias (actual - projected) | Complete projections |
|---|---|---|---|
| ESPN | 5.84 | -0.56 | 194/194 (100%) |
| The Athletic | 5.74 | -0.11 | 194/194 (100%) |
| Yahoo | 5.91 | -0.73 | 194/194 (100%) |

NOTE: fumbles_lost is missing for nearly every RB/WR/TE row in every source, so 'complete'
above is effectively QB-only. Read the position and fumbles_lost-excluded views below for
RB/WR/TE.

## Complete except fumbles_lost, all sources
Same player-weeks for every source shown: n = 375

| Source | MAE | Bias (actual - projected) | Complete projections |
|---|---|---|---|
| ESPN | 5.81 | +0.09 | 194/375 (52%) |
| The Athletic | 5.71 | +0.43 | 194/375 (52%) |
| Yahoo | 5.80 | +0.08 | 375/375 (100%) |

## Position QB: all sources comparable
Same player-weeks for every source shown: n = 195

| Source | MAE | Bias (actual - projected) | Complete projections |
|---|---|---|---|
| ESPN | 5.81 | -0.56 | 195/195 (100%) |
| The Athletic | 5.79 | -0.04 | 195/195 (100%) |
| Yahoo | 5.96 | -0.65 | 194/195 (99%) |

## Position QB: complete except fumbles_lost
Same player-weeks for every source shown: n = 194

| Source | MAE | Bias (actual - projected) | Complete projections |
|---|---|---|---|
| ESPN | 5.84 | -0.56 | 194/194 (100%) |
| The Athletic | 5.74 | -0.11 | 194/194 (100%) |
| Yahoo | 5.91 | -0.73 | 194/194 (100%) |

## Position RB: all sources comparable
Same player-weeks for every source shown: n = 372

| Source | MAE | Bias (actual - projected) | Complete projections |
|---|---|---|---|
| ESPN | 5.18 | +1.36 | 0/372 (0%) |
| The Athletic | 5.22 | +0.20 | 0/372 (0%) |
| Yahoo | 5.12 | +0.49 | 311/372 (84%) |

## Position RB: complete except fumbles_lost
Same player-weeks for every source shown: n = 92

| Source | MAE | Bias (actual - projected) | Complete projections |
|---|---|---|---|
| ESPN | 5.93 | +1.54 | 0/92 (0%) |
| The Athletic | 6.00 | +1.81 | 0/92 (0%) |
| Yahoo | 5.95 | +1.97 | 92/92 (100%) |

## Position WR: all sources comparable
Same player-weeks for every source shown: n = 453

| Source | MAE | Bias (actual - projected) | Complete projections |
|---|---|---|---|
| ESPN | 5.83 | +3.15 | 0/453 (0%) |
| The Athletic | 5.41 | +0.68 | 0/453 (0%) |
| Yahoo | 5.39 | +0.37 | 295/453 (65%) |

## Position WR: complete except fumbles_lost
Same player-weeks for every source shown: n = 42

| Source | MAE | Bias (actual - projected) | Complete projections |
|---|---|---|---|
| ESPN | 6.59 | -0.48 | 0/42 (0%) |
| The Athletic | 6.14 | -0.16 | 0/42 (0%) |
| Yahoo | 6.25 | -0.56 | 42/42 (100%) |

## Position TE: all sources comparable
Same player-weeks for every source shown: n = 174

| Source | MAE | Bias (actual - projected) | Complete projections |
|---|---|---|---|
| ESPN | 5.99 | +3.74 | 0/174 (0%) |
| The Athletic | 5.27 | +0.83 | 0/174 (0%) |
| Yahoo | 5.30 | +0.68 | 146/174 (84%) |

## Position TE: complete except fumbles_lost
Same player-weeks for every source shown: n = 47

| Source | MAE | Bias (actual - projected) | Complete projections |
|---|---|---|---|
| ESPN | 4.74 | +0.41 | 0/47 (0%) |
| The Athletic | 4.62 | +0.48 | 0/47 (0%) |
| Yahoo | 4.68 | +0.29 | 47/47 (100%) |

## Athletic vs Yahoo only (ESPN excluded: its Weeks 2-6 projections have no receptions)
These two are not independent (both derive from Rotowire); the comparison is for sanity,
not for choosing between independent opinions.

## Position QB: The Athletic vs Yahoo
Same player-weeks for every source shown: n = 199

| Source | MAE | Bias (actual - projected) | Complete projections |
|---|---|---|---|
| The Athletic | 5.83 | -0.09 | 199/199 (100%) |
| Yahoo | 5.95 | -0.74 | 197/199 (99%) |

## Position RB: The Athletic vs Yahoo
Same player-weeks for every source shown: n = 377

| Source | MAE | Bias (actual - projected) | Complete projections |
|---|---|---|---|
| The Athletic | 5.20 | +0.20 | 0/377 (0%) |
| Yahoo | 5.10 | +0.47 | 316/377 (84%) |

## Position WR: The Athletic vs Yahoo
Same player-weeks for every source shown: n = 454

| Source | MAE | Bias (actual - projected) | Complete projections |
|---|---|---|---|
| The Athletic | 5.42 | +0.70 | 0/454 (0%) |
| Yahoo | 5.40 | +0.39 | 295/454 (65%) |

## Position TE: The Athletic vs Yahoo
Same player-weeks for every source shown: n = 174

| Source | MAE | Bias (actual - projected) | Complete projections |
|---|---|---|---|
| The Athletic | 5.27 | +0.83 | 0/174 (0%) |
| Yahoo | 5.30 | +0.68 | 146/174 (84%) |

## MAE by week (all sources comparable)
| Week | n | ESPN | The Athletic | Yahoo |
|---|---|---|---|---|
| 1 | 0 | - | - | - |
| 2 | 190 | 5.65 | 5.45 | 5.40 |
| 3 | 194 | 5.63 | 5.20 | 5.23 |
| 4 | 189 | 6.03 | 5.50 | 5.36 |
| 5 | 147 | 5.91 | 5.56 | 5.64 |
| 6 | 162 | 5.13 | 5.10 | 5.04 |
| 7 | 156 | 5.44 | 5.30 | 5.49 |
| 8 | 156 | 5.68 | 5.69 | 5.60 |

Do not declare a winner from these numbers alone: compare the headline and complete-only
tables, and check that the gap exceeds week-to-week variation and sample size.
