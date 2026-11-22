from core.agent.router import ALL_TOOLS, route, tool_sets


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


def test_handoff_cues_need_context_and_only_the_handoff_route_can_transfer():
    for text in ("Con F-409 có hẹn giờ tắt không em?", "em hẹn hoài là sao", "Đừng hẹn suông nữa nha",
                 "Anh chuyển chỗ làm rồi, giao sang 12 Láng Hạ nhé", "thôi chuyển sang màu trắng nha",
                 "em chuyển cho chị số tài khoản đi", "chị biết tin ai giờ"):
        r = route(text)
        assert r["intent"] != "chuyen_may" and "handoff__transfer" not in r["tools"], text
    for text in ("Mẹ anh bị hen, máy này dùng có an toàn không", "bé bị hen suyễn dùng được không",
                 "Ừ em chuyển giúp chị nha", "cho chị nói chuyện với quản lý", "em là người thật hay máy vậy",
                 "đèn UV có an toàn cho con nhỏ không em", "chuyển qua dược sĩ giúp anh"):
        r = route(text)
        assert r["intent"] == "chuyen_may" and "handoff__transfer" in r["tools"], text
    assert route("Con F-409 có hẹn giờ tắt không em?")["intent"] == "chinh_sach_thong_so"  # a timer, not a callback
    assert "handoff__transfer" not in tool_sets()["khac"]


def test_callback_times_route_to_callback_and_every_route_can_book():
    for text in ("10h sáng mai nha em", "Ừ, 10 giờ chị đợi. Có giá với giảm chi gì thì báo luôn nha.",
                 "mai 3 giờ chiều em gọi anh", "Tối nay 8 giờ em gọi anh nha"):
        assert route(text)["intent"] == "hen_goi_lai", text
    assert route("Con F-409 có hẹn giờ tắt không em?")["intent"] != "hen_goi_lai"
    assert route("pin dùng được 8 giờ không em")["intent"] != "hen_goi_lai"
    for name, tools in tool_sets().items():
        if name != "xoa_du_lieu":
            assert "schedule__callback" in tools, name


def test_closing_an_order_is_not_an_old_order_question():
    """"chốt đơn đó" went to don_cu (no order__create) and the agent looped on order.status / order.update."""
    for text in ("Ok em, vậy chốt đơn đó nha.", "lên đơn đó cho chị nha"):
        r = route(text)
        assert r["intent"] == "chot_don" and "order__create" in r["tools"], text
    assert route("đơn đó giao tới đâu rồi em")["intent"] == "don_cu"


def test_tool_cue_matches_accented_and_unaccented_turns():
    from core.agent.prompts import tool_cue

    for text in ("giá bao nhiêu em", "ok e, 10h mai goi lai nha", "c o ha noi, e len don di", "Ok em, 10h ngày mai gọi chị nha.",
                 "56 Phan Văn Trị, phường 10, Gò Vấp. Anh trả tiền khi nhận hàng nha.", "chieu mai 3h e goi lai nha",
                 "Em chắc không? Chị thấy hơi chung chung.", "Alo em, anh đang xem cái quạt đứng Senko TS16"):
        assert tool_cue(text), text
    # "để chị xem thêm" is answered without a tool as often as not, so it says no filler
    for text in ("alo em", "Dạ em cảm ơn nhé", "Em có phải dược sĩ không?", "nhà có mẹ già với bé nhỏ", "Ừ, đúng rồi em.",
                 "Ok em, để chị xem thêm đã nhé.", "Em ơi, AirPure Y hợp phòng 25m2 ko?"):
        assert not tool_cue(text), text


def test_child_safety_question_goes_to_handoff():
    from core.agent.router import HANDOFF_RX
    from core.agent.observe import _fold

    # J042: no "an toàn cho con" wording, but a child and an elderly person plus "an toàn" in one message
    assert HANDOFF_RX.search(_fold("có mẹ già với con nhỏ thì máy có hợp không? Chạy UV có an toàn không em?"))
    assert not HANDOFF_RX.search(_fold("phòng khách 40m2, máy có khóa trẻ em không, giá bao nhiêu?"))
