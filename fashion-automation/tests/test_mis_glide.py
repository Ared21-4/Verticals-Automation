"""A MIS is checked against last month and the history trend, not taken as a hard input.

A figure between last month's and the trend (give or take a tolerance) is taken as it stands; one outside that range
is eased: only part of the excess is taken, never more than a cap. Same fixture as test_generic_mis (Nykaa Fashion,
September 2026); the "far above" case is that MIS with its gross GMV raised by 60%. history_weight is 0 throughout so
the only thing moving the figure is the glide.
"""

from __future__ import annotations

from pathlib import Path

import openpyxl
import pytest

from fashion_intel.domain import Provenance
from fashion_intel.engine.estimate import Estimator
from fashion_intel.pipeline import run_month
from fashion_intel.store import Store

FIX = Path(__file__).parent / "fixtures"
MIS = FIX / "Nykaa Fashion MIS Sep26.xlsx"
MONTH = "2026-09"
MIS_GROSS = 225.2120679                      # the MIS's own platform GMV (Cr): close to last month's 229.8

pytestmark = pytest.mark.skipif(not MIS.exists(), reason="fixtures missing")


@pytest.fixture(scope="module")
def high_mis(tmp_path_factory):
    wb = openpyxl.load_workbook(MIS)
    ws = wb.active
    ws["C2"] = float(ws["C2"].value) * 1.6        # 360 Cr against last month's 230 and a trend near 290
    p = tmp_path_factory.mktemp("m") / "Nykaa Fashion MIS high.xlsx"
    wb.save(p)
    return p


def _run(tmp_path_factory, mis, weight=None):
    return run_month("Nykaa Fashion", MONTH, mis_path=str(mis), out_dir=tmp_path_factory.mktemp("o"),
                     store=Store(tmp_path_factory.mktemp("d")), history_weight=0.0, mis_weight=weight)


def gross(r):
    return r.estimate.value_for_par(r.reference, 241)


@pytest.fixture(scope="module")
def agrees(tmp_path_factory):
    return _run(tmp_path_factory, MIS)


@pytest.fixture(scope="module")
def high_raw(tmp_path_factory, high_mis):
    return _run(tmp_path_factory, high_mis, 1.0)


@pytest.fixture(scope="module")
def high_eased(tmp_path_factory, high_mis):
    return _run(tmp_path_factory, high_mis)


def test_a_mis_that_agrees_with_last_month_is_taken_as_it_stands(agrees):
    v = gross(agrees)
    assert v.value == pytest.approx(MIS_GROSS, abs=1e-3)
    assert v.provenance is Provenance.REPORTED and v.uncalibrated is None


def test_weight_one_is_the_mis_as_reported(high_raw):
    assert gross(high_raw).value == pytest.approx(MIS_GROSS * 1.6, abs=1e-3)
    assert not high_raw.estimate.glide_applied
    assert not any(f.code == "MIS_GLIDE" for f in high_raw.estimate.findings)


def test_a_mis_far_above_last_month_and_the_trend_is_eased(high_raw, high_eased):
    raw, eased = gross(high_raw).value, gross(high_eased).value
    assert eased < raw
    prior = high_raw.reference.value(high_raw.config["platform_rows"]["gross_gmv"], "2026-08")
    assert abs(eased / prior - 1) < abs(raw / prior - 1)           # a smaller jump against last month
    assert eased > prior                                            # but the MIS still moves it up


def test_the_mis_figure_is_kept_on_the_value_and_explained(high_eased):
    v = gross(high_eased)
    assert v.provenance is Provenance.CALIBRATED
    assert v.uncalibrated == pytest.approx(MIS_GROSS * 1.6, abs=1e-3)
    f = [x for x in high_eased.estimate.findings if x.code == "MIS_GLIDE"]
    assert f and "last month" in f[0].detail
    assert any(a.driver == "MIS glide" for a in high_eased.estimate.adjustments)


def test_the_comparison_to_the_mis_exists_and_the_eased_figures_become_history(high_eased):
    assert high_eased.mis_only is not None
    assert gross(high_eased).value < high_eased.mis_only.value_for_par(high_eased.reference, 241).value
    assert high_eased.history_estimate is high_eased.estimate       # delivered figures are saved: the gap closes over months


def test_inside_the_range_the_mis_stands_and_outside_it_is_eased():
    # last month 100, trend 120: anything from 95 to 126 is a movement history can explain
    new, capped, held = Estimator._ease(mis=110.0, anchor=120.0, prior=100.0, w=0.5, cap=0.10, tol=0.05)
    assert (new, capped, held) == (110.0, False, True)
    # above the range: half the part beyond its top edge (126), and the edge to 126 itself is not touched
    new, capped, held = Estimator._ease(mis=146.0, anchor=120.0, prior=100.0, w=0.5, cap=0.10, tol=0.05)
    assert new == pytest.approx(126.0 + 0.5 * 20.0) and not capped and not held
    # a huge MIS is held at the cap
    new, capped, held = Estimator._ease(mis=300.0, anchor=120.0, prior=100.0, w=0.5, cap=0.10, tol=0.05)
    assert new == pytest.approx(126.0 * 1.10) and capped
    # below the range, and a share in points
    new, capped, held = Estimator._ease(mis=60.0, anchor=120.0, prior=100.0, w=0.5, cap=0.10, tol=0.05)
    assert new == pytest.approx(95.0 * 0.90) and capped and not held          # half of -35 is -17.5; the cap is -9.5
    new, capped, held = Estimator._ease(mis=88.0, anchor=120.0, prior=100.0, w=0.5, cap=0.10, tol=0.05)
    assert new == pytest.approx(95.0 + 0.5 * (88.0 - 95.0)) and not capped and not held
    new, capped, held = Estimator._ease(mis=0.40, anchor=0.30, prior=0.30, w=1.0, cap=0.015, tol=0.01, absolute=True)
    assert new == pytest.approx(0.31 + 0.015) and capped and not held


def test_a_gap_held_back_last_month_moves_with_the_mis_not_as_a_jump():
    est = object.__new__(Estimator)
    est.past_calibration = [{"month": "2026-10", "glide_gaps": {"7": {"mis": 62.6, "new": 22.8}}}]
    est.prior, est.mis_weight, est.cfg = "2026-10", 0.5, {}
    est.mis, est.month = type("M", (), {"months": ["2026-11"]})(), "2026-11"
    a, p, was = est._gap_carry("7", 46.0, 80.0, 22.8)
    assert was and a == p == pytest.approx(22.8 * 46.0 / 62.6)      # the MIS's own -26%, applied to what was delivered
    assert est._gap_carry("8", 46.0, 80.0, 22.8) == (80.0, 22.8, False)   # nothing held back on that figure
    est._ledger_cache = {"9": {"mis": 0.40, "new": 0.30}}
    a, p, was = est._gap_carry("9", 0.38, 0.2, 0.2, pct=True)
    assert was and a == pytest.approx(0.30 + (0.38 - 0.40))            # shares: points move with the MIS
