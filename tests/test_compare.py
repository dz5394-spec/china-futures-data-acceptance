"""compare / models 测试。"""
from acceptance.compare import compare_bars, compare_check
from acceptance.models import (Category, CheckList, CheckResult, Severity,
                               Status)
from tests.conftest import build_bars


def test_compare_exact(cfg_thresholds):
    a = build_bars(n=5)
    b = build_bars(n=5)
    counts = compare_bars(a, b, cfg_thresholds)
    assert counts == {"exact": 5, "minor": 0, "significant": 0, "missing": 0}
    assert compare_check("s", counts).status == Status.PASS


def test_compare_minor_within_threshold(cfg_thresholds):
    a = build_bars(n=3)
    b = build_bars(n=3)
    b[1].close = a[1].close * 1.00005  # 相对差 5e-05 < 1e-04
    counts = compare_bars(a, b, cfg_thresholds)
    assert counts["minor"] == 1 and counts["exact"] == 2


def test_compare_significant(cfg_thresholds):
    a = build_bars(n=3)
    b = build_bars(n=3)
    b[0].close = a[0].close * 1.05
    counts = compare_bars(a, b, cfg_thresholds)
    assert counts["significant"] == 1
    assert compare_check("s", counts).status == Status.FAIL


def test_compare_missing_timestamp(cfg_thresholds):
    from datetime import timedelta
    a = build_bars(n=3)
    b = build_bars(n=3)
    b[2].timestamp = b[2].timestamp + timedelta(minutes=30)  # 对不齐
    counts = compare_bars(a, b, cfg_thresholds)
    assert counts["missing"] == 2  # 两边各一根对不上


def test_compare_none_field_significant(cfg_thresholds):
    a = build_bars(n=2)
    b = build_bars(n=2, open_oi=None)
    b[0].close_oi = None
    counts = compare_bars(a, b, cfg_thresholds)
    assert counts["significant"] >= 1


def test_compare_empty_blocked(cfg_thresholds):
    r = compare_check("s", {"exact": 0, "minor": 0, "significant": 0,
                            "missing": 0})
    assert r.status == Status.BLOCKED


def test_checklist_aggregation():
    rs = CheckList([
        CheckResult("a", Category.SCHEMA, Status.PASS, Severity.CRITICAL, "ok"),
        CheckResult("b", Category.OHLC, Status.FAIL, Severity.CRITICAL, "bad"),
        CheckResult("c", Category.TIME, Status.BLOCKED, Severity.IMPORTANT, "?"),
    ])
    assert rs.has(Status.FAIL)
    assert not rs.has(Status.PASS) is False
    assert rs.count_by_status() == {"PASS": 1, "FAIL": 1, "BLOCKED": 1}
    assert len(rs.critical_failures()) == 1
