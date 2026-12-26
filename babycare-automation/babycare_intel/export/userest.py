"""User Estimation: add a month to the sector's User Estimation workbook from the players' Outputs.

The workbook's "Sectorwide" sheet has one column per month (Jan'19 ...), a Gross GMV block and a Gross Transactions
block with one row per player, and formula rows below them (totals, AOV, frequency, MTU, shares). Each month the
analyst adds a column, types in the players' figures and carries the formulas across. This does that:

* the new month's column is inserted after the last month (Excel does it, so every formula and the rolling
  MoM / YoY columns on the right keep pointing at the right cells) and the previous month's formulas are carried over;
* each player's Gross GMV (INR Cr) and Gross Transactions (Mn) come from its Output or Analysis workbook, for this
  workbook's sector only: a platform that sells Fashion, BPC and Home & Furniture feeds each workbook just its own
  category group (never the platform total), and the BPC and Home & Furniture rows ("Myntra BPC" ...) are filled from
  the same Fashion Outputs;
* a portal player with no Output uploaded is left blank (never carried forward); the other platforms and the
  assumption rows (FK, AZ, frequency ...) have no Output behind them, so they carry last month's figure shaded
  yellow for you to update;
* the "<Mon> MoM" and "<Mon> YoY" columns are pointed at the new month.

Excel does the editing (the workbook carries links and formatting a Python library would lose), so this needs Excel
on the machine, as the portal's recalculation step already does.
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any

import openpyxl
from openpyxl.utils import get_column_letter as L

from .clientqc import month_key, norm, num, read_figures

SHEET = "Sectorwide"
GMV_PAR, TXN_PAR = 241, 239            # Gross GMV (INR Cr) and Gross Transactions (Mn): the same par_ids in every portal
_MON = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
_PS1 = Path(__file__).with_name("userest_apply.ps1")
# portal player name -> the other spellings its row can carry in the workbook (everything is compared without spaces)
_EXTRA = {"ms": ["marksnspencer", "marksspencer"], "mcaffeine": ["mccaffine"], "nykaa": ["nykaabpc"],
          "firstcry": ["firstcryfashion"]}
# Platforms whose figures come from Outputs in more than one sector's workbook (a Fashion Output also feeds the BPC and
# Home & Furniture workbooks), so their rows are left blank, not carried forward, when nothing is uploaded for them.
_CROSS = {"myntra", "ajio", "snapdeal", "tatacliq", "nykaa", "nykaafashion", "firstcry"}
_SHIP_PAR = 243                                  # platform shipped GMV (INR Cr)
_CAT_SHIP = {"fashion": 457, "hnf": 458, "bpc": 580}   # shipped GMV of each category group, par_ids
_CAT_GROSS = {"fashion": 4191, "hnf": 4192, "bpc": 4194}   # the same as gross GMV, when the Analysis carries it
_SECTOR_OF = {"fashion_intel": "fashion", "bpc_intel": "bpc", "furniture_intel": "hnf", "babycare_intel": "babycare"}
_SECTOR_NAME = {"fashion": "Fashion", "bpc": "BPC", "hnf": "Home & Furniture", "babycare": "Babycare"}


def _key(s: Any) -> str:
    return norm(s).replace(" ", "")


def _label(key: str) -> str:
    y, m = key.split("-")
    return f"{_MON[int(m) - 1]}'{y[2:]}"


def _next(key: str) -> str:
    y, m = (int(x) for x in key.split("-"))
    return f"{y + (m == 12):04d}-{m % 12 + 1:02d}"


def plan(path) -> dict[str, Any]:
    """Where things are in the workbook: the month columns, the player rows of each block, the typed inputs."""
    wb = openpyxl.load_workbook(path)
    try:
        if SHEET not in wb.sheetnames:
            raise ValueError(f"this workbook has no '{SHEET}' sheet (it has: {', '.join(wb.sheetnames)})")
        ws = wb[SHEET]
        hr = next((r for r in range(1, 30) if norm(ws.cell(r, 2).value).startswith("particular")), None)
        if hr is None:
            raise ValueError("no 'Particular' header row found on the Sectorwide sheet")
        months: dict[str, int] = {}
        for c in range(4, ws.max_column + 1):
            mk = month_key(ws.cell(hr, c).value)
            if mk:
                months[mk] = c
            elif months:
                break
        if not months:
            raise ValueError("no month columns found on the Sectorwide sheet")
        last_key = max(months)
        last = months[last_key]
        rows: dict[str, dict[str, int]] = {"gmv": {}, "txn": {}}
        sect = None
        for r in range(hr + 1, ws.max_row + 1):
            lab = norm(ws.cell(r, 2).value)
            if lab == "gross gmv" and not rows["gmv"]:
                sect = "gmv"
            elif lab == "gross transactions" and not rows["txn"]:
                sect = "txn"
            elif sect and lab in ("total", "new total"):
                sect = None
            elif sect and lab:
                rows[sect].setdefault(_key(lab), r)
        typed = [r for r in range(hr + 1, ws.max_row + 1)
                 if isinstance(ws.cell(r, last).value, (int, float)) and not isinstance(ws.cell(r, last).value, bool)]
        names = {r: str(ws.cell(r, 2).value or "").strip() for r in range(hr + 1, ws.max_row + 1)}
        return {"header_row": hr, "months": months, "last_key": last_key, "last_col": last,
                "next_key": _next(last_key), "rows": rows, "typed_rows": typed, "names": names}
    finally:
        wb.close()


def _pars() -> tuple[int, int, int]:
    """(Gross GMV, Gross Transactions, AOV) par_ids from this portal's own config; they differ by sector."""
    try:
        f = next((Path(__file__).resolve().parent.parent / "config").glob("base_*.json"))
        m = json.loads(f.read_text(encoding="utf-8-sig"))["metrics"]
        return int(m.get("gross_gmv", GMV_PAR)), int(m.get("gross_transactions", TXN_PAR)), int(m.get("aov", 240))
    except Exception:
        return GMV_PAR, TXN_PAR, 240


