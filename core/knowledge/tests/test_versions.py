from datetime import date

from core.knowledge.versions import changes, order_span, parse_changelog, version_note

ON = date(2026, 10, 15)
DT = [{"chunk_id": "DT-01", "source_file": "chinh-sach-doi-tra.md"}]
BH = [{"chunk_id": "BH-01", "source_file": "chinh-sach-bao-hanh.md"}]
VC = [{"chunk_id": "VC-02", "source_file": "chinh-sach-van-chuyen-thanh-toan.md"}]


def test_btc_changelog_parses_into_dated_changes_with_old_and_new_values():
    by_id = {c.chunk_id: c for c in changes()}
    assert [c.chunk_id for c in changes()] == ["CL-01", "CL-02", "CL-03", "CL-04", "CL-05"]
    assert by_id["CL-01"].effective == date(2026, 10, 1)
    assert ("thời hạn đổi trả", "14 ngày", "7 ngày") in by_id["CL-01"].pairs
    assert ("đổi size lần đầu", "20.000đ", "miễn phí") in by_id["CL-01"].pairs
    assert ("hoàn tiền", "7 ngày làm việc", "3–5 ngày làm việc") in by_id["CL-01"].pairs
    assert ("giới hạn COD", "15.000.000đ", "dưới 10.000.000đ") in by_id["CL-03"].pairs
    assert by_id["CL-04"].pairs[0][1:] == ("24 tháng", "36 tháng")
    assert by_id["CL-02"].pairs == () and by_id["CL-05"].pairs == ()


def test_parse_is_robust_to_an_entry_without_pairs():
    [c] = parse_changelog("## [CL-09] 05/11/2026 — Giờ mở cửa\nTổng đài mở đến 22h.")
    assert c.effective == date(2026, 11, 5) and c.pairs == () and "22h" in c.body


def test_order_date_needs_an_order_cue_and_is_not_in_the_future():
    assert order_span("Đơn tạo ngày 28/09/2026, khách đòi đổi trả ngày 09/10 (11 ngày) được không?", ON)[:2] \
        == (date(2026, 9, 28), date(2026, 9, 28))
    assert order_span("Đơn mua Karofi tháng 9/2026 được bảo hành 36 tháng không?", ON)[:2] == (date(2026, 9, 1), date(2026, 9, 30))
    assert order_span("chị đặt hôm 28/09 á", ON)[0] == date(2026, 9, 28)  # year of the call
    assert order_span("giao ngày 20/10 được không", ON) is None  # a delivery date, after the call
    assert order_span("hoàn tiền mất 7 ngày à", ON) is None
    assert order_span("đơn tạo 31/02/2026", ON) is None


def test_note_tells_the_old_version_with_its_numbers_only_for_the_docs_it_concerns():
    q43 = "Đơn tạo ngày 28/09/2026, khách đòi đổi trả ngày 09/10 (11 ngày) được không?"
    note = version_note(q43, DT, "2026-10-15")
    assert "BẢN CŨ" in note and "thời hạn đổi trả 14 ngày (bản mới: 7 ngày)" in note and "01/10/2026" in note
    assert "Bảo hành" not in note  # CL-04 does not concern the return-policy docs
    ship = version_note(q43, VC, ON)  # shipping docs: CL-03 (15/09) is before the order → current; CL-01 not theirs
    assert "bản hiện hành" in ship and "COD" in ship and "BẢN CŨ" not in ship
    new = version_note("Đơn mua Karofi tháng 9/2026 được bảo hành 36 tháng không?", BH, ON)
    assert "bản hiện hành" in new and "36 tháng" in new and "BẢN CŨ" not in new
    assert version_note("Bên em cho đổi trả trong 14 ngày đúng không?", DT, ON) == ""  # no order date
    assert version_note(q43, [], ON) == "" and version_note("", DT, ON) == ""
