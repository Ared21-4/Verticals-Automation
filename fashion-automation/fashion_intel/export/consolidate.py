"""One consolidated workbook from several players' Output files for a month.

Each Output carries a single month. The player's history comes from the reference (the same figures the
Analysis files use), so every player gets a tab with the previous fourteen months, the Output's month, and MoM and
YoY for the last three months. A Summary of the headline figures and an All-players sheet set the players side by side. Everything on those
two sheets, and the growth columns, are formulas that read the player tabs, so changing a figure on a player's tab
carries through.
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import openpyxl
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter as L

from ..domain import month_label, shift_months
from . import clientqc
from .webform import _num, _sheet, output_label

HEADLINE = ("gross_gmv", "shipped_gmv", "net_gmv", "aov", "asp", "cancellation_pct", "returns_pct", "rto_pct", "rvp_pct",
            "mtu", "gross_transactions", "frequency")
BLUE = PatternFill("solid", fgColor="2F5597")
GREEN = PatternFill("solid", fgColor="548235")
GREY = PatternFill("solid", fgColor="F2F2F2")
HEAD = Font(bold=True, color="FFFFFF")
SCALE = 100 if clientqc.OUT_PCT_POINTS else 1        # history is kept as fractions; the Output's scale decides


def read_output(path) -> dict[str, Any]:
    """player, month and the Output's rows in its own order: (section, parameter, par_id, unit, value)."""
    player, label = output_label(path)
    wb = openpyxl.load_workbook(path, data_only=True, read_only=True)
    rows, seen = [], set()
    sec_now = ""
    for r in _sheet(wb).iter_rows(values_only=True):
        if len(r) < 5 or r[2] is None:
            continue
        try:
            par = int(r[2])
        except (TypeError, ValueError):
            continue
        if par in seen:
            continue
        seen.add(par)
        d = _num(r[4])
        sec_now = str(r[0]).strip() if r[0] not in (None, "") else sec_now      # the sheet names a block once, on its first row
        rows.append((sec_now, str(r[1] or "").strip(), par, str(r[3] or "").strip(),
                     float(d) if d is not None else None))
    wb.close()
    return {"player": player, "label": label, "month": clientqc.month_key(label.replace(" ", "'")), "rows": rows, "path": str(path)}


def _banner(ws, r: int, text: str, width: int) -> None:
    """A shaded row that names the block of rows below it."""
    for i in range(1, width + 1):
        ws.cell(r, i).fill = PatternFill("solid", fgColor="D9E1F2")
    ws.cell(r, 1, text).font = Font(bold=True, color="1F3864")


def canonical(player: str, known: list[str]) -> str | None:
    key = clientqc.norm(player).replace(" ", "")
    return next((n for n in known if clientqc.norm(n).replace(" ", "") == key), None)


def _title(player: str, used: set[str]) -> str:
    t = re.sub(r"[\\/*?:\[\]]", "", player)[:28] or "Player"
    while t in used:
        t = t[:26] + "_2"
    used.add(t)
    return t