def _portal_keys() -> set[str]:
    """The workbook-row keys of this portal's own players (the ones whose figures come from Outputs)."""
    keys: set[str] = set()
    try:
        f = next((Path(__file__).resolve().parent.parent / "config").glob("*_players.json"))
        pj = json.loads(f.read_text(encoding="utf-8-sig"))
        pj = pj.get("players", pj)
        for x in (pj if isinstance(pj, list) else pj.values()):
            for n in (x.get("name"), x.get("display_name"), x.get("key")):
                if n:
                    k = _key(n)
                    keys.update([k, *_EXTRA.get(k, [])])
    except Exception:
        pass
    return keys


def _output_keys() -> set[str]:
    """Every row key whose figures come from an Output: this portal's players and the cross-sector platforms."""
    return _portal_keys() | _CROSS | {k_ + "bpc" for k_ in _CROSS} | {k_ + "fashion" for k_ in _CROSS}


def _txn_mn(gmv: float | None, txn: float | None, aov: float | None) -> tuple[float | None, str]:
    """Gross transactions in Mn. GMV (Cr) x 10 / AOV is the count in Mn, so it fixes the unit of a reported count
    (some sectors report orders, not millions) and stands in when the Output has no transactions figure."""
    implied = gmv * 10.0 / aov if gmv and aov else None
    if txn is None or txn <= 0:
        return (implied, "from GMV and AOV") if implied else (None, "")
    if implied:
        ratio = txn / implied
        for scale in (1e6, 1e3):
            if 0.3 < ratio / scale < 3:
                return txn / scale, f"reported in units of {scale:,.0f}"
    return txn, ""


def _consolidated(path) -> list[dict[str, Any]]:
    """The 'Consolidated Output' workbook: a Summary, an All players sheet and one tab per player (par_ids in column D,
    the Output's month in the column headed '... (Output)'). Figures are read as typed on the tabs, so an edit stands."""
    wb = openpyxl.load_workbook(path, data_only=True, read_only=True)
    out = []
    try:
        for ws in wb.worksheets:
            if ws.title in ("Summary", "All players"):
                continue
            rows = list(ws.iter_rows(min_row=1, max_row=ws.max_row, values_only=True))
            if len(rows) < 5:
                continue
            head = rows[3]
            cur = next((i for i, h in enumerate(head) if "(output" in str(h or "").lower()), None)
            player, _, rest = str(rows[0][0] or "").partition(":")
            m = re.match(r"\s*([A-Za-z]{3,9}\W*\d{2,4})", rest)
            label = m.group(1).strip() if m else ""
            if cur is None or not label:
                continue
            vals: dict[int, float] = {}
            for r in rows[4:]:
                par = r[3] if len(r) > 3 else None
                try:
                    par = int(par)
                except (TypeError, ValueError):
                    continue
                v = num(r[cur]) if cur < len(r) else None
                if v is not None:
                    vals[par] = v
            out.append({"player": player.strip() or ws.title, "label": label, "month": month_key(label.replace(" ", "'")),
                        "values": vals})
    finally:
        wb.close()
    return out


