"""Generate the voice-stream diagrams (same kit as docs/architecture/pipeline). Usage: python diagrams.py OUT_DIR"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "overview"))
from svgkit import BLUE, CYAN, GRAY, PEACH, RED, TEAL, Svg, legend  # noqa: E402

OUT = Path(sys.argv[1])
OUT.mkdir(parents=True, exist_ok=True)
NOTE = "#4B5563"


def note(s, x, y, text, size=12.5):
    """Grey line under a module: model · framework · lib."""
    s.text(x, y, text, size=size, color=NOTE)


# 1. Overview ---------------------------------------------------------------------------------------------------
s = Svg(1900, 1120, "V1 · Gọi thoại — Toàn cảnh (khung realtime v1)")

s.frame(40, 120, 400, 960, "Trình duyệt · ui/app/call")
s.pill(240, 200, 220, 54, "Khách nói")
s.box(70, 250, 340, 70, "Mic: getUserMedia\nAEC · khử ồn · tự chỉnh âm lượng", size=14)
note(s, 240, 334, "Web Audio API · AudioWorklet (khung 20 ms)")
s.edge([(240, 227), (240, 250)])
s.diamond(240, 425, 150, 52, "VAD năng lượng: có tiếng?\nim ≥ 700 ms → hết lượt", size=13)
note(s, 240, 352, "lib/voice/mic.ts · ngưỡng 3,5 × nền ồn · bỏ cụm < 250 ms")
s.edge([(240, 362), (240, 373)])
s.box(70, 510, 340, 60, "Cắt câu → WAV 16 kHz mono PCM16", size=14)
s.edge([(240, 477), (240, 510)])
s.box(70, 640, 340, 80, "PcmPlayer: phát PCM 24 kHz nối liền\nmic ĐÓNG khi agent đang nói\n(half-duplex, mở lại sau 300 ms)", size=13, stroke=CYAN)
note(s, 240, 734, "lib/voice/player.ts · AudioBufferSourceNode")
s.box(70, 790, 340, 90, "Bong bóng chat + trạng thái\nĐang nghe · Khách nói · Đang xử lý · Agent nói\nbảng ASR / TTFA mỗi lượt", size=13)
note(s, 240, 894, "Next.js 16 · React 19 · Tailwind · shadcn (Base UI)")
s.box(70, 930, 340, 60, "Nhắn tin: cùng cuộc gọi, POST /turns", size=14, stroke=GRAY, dash="6 4")
note(s, 240, 1004, "components/voice/voice-call-screen.tsx")

s.frame(480, 120, 400, 960, "Gateway · harness-api")
s.box(505, 230, 350, 90, "POST /calls/{id}/voice/turn\nbody = WAV · header x-speech-end-lag-ms\n→ SSE: transcript · say · audio · turn · done", size=13)
s.box(505, 360, 350, 70, "POST /calls/{id}/voice/interject\nkhách nói khi agent còn xử lý → JSON", size=13)
s.box(505, 470, 350, 60, "POST /calls/{id}/voice/pickup · bắt máy", size=13)
s.box(505, 570, 350, 60, "GET /voice/health · POST /voice/warmup", size=13, stroke=GRAY, dash="6 4")
note(s, 680, 660, "gateway/voice_routes.py · FastAPI StreamingResponse (SSE)")
note(s, 680, 684, "không logic AI · ghi lượt vào registry như /turns")
note(s, 680, 708, "UI → /api/gw/* (rewrite của Next) → :8000")
s.edge([(410, 540), (450, 540), (450, 275), (505, 275)])
s.edge([(505, 300), (465, 300), (465, 680), (410, 680)])

s.frame(920, 120, 520, 960, "core/voice · VoiceRuntime")
s.block(945, 170, 470, 150, "1 · ASR một câu (asr.py)", [
    "Whisper large-v3-turbo local + prompt domain, 1 câu / lần (khóa luồng)",
    "lọc câu ảo kiểu \"cảm ơn các bạn đã theo dõi\"",
])
note(s, 1180, 334, "core.asr · transformers + torch · GPU Mac (MPS) / CUDA · models/voice/asr/whisper-large-v3-turbo")
s.block(945, 360, 470, 200, "2 · CallAgent.respond_stream (giữ nguyên)", [
    "normalize (ITN) → PII → graph → guard từng câu",
    "câu chờ của harness khi lượt cần tool",
    "observe nền · memory · trace như kênh chat",
], color=CYAN)
note(s, 1180, 574, "app.py · LangGraph · LLM qua API · MCP catalog / memory · Postgres")
s.block(945, 600, 470, 150, "3 · Câu của harness (phrases.py)", [
    "bắt máy · chờ lâu > 2 s · khách chen · nghe không rõ",
    "theo chủ đề + xưng hô · ≤ 1 câu / lượt · không lặp",
], color=PEACH)
s.block(945, 790, 470, 150, "4 · Lời đọc → TTS (spoken.py, tts.py)", [
    "token PII → lời · bỏ markdown · TN số / mã / tên",
    "hàng đợi câu: đọc đúng thứ tự, câu chen lên đầu",
], color=TEAL)
note(s, 1180, 954, "core.speech.tn (giọng Bắc) · httpx stream")
note(s, 1180, 990, "runtime.py: producer (agent) ∥ consumer (TTS) qua _SpeakQueue")
s.edge([(855, 275), (945, 245)])
s.edge([(1415, 460), (1430, 460), (1430, 865), (1415, 865)], label="từng câu", at=(1436, 660), ldy=0, lanchor="start")

s.frame(1480, 120, 380, 960, "Dịch vụ local")
s.box(1505, 180, 330, 150, "VieNeu-TTS v3 Turbo\nprocess riêng (venv ../VieNeu-TTS)\nPOST /v1/audio/speech\nPCM 24 kHz · giọng Xuân Vĩnh", size=14, stroke=BLUE)
note(s, 1670, 346, "ONNX Runtime (CPU) hoặc PyTorch (GPU NVIDIA)")
note(s, 1670, 368, "model và giọng chọn bằng scripts/setup_voice.sh")
s.box(1505, 420, 330, 110, "Postgres: checkpoint + memory\nQdrant: RAG chính sách\nMCP: catalog · memory", size=14, stroke=BLUE)
note(s, 1670, 546, "docker compose · đã có, voice không đổi")
s.box(1505, 600, 330, 80, "LLM qua API\n(HARNESS_PROVIDER)", size=14, stroke=GRAY, dash="6 4")
s.edge([(1415, 900), (1460, 900), (1460, 255), (1505, 255)], label="câu đã đọc hóa", at=(1466, 720), ldy=0, lanchor="start")
s.edge([(1415, 470), (1505, 470)])
legend(s, 1505, 760, [(BLUE, "dịch vụ / dữ liệu", False), (CYAN, "agent hiện có", False),
                      (PEACH, "câu của harness", False), (TEAL, "ra tiếng", False), (GRAY, "tùy chọn", True)])
s.save(OUT / "voice-overview.svg")

# 2. One voice turn: turn detection, timeline, interjection ---------------------------------------------------
s = Svg(1900, 1060, "V2 · Một lượt thoại — hết lượt, độ trễ, khách nói chen")

s.frame(40, 120, 1820, 330, "Dòng thời gian một lượt (TTFA tính từ lúc khách ngừng nói, theo eval/huong-dan-do-latency.md)")
steps = [
    ("Khách ngừng nói\n(frame có tiếng cuối)", RED, "t0 · TTFA bắt đầu"),
    ("VAD đợi im 700 ms\n→ cắt câu", PEACH, "speech_end_lag_ms"),
    ("Gửi WAV\n/voice/turn", GRAY, "localhost ~ms"),
    ("ASR\nWhisper Turbo", BLUE, "asr_ms"),
    ("respond_stream\ncâu đầu / câu chờ", CYAN, "TTFT agent hoặc câu chờ"),
    ("TN + TTS\nchunk đầu", TEAL, "tts chunk đầu"),
    ("Byte audio đầu\n→ ttfa_ms", RED, "ttfa_content_ms = câu thật"),
]
x = 70
for i, (lab, col, sub) in enumerate(steps):
    s.box(x, 190, 225, 90, lab, stroke=col, size=14)
    note(s, x + 112, 300, sub, size=12)
    if i < len(steps) - 1:
        s.edge([(x + 225, 235), (x + 252, 235)])
    x += 252
s.text(950, 360, "Mục tiêu M2: TTFA p95 ≤ 2,5 s. v1 ưu tiên chạy được; tối ưu ở checklist (ASR GPU / streaming, VAD Silero, turn model).",
       size=15, color="#374151")
s.text(950, 395, "ttfa_ms gồm cả câu chờ (giống ttft_ms); ttfa_content_ms chỉ tính câu trả lời thật — báo cả hai để câu chờ không che lượt chậm.",
       size=14, color=NOTE)

s.frame(40, 490, 880, 530, "Hết lượt (turn detection) — v1 và đích")
s.box(70, 550, 250, 70, "Âm thanh mic\nkhung 20 ms", size=14)
s.diamond(470, 585, 120, 48, "VAD: có tiếng?", size=14)
s.edge([(320, 585), (350, 585)])
s.box(650, 545, 240, 80, "Không → đặt timer 700 ms\nhết timer = hết lượt", size=13, stroke=PEACH)
s.edge([(590, 585), (650, 585)])
s.box(70, 690, 380, 90, "Đích (checklist): Silero VAD +\nmodel hết câu: Smart Turn v3 (audio,\ncó tiếng Việt, chưa kiểm độ chính xác)", size=13, stroke=GRAY, dash="6 4")
s.box(490, 690, 400, 90, "Câu chưa xong (\"anh muốn hỏi là…\",\nđọc dở SĐT / địa chỉ) → kéo dài timer;\nxong rõ → cắt sớm 300 ms", size=13, stroke=GRAY, dash="6 4")
s.edge([(450, 735), (490, 735)], dash=True)
s.text(480, 840, "Turn detector của LiveKit (MultilingualModel): không thấy tiếng Việt (chưa đối chiếu docs chính thức);", size=14, color=NOTE)
s.text(480, 868, "Whisper Turbo không stream nên chưa có transcript từng phần cho nhánh semantic.", size=14, color=NOTE)
s.text(480, 920, "Nghe khi agent đang nói: v1 bỏ (mic đóng). Barge-in = checklist B.", size=15, weight=600)
s.text(480, 952, "Lưu ý khi làm: câu agent bị cắt giữa chừng phải sửa lại message đã lưu (khách chưa nghe hết).", size=13, color=NOTE)

s.frame(960, 490, 900, 530, "Khách nói khi agent còn đang xử lý (chưa có tiếng)")
s.pill(1130, 560, 300, 50, "Khách nói chen")
s.box(985, 620, 290, 70, "POST /voice/interject\nASR câu chen", size=13)
s.edge([(1130, 585), (1130, 620)])
s.diamond(1130, 760, 140, 48, "còn lượt đang chạy?", size=13)
s.edge([(1130, 690), (1130, 712)])
s.box(985, 850, 290, 90, "Không: gửi như lượt thường\n(/voice/turn)", size=13, stroke=GRAY, dash="6 4")
s.edge([(1130, 808), (1130, 850)], label="không", at=(1140, 828), ldy=0, lanchor="start")
s.box(1330, 600, 500, 120, "Có: câu chen vào pending\n+ 1 câu đáp theo nội dung, chen lên đầu hàng đợi:\n\"alo / lâu vậy\" → \"em vẫn đây, đang kiểm tra…\"\nthêm ý → \"Dạ vâng, em ghi nhận thêm ạ.\"", size=13, stroke=PEACH)
s.edge([(1270, 760), (1300, 760), (1300, 660), (1330, 660)], label="có", at=(1306, 745), ldy=0, lanchor="start")
s.box(1330, 760, 500, 90, "Không đáp nếu: đã nói câu chờ / câu đáp ở lượt này,\nhoặc câu trả lời thật đã bắt đầu đọc", size=13)
s.edge([(1580, 720), (1580, 760)])
s.box(1330, 890, 500, 90, "Hết lượt hiện tại → pending thành lượt kế tiếp\ntrong cùng stream SSE (không mất lời khách)", size=13, stroke=CYAN)
s.edge([(1580, 850), (1580, 890)])
s.save(OUT / "voice-turn.svg")
print("wrote", OUT)
