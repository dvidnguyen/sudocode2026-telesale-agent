"""Generate RAG diagrams (DevFest style) as SVG. Usage: python diagrams.py OUT_DIR"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "overview"))
from svgkit import BLUE, CYAN, GRAY, PEACH, RED, TEAL, Svg  # noqa: E402

OUT = Path(sys.argv[1])
OUT.mkdir(parents=True, exist_ok=True)

# 1. Architecture ---------------------------------------------------------------------------
s = Svg(1640, 840, "01 · RAG chính sách — Toàn cảnh")
s.frame(40, 120, 520, 600, "Chuẩn bị dữ liệu · chạy một lần")
s.box(70, 190, 460, 84, "policy/*.md\n14 file chính sách của BTC", size=16)
s.edge([(300, 274), (300, 320)])
s.box(70, 320, 460, 84, "ingest: tách theo tiêu đề “## [XX-nn]”\n→ chunks.jsonl · 99 chunk", size=16)
s.edge([(300, 404), (300, 450)])
s.box(70, 450, 460, 96, "indexer: mỗi chunk có 2 loại vector\nBM25 (tách từ tiếng Việt bằng PyVi)\nColBERT (BGE-M3, một vector cho mỗi token)", size=15)
s.text(300, 610, "core/knowledge/sparse_colbert (Thy)\nlệnh chạy: rag.md, phụ lục B", size=14, color="#374151")
s.box(620, 450, 300, 96, "Qdrant (Docker)\ntelesale_policy_sparse_colbert", stroke=TEAL, size=16, weight=600)
s.edge([(530, 498), (620, 498)])

s.frame(980, 120, 620, 600, "Mỗi lượt khách nói · graph")
s.pill(1290, 205, 280, 50, "Khách vừa nói một câu")
s.edge([(1290, 230), (1290, 260)])
s.box(1040, 260, 500, 84, "retrieve\nlấy 3 chunk liên quan → state.docs", stroke=CYAN, size=17, weight=600)
s.edge([(1040, 302), (770, 302), (770, 450)], label="search", at=(900, 284), ldy=0, dash=True)
s.edge([(1290, 344), (1290, 384)])
s.box(1040, 384, 500, 84, "turn\nbản nháp (đọc docs) song song với identify (không đọc docs)", size=16)
s.edge([(1290, 468), (1290, 508)])
s.box(1040, 508, 500, 84, "tools → agent\nagent đọc lại cùng docs sau khi tool chạy", size=16)
s.edge([(1290, 592), (1290, 632)])
s.pill(1290, 657, 280, 50, "Agent trả lời khách")
s.frame(40, 750, 1560, 70)
s.text(820, 785, "docs chỉ vào prompt của agent   ·   NOI-BO bị che   ·   HET-HIEU-LUC gắn nhãn bản cũ   ·   "
       "Qdrant lỗi → agent vẫn chạy, không có docs", size=15)
s.save(OUT / "rag-architecture.svg")

# 2. retrieve step and prompt ------------------------------------------------------------------
s = Svg(1640, 920, "02 · Bước retrieve trong một lượt")
s.pill(330, 140, 280, 56, "Khách vừa nói một câu")
s.edge([(330, 168), (330, 200)])
s.diamond(330, 260, 130, 60, "Câu có\n≥ 4 từ?")
s.box(560, 228, 270, 64, "Không search\ngiữ docs của lượt trước", stroke=PEACH, size=15)
s.edge([(460, 260), (560, 260)], label="không", at=(510, 244), ldy=0)
s.edge([(330, 320), (330, 360)], label="có", at=(342, 340), ldy=0, lanchor="start")
s.box(180, 360, 300, 64, "Search Qdrant · 1 query, timeout 5 s", size=16)
s.edge([(330, 424), (330, 460)])
s.box(180, 460, 300, 76, "Bước 1 · BM25\nlấy 15 chunk khớp từ khoá", size=15)
s.edge([(330, 536), (330, 572)])
s.box(180, 572, 300, 76, "Bước 2 · ColBERT MaxSim\nxếp lại 15 chunk, giữ 3", stroke=TEAL, size=15)
s.edge([(330, 648), (330, 684)])
s.box(180, 684, 300, 64, "Ghi đè state.docs = 3 chunk mới", stroke=BLUE, size=15)
s.box(560, 460, 270, 76, "Lỗi hoặc quá 5 s\nstate.docs = [] (không có docs)", stroke=RED, size=15)
s.edge([(480, 392), (695, 392), (695, 460)], label="lỗi", at=(600, 376), ldy=0)
s.edge([(480, 716), (870, 716), (870, 345), (930, 345)])
s.edge([(830, 260), (870, 260), (870, 345)], arrow=False)
s.edge([(830, 498), (870, 498)], arrow=False)

s.frame(900, 120, 700, 640, "Prompt của agent (_prompt)")
s.box(930, 180, 640, 56, "SYSTEM_PROMPT (cố định)", stroke=GRAY, size=16)
s.box(930, 250, 640, 56, "Khối “Khách hàng”  ←  state.customer, kết quả của identify", size=16)
s.box(930, 320, 640, 56, "Khối “Tài liệu chính sách”  ←  docs_block(state.docs)", stroke=CYAN, size=16, weight=600)
s.box(930, 390, 640, 56, "Toàn bộ lịch sử hội thoại", stroke=GRAY, size=16)
s.text(950, 560, "docs_block viết mỗi chunk thành một dòng:\n"
       "•  chunk thường: [mã] tiêu đề. nội dung\n"
       "•  file NOI-BO: chỉ một lời dặn “không được nói”, không có nội dung\n"
       "•  file HET-HIEU-LUC: gắn nhãn “bản cũ, chỉ cho đơn tạo trước…”\n"
       "•  luôn thêm dòng PB-05: không có trong tài liệu thì nói\n"
       "    “hiện em chưa có thông tin…”", size=15, anchor="start", lh=1.45)
s.frame(40, 790, 1560, 110)
s.text(820, 845, "Prompt này dùng cho: bản nháp (chạy cùng lúc với identify) · bản viết lại nếu khối “Khách hàng” đổi · "
       "node agent sau khi tool chạy\n"
       "identify và decider không nhận docs · docs không được gộp giữa các lượt, chỉ thay mới hoặc giữ nguyên\n"
       "Đo trên máy dev, 60 câu qa_labeled: retrieve median 122 ms, p95 149 ms · warm-up khi mở CLI ~10 s", size=15, lh=1.6)
s.save(OUT / "rag-turn.svg")
# 3. four retrieval variants (Thy) ---------------------------------------------------------------
s = Svg(1640, 820, "03 · Bốn cách tìm Thy đã thử")
for x, label in ((210, "Cách tìm"), (610, "Bước 1 · lọc 15 ứng viên"), (1025, "Bước 2 · xếp lại, giữ top k"),
                 (1420, "Recall@3 · multi-hop đủ @3")):
    s.text(x, 140, label, size=17, weight=700)
rows = [
    ("Dense + ColBERT", GRAY, "BGE-M3 dense: so “đại ý” cả câu\nchunk đúng có trong 15 ứng viên: 56/59",
     "ColBERT MaxSim", "88,1% · 50,0%"),
    ("Hybrid (RRF)", GRAY, "BM25 + dense, mỗi bên 15\nchunk đúng có trong 15 ứng viên BM25: 59/59",
     "RRF: trộn theo thứ hạng\nkhông đọc lại nội dung", "81,4% · 41,7%"),
    ("Hybrid + ColBERT", GRAY, "BGE-M3 dense + BGE-M3 sparse\n(không tách từ tiếng Việt)",
     "ColBERT MaxSim", "89,8% · 50,0%"),
    ("Sparse + ColBERT · đã chọn", BLUE, "BM25 + tách từ PyVi: khớp từ khoá\nchunk đúng có trong 15 ứng viên: 59/59",
     "ColBERT MaxSim\nBM25 top 3: 49/59 → sau xếp lại: 53/59", "89,8% · 58,3%"),
]
for i, (name, color, cand, rerank, result) in enumerate(rows):
    y = 175 + i * 125
    chosen = color == BLUE
    s.box(60, y, 300, 92, name, stroke=color, size=17, weight=700 if chosen else 600, sw=4 if chosen else 3)
    s.box(420, y, 380, 92, cand, stroke=color, size=14)
    s.box(860, y, 330, 92, rerank, stroke=TEAL if "ColBERT" in rerank else PEACH, size=14)
    s.text(1420, y + 46, result, size=20 if chosen else 18, weight=700 if chosen else 400)
    s.edge([(360, y + 46), (420, y + 46)])
    s.edge([(800, y + 46), (860, y + 46)])
    s.edge([(1190, y + 46), (1290, y + 46)])
s.frame(40, 690, 1560, 100)
s.text(820, 740, "Bước 1 lọc sót thì bước 2 không cứu được · bước 1 đủ mà xếp lại kém (RRF) thì chunk đúng tụt khỏi top 3\n"
       "Số liệu: eval/reports/rag_eval_*_report.json (60 câu qa_labeled, 59 câu có chunk đúng)", size=15, lh=1.6)
s.save(OUT / "rag-variants.svg")
print("ok", sorted(p.name for p in OUT.iterdir()))
