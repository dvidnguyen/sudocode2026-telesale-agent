"""Generate the MCP diagram (DevFest style) as SVG. Usage: python diagrams.py OUT_DIR"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "overview"))
from svgkit import BLUE, CYAN, GRAY, PEACH, TEAL, Svg, legend  # noqa: E402

OUT = Path(sys.argv[1])
OUT.mkdir(parents=True, exist_ok=True)

s = Svg(1700, 960, "MCP · Harness và hai server nghiệp vụ")
s.frame(40, 120, 640, 780, "Harness (một process, một agent)")
s.block(65, 170, 590, 230, "LLM chỉ thấy tool đọc", [
    "catalog__search · inventory__check · pricing__get_quote",
    "crm__get_customer · order__status · memory__search",
    "+ order__create / update, schedule__callback, handoff__transfer",
], color=CYAN)
s.text(360, 418, "(tool ghi được LLM gọi, nhưng harness điền SĐT / ngày / địa chỉ và chặn SKU chưa báo giá)",
       size=13, color="#374151")
s.block(65, 445, 590, 200, "Lớp chính sách (core/agent/tools.py)", [
    "điền `on`, SĐT từ state / vault, địa chỉ thật từ vault",
    "lọc crm / order__status theo khách đang nói · che SĐT trong kết quả",
    "timeout → tool_timeout · lỗi server → tool_error → agent nói sẽ kiểm tra lại",
], color=BLUE)
s.block(65, 690, 590, 190, "core/mcp (client)", [
    "MCPClient: session theo tên, thread + loop riêng, gọi async hoặc sync",
    "catalog_tools(): dict kiểu BTC · MemoryProxy: dáng LongTermMemory",
    "start_call → get_brief qua proxy · end_call → memory__consolidate",
], color=TEAL)
s.edge([(360, 400), (360, 445)])
s.edge([(360, 645), (360, 690)])

s.frame(760, 120, 420, 380, "mcp-catalog (stdio)")
s.box(785, 170, 370, 60, "FastMCP · bọc eval/mock_tools.py của BTC\nkhông sửa logic BTC", size=13)
s.box(785, 245, 370, 90, "đọc: crm__get_customer · catalog__search\ninventory__check · pricing__get_quote · order__status", stroke=BLUE, size=13)
s.box(785, 350, 370, 70, "ghi: order__create · order__update\nschedule__callback · handoff__transfer", stroke=PEACH, size=13)
s.box(785, 435, 370, 46, "admin: reset_state (không cho LLM)", stroke=GRAY, dash="6 4", size=13)

s.frame(760, 530, 420, 370, "mcp-memory (stdio · Postgres)")
s.box(785, 580, 370, 60, "FastMCP · bọc core/memory\nlifespan mở pool Postgres", size=13)
s.box(785, 655, 370, 100, "đọc: profile · profile_history · episodes · episode\nevents · open_items · timeline · forgotten_on\nsearch (cho LLM)", stroke=BLUE, size=13)
s.box(785, 770, 370, 70, "ghi (có log): consolidate · forget\n→ ConsolidateResult.writes = memory_writes", stroke=PEACH, size=13)
s.text(970, 870, "extractor LLM chạy trong process này", size=13, color="#374151")

s.edge([(655, 760), (720, 760), (720, 310), (760, 310)], label="stdio", at=(720, 292), ldy=0, lsize=12)
s.edge([(720, 600), (760, 600)])
s.text(720, 584, "p95 0,9 ms", size=11, color="#6B7280")

s.frame(1240, 120, 420, 380, "Client khác, cùng server")
for i, lab in enumerate(["Runner eval (C.4): cùng tool, reset_state đầu mỗi lần chạy",
                         "UI timeline (C.6): memory__timeline, memory__episodes",
                         "Evaluator / Knowledge Gap (C.5): memory__search, episodes",
                         "MCP Inspector / Claude Desktop: `uv run mcp dev`"]):
    s.box(1265, 170 + i * 80, 370, 64, lab, stroke=GRAY, dash="6 4", size=13)
s.edge([(1180, 310), (1240, 310)], dash=True)
s.edge([(1180, 700), (1210, 700), (1210, 420), (1240, 420)], dash=True)

s.frame(1240, 530, 420, 370, "Vì sao MCP, không A2A")
s.text(1450, 600, "Thứ cần chia sẻ là bộ nhớ khách và hệ thống\nnghiệp vụ, không phải quyết định giữa các agent.", size=14)
s.text(1450, 690, "A2A = thêm ≥ 1 lần gọi LLM nối tiếp mỗi lượt\n(TTFT ≤ 3 s không chịu nổi) và phải chứng minh\n\"agent chia sẻ trạng thái thật\".", size=14)
s.text(1450, 790, "Router / Memory / Policy agent ở đây là code tất định\n(identify, build_brief, guard): nhanh, đo được.", size=14)
s.text(1450, 860, "A2A chỉ đáng khi có tác nhân độc lập thật (M2: QA agent).", size=13, color="#374151")
legend(s, 60, 905, [(BLUE, "tool đọc", False), (PEACH, "tool ghi", False), (GRAY, "chưa làm / tùy chọn", True)])
s.save(OUT / "mcp-architecture.svg")
print("wrote", OUT)
