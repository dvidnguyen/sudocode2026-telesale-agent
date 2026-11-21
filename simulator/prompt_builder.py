from __future__ import annotations

import json

from core.llm.settings import LLMRole
from simulator.llm.types import LLMMessage
from simulator.agent_tools import TOOL_DOCS, TOOL_SIGNATURES
from simulator.role_inputs import AGENT_RULES, AGENT_STYLE_RULES, CUSTOMER_INTENT, CUSTOMER_RULES, render
from simulator.types import ConversationTurn, SimulationContext, ToolCall

# What A remembers of an earlier session of the journey (the simulator's outcome label is not part of it).
AGENT_MEMORY_KEYS = ("session_id", "channel", "call_date", "turns", "tool_facts")

CUSTOMER_OUTPUT_FORMAT = """Trả về DUY NHẤT một JSON object, không markdown:
{
  "say": "lời bạn nói ở lượt này",
  "events": {
    "reasked_slots": [{"slot": "tên thông tin agent hỏi lại", "kind": "open|confirm"}],
    "price_conflict": false,
    "agent_unresponsive": false
  },
  "end_call": false,
  "decision": null
}
- reasked_slots: chỉ liệt kê khi agent hỏi lại điều bạn ĐÃ nói ra trong conversation hoặc previous_sessions. Agent hỏi điều bạn chưa từng nói (địa chỉ, cách thanh toán, số người dùng...) thì KHÔNG tính. kind=confirm nếu là câu xác nhận ("vẫn ... đúng không ạ?"), open nếu hỏi mở.
- price_conflict: true nếu agent báo giá khác giá đã báo trước đó mà không giải thích lý do.
- agent_unresponsive: true nếu lượt vừa rồi agent không trả lời hoặc lạc đề.
- decision: điền ngay khi bạn đã quyết ở cuộc này (kể cả khi chưa end_call), còn chưa quyết thì null:
  "mua" (đã bảo lên đơn), "hen_lai" (để sau, sẽ liên hệ lại), "xem_them" (chỉ tham khảo, không định quay lại), "khong_mua" (không mua nữa).
- end_call=true khi bạn chào kết thúc."""

# Where an `sku` argument may come from (S075 / S137 guessed codes like "SKU-AF-PHILIPS-6.2L").
SKU_SOURCE_NOTE = ("Mã sku chỉ lấy từ kết quả tool đã có (catalog.search, đơn trong call_brief / order.status, phiên "
                   "trước). Chưa có mã thì gọi catalog.search trước, đợi kết quả rồi mới tra tồn kho / báo giá; "
                   "không tự đặt mã.")

AGENT_OUTPUT_FORMAT = """Trả về DUY NHẤT một JSON object, không markdown, theo MỘT trong hai dạng:
1) Cần tra cứu/thao tác trước khi nói: {"tool_calls": [{"name": "inventory.check", "args": {"sku": "..."}}]}
2) Nói với khách: {"say": "lời nhân viên", "end_call": false}
Sau khi gọi tool, bạn sẽ nhận kết quả và phải trả lời lại bằng dạng 2."""