def build(outputs: list[dict], month: str, ref_path, path, n_hist: int = 14) -> tuple[Path, list[str]]:
    """Write the consolidated workbook for `month` from parsed Outputs (see read_output). Returns (path, notes)."""
    from ..config_resolver import resolve_config
    from ..readers.reference import load_reference

    notes: list[str] = []
    prior = [shift_months(month, -i) for i in range(n_hist, 0, -1)]
    wb = Workbook()
    summ = wb.active
    summ.title = "Summary"
    allp = wb.create_sheet("All players")
    used = {"Summary", "All players"}
    players = []                                           # {title, player, cells{par: row}, col(cur), metrics}
    for o in outputs:
        cfg = resolve_config(o["player"], reference_path=ref_path)
        hist = clientqc.our_history(load_reference(ref_path, cfg), cfg)
        title = _title(o["player"], used)
        ws = wb.create_sheet(title)
        n = len(prior)
        c_hist, c_cur = 5, 5 + n
        months = prior + [month]                           # column of months[i] is c_hist + i
        last3 = list(range(len(months) - 3, len(months)))
        c_mom, c_yoy = c_cur + 1, c_cur + 4                # three MoM columns, then three YoY columns
        ws["A1"] = f"{o['player']}: {month_label(month)} Output against the last {n} months"
        ws["A1"].font = Font(bold=True, size=13)
        ws["A2"] = ("History comes from the reference; the highlighted column is the Output. "
                    + ("Percentages are in points" if clientqc.OUT_PCT_POINTS else "Percentages are fractions")
                    + ", and their growth is in percentage points. MoM and YoY cover the last three months and are formulas: "
                    "change a figure and they follow.")
        ws["A2"].font = Font(italic=True, color="7F7F7F")
        head = ["Section", "Parameter", "Units", "par_id"] + [month_label(m) for m in prior] \
            + [f"{month_label(month)} (Output)"] + [f"MoM {month_label(months[i])}" for i in last3] \
            + [f"YoY {month_label(months[i])}" for i in last3]
        for i, h in enumerate(head, 1):
            c = ws.cell(4, i, h)
            c.font, c.fill = HEAD, (GREEN if i == c_cur else PatternFill("solid", fgColor="7F6000") if i > c_cur else BLUE)
            c.alignment = Alignment(horizontal="center" if i > 4 else "left", vertical="center", wrap_text=True)
        ws.row_dimensions[4].height = 30
        cells: dict[int, int] = {}
        r, cur_sec = 5, None
        for sec, name, par, unit, val in o["rows"]:
            if val is None and not (hist.get(par, {}).get("series")):
                continue
            if sec != cur_sec:                                  # a shaded banner opens each block
                cur_sec = sec
                _banner(ws, r, sec or "Other", len(head))
                r += 1
            pct = "%" in unit
            series = hist.get(par, {}).get("series", {})
            ws.cell(r, 1, sec).font = Font(color="7F7F7F")
            ws.cell(r, 2, name)
            ws.cell(r, 3, unit)
            ws.cell(r, 4, par)
            for j, m in enumerate(prior):
                v = series.get(m)
                if v is not None:
                    ws.cell(r, c_hist + j, v * SCALE if pct else v).number_format = "#,##0.00"
            cur = ws.cell(r, c_cur, val)
            cur.number_format, cur.fill, cur.font = "#,##0.00", PatternFill("solid", fgColor="FFF6F7"), Font(bold=True)
            for k, i in enumerate(last3):
                c_, p_, y_ = f"{L(c_hist + i)}{r}", f"{L(c_hist + i - 1)}{r}", f"{L(c_hist + i - 12)}{r}"
                if pct:
                    f_, fmt = ("{a}-{b}" if clientqc.OUT_PCT_POINTS else "({a}-{b})*100"), '0.0" pp"'
                    ws.cell(r, c_mom + k, f'=IF(AND(ISNUMBER({c_}),ISNUMBER({p_})),' + f_.format(a=c_, b=p_) + ',"")').number_format = fmt
                    ws.cell(r, c_yoy + k, f'=IF(AND(ISNUMBER({c_}),ISNUMBER({y_})),' + f_.format(a=c_, b=y_) + ',"")').number_format = fmt
                else:
                    ws.cell(r, c_mom + k, f'=IF(AND(ISNUMBER({c_}),ISNUMBER({p_}),{p_}<>0),{c_}/{p_}-1,"")').number_format = "0.0%"
                    ws.cell(r, c_yoy + k, f'=IF(AND(ISNUMBER({c_}),ISNUMBER({y_}),{y_}<>0),{c_}/{y_}-1,"")').number_format = "0.0%"
            cells[par] = r
            r += 1
        for i, w in enumerate([24, 36, 9, 8] + [10] * n + [14] + [9] * 6, 1):
            ws.column_dimensions[L(i)].width = w
        ws.freeze_panes = ws.cell(5, 5)
        ws.auto_filter.ref = f"A4:{L(c_yoy + 2)}{max(r - 1, 5)}"
        players.append({"title": title, "player": o["player"], "cells": cells, "col": L(c_cur), "metrics": cfg.get("metrics") or {},
                        "rows": o["rows"]})
        if not any(hist.get(p, {}).get("series") for p in cells):
            notes.append(f"{o['player']}: no history found in the reference, so only the Output month is filled.")

    # ---- Summary: headline figures per player, read from the player tabs
    summ["A1"] = f"Consolidated Output: {month_label(month)}"
    summ["A1"].font = Font(bold=True, size=14)
    summ["A2"] = "Each figure reads the player's own tab. " + ("Percentages are in points." if clientqc.OUT_PCT_POINTS else "Percentages are fractions.")
    summ["A2"].font = Font(italic=True, color="7F7F7F")
    label_of: dict[int, tuple[str, str]] = {}
    for p in players:
        for _s, name, par, unit, _v in p["rows"]:
            label_of.setdefault(par, (name, unit))
    cols = [k for k in HEADLINE if any(isinstance(p["metrics"].get(k), int) for p in players)]
    summ.append([])
    pars = {k: next((p["metrics"][k] for p in players if isinstance(p["metrics"].get(k), int)), None) for k in cols}
    heads = []
    for k in cols:
        nm, un = label_of.get(pars[k], (k, ""))
        heads.append(nm or k)
    summ.append(["Player", "Month"] + heads)
    for c in summ[4]:
        c.font, c.fill = HEAD, BLUE
        c.alignment = Alignment(wrap_text=True, vertical="center", horizontal="center")
    summ.row_dimensions[4].height = 44
    for p in players:
        row = [p["player"], month_label(month)]
        for k in cols:
            par = p["metrics"].get(k)
            row.append(f"='{p['title']}'!{p['col']}{p['cells'][par]}" if isinstance(par, int) and par in p["cells"] else None)
        summ.append(row)
        for c in range(3, 3 + len(cols)):
            summ.cell(summ.max_row, c).number_format = "#,##0.00"
    summ.column_dimensions["A"].width = 22
    summ.column_dimensions["B"].width = 10
    for i in range(3, 3 + len(cols)):
        summ.column_dimensions[L(i)].width = 15
    summ.freeze_panes = "C5"

    # ---- All players: every metric, players across
    allp["A1"] = f"All players: {month_label(month)} Output"
    allp["A1"].font = Font(bold=True, size=13)
    for i, h in enumerate(["Section", "Parameter", "Units", "par_id"] + [p["player"] for p in players], 1):
        c = allp.cell(3, i, h)
        c.font, c.fill = HEAD, BLUE
        c.alignment = Alignment(horizontal="center" if i > 4 else "left", vertical="center", wrap_text=True)
    sec_of: dict[int, str] = {}
    blocks: dict[str, list[int]] = {}                  # section -> pars, both in the order the Outputs give them
    for p in players:
        for sec, _n, par, _u, _v in p["rows"]:
            if par not in sec_of:
                sec_of[par] = sec
                blocks.setdefault(sec, []).append(par)
    r, cur_sec = 4, None
    for par in (q for pars_ in blocks.values() for q in pars_):
        if not any(par in p["cells"] for p in players):
            continue
        if sec_of[par] != cur_sec:
            cur_sec = sec_of[par]
            _banner(allp, r, cur_sec or "Other", 4 + len(players))
            r += 1
        name, unit = label_of[par]
        allp.cell(r, 1, sec_of[par]).font = Font(color="7F7F7F")
        allp.cell(r, 2, name)
        allp.cell(r, 3, unit)
        allp.cell(r, 4, par)
        for j, p in enumerate(players):
            if par in p["cells"]:
                allp.cell(r, 5 + j, f"='{p['title']}'!{p['col']}{p['cells'][par]}").number_format = "#,##0.00"
        r += 1
    for i, w in enumerate([24, 38, 9, 8] + [14] * len(players), 1):
        allp.column_dimensions[L(i)].width = w
    allp.freeze_panes = "E4"
    allp.auto_filter.ref = f"A3:{L(4 + len(players))}{max(r - 1, 4)}"
    allp.row_dimensions[3].height = 30
    wb.save(path)
    return Path(path), notes
