# Methodology (Babycare)

The estimation, weighting, history-balance and calibration logic is the Fashion portal's, unchanged
(see `Downloads\Fashion automation\METHODOLOGY.md`). This file records only what is specific to babycare.

## Platform identities (taken from the Revised Babycare sheet's own formulas)

```
Gross GMV            anchors (the sheet stores gross)
Shipped GMV          = Gross GMV x (1 - cancellation %)
Returns %            = RTO + RVP                     (row 12)
Net GMV              = Shipped GMV x (1 - returns %)
Monthly transactions = Gross GMV x 10 / AOV           (Mn)
MTU                  estimated directly (the sheet types it; it is not derived from transactions)
Category GMV         = category share x Shipped GMV   (Kids Fashion, Diaper & Nappies, Supplies, Gear, Others)
Category units ('000)= Category GMV x 10^7 / ASP / 10^3
Platform ASP         = Shipped GMV x 10^4 / total units
```

## Webform blocks (replicating rows 59-84 of the sheet)

```
Kids Fashion gross GMV = Kids Fashion share x Gross GMV
Kids Fashion AOV       = last month's x (Kids Fashion ASP / last month's ASP)
Fashion gross txns     = Kids Fashion gross GMV x 10 / Kids Fashion AOV                 (par 4254)
Platform frequency     = monthly transactions / MTU
Kids Fashion frequency = last month's x (platform frequency / last month's)
Fashion MTU            = Fashion gross txns / Kids Fashion frequency                    (par 3616)

Babycare AOV           = (AOV - share_KF x KF AOV) / (1 - share_KF)
Babycare gross txns    = (Gross GMV - Kids Fashion gross GMV) x 10 / Babycare AOV       (par 7801)
Babycare MTU           = Babycare gross txns / platform frequency                       (par 7802)
Babycare shipped GMV   = Diaper + Supplies + Gear + Others                              (par 7804)
Babycare ASP           = Babycare shipped GMV x 10^4 / Babycare units                   (par 7805)
Cancelled, payment, city tier, RTO, RVP = the platform figures, unchanged               (7803, 7806-7812)
```

"Babycare" means everything except Kids Fashion, as the sheet's own "Babycare Gross Transactions" does.

## Choices that differ from Fashion, BPC and Furniture

| | Fashion / BPC | Furniture | Babycare |
|---|---|---|---|
| Players | 11 | 2 | 1 (Firstcry) |
| History read from | first month | Apr'21 | Jan'21 |
| Gross transactions | Mn | count (#) | Mn |
| Units | - | items (#) | '000 |
| Returns | RTO + RVP | direct | RTO + RVP (returned GMV on shipped) |
| Wrong-player MIS guard | 0.2x-5x | 0.6x-1.6x | 0.6x-1.6x |
| Template | 178 rows | 67 rows | 86 rows (Firstcry Webform) |
| Channel Distribution | - | Pepperfry | none |

## Limits

- No Firstcry MIS or expert-call write-up existed when this was built. The MIS reader is the generic one and
  has not been run against a real Firstcry MIS; label or unit differences will be reported as findings, not guessed.
- Apr'26-Sep'26 in `Revised Babycare` are projection formulas, not typed actuals.
- Traffic, user-base, app and logistics metrics are not in the Revised Babycare sheet; they are reported unavailable.
- BPC and Home & Furniture webform rows are not modelled for Firstcry and export as null.
- Babycare MTU uses the platform frequency; Kids Fashion frequency and AOV chain off last month's value, so they
  need the previous month's column (or a saved month) to be populated.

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
