"""Generate pipeline diagrams (DevFest style) as SVG. Usage: python diagrams.py OUT_DIR"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "overview"))
from svgkit import BLUE, CYAN, GRAY, PEACH, RED, TEAL, Svg, legend  # noqa: E402

OUT = Path(sys.argv[1])
OUT.mkdir(parents=True, exist_ok=True)

# 1. One call, end to end -------------------------------------------------------------------
s = Svg(1700, 1040, "01 · Một cuộc gọi — Toàn cảnh")
s.frame(40, 150, 230, 300, "Khách / Gateway")
s.pill(155, 230, 190, 56, "Khách gọi / nhắn")
s.box(62, 300, 186, 110, "gateway/cli.py\nđịnh danh kênh\n(SĐT / Zalo / FB)\n+ ngày gọi `on`", size=14)
s.edge([(155, 258), (155, 300)])
s.edge([(248, 355), (300, 355), (300, 245), (330, 245)])

s.frame(310, 120, 520, 890, "Harness · CallAgent (app.py)")
s.block(335, 170, 470, 230, "1 · start_call", [
    "resolve: khách là ai? CRM, không LLM",
    "build_brief: Call Brief + kiểm tra tính mới theo `on`",
    "ghi state: on · identity · customer · brief",
])
s.block(335, 440, 470, 350, "2 · respond — mỗi lượt khách", [
    "normalize_text → pii.redact: SĐT / địa chỉ → token",
    "graph: perceive → retrieve → route → turn ⇄ tools → guard",
    "trước tools: approve (Jev) duyệt order · handoff · xóa dữ liệu",
    "guard lớp 1: 9 luật code trên từng câu khi stream",
    "observe (nền): intent · questions · claims · facts",
    "+ Jev verify: 8 câu hỏi về câu cuối → cờ judge:* cho QA",
], color=CYAN)
s.block(335, 830, 470, 160, "3 · end_call", [
    "consolidate: tool events + turn_notes + 1 lần LLM",
    "ConsolidateResult.writes = memory_writes (BTC)",
], color=TEAL)
s.edge([(570, 400), (570, 440)], label="lượt đầu", at=(620, 420), ldy=0)
s.edge([(570, 790), (570, 830)], label="khách cúp máy", at=(650, 810), ldy=0)
s.edge([(335, 600), (300, 600), (300, 470), (335, 470)], label="lặp mỗi lượt", at=(295, 535), ldy=0, lanchor="end")

s.frame(880, 150, 540, 560, "Dữ liệu")
stores = [
    ("Postgres · checkpoint CallState\nmessages (token hóa) · pii vault · brief · turn_notes", BLUE),
    ("mcp-memory → Postgres long-term memory\nprofile_facts (supersede, TTL) · episodes · episode_events", BLUE),
    ("mcp-catalog → CRM + mock tools BTC\nkhách, giá, KM, tồn kho, đơn — theo ngày `on`", BLUE),
    ("Qdrant · chunk chính sách (RAG, tùy chọn)", GRAY),
]
for i, (lab, c) in enumerate(stores):
    s.box(905, 200 + i * 120, 490, 90, lab, stroke=c, size=14)
s.edge([(805, 285), (905, 285)], label="đọc CRM + long-term", at=(855, 285), ldy=-12, lsize=13)
s.edge([(805, 585), (905, 585)], label="checkpoint · tools · docs", at=(855, 585), ldy=-12, lsize=13)
s.edge([(805, 910), (830, 910), (830, 1015), (1440, 1015), (1440, 400), (1395, 400)], label="ghi long-term", at=(1130, 1015), ldy=18, lsize=13)

s.frame(880, 740, 540, 240, "Bên ngoài")
s.text(1150, 795, "LLM qua API (HARNESS_PROVIDER): agent · decider · observer · extractor", size=15)
s.text(1150, 830, "Jev (TypeSafe, HARNESS_JUDGE): duyệt tool khó hoàn tác · chấm câu trả lời", size=15)
s.text(1150, 865, "chỉ thấy token [PHONE_n] / [ADDRESS_n], CCCD/STK đã che ****1234", size=14, color="#374151")
s.text(1150, 900, "Jev trả xác suất, code quyết (core/agent/judge/decide.py) · lỗi API = chỉ ghi", size=14, color="#374151")
s.text(1150, 935, "LangSmith: tắt khi chấm điểm", size=14, color="#6B7280")
s.edge([(805, 700), (880, 800)], dash=True)

s.box(1450, 200, 210, 130, "Khách gọi lại\nstart_call lần sau đọc\nđúng những gì end_call\nlần trước đã ghi", stroke=TEAL, size=14, weight=600)
s.edge([(1395, 345), (1425, 345), (1425, 265), (1450, 265)], dash=True)
legend(s, 1450, 400, [(BLUE, "DB / nguồn sự thật", False), (CYAN, "mỗi lượt", False), (TEAL, "ghi bộ nhớ", False), (GRAY, "tùy chọn", True)])
s.save(OUT / "pipeline-overview.svg")

# 2. One respond turn -----------------------------------------------------------------------
s = Svg(1800, 1150, "02 · Một lượt respond — từ câu khách đến bộ nhớ")
s.pill(300, 130, 260, 56, "Khách nói một câu")
s.box(170, 210, 260, 76, "normalize_text → pii.redact (app.py)\nSĐT → [PHONE_n], CCCD → ****1234", size=13)
s.edge([(300, 158), (300, 210)])
s.box(170, 320, 260, 60, "perceive · reset guard", size=15)
s.edge([(300, 286), (300, 320)])
s.box(170, 414, 260, 70, "retrieve (nếu bật RAG)\ncâu ≥ 4 từ → docs", stroke=GRAY, dash="6 4", size=14)
s.edge([(300, 380), (300, 414)])
s.box(130, 520, 340, 96, "route (luật): bộ tool + gợi ý lượt\nturn: nháp  ∥  identify (decider, chỉ khi cần)\nđổi Khách hàng / Call Brief → sinh lại", stroke=CYAN, size=14)
s.edge([(300, 484), (300, 520)])
s.diamond(300, 690, 110, 50, "có tool_calls?")
s.edge([(300, 616), (300, 640)])
s.box(520, 650, 300, 80, "tools (qua mcp-catalog)\nharness điền on · SĐT · địa chỉ thật\nkiểm SKU · số lượng · đơn trùng", size=13)
s.edge([(410, 690), (520, 690)], label="có", at=(465, 672), ldy=0)
s.box(520, 770, 300, 60, "agent · trả lời sau tool", stroke=CYAN, size=15)
s.edge([(670, 730), (670, 770)])
s.edge([(820, 800), (860, 800), (860, 690), (820, 690)], label="tool_calls nữa", at=(880, 672), ldy=0, lanchor="start")
s.edge([(520, 800), (300, 800), (300, 740)], arrow=False)
s.diamond(300, 900, 130, 56, "guard: giá có nguồn?\nkhông hỏi lại · bảo hành đúng?\nkhông nhận là người · nội bộ?", size=11)
s.edge([(300, 740), (300, 844)], label="không", at=(312, 790), ldy=0, lanchor="start")
s.box(520, 870, 260, 60, "sinh lại 1 lần (ghi chú guard)", stroke=PEACH, size=14)
s.edge([(430, 900), (520, 900)], label="sai", at=(475, 882), ldy=0)
s.edge([(780, 900), (930, 900), (930, 800), (820, 800)], arrow=True)
s.box(520, 960, 260, 60, "vẫn sai → câu cố định", stroke=RED, size=14)
s.edge([(650, 930), (650, 960)], dash=True)
s.pill(300, 1050, 260, 56, "Trả lời (stream)")
s.edge([(300, 956), (300, 1022)], label="ok", at=(312, 990), ldy=0, lanchor="start")
s.edge([(520, 990), (440, 990), (440, 1050), (430, 1050)], arrow=True)

s.frame(1000, 120, 760, 420, "Prompt mỗi lần gọi agent (nodes.py: _prompt)")
rows = [
    "SYSTEM_PROMPT = FRAME (code) + playbook (config/playbook.md)",
    "Ngày gọi `on` + thứ (quy đổi 'chiều mai')",
    "Khách hàng: tên / xưng hô theo status — KHÔNG có SĐT",
    "Khách quay lại (Call Brief): sản phẩm, giá cũ vs hôm nay, must_not_ask",
    "Docs RAG · lịch sử cũ rút gọn · ghi chú guard · gợi ý lượt (route)",
    "16 lượt gần nhất dạng message (không tách tool call / result)",
]
for i, r in enumerate(rows):
    s.box(1025, 170 + i * 58, 710, 46, r, size=14, sw=2)

s.frame(1000, 580, 760, 520, "Sau khi trả lời · observe (nền, không tính vào latency)")
s.block(1025, 630, 710, 200, "turn_notes[n]", [
    "luật: claims giá / KM / tồn kho từ kết quả tool · questions theo dấu ?",
    "LLM (observer, tùy chọn): intent · questions gán slot · facts · facts_used",
    "facts.address → vault [ADDRESS_n], message của lượt đổi sang token",
], color=TEAL)
s.box(1025, 860, 340, 100, "Ai đọc turn_notes?\n• consolidate (end_call): facts theo lượt\n• trace BTC (C.4): questions, claims, facts_used", size=13)
s.box(1395, 860, 340, 100, "Chưa đọc (C.2 / C.5 / C.6):\n• intent → prompt lượt sau\n• Knowledge Gap Loop · timeline UI", stroke=GRAY, dash="6 4", size=13)
s.edge([(430, 1050), (965, 1050), (965, 730), (1000, 730)], dash=True, label="respond đã trả xong", at=(700, 1032), ldy=0)
s.frame(40, 1100, 1720, 40)
s.text(900, 1120, "SĐT / địa chỉ thật chỉ nằm trong state.pii · LLM, checkpoint, tóm tắt bộ nhớ và trace chỉ thấy token · tool nhận giá trị thật qua harness", size=14)
s.save(OUT / "pipeline-turn.svg")
print("wrote", OUT)
