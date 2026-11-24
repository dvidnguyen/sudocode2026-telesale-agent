"""What the current BTC policy docs say; a format change in a new package fails here instead of disabling a check."""

from datetime import date, datetime, time

from core.assist.policy import policy


def test_policy_facts_match_the_btc_docs():
    p = policy()
    assert (p.return_days, p.defect_days, p.return_days_before) == (7, 30, (14, date(2026, 10, 1)))
    assert (p.exchange_fee_vnd, p.refund_days, p.delivery_days) == (30_000, (3, 5), (1, 7))
    assert (p.freeship_min_vnd, p.freeship_mom_min_vnd, p.cod_max_vnd, p.installment) == (2_000_000, 500_000, 10_000_000, False)
    assert "ghi-chu-nhap-hang-NOI-BO.md" not in {c.file for c in p.chunks.values()}
    assert p.cite("KM-06")["file"] == "dieu-khoan-khuyen-mai.md"


def test_working_hours_follow_ln01_and_ln02():
    h = policy().hours
    assert h.is_open(datetime(2026, 10, 15, 20, 30)) and not h.is_open(datetime(2026, 10, 15, 21, 0))
    assert not h.is_open(datetime(2026, 10, 18, 19, 0))  # Sunday closes at 18:00
    assert not h.is_open(datetime(2026, 10, 26, 10, 0))  # LN-02: company day off
    assert h.next_open(datetime(2026, 10, 26, 10, 0)) == datetime(2026, 10, 27, 8, 0)
    assert h.next_open(datetime(2026, 10, 15, 22, 0)) == datetime(2026, 10, 16, 8, 0)
    assert h.window(date(2026, 11, 11)) == (time(7), time(23))  # sale day