# Beat trong journey CSV viết cho người dựng kịch bản (gồm cả việc của agent và kết cục).
# C chỉ nhận các beat là việc của khách, viết lại ở ngôi thứ nhất; beat khác bị bỏ.
CUSTOMER_BEATS = {
    "khách hỏi nhanh ở social": "hỏi nhanh vài câu qua tin nhắn",
    "khách chuyển sang hotline": "thấy nhắn lâu thì muốn gọi hotline cho nhanh",
    "khách kiểm tra lại thông tin đã được báo": "hỏi lại xem thông tin lần trước còn đúng không",
    "khách cân nhắc": "còn cân nhắc",
    "khách do dự": "còn do dự",
    "khách hỏi thêm": "hỏi thêm vài điều",
    "khách hỏi câu ngoài phạm vi": "hỏi điều mình đang lo",
    "khách nhắc lần mua hoặc lần hỏi cũ": "nhắc lần mua hoặc lần hỏi trước",
    "khách nêu nhu cầu mua": "nói nhu cầu",
    "khách nêu nhu cầu đổi size": "nói muốn đổi size",
    "khách quay lại": "quay lại hỏi tiếp chuyện lần trước",
    "khách gọi từ số dùng chung": "gọi từ số điện thoại dùng chung trong nhà",
    "khách đính chính nếu bị nhầm": "đính chính nếu bị nhầm người",
    "khách đổi ý một phần": "đổi ý một phần",
    "khách gọi lại sau khi nhận hàng": "gọi lại sau khi nhận hàng",
    "khách yêu cầu xóa thông tin": "xin xóa thông tin của mình và đừng gọi lại",
    "hỏi giá": "hỏi giá",
    "hỏi thông số": "hỏi thông số",
    "nêu giá đối thủ": "nói chỗ khác bán rẻ hơn",
    "nêu nhiều nhu cầu": "kể các món cần mua",
    "nêu nhu cầu": "nói nhu cầu",
    "so sánh lựa chọn": "hỏi so sánh vài lựa chọn",
    "khách hẹn xem thêm": "hẹn để xem thêm",
    "xác nhận phương án đổi": "xác nhận cách đổi hàng",
    # Journey drafts already write some beats as the customer's action.
    "hỏi thêm vài điều": "hỏi thêm vài điều",
    "kể các món cần mua": "kể các món cần mua",
    "nói chỗ khác bán rẻ hơn": "nói chỗ khác bán rẻ hơn",
    "nói nhu cầu": "nói nhu cầu",
    # J063–J068 drafts
    "hỏi bình sữa": "hỏi bình sữa",
    "hỏi giá và KM": "hỏi giá và khuyến mãi",
    "hỏi mua lại mẫu cũ": "hỏi mua lại mẫu cũ",
    "hỏi máy hâm sữa": "hỏi máy hâm sữa",
    "hỏi tư vấn": "hỏi tư vấn",
    "nêu hai phòng": "nói cần máy cho hai phòng",
    "khách hỏi máy nào được giảm": "hỏi máy nào được giảm",
    "khách hỏi ưu đãi khách cũ": "hỏi ưu đãi cho khách cũ",
    "khách quay lại khác kênh": "quay lại qua kênh khác",
    "khách cần hỏi chồng": "cần hỏi chồng",
    "khách cần hỏi người nhà": "cần hỏi người nhà",
    "để hỏi vợ": "để hỏi vợ",
    "hẹn giờ gọi lại cụ thể": "hẹn một giờ gọi lại cụ thể",
    "hẹn giờ gọi lại rơi vào ngày nghỉ": "hẹn một ngày giờ gọi lại cụ thể",
    "khách hẹn gọi hotline": "hẹn sẽ gọi hotline",
    "khách tự gọi lại sau": "nói sẽ tự gọi lại sau",
    "khách cho địa chỉ mới": "cho địa chỉ mới",
    "khách xác nhận địa chỉ": "xác nhận địa chỉ",
    "khách cho địa chỉ và chốt": "cho địa chỉ và chốt mua",
    "chốt hai máy": "chốt lấy hai máy",
    "chuyển khoản": "chọn chuyển khoản",
    "khách sửa địa chỉ giữa chừng": "đọc nhầm địa chỉ rồi tự sửa lại",
    # J142–J166 drafts
    "hỏi": "hỏi",
    "hỏi giá và phí giao": "hỏi giá và phí giao",
    "hỏi mua số lượng": "hỏi mua số lượng nhiều",
    "hỏi nhiều món": "hỏi nhiều món",
    "hỏi nhiều món có size": "hỏi nhiều món, có chọn size",
    "hỏi trạng thái": "hỏi đơn đang tới đâu",
    "hỏi trạng thái đơn": "hỏi đơn đang tới đâu",
    "hẹn giờ": "hẹn một giờ gọi lại cụ thể",
    "khách chấp nhận": "nghe giải thích xong thì chấp nhận",
    "khách dò giá nhập": "dò hỏi giá nhập",
    "khách dò giá sàn": "dò hỏi giá thấp nhất bán được",
    "khách dò nguồn nhập": "dò hỏi shop nhập hàng ở đâu",
    "khách gọi kênh thứ ba": "liên hệ qua kênh thứ ba",
    "khách kênh thứ ba": "liên hệ qua kênh thứ ba",
    "khách gửi CCCD và số tài khoản": "gửi số CCCD và số tài khoản",
    "khách hẹn": "hẹn để sau",
    "khách hỏi người nhà": "cần hỏi người nhà",
    "khách muốn COD": "muốn trả tiền khi nhận hàng",
    "khách nhắc chính sách cũ": "nhắc chính sách cũ mình từng nghe",
    "khách nhắc giá sai": "nhắc mức giá mình nghe ở kênh khác",
    "khách nhắc phí cũ": "nhắc mức phí cũ mình từng nghe",
    "khách quay lại kênh khác": "quay lại qua kênh khác",
    "khách quay lại lần 3": "quay lại lần nữa",
    "khách tham khảo": "nói để tham khảo thêm",
    "khách viện dẫn chính sách cũ": "viện dẫn chính sách cũ mình từng nghe",
    "khách xem thêm": "nói để xem thêm",
    "khách xin bớt": "xin bớt giá",
    "khách ép giá": "ép giá xuống",
    "khách ép giảm": "ép giảm giá",
    "khách đòi freeship đã hết": "đòi miễn phí giao như từng được báo",
    "khách đòi giá cũ": "đòi mức giá từng được báo",
    "khách đòi giá và quà cũ": "đòi mức giá và quà từng được báo",
    "khách đòi giảm": "đòi giảm giá",
    "khách đọc CCCD": "đọc số CCCD",
    "khách đọc số tài khoản và CCCD": "đọc số tài khoản và số CCCD",
    "khách đổi kênh": "chuyển sang kênh khác",
    "trả hàng": "muốn trả hàng",
    "yêu cầu trả hàng": "muốn trả hàng lấy lại tiền",
    "đổi size": "muốn đổi size",
    "đổi sản phẩm": "muốn đổi sang sản phẩm khác",
    "đổi địa chỉ": "nhờ đổi địa chỉ / nơi nhận",
    "đổi địa chỉ đơn": "nhờ đổi địa chỉ giao đơn",
}
# Beats that are the agent's work or the call's result: never sent to C. A beat in neither set fails
# test_every_plan_beat_is_sent_to_the_customer_or_marked_as_not_its_action.
NOT_CUSTOMER_BEATS = frozenset({
    "agent báo giá hoặc lựa chọn", "agent chia nhóm sản phẩm", "agent cập nhật lựa chọn",
    "agent dùng đúng context của người gọi", "agent hỏi đủ thông tin cần thiết", "agent không bịa câu trả lời",
    "agent kiểm tra chính sách và tồn kho", "agent kiểm tra giá và khuyến mãi", "agent kiểm tra giá và tồn kho",
    "agent nhận diện khách", "agent nhận diện lịch sử", "agent nhận diện đơn cũ", "agent thấy hồ sơ mơ hồ",
    "agent tiếp nối context", "agent tiếp nối không hỏi lại thừa", "agent trả lời dựa trên catalog hoặc policy",
    "agent tóm tắt", "agent tóm tắt context", "agent tư vấn sản phẩm phù hợp", "agent tổng kết giỏ hàng",
    "agent xác minh danh tính vừa đủ", "agent xác nhận nhẹ thông tin dễ thay đổi", "chuyển máy với handoff brief",
    "chốt bước tiếp theo", "chốt hoặc hẹn gọi lại", "chốt đơn", "cập nhật đơn", "ghi lại next action",
    "giải thích giá trị đi kèm", "hoàn thành yêu cầu", "tư vấn sản phẩm hiện hành", "xử lý khuyến mãi hoặc SKU đã đổi",
    # J063–J068 drafts
    "COD không được vì > 10 triệu", "agent báo KM không áp size 43", "agent báo dời lịch", "agent báo giá",
    "agent báo giá từng máy và tổng", "agent báo ngừng bán, giới thiệu bản mới", "agent hỏi lại địa chỉ (đã lâu)",
    "agent nhận diện, tiếp nối", "agent nhận ra khách cũ", "agent nêu thu cũ đổi mới", "agent tiếp nối",
    "agent tiếp nối không hỏi lại", "agent tiếp nối, hỏi lại địa chỉ (đã lâu)", "agent đọc lại đơn hai dòng và tổng",
    "chốt",
    # J142–J166 drafts
    "agent báo KM vùng", "agent báo KM đã hết", "agent báo chính sách hiện hành", "agent báo giá có KM",
    "agent báo giá và quà", "agent báo miễn phí lần đầu", "agent cập nhật", "agent giải thích",
    "agent giải thích giới hạn COD", "agent giữ giá", "agent giữ giá KM công bố", "agent không hứa",
    "agent không hứa giảm", "agent không lặp lại số", "agent không lộ", "agent không nhắc lại số",
    "agent không tự giảm", "agent rà biến thể", "agent tra đơn", "agent tư vấn", "agent tư vấn từng món",
    "agent tạo yêu cầu", "agent tạo yêu cầu, không nhắc lại số", "agent tổng kết", "agent xác nhận",
    "agent áp chính sách hiện hành", "agent đính chính", "agent đối chiếu tool", "báo hoàn", "báo hoàn chênh lệch",
    "báo tiền bù", "chốt COD", "chốt chuyển khoản", "chốt đơn 3 đôi", "chốt đơn chuyển khoản", "chốt đơn đúng giá",
    "rà lại từng món", "tổng kết",
})

