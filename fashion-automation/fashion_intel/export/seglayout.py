"""Top-down layout of the category (segment) blocks on the Analysis sheet, and their reconciliation checks.

Used for a player whose config names a `balancing_segment` (Myntra): BPC, Home & Furniture and Fashion are the
whole platform, Fashion being what the other two leave. The blocks then read
headline -> checks -> cancellation -> gross GMV -> shipped GMV -> shares -> ASP -> units -> transactions,
AOV, basket and MTU, each with the segment total first and its sub-categories beneath it, in the order
BPC, Home & Furniture, Fashion.
"""

from __future__ import annotations

import copy
from typing import Any

SEG_ORDER = ("bpc", "home_furniture", "fashion")
SEG_LABEL = {"bpc": "BPC", "home_furniture": "Home & Furniture", "fashion": "Fashion"}

# the segment-level rows moved into blocks of their own, and the heading each block carries
BLOCKS = (("cancellation", "Category Cancelled GMV (%)"),
          ("gross_gmv", "Category Gross GMV (INR Cr)"))
LATE_BLOCKS = (("transactions", "Category Gross Transactions (Mn)"),
               ("aov", "Category AOV (INR)"),
               ("basket", "Category Basket Size (#)"),
               ("users", "Category MTU (Mn)"))
LATE_SECTION = "Category transactions, AOV and MTU"
CHECK_HEAD = "Reconciliation checks - the three categories against the platform (all should be 0)"


def active(cfg: dict) -> bool:
    return bool(cfg.get("balancing_segment")) and bool(cfg.get("segments"))


def seg_pars(ref, cfg: dict) -> dict[str, dict[str, int]]:
    out: dict[str, dict[str, int]] = {}
    for sk, sv in (cfg.get("segments") or {}).items():
        out[sk] = {k: p for k, r in sv.items() if isinstance(r, int) and (p := ref.row_to_par.get(r)) is not None}
    return out


def _move_first(rows: list, par: int) -> None:
    """Bring the row `par` to the top of its block (the rows sharing its parent heading)."""
    idx = next((i for i, (t, _s) in enumerate(rows) if t.par_id == par), None)
    if idx is None:
        return
    head = (rows[idx][0].parent_question or "").strip()
    first = next(i for i, (t, _s) in enumerate(rows) if (t.parent_question or "").strip() == head)
    if idx > first:
        rows.insert(first, rows.pop(idx))


