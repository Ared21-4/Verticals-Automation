# Methodology (Furniture)

The estimation, weighting, history-balance and calibration logic is the Fashion portal's, unchanged
(see `Downloads\Fashion automation\METHODOLOGY.md`; its worked numbers are Myntra's and Nykaa
Fashion's). This file records only what is specific to furniture.

## Platform identities (taken from the player sheets' own formulas)

```
Gross GMV           anchors (the sheets store gross)
Shipped GMV         = Gross GMV x (1 - cancellation %)
Returned GMV        = Gross GMV x returns %      Pepperfry
                    = Shipped GMV x returns %    Urban Ladder      (returns_base)
Net GMV             = Shipped GMV - Returned GMV
Gross transactions  = Gross GMV x 10^7 / AOV                      (a count, not Mn)
MTU (Mn)            = Gross transactions / 10^6
Orders shipped/day  = Shipped GMV x 10^7 / AOV / days in month
Category GMV        = category share x Shipped GMV                 (five categories)
Category items      = Category GMV x 10^7 / Category ASP
Items shipped       = sum of the categories
Platform ASP        = Shipped GMV x 10^7 / Items shipped           (a MIS-reported ASP is kept)
Metro (output row)  = Metro % + Tier 1 %     Others = Tier 2+ (the sheets' 2-way "Metro" row)
```

Returns % is the sheet's own "Returns(RTO+RVP)" row, estimated directly (`returns_direct`). Urban
Ladder's RTO and RVP rows are on a different base and do not sum to it, so no RTO + RVP = returns
check is run for furniture.

## Categories

Home furnishings, Furniture, Home Décor, Home improvement tools, Household. Share par_ids
1426-1430, ASP 498/499/500/502/503, GMV 7101-7105. Urban Ladder carries only the first three (tools
and household are blank in recent months, so they export as null).

## Channel distribution (Pepperfry)

```
Channel GMV by category = online (or studio) share x that channel's category mix x Shipped GMV
Contribution            = sum over both channels / Shipped GMV
Check                   = platform category share (Output) - Contribution
```

The run's category shares (par 1426-1430) are the target. With online share o fixed at the last
three months' mean, each category's gap `r = share - (o x on0 + (1-o) x off0)` is closed by moving
`on` and `off` in proportion to their own squared size (so each moves about the same relative
amount); `on` is then rescaled to total 1 and `off` follows from the identity. A 0.05% floor keeps
mixes positive; any residual it causes shows in Check. The sheet's last typed month (Sep'26) does not
itself reconcile (up to 4.7 points on Furniture), so the first reconciled month moves the mixes by
that much.

## Choices that differ from Fashion and BPC

| | Fashion / BPC | Furniture |
|---|---|---|
| Players | 11 each | 2 (Pepperfry, Urban Ladder) |
| History read from | first month in the sheet | Apr'21 (`start_month`) |
| Gross transactions | Mn | count (#); MTU = transactions / 10^6 |
| Upload percentages | 12.5 | 0.125, formatted as % |
| Wrong-player MIS guard | stop outside 0.2x-5x of last month | stop outside 0.6x-1.6x (`mis_level_bounds`) |
| Template | 178 rows (BPC) | 67 rows, the Furniture Output layout |

The tighter MIS bound exists because the two furniture players differ by only about 2x, so the
fashion/BPC bound would let one player's MIS through for the other.

## Limits

- No furniture MIS or expert-call write-up existed when this was built. The MIS reader is the
  generic one (sections Overall, Category GMV, Category ASP, Payment Split, Geographic Split) and was
  tested on a synthetic Pepperfry MIS (`tests/fixtures`); the first real MIS may surface label or unit
  differences. They are reported as findings, not guessed. Category lines are matched by name in
  `mis_generic.categories` (furniture, home furnishings, home decor, home improvement tools, household).
- Gross GMV is a formula (for example last month x a factor) rather than a typed figure in every
  month since May'25 for Pepperfry and since Dec'25 for Urban Ladder. Whether those months are
  actuals or the sheet owner's projections is not recorded in the workbook, and a history-only run
  builds on them either way. Check before relying on them.
- Unique visitors, Fulfilled+ share and Tier-I have no usable history in Pepperfry and export as null.
  Urban Ladder's unique-visitor unit is "Cr" in the sheet but the magnitudes do not match its sessions;
  it is carried as the sheet has it.
- The sheets' helper rows 82-90 are not part of the model; only Pepperfry's RTO%/RVP% rows (89/90)
  are read, because its own RTO/RVP rows (17/18) are empty.

## Consistency guards (December 2026)
- **Share bounds.** A percentage row whose last 12 months of history all sit between 0 and 100% (three points at
  least) is held to that range when an estimate overshoots it; the change is noted on the cell.
- **Splits close to 100%.** The sheet's own "= 1 - the rest" splits (listed in KNOWN_SPLITS, plus any
  split_groups in the player config) take the last member as what the others leave, when that moves it by
  no more than one point.
- **Blank MIS categories.** A category the MIS leaves blank or at zero, and that has history, keeps a share
  estimated from that history; the reported categories are scaled to leave room for it and the finding
  MIS_CATEGORY_BLANK_KEPT is raised. Its GMV is marked estimated, not derived from the MIS.
- **Coverage cap.** The prior month's category coverage used to scale estimated shares is capped at 100%.- **Reconciliation checks.** The Analysis sheet carries, under the headline figures, the sum of category shipped GMV and of category shares with a check against the platform's shipped GMV and against 100%, in every month column. A check within 0.005 Cr (0.05 points for a share) shows green, anything else red. A red cell in an earlier month is a gap in the source sheet, not in this month's estimate.

## The MIS is checked against history, not taken as a hard input

A MIS is one month's view from one source. Applied as a hard input, a category the MIS defines differently or books late
jumps against last month, and its year-on-year breaks with it. So each MIS figure is checked against two things history
gives: **last month's figure** and the **trend** (the engine's own seasonal estimate, which carries last year's month and
the recent growth).

* A MIS figure that sits **between last month and the trend** (widened by a small tolerance) is a movement history can
  explain, and is taken as it stands.
* A figure **outside** that range is eased: only part of the excess beyond the range's edge is taken (the MIS weight,
  50% by default), and never more than a cap. Platform GMV: tolerance 5%, cap 10%. Category GMV: 10% and 15%. ASP and
  AOV: 5% and 5%. Shares and rates: 1 point and 1.5 points.
* Category GMV is eased category by category and the platform total is checked the same way; the categories are then
  scaled so they still add up to the platform.
* Eased figures are `calibrated`, keep the MIS figure on the Value, and appear as "MIS glide" adjustments and one
  `MIS_GLIDE` finding. The Vs MIS sheet keeps the MIS as reported.
* A figure eased in one month is remembered (the MIS figure and what was delivered). Next month it starts from what was delivered moved by the MIS's own month-on-month change, so the open gap is not read as a jump; the caps then close part of the gap each month. The adjustment says so.
* The delivered figures are saved as history (not the raw MIS), so what was held back closes over the months the MIS
  keeps arriving rather than in one step. The settings are `mis_glide` in the profile config; the portal's **MIS weight**
  slider overrides the weight (100% = the MIS as it stands).