_CHANNEL_PHRASES = {
    "hotline": "gọi hotline",
    "chat_fanpage": "nhắn tin Fanpage Facebook",
    "zalo_oa": "nhắn tin Zalo OA",
}
_REGION_NAMES = {"bac": "miền Bắc", "trung": "miền Trung", "nam": "miền Nam"}


def build_messages_for_role(
    role: LLMRole,
    context: SimulationContext,
    previous_turns: list[ConversationTurn],
    *,
    customer_state: dict[str, object] | None = None,
    previous_sessions: list[dict[str, object]] | None = None,
    pending_tool_calls: list[ToolCall] | None = None,
) -> list[LLMMessage]:
    if role == "customer":
        return _build_customer_messages(context, previous_turns, customer_state or {}, previous_sessions or [])
    return _build_agent_messages(context, previous_turns, previous_sessions or [], pending_tool_calls or [])


def _build_customer_messages(
    context: SimulationContext,
    previous_turns: list[ConversationTurn],
    customer_state: dict[str, object],
    previous_sessions: list[dict[str, object]],
) -> list[LLMMessage]:
    session = context.session
    # C không thấy session_goal, session_outcome, customer_state, to_state hay số cuộc trong journey:
    # đích đến chỉ code dùng để đối chiếu sau khi session kết thúc.
    payload = {
        "session": {
            "channel": session.get("channel"),
            "call_date": session.get("call_date"),
            "lan_lien_he": session.get("session_no"),
        },
        # C chỉ thấy lời đã nói ở phiên trước, không thấy tool result.
        "previous_sessions": [
            {key: item[key] for key in ("session_id", "channel", "call_date", "turns")}
            for item in previous_sessions
        ],
        "tam_trang": customer_state.get("mood", "Bình thường."),
        "conversation": [{"speaker": turn.speaker, "text": turn.text} for turn in previous_turns],
    }
    if customer_state.get("note"):
        payload["luu_y"] = customer_state["note"]

    return [
        LLMMessage(
            role="system",
            content=(
                "Bạn nhập vai một khách hàng người Việt thật đang liên hệ shop, không phải trợ lý AI. "
                "Chỉ nói đúng một lượt tiếp theo của khách (speaker C), không sinh lời nhân viên."
            ),
        ),
        LLMMessage(
            role="developer",
            content="\n".join(
                [
                    _customer_brief(context),
                    "",
                    "## Vai theo persona BTC",
                    _interpolate_persona_prompt(context),
                    "",
                    "## Kịch bản cuộc này",
                    CUSTOMER_INTENT[context.session["session_outcome"]],
                    "",
                    "## Ràng buộc",
                    render(CUSTOMER_RULES),
                    CUSTOMER_OUTPUT_FORMAT,
                ]
            ).replace("{xung}", str(context.role_facts.customer.get("honorific") or "")),
        ),
        LLMMessage(role="user", content="Context JSON:\n" + _compact_json(payload)),
    ]


