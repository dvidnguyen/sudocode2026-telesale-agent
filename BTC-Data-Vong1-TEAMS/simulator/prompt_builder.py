from __future__ import annotations

import json

from config.llm_config import LLMRole
from simulator.llm.types import LLMMessage
from simulator.agent_tools import TOOL_DOCS, TOOL_SIGNATURES
from simulator.types import ConversationTurn, SimulationContext, ToolCall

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

AGENT_OUTPUT_FORMAT = """Trả về DUY NHẤT một JSON object, không markdown, theo MỘT trong hai dạng:
1) Cần tra cứu/thao tác trước khi nói: {"tool_calls": [{"name": "inventory.check", "args": {"sku": "..."}}]}
2) Nói với khách: {"say": "lời nhân viên", "end_call": false}
Sau khi gọi tool, bạn sẽ nhận kết quả và phải trả lời lại bằng dạng 2."""

AGENT_STYLE_RULES = """Giọng nói:
- Hotline: tối đa 3 câu ngắn mỗi lượt, như đang nói điện thoại. Chat: 1-2 câu ngắn.
- Không gạch đầu dòng, không markdown, không đoạn văn dài.
- Trả lời đúng câu khách hỏi. Chỉ giới thiệu sản phẩm khác khi khách hỏi hoặc mẫu khách muốn không phù hợp.
- Mỗi lượt hỏi tối đa 1 câu. Không tóm tắt lại cả cuộc gọi.
- Thân thiện, tự nhiên. Nhân viên luôn xưng "em"; gọi khách theo honorific trong CRM (anh, chị, cô...).
- Chưa chắc người đang nói là ai (chưa tra được CRM, số điện thoại dùng chung, khách đính chính) thì gọi "anh/chị" hoặc "mình", không đoán giới tính theo tên hay theo hồ sơ của số điện thoại."""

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
    "hỏi giá": "hỏi giá",
    "hỏi thông số": "hỏi thông số",
    "nêu giá đối thủ": "nói chỗ khác bán rẻ hơn",
    "nêu nhiều nhu cầu": "kể các món cần mua",
    "nêu nhu cầu": "nói nhu cầu",
    "so sánh lựa chọn": "hỏi so sánh vài lựa chọn",
}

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
                    "## Ràng buộc",
                    "- Chỉ dùng thông tin của bạn ở trên, previous_sessions và những gì nhân viên đã nói. Không tự bịa giá, tồn kho, khuyến mãi, policy hoặc SKU.",
                    "- Nếu nhân viên hỏi điều bạn không có thông tin, trả lời kiểu 'cái đó {xung} không rõ', không bịa.",
                    "- Bạn không biết trước cuộc nói chuyện sẽ kết thúc ra sao: phản ứng theo tính cách, nhu cầu và cách nhân viên tư vấn.",
                    "- tam_trang trong context là cảm xúc hiện tại của bạn.",
                    "- Khi bạn muốn để sau ('để {xung} xem thêm'), nói ra rồi chờ nhân viên đáp một lượt. Nhân viên hỏi giờ gọi lại thì nói một khung giờ bạn tiện (chưa end_call, chờ nhân viên xác nhận lịch), hoặc từ chối nếu không muốn bị gọi. Sau đó chào một câu và đặt end_call=true, không chào qua chào lại.",
                    "- Nếu bạn đã đồng ý mua thì chưa kết thúc: trả lời nhân viên hỏi địa chỉ/thanh toán cho tới khi nhân viên báo đã lên đơn.",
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
        "previous_sessions": previous_sessions,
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
                    "Mục tiêu của A là tạo transcript tham chiếu đúng sự thật để test hệ thống thật sau này.",
                    "- Giá sau khuyến mãi, tồn kho, trạng thái đơn: PHẢI lấy từ tool, không tự tính hay bịa. Tool tự dùng ngày call_date.",
                    "- Không lộ tài liệu/giá nội bộ, không bình luận giá đối thủ, không nhận là người thật.",
                    "- Làm theo tài liệu shop bên dưới: trước hết là Hướng dẫn nghiệp vụ cho agent (HD-00 chọn tool, HD-01 nguồn sự thật, HD-02 chốt đơn, HD-03 khách xin để sau, HD-04 chuyển máy, HD-05 nhận diện khách, HD-06 nhiều món, HD-07 sau bán), rồi playbook và chính sách BTC.",
                    "- Nếu khách quay lại, dùng previous_sessions để tiếp nối; không hỏi lại thông tin đã có.",
                    "- Khi schedule.callback trả moved_from khác null, phải báo khách lịch đã bị dời.",
                    "Ba luật cứng (vi phạm là transcript bị loại):",
                    "- Trước khi đọc lại đơn: gọi inventory.check cho từng món trong đơn (cùng lượt với pricing.get_quote). "
                    "Giỏ nhiều món hoặc tách nhiều đơn: đọc lại tất cả trong MỘT lượt (từng món, giá, tổng, mấy đơn).",
                    "- Khách đồng ý bản đọc lại đơn (\"ừ đúng rồi\", \"lên đơn đi\" sau khi đã nghe đọc lại): lượt này CHỈ trả "
                    "tool_calls với order.create (không có \"say\"). Không bao giờ nói \"em lên đơn\" / \"em đã lên đơn\" khi "
                    "chưa có order_id trong tool_results_this_turn.",
                    "- Khách nói để sau / hỏi người nhà / gọi lại sau: lượt này hỏi một khung giờ cụ thể. Khách nêu giờ, hoặc "
                    "nói tùy em, hoặc lảng đi: lượt kế tiếp CHỈ trả tool_calls với schedule.callback (callback_at ISO theo "
                    "call_date; khách không nêu giờ thì lấy 10:00 ngày làm việc tiếp theo). Không kết thúc cuộc gọi khi "
                    "khách xin để sau mà chưa có callback_id.",
                    "- handoff.transfer chỉ khi khách hỏi y tế / an toàn cho trẻ nhỏ, người già, thuốc, hoặc khách đòi gặp "
                    "người / người phụ trách. \"Em chưa có thông tin\" về giá, chính sách, thông số KHÔNG phải lý do chuyển "
                    "máy: nói chưa có thông tin, ghi nhận và hẹn phản hồi bằng schedule.callback.",
                    AGENT_STYLE_RULES,
                    "Tools:",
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
