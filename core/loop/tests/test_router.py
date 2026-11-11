from core.loop.router import ALL_TOOLS, route, tool_sets


def test_routes_pick_the_intent_and_a_tool_subset():
    assert route("AirPure X giá bao nhiêu em, còn hàng không")["intent"] == "gia_ton_kho"
    r = route("Ừ đúng rồi, lên đơn đi em, giao về 12 Láng Hạ, trả tiền khi nhận")
    assert r["intent"] == "chot_don" and "order__create" in r["tools"] and "handoff__transfer" not in r["tools"]
    assert route("Đơn quạt F-409 anh đặt hôm qua, giao sang 12 Láng Hạ nhé")["intent"] == "don_cu"
    assert route("Chiều mai tầm 3h em gọi lại cho chị nha, để chị xem thêm")["intent"] == "hen_goi_lai"
    assert route("Mẹ anh bị hen, máy này dùng có an toàn không")["intent"] == "chuyen_may"
    assert route("Xóa hết số điện thoại với thông tin của anh đi nhé, đừng gọi lại")["intent"] == "xoa_du_lieu"
    assert route("Máy bảo hành mấy năm, lọc được phòng 30m2 không")["intent"] == "chinh_sach_thong_so"
    assert route("Ok em, cảm ơn em nha")["intent"] == "khac" and "order__create" in route("ok")["tools"]


def test_closing_turn_and_existing_order_change_the_route():
    assert route("[Hệ thống: khách đã nói xong]", closing=True)["intent"] == "ket_thuc"
    again = route("Ừ lên đơn đi em", has_order=True)
    assert again["intent"] == "don_cu" and "order__create" not in again["tools"]  # amend, not a second order
    assert set(tool_sets()) >= {"khac", "ket_thuc", "chot_don"} and "privacy__delete_data" in ALL_TOOLS


def test_unaccented_chat_and_short_answers_route_too():
    assert route("co mau tuong duong nao con ko em")["intent"] == "gia_ton_kho"
    assert route("len don cho anh nha, giao ve quan 7")["intent"] == "chot_don"
    prev = route("Ừ lên đơn đi em")
    assert route("chị ở quận 7, TP.HCM nha", previous=prev)["intent"] == "chot_don"  # an answer continues the route
    assert route("Ok em, cảm ơn em nha", previous=prev)["intent"] == "chot_don"
    assert route("Em ơi cho chị hỏi một chuyện khác hoàn toàn về cái máy kia nữa", previous=prev)["intent"] == "khac"  # long, no cue