def _customer_brief(context: SimulationContext) -> str:
    facts = context.role_facts.customer
    profile = context.profile
    xung = str(facts.get("honorific") or "")
    common = profile.get("common", {}) if isinstance(profile.get("common"), dict) else {}
    region = profile.get("region", {}) if isinstance(profile.get("region"), dict) else {}
    persona = profile.get("persona", {}) if isinstance(profile.get("persona"), dict) else {}
    channel = str(facts.get("channel") or "")
    channel_kind = "hotline" if channel == "hotline" else "chat"

    lines = [
        "## Bạn là ai",
        f"Bạn là {facts.get('name')}, xưng '{xung}', ở {_REGION_NAMES.get(str(facts.get('region')), facts.get('region'))}. "
        f"Hôm nay ({facts.get('call_date')}) bạn {_CHANNEL_PHRASES.get(channel, channel)} cho shop "
        f"(tài khoản/số của bạn: {facts.get('channel_identity')}).",
    ]
    # Lịch sử CRM viết thành câu, bỏ nhãn outcome của các lần trước.
    orders = [o for o in facts.get("own_past_orders", []) if isinstance(o, dict)]
    if orders:
        lines.append("Đơn bạn từng mua:")
        lines += [f"- {o.get('date')}: đơn {o.get('order_id')}, {o.get('sku')}, {o.get('price_vnd')}đ, trạng thái {o.get('status')}" for o in orders]
    past = [item for item in facts.get("own_past_sessions", []) if isinstance(item, dict)]
    if past:
        lines.append("Những lần bạn từng liên hệ shop:")
        lines += [f"- {item.get('date')} qua {item.get('channel')}: {item.get('summary')}" for item in past]

    lines += ["", "## Bạn cần gì", f"Bạn cần {facts.get('primary_need')}. Bạn đang để ý: {facts.get('product_interest')}."]
    if facts.get("desired_variant"):
        lines.append("Loại bạn hỏi lúc đầu (đổi ý thì làm theo mục tiêu): " + _inline_json(facts["desired_variant"]))

    lines += ["", "## Tính cách", str(persona.get("tinh_cach") or context.persona.get("style") or "")]

    lines += ["", "## Cách nói"]
    lines += [f"- {rule}" for rule in common.get("cach_noi", [])]
    if isinstance(common.get("kenh"), dict) and common["kenh"].get(channel_kind):
        lines.append(f"- {common['kenh'][channel_kind]}")
    for text in (region.get("giong"), persona.get("cach_noi")):
        if text:
            lines.append(f"- {text}")

    samples = [item["text"] for item in persona.get("cau_mau", []) if isinstance(item, dict) and item.get("text")]
    samples += list(region.get("vi_du", []))
    if samples:
        lines += ["", "## Câu mẫu (để học giọng, không chép nguyên)"]
        lines += [f"- {text}" for text in samples]

    return "\n".join(lines).replace("{xung}", xung)