def apply_segment_layout(rows: list[tuple[Any, str]], ref, cfg: dict) -> list[tuple[Any, str]]:
    """Reorder the Analysis template rows as the module docstring describes. Rows only move or get a new
    parent heading, so every par_id still appears once."""
    if not active(cfg):
        return rows
    sp = seg_pars(ref, cfg)
    order = [s for s in SEG_ORDER if s in sp]
    rows = list(rows)

    # 1. the segment total first in its shipped GMV block
    for sk in order:
        p = sp[sk].get("shipped_gmv")
        if p is not None:
            _move_first(rows, p)

    # 2. pull the segment-level rows into blocks, BPC / Home & Furniture / Fashion
    by_par = {t.par_id: i for i, (t, _s) in enumerate(rows)}
    taken: set[int] = set()

    def collect(key: str, head: str, sec: str | None) -> list[tuple[Any, str]]:
        out = []
        for sk in order:
            p = sp[sk].get(key)
            if p in by_par and p not in taken:
                t, s = rows[by_par[p]]
                t = copy.copy(t)
                t.parent_question = head
                out.append((t, sec or s))
                taken.add(p)
        return out

    early = [x for key, head in BLOCKS for x in collect(key, head, "Key metrics")]
    late = [x for key, head in LATE_BLOCKS for x in collect(key, head, LATE_SECTION)]
    rows = [(t, s) for t, s in rows if t.par_id not in taken]

    # 3. where they go: the early blocks under the headline figures, the late ones after the units
    head_end = next((i for i, (t, s) in enumerate(rows) if s == "Key metrics" and (t.parent_question or "").strip()),
                    len(rows))
    rows[head_end:head_end] = early
    live_end = max((i for i, (_t, s) in enumerate(rows) if s != "Not available this month"), default=-1) + 1
    rows[live_end:live_end] = late

    # 4. ASP blocks: BPC, Home & Furniture, then the rest (the Fashion sub-categories)
    def asp_rank(t) -> int:
        q = (t.parent_question or "").lower()
        if "asp" not in q or not q.strip().startswith("category"):
            return -1
        return 0 if "bpc" in q else 1 if "home" in q else 3 if "others" in q else 4
    idxs = [i for i, (t, s) in enumerate(rows) if s == "Key metrics" and asp_rank(t) >= 0]
    if idxs:
        pos = idxs[0]
        block = sorted((rows[i] for i in idxs), key=lambda x: asp_rank(x[0]))     # stable: keeps each block's order
        for i in reversed(idxs):
            rows.pop(i)
        rows[pos:pos] = block
        for sk in order:
            for k in ("asp",):
                p = sp[sk].get(k)
                if p is not None:
                    _move_first(rows, p)

    # 5. units: BPC, Home & Furniture, Fashion, each total first, then whatever has no segment
    seg_of: dict[int, tuple[int, int]] = {}
    for rank, sk in enumerate(order):
        for k in ("items", "asp"):
            if sp[sk].get(k) is not None:
                seg_of[sp[sk][k]] = (rank, 0 if k == "items" else 1)
    for lf in (cfg.get("l2_categories") or {}).values():
        p, sk = ref.row_to_par.get(lf.get("units")), lf.get("segment")
        if p is not None and sk in order:
            seg_of.setdefault(p, (order.index(sk), 2))
    uidx = [i for i, (t, s) in enumerate(rows) if s == "Units by category" and t.par_id in seg_of]
    if uidx:
        pos = uidx[0]
        picked = [rows[i] for i in uidx]
        picked.sort(key=lambda x: seg_of[x[0].par_id])
        for i in reversed(uidx):
            rows.pop(i)
        out = []
        for t, s in picked:
            t = copy.copy(t)
            t.parent_question = f"Category Units - {SEG_LABEL[order[seg_of[t.par_id][0]]]} (Mn)"
            out.append((t, s))
        rows[pos:pos] = out
    return rows


def row_styles(ref, cfg: dict) -> dict[str, set[int]]:
    """The pars to style: `total` = a segment's own rows (bold, shaded across the whole row), `bold` = the
    middle tier of a segment (Apparel, Footwear, Accessories), `italic` = the tier beneath it (Women / Men
    groups) and `indent2` = leaves that sit one tier higher than the rest. The last three come from the
    config's `layout`."""
    lay = cfg.get("layout") or {}
    total = {p for d in seg_pars(ref, cfg).values() for p in d.values()} if active(cfg) else set()
    return {"total": total, "bold": set(lay.get("bold", [])), "italic": set(lay.get("italic", [])),
            "indent2": set(lay.get("indent2", []))}


