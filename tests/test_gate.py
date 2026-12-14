from mandate.checks import CONFLICT, FAIL, MISSING, NA, PASS, Check, _in_window
from mandate.gate import BLOCK, CLEAR, REFUSE, decide


def c(status):
    return Check("x", [], status, f"reason {status}")


def test_fail_outranks_missing():
    assert decide([c(MISSING), c(FAIL), c(PASS)])[0] == BLOCK


def test_missing_or_conflict_refuses():
    assert decide([c(PASS), c(MISSING)])[0] == REFUSE
    assert decide([c(PASS), c(CONFLICT)])[0] == REFUSE


def test_clear_needs_no_failures_or_gaps():
    assert decide([c(PASS), c(NA)])[0] == CLEAR


def test_every_outcome_has_reasons():
    for checks in ([c(FAIL)], [c(MISSING)], [c(PASS)]):
        assert decide(checks)[1]


def test_window_crossing_midnight():
    assert _in_window("22:00", "21:00", "05:00")
    assert _in_window("03:00", "21:00", "05:00")
    assert not _in_window("18:00", "21:00", "05:00")