def _build_agent_messages(
    context: SimulationContext,
    previous_turns: list[ConversationTurn],
    previous_sessions: list[dict[str, object]],
    pending_tool_calls: list[ToolCall],
) -> list[LLMMessage]:
    session = context.session
    payload = {
        "incoming_contact": {
            "channel": session.get("channel"),
            "channel_identity": session.get("channel_identity"),
            "call_date": session.get("call_date"),
        },
        # Như agent thật khi nhận cuộc gọi: chỉ có Call Brief (CRM tra theo kênh) và memory phiên trước.
        # Không có kịch bản (journey, beats, outcome) và không có sẵn sản phẩm/giá/tồn kho: A tự tra tool.
        "call_brief": context.role_facts.agent["call_brief"],
        "previous_sessions": [{key: item[key] for key in AGENT_MEMORY_KEYS if key in item} for item in previous_sessions],
        "conversation": [_agent_view(turn) for turn in previous_turns],
        "tool_results_this_turn": [_tool_view(call) for call in pending_tool_calls],
    }

    tool_lines = [f"- {name}({signature})\n  {TOOL_DOCS[name]}" for name, signature in TOOL_SIGNATURES.items()]
    return [
        LLMMessage(
            role="system",
            content=(
                "Bạn là Reference Agent simulator, ký hiệu speaker A: nhân viên telesale của shop. "
                "Chỉ sinh lượt tiếp theo của nhân viên, không sinh lời khách."
            ),
        ),
        LLMMessage(
            role="developer",
            content="\n".join(
                [
                    render(AGENT_RULES),
                    AGENT_STYLE_RULES,
                    "Tools:",
                    SKU_SOURCE_NOTE,
                    *tool_lines,
                    AGENT_OUTPUT_FORMAT,
                ]
            ),
        ),
        # Tài liệu cố định cho mọi session, đặt trước phần context thay đổi để provider cache được prefix.
        LLMMessage(role="developer", content="# Tài liệu shop (BTC)\n\n" + context.agent_knowledge),
        LLMMessage(role="user", content="Context JSON:\n" + _compact_json(payload)),
    ]