def figures_of(path) -> list[dict[str, Any]]:
    """Every player/month figure set in a workbook: one for an Output or an Analysis, many for a consolidated Output."""
    wb = openpyxl.load_workbook(path, read_only=True)
    names = list(wb.sheetnames)
    wb.close()
    if "Summary" in names and "All players" in names and "Analysis" not in names:
        return _consolidated(path)
    return [read_figures(path)]


def _sector() -> str:
    return _SECTOR_OF.get((__package__ or "").split(".")[0], "fashion")


def _sector_gmv(v: dict[int, float], g_par: int) -> tuple[float | None, bool, str]:
    """This workbook's sector GMV of a platform, not the platform's whole GMV (a Myntra or Snapdeal Output carries
    Fashion, Home & Furniture and BPC together). Returns (gross GMV, segment?, note).

    The Analysis carries each category group's gross GMV; the Output carries its shipped GMV, so the group's share of
    shipped GMV is applied to the platform's gross GMV. An Output with no category split is a single-sector
    platform and its whole GMV is used."""
    gross, ship, sec = v.get(g_par), v.get(_SHIP_PAR), _sector()
    if gross is None:
        return None, False, ""
    name = _SECTOR_NAME[sec]
    if sec in _CAT_SHIP:
        own = _CAT_SHIP[sec]
        if v.get(_CAT_GROSS[sec]) is not None:
            return v[_CAT_GROSS[sec]], True, f"{name} category gross GMV (platform total {gross:,.1f} Cr)"
        if v.get(own) is not None and ship:
            return gross * v[own] / ship, True, (f"{name} share of shipped GMV ({v[own]:,.1f} of {ship:,.1f} Cr) "
                                                 f"applied to the platform gross GMV of {gross:,.1f} Cr")
        if any(v.get(p) for k_, p in _CAT_SHIP.items() if k_ != sec):
            return None, True, f"no {name} category in this Output (it splits {', '.join(_SECTOR_NAME[k_] for k_ in _CAT_SHIP if v.get(_CAT_SHIP[k_]))})"
        return gross, False, "no category split in this Output, so the whole platform is used"
    out_ = [v.get(_CAT_SHIP[k_]) for k_ in ("hnf", "bpc") if v.get(_CAT_SHIP[k_])]   # Babycare: leave out BPC and H&F
    if out_ and ship:
        return gross * (1 - sum(out_) / ship), True, f"platform gross GMV less its BPC and Home & Furniture share ({sum(out_):,.1f} of {ship:,.1f} Cr shipped)"
    return gross, False, ""


def read_outputs(paths: list[str]) -> list[dict[str, Any]]:
    """One entry per player in the uploaded workbooks (Output, Analysis or consolidated Output): month and figures,
    for this workbook's sector only."""
    out = []
    g_par, t_par, a_par = _pars()
    for p in paths:
        for f in figures_of(p):
            v = f["values"]
            gmv, seg, gnote = _sector_gmv(v, g_par)
            # a segment's transactions are its GMV over the platform AOV; a whole platform keeps its reported count
            txn, tnote = _txn_mn(gmv, None if seg else v.get(t_par), v.get(a_par))
            note = "; ".join(x for x in (gnote, tnote) if x)
            out.append({"player": f["player"], "month": f["month"], "label": f["label"],
                        "gmv": gmv, "txn": txn if gmv is not None else None, "note": note, "file": Path(str(p)).name})
    return out


