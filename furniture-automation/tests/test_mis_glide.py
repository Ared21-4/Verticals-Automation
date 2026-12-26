"""The MIS glide rule: inside the range spanned by last month and the trend the MIS stands; beyond it only part of
the excess is taken, never more than the cap."""
import pytest

from furniture_intel.engine.estimate import Estimator


def test_inside_the_range_the_mis_stands_and_outside_it_is_eased():
    new, capped, held = Estimator._ease(mis=110.0, anchor=120.0, prior=100.0, w=0.5, cap=0.10, tol=0.05)
    assert (new, capped, held) == (110.0, False, True)
    new, capped, held = Estimator._ease(mis=146.0, anchor=120.0, prior=100.0, w=0.5, cap=0.10, tol=0.05)
    assert new == pytest.approx(126.0 + 0.5 * 20.0) and not capped and not held
    new, capped, held = Estimator._ease(mis=300.0, anchor=120.0, prior=100.0, w=0.5, cap=0.10, tol=0.05)
    assert new == pytest.approx(126.0 * 1.10) and capped
    new, capped, held = Estimator._ease(mis=60.0, anchor=120.0, prior=100.0, w=0.5, cap=0.10, tol=0.05)
    assert new == pytest.approx(95.0 * 0.90) and capped and not held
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