def own_check_specs(ref, cfg: dict) -> list[dict]:
    """The reconciliation rows for Tata CLiQ and Snapdeal, whose categories are the sheet's own: the top-level categories'
    gross and shipped GMV against the platform's, the weighted cancellation, and the category shares against 100%."""
    from ..engine import ownmodel
    from .workbook import _row_to_par, own_share_pairs
    m = ownmodel.build(ref) if ref is not None else None
    if m is None or not own_share_pairs(ref, cfg):
        return []
    mt = cfg.get("metrics") or {}
    r2p = _row_to_par(ref)
    gp = [r2p[r] for r in m.gross_rows if r in r2p]
    sp = [r2p[r] for r in m.l1_rows if r in r2p]
    shp = [s for _r, _g, s, _t in own_share_pairs(ref, cfg)]
    return [
        dict(key="g_sum", label="Sum of category Gross GMV (INR Cr)", unit="INR Cr", fmt="#,##0.00", kind="sum", pars=gp),
        dict(key="g_chk", label="Check: category Gross GMV less platform Gross GMV", unit="INR Cr", fmt="0.000",
             kind="diff", of="g_sum", plat=mt.get("gross_gmv")),
        dict(key="s_sum", label="Sum of category Shipped GMV (INR Cr)", unit="INR Cr", fmt="#,##0.00", kind="sum", pars=sp),
        dict(key="s_chk", label="Check: category Shipped GMV less platform Shipped GMV", unit="INR Cr", fmt="0.000",
             kind="diff", of="s_sum", plat=mt.get("shipped_gmv")),
        dict(key="c_chk", label="Check: weighted category cancellation less platform cancellation", unit="%", fmt="0.000%",
             kind="canc", plat=mt.get("cancellation_pct")),
        dict(key="p_sum", label="Sum of category shares of shipped GMV (%)", unit="%", fmt="0.00%", kind="sum", pars=shp),
        dict(key="p_chk", label="Check: category shares less 100%", unit="%", fmt="0.000%", kind="one", of="p_sum"),
    ]


def tree_check_specs(ref, cfg: dict) -> list[dict]:
    """The reconciliation row for every other player: the category shares (the leaves of its category tree and the
    other shares beside them) add up to 100% of shipped GMV, in every month column."""
    tree = cfg.get("fashion_tree") or {}
    sp = [lf["share"] for lf in tree.get("leaves") or [] if lf.get("share") is not None] + list(tree.get("other_shares") or [])
    if not sp:
        return []
    return [
        dict(key="p_sum", label="Sum of category shares of shipped GMV (%)", unit="%", fmt="0.00%", kind="sum", pars=sp),
        dict(key="p_chk", label="Check: category shares less 100%", unit="%", fmt="0.000%", kind="one", of="p_sum"),
    ]


def check_specs(ref, cfg: dict) -> list[dict]:
    """The reconciliation rows: (key, label, unit, number format, kind, parts). A "sum" adds the segment pars
    of `field`; a "diff" is a sum row less the platform figure `plat`; "canc" is the weighted category
    cancellation less the platform's."""
    mt = cfg.get("metrics") or {}
    sp = seg_pars(ref, cfg)
    pars = lambda f: [sp[s][f] for s in SEG_ORDER if s in sp and f in sp[s]]
    return [
        dict(key="g_sum", label="Sum of category Gross GMV (INR Cr)", unit="INR Cr", fmt="#,##0.00", kind="sum", pars=pars("gross_gmv")),
        dict(key="g_chk", label="Check: category Gross GMV less platform Gross GMV", unit="INR Cr", fmt="0.000",
             kind="diff", of="g_sum", plat=mt.get("gross_gmv")),
        dict(key="s_sum", label="Sum of category Shipped GMV (INR Cr)", unit="INR Cr", fmt="#,##0.00", kind="sum", pars=pars("shipped_gmv")),
        dict(key="s_chk", label="Check: category Shipped GMV less platform Shipped GMV", unit="INR Cr", fmt="0.000",
             kind="diff", of="s_sum", plat=mt.get("shipped_gmv")),
        dict(key="c_chk", label="Check: weighted category cancellation less platform cancellation", unit="%", fmt="0.000%",
             kind="canc", plat=mt.get("cancellation_pct")),
        dict(key="t_sum", label="Sum of category Gross Transactions (Mn)", unit="Mn", fmt="#,##0.00", kind="sum", pars=pars("transactions")),
        dict(key="t_chk", label="Check: category Gross Transactions less platform", unit="Mn", fmt="0.000",
             kind="diff", of="t_sum", plat=mt.get("gross_transactions")),
        dict(key="m_sum", label="Sum of category MTU (Mn)", unit="Mn", fmt="#,##0.00", kind="sum", pars=pars("users")),
        dict(key="m_chk", label="Check: category MTU less platform MTU", unit="Mn", fmt="0.000",
             kind="diff", of="m_sum", plat=mt.get("mtu")),
    ]