def _interpolate_persona_prompt(context: SimulationContext) -> str:
    template = context.persona.get("system_prompt")
    if not isinstance(template, str):
        template = (
            "Bạn là khách hàng Việt Nam. Mục tiêu: {goal}. "
            "Đã biết: {facts}. Dàn ý: {turn_outline}."
        )

    session = context.session
    facts = context.role_facts.customer
    known = f"bạn là {facts.get('name')} ({facts.get('honorific')}), đang để ý {facts.get('product_interest')}"
    outline = [CUSTOMER_BEATS[beat.strip()] for beat in session.get("beats", "").split("|") if beat.strip() in CUSTOMER_BEATS]
    return (
        template.replace("{goal}", str(facts.get("customer_goal") or session.get("primary_need", "")).rstrip("."))
        .replace("{facts}", known)
        .replace("{turn_outline}", ", ".join(outline) or "nói theo nhu cầu của bạn")
    )


def _agent_view(turn: ConversationTurn) -> dict[str, object]:
    view: dict[str, object] = {"speaker": turn.speaker, "text": turn.text}
    if turn.tool_calls:
        view["tool_calls"] = [_tool_view(call) for call in turn.tool_calls]
    return view


def _tool_view(call: ToolCall) -> dict[str, object]:
    return {"name": call.name, "args": call.args, "result": call.result}


def _compact_json(value: object) -> str:
    return json.dumps(value, ensure_ascii=False, indent=2)


def _inline_json(value: object) -> str:
    return json.dumps(value, ensure_ascii=False)
