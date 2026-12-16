# Methodology (BPC)

The estimation, weighting, history-balance and calibration logic is the Fashion portal's, unchanged.
The full write-up (evidence weights, the seasonal estimator and its damping, the calendar lever,
reconciliation of level against stated MoM and YoY, double-counting control, calibration) is in
`Downloads\Fashion automation\METHODOLOGY.md`. Its worked numbers are Myntra's and Nykaa Fashion's, not BPC's.
This file records only what is specific to BPC.

## Platform identities

```
Gross GMV          anchors (BPC sheets store gross)
Shipped GMV        = Gross GMV x (1 - cancellation %)
Net GMV            = Shipped GMV x (1 - RTO % - RVP %)
Gross transactions = Gross GMV x 10 / AOV
Category GMV       = category share x shipped GMV        units = GMV x 10 / ASP
```

## Categories

The MIS carries nine lines and the upload sheet three:

| Output category | MIS lines | share / ASP / GMV par_id |
|---|---|---|
| Grooming (personal care) | Body Skin, Face Skin, Hair Care, Hair Care Others, Hair Colour, Hygiene | 1580 / 492 / 249 |
| Makeup & Fragrance | Make up, Fragrance | 1581 / 493 / 250 |
| Others | Others | 1583 / 494 / 4571 |

GMV is the sum of the lines. ASP is the combined GMV over the combined units, where a line's units
are GMV x 10 / ASP. A line with GMV but no ASP is left out of that ASP and the gap is reported
(`MIS_ASP_PARTIAL`). The category mix is the MIS mix; the platform figure sets the level.

## Parameters the BPC sheets do not number

Shipped GMV (243), Returned GMV (244), Net GMV (247), Gross Transactions (4257), Basketsize (519),
Category ASP (468) and the three category GMV rows (249, 250, 4571) carry no par_id in most sheets.
`label_pars.json` binds each by its label, the first row only, and only if no other row holds that
par_id. A test checks each binding: category GMV over shipped GMV must equal the category's share row.

## Choices that differ from Fashion

| | Fashion | BPC |
|---|---|---|
| AOV | ASP x basket size | Own history, or the MIS figure if within 65-135% of history |
| Category tree | Apparel L1/L2/L3, footwear, accessories | Three categories |
| Category-level rows | Separate series | Mirror the platform rows (`mirrors`) |
| Upload sheet | Myntra-WF, reordered by section | 178 rows in the delivered order, additions after |
| Output template | Read from the workbook | Shipped with the portal (`bpc_template.json`) |

## Limits

- No filled BPC MIS existed when this was built. The MIS reader was tested on a Nykaa MIS built
  from the real template with synthetic figures (`tests/fixtures`), so the first real MIS may surface
  label or unit differences. They are reported as findings, not guessed.
- Unit economics, delivery-model split, Reliance and channel rows are in the template but have no
  history in the sheets, so they are exported as null.
- Several reference sheets are loosely kept (placeholder months, `#DIV/0!`, zeros). The engine
  reports these; it does not repair them.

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
