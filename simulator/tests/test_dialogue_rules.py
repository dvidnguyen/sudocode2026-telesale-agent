from __future__ import annotations

import unittest

from simulator.dialogue_rules import budget_dead_end, callback_now, is_repeat, leave_outcome, loop_reason


def _turns(*pairs: tuple[str, str]) -> list[dict]:
    return [{"speaker": who, "text": text} for who, text in pairs]


class LeaveOutcomeTest(unittest.TestCase):
    def test_customer_coming_back_is_hen_goi_lai(self) -> None:
        # SAMPLE-01 / SAMPLE-05 call_1 lines, labelled hen_goi_lai by BTC.
        for text in ("Ừ để chị hỏi ông xã rồi gọi lại em nhé.", "Ok để chị tính rồi gọi lại.",
                     "Ừ chị coi lại đã, cần thì chị nhắn sau nha em.", "Mai chị nhắn em nha"):
            self.assertEqual(leave_outcome(text), "hen_goi_lai", text)

    def test_customer_leaving_is_tu_choi(self) -> None:
        # No return intent: the customer declines in this call → tu_choi (scenario_format.md expected_outcome).
        for text in ("Thôi để chị xem lại.", "Ừ thế chị xem đã, cảm ơn em nhé.",
                     "Hỏi hoài mà em cứ vòng vo, chị kiếm chỗ khác."):
            self.assertEqual(leave_outcome(text), "tu_choi", text)


class RepeatTest(unittest.TestCase):
    def test_same_no_info_sentence_is_a_repeat(self) -> None:
        earlier = ["Dạ chị, em chưa có thông tin chi phí thay lõi hằng năm của từng mẫu trong hệ thống ạ."]
        self.assertTrue(is_repeat("Dạ hiện em chưa có thông tin chi phí thay lõi hằng năm của từng mẫu trong hệ thống ạ.",
                                  earlier))

    def test_naming_product_and_price_again_is_not_a_repeat(self) -> None:
        # data/dev S038: reading the product back before the order (similarity ~0.76).
        earlier = ["Dạ chị Linh, đôi Urban Classic size 38 màu trắng hiện vẫn còn hàng ạ."]
        self.assertFalse(is_repeat("Dạ chị Linh, đôi Urban Classic size 38 màu trắng giá 890.000đ ạ. Chị cho em xin "
                                   "địa chỉ giao đầy đủ để em đọc lại đơn nhé?", earlier))

    def test_loop_needs_two_repeats_and_complaining_persona_gets_one_more(self) -> None:
        line = "Anh ở Hà Nội thôi, địa chỉ cụ thể anh nhắn em ngay đây nhé."
        once = _turns(("C", line), ("A", "Dạ anh cho em xin số nhà ạ?"), ("C", line))
        twice = once + _turns(("A", "Dạ em chờ anh ạ."), ("C", line))
        self.assertIsNone(loop_reason(once, "khach_mua_nhieu_mon"))
        self.assertIn("customer repeats", loop_reason(twice, "khach_mua_nhieu_mon"))
        self.assertIsNone(loop_reason(twice, "khach_da_kenh_mau_thuan"))


class SpokenAmountTest(unittest.TestCase):
    def test_own_price_in_words_is_flagged_echo_and_thresholds_are_not(self) -> None:
        from simulator.order_rules import spoken_amounts

        self.assertEqual(spoken_amounts("Dạ máy giá 4 triệu 290 nghìn đồng ạ."), ["4 triệu 290"])
        self.assertEqual(spoken_amounts("Phí ship 25 nghìn ạ."), ["25 nghìn"])
        self.assertEqual(spoken_amounts("Dạ máy giá 4.290.000đ, đơn COD trên 2 triệu bên em gọi xác nhận ạ."), [])
        # The customer said "4tr9" (data/dev S088): the agent may say it back the same way.
        self.assertEqual(spoken_amounts("Em chưa có thông tin về mức 4tr9 chị nghe ạ.", "bạn chị nói bên em bán 4tr9"), [])



class ClockTimeTest(unittest.TestCase):
    def test_agent_says_times_the_vietnamese_way(self) -> None:
        from simulator.dialogue_rules import say_clock_times

        for written, said in (("lúc 10:00 ngày 16/10", "lúc 10 giờ sáng ngày 16/10"), ("14:00", "2 giờ chiều"),
                              ("15:30 chiều mai", "3 rưỡi chiều mai"), ("19:00", "7 giờ tối"),
                              ("9:45", "10 giờ kém 15 sáng"), ("12:00", "12 giờ trưa"),
                              ("giá 4.890.000đ", "giá 4.890.000đ")):
            self.assertEqual(say_clock_times(written), said)


class DeadLoopTest(unittest.TestCase):
    def test_budget_search_without_uncapped_retry(self):
        capped = {"name": "catalog.search", "args": {"category": "gia-dung/noi-chien", "max_price_vnd": 1000000},
                  "result": {"items": [], "total": 0}}
        self.assertIsNotNone(budget_dead_end([capped]))
        retry = {"name": "catalog.search", "args": {"category": "gia-dung/noi-chien"},
                 "result": {"items": [{"sku": "SKU-AF-XM"}], "total": 1}}
        self.assertIsNone(budget_dead_end([capped, retry]))
        found = dict(capped, result={"items": [{"sku": "SKU-AF-XM"}], "total": 1})
        self.assertIsNone(budget_dead_end([found]))

    def test_callback_acted_out_in_same_call(self):
        booked = {"speaker": "A", "text": "Dạ em đã hẹn 7 giờ tối ạ.",
                  "tool_calls": [{"name": "schedule.callback", "result": {"callback_id": "CB1"}}]}
        later = {"speaker": "A", "text": "Dạ chị Giang, em gọi lại đúng hẹn đây ạ."}
        self.assertIsNotNone(callback_now([booked, {"speaker": "C", "text": "ừ"}, later]))
        self.assertIsNone(callback_now([later]))  # a real callback call opens like this


class ComeBackRuleTest(unittest.TestCase):
    def test_negated_callback_is_a_refusal(self):
        self.assertEqual(leave_outcome("Thôi em không cần gọi lại, nhà cô chưa mua lúc này, cô tự xem thêm."), "tu_choi")
        self.assertEqual(leave_outcome("Thôi để chị xem thêm đã, giờ em khỏi gọi lại nha."), "tu_choi")

    def test_customer_calls_the_hotline_is_a_come_back(self):
        self.assertEqual(leave_outcome("nhắn lâu chị gọi hotline cho nhanh, ừ chị gọi luôn đây"), "hen_goi_lai")
        self.assertEqual(leave_outcome("Mai em gọi lại cho chị nhé"), "hen_goi_lai")


if __name__ == "__main__":
    unittest.main()