def match(pl: dict[str, Any], figs: list[dict[str, Any]], month: str) -> dict[str, Any]:
    """Pair the figures of `month` with the workbook's player rows."""
    entries, skipped, used, seen = [], [], set(), set()
    for f in figs:
        if f["month"] != month:
            skipped.append({**f, "why": f"it is the {f['label'] or f['month']} figure, not {_label(month)}"})
            continue
        k = _key(f["player"])
        if k in seen:                       # the same player in two uploads: the first one stands
            skipped.append({**f, "why": "this player was already taken from an earlier file"})
            continue
        seen.add(k)
        ks = [k, *_EXTRA.get(k, [])] + ([k + "bpc"] if _sector() == "bpc" else [])   # BPC rows read "Myntra BPC", "Ajio BPC"
        g = next((pl["rows"]["gmv"][x] for x in ks if x in pl["rows"]["gmv"]), None)
        t = next((pl["rows"]["txn"][x] for x in ks if x in pl["rows"]["txn"]), None)
        if g is None and t is None:
            skipped.append({**f, "why": "no row for this player in the workbook"})
            continue
        entries.append({"player": f["player"], "file": f["file"], "gmv_row": g, "gmv": f["gmv"],
                        "txn_row": t, "txn": f["txn"], "note": f.get("note", "")})
        used.update(r for r in (g, t) if r)
    cells = {}
    for e in entries:
        for rk, vk in (("gmv_row", "gmv"), ("txn_row", "txn")):
            if e[rk] and e[vk] is not None:
                cells[e[rk]] = float(e[vk])
    mine = _output_keys()
    open_rows = [(k_, r) for blk in ("gmv", "txn") for k_, r in pl["rows"][blk].items() if r not in cells and k_ != "others"]
    return {"entries": entries, "skipped": skipped, "cells": cells,
            "blank": sorted({pl["names"][r] for k_, r in open_rows if k_ in mine}),
            "carried": sorted({pl["names"][r] for k_, r in open_rows if k_ not in mine})}


def apply(path, dst, month: str, pl: dict[str, Any], m: dict[str, Any]) -> dict[str, Any]:
    """Write the workbook with `month` added (or refilled, when its column already exists)."""
    if month in pl["months"]:
        mode, col = "update", pl["months"][month]
    elif month == pl["next_key"]:
        mode, col = "insert", pl["last_col"] + 1
    else:
        raise ValueError(f"the workbook runs to {_label(pl['last_key'])}; {_label(month)} is not the next month "
                         f"({_label(pl['next_key'])}) and has no column yet")
    # a player row with no Output behind it is left blank (never carried forward); only the assumption rows
    # (frequency, other ASP ...) carry last month's figure, shaded yellow, because the formulas below need them
    mine = _output_keys()
    blank = sorted({r for blk in ("gmv", "txn") for k_, r in pl["rows"][blk].items()
                    if k_ in mine and r not in m["cells"]}) if mode == "insert" else []
    carry = [r for r in pl["typed_rows"] if r not in m["cells"] and r not in blank] if mode == "insert" else []
    Path(dst).parent.mkdir(parents=True, exist_ok=True)
    # Excel works on a copy in the temp folder and the result is copied out afterwards. Opening the uploaded file
    # itself is unsafe: in a OneDrive folder Excel's AutoSave writes every edit straight into it.
    with tempfile.TemporaryDirectory() as td:
        tmp_src, tmp_dst = Path(td) / "in.xlsx", Path(td) / "out.xlsx"
        shutil.copy2(path, tmp_src)
        job = {"src": str(tmp_src), "dst": str(tmp_dst), "sheet": SHEET, "mode": mode,
               "header_row": pl["header_row"], "last_col": pl["last_col"], "col": col, "label": _label(month),
               "mon": _MON[int(month[5:]) - 1], "cells": [{"row": r, "value": v} for r, v in m["cells"].items()],
               "carry_rows": carry, "blank_rows": blank}
        jp = Path(td) / "job.json"
        jp.write_text(json.dumps(job), encoding="utf-8")
        r = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(_PS1), str(jp)],
                           capture_output=True, text=True)
        if r.returncode == 0 and tmp_dst.exists():
            shutil.copy2(tmp_dst, dst)
    out = (r.stdout or "").strip().splitlines()
    res = json.loads(out[-1]) if out and out[-1].startswith("{") else {}
    if r.returncode != 0 or not res.get("ok"):
        raise RuntimeError("Excel could not write the workbook: " + ((res.get("error") or r.stderr or r.stdout or "no detail").strip()[:400]))
    return {"mode": mode, "column": L(col), "month": _label(month), "carried_rows": len(carry), "blank_rows": len(blank),
            "filled": len(m["cells"]), **res}
