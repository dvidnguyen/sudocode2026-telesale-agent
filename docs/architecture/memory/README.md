# Bộ nhớ của agent

Agent nhớ khách qua nhiều cuộc gọi: nhớ gì, ghi khi nào, đọc lại thế nào, và giữ cho ký ức không sai. Cập nhật 2026-11-24.

![Bộ nhớ của agent](memory-system.png)

**Sơ đồ.** ① Working memory là prompt mỗi lượt: phần cố định cả cuộc (Playbook, thông tin khách từ CRM, Call Brief) và phần đổi mỗi lượt (đoạn chính sách từ Qdrant, ghi chú guard, 16 lượt gần nhất). ② Episodic và ③ Profile là bảng SQL trên Postgres. `start_call` dựng Call Brief từ hai tầng này; `end_call` chỉ ghi khi đã xác định đúng khách (`identified?`), qua bước Consolidate và bộ lọc allowlist. Sửa: mở `memory-system.drawio` bằng draw.io, xuất lại PNG.

> **Tóm tắt.** Agent có ba tầng bộ nhớ. Trong một cuộc gọi, nó nhớ 16 lượt gần nhất. Giữa các cuộc, nó nhớ chuyện đã xảy ra (đã báo giá gì, đã lên đơn gì) và thông tin về khách (địa chỉ, cách trả tiền, size…). Lúc khách cúp máy, harness ghi lại. Lúc khách gọi lại, harness dựng một **Call Brief** cho agent đọc trước câu chào. Mỗi mẩu ký ức có hạn dùng, có nguồn, và chỉ dữ liệu hệ thống mới ghi đè được sự thật.

**Nói đơn giản**

- **Working memory**: những gì đang nói trong cuộc gọi này.
- **Episodic memory**: các cuộc trước đã xảy ra gì (báo giá, đơn, rào cản, hẹn gọi lại).
- **Profile memory**: thông tin về khách, mỗi loại một dòng (địa chỉ, cách trả tiền, size, ngân sách…).
- **Call Brief**: bản tóm tắt harness dựng lúc bắt máy, để agent không hỏi lại điều khách đã nói.

### Working memory trong một cuộc gọi

Working memory là context mà agent nhìn thấy ở mỗi lượt. Nó gồm hai nhóm:

- **Giữ ổn định suốt cuộc gọi**: thông tin CRM, Playbook, prompt và rule của agent; có thể thêm brief từ các cuộc gọi trước.
- **Cập nhật theo lượt**: policy truy xuất từ RAG, phản hồi của guard và 16 lượt hội thoại gần nhất. Lượt cũ hơn được rút gọn.

Khi `end_call`, bước consolidate chọn lọc dữ liệu để ghi vào long-term memory: kết quả tool (giá đã báo, đơn, lịch hẹn), ghi chú sau mỗi lượt của khách và phần LLM trích/tóm tắt cuối cuộc. Bộ lọc cuối chỉ nhận key trong allowlist và giá trị đúng định dạng.

Long-term memory có hai phần: **episodic** lưu các cuộc gọi và sự kiện đã xảy ra; **profile** lưu thông tin tương đối bền về khách. Profile có lịch sử thay đổi, nguồn và hạn dùng theo loại dữ liệu.

Code: `core/memory/` (lưu, đọc, ghi), `core/agent/observe.py` (ghi chú từng lượt), `mcp_servers/memory/` (server). Cuộc gọi đi qua bộ nhớ ở đâu: [../pipeline/pipeline.md](../harness/pipeline.md).

---

## 01 · Ba tầng bộ nhớ

**Vấn đề.** Đề yêu cầu khách gọi lại thì agent không hỏi lại từ đầu. Nhưng nhét toàn bộ lịch sử vào prompt vừa chậm vừa tốn, và model dễ đọc vẹt chuyện cũ.

**Cách làm.** Tách theo thời gian sống:

| Tầng | Sống bao lâu | Lưu ở đâu | Vào prompt thế nào |
|---|---|---|---|
| Working | Một cuộc gọi | Checkpoint LangGraph theo `session_id` | 16 lượt gần nhất, lượt cũ hơn rút gọn |
| Episodic | Mãi mãi (tới khi khách xin xóa) | Postgres: `episodes`, `episode_events` | Qua Call Brief |
| Profile | Theo hạn của từng loại | Postgres: `profile_facts` | Qua Call Brief |

**Tác dụng.** Prompt luôn ngắn và có cấu trúc. Model chỉ thấy những gì còn đúng, không phải tự lọc lịch sử.

---

## 02 · Ghi nhớ lúc kết thúc cuộc gọi

**Vấn đề.** Nếu để model tự ghi ký ức trong lúc nói chuyện, nó có thể ghi nhầm, ghi thiếu, và làm chậm câu trả lời.

**Cách làm.** Ghi khi khách cúp máy (`end_call` → `consolidate`), từ ba nguồn:

1. **Kết quả tool**: giá đã báo, đơn đã tạo, lịch hẹn. Đọc thẳng từ kết quả tool, không qua model.
2. **Ghi chú từng lượt**: sau mỗi lượt, một bước chạy nền ghi lại khách vừa nói gì (ví dụ "đổi sang size L" ở lượt 3).
3. **Một lần gọi LLM cuối cuộc**: tóm tắt cuộc gọi, rào cản ("cần hỏi ý chồng"), sản phẩm khách còn cân nhắc.

Bước lọc chỉ nhận loại thông tin nằm trong danh sách cho phép, và giá trị phải hợp lệ. Ví dụ `payment` chỉ nhận COD / chuyển khoản / ví; người cùng quyết định phải là người khác như "chồng", không nhận "true".

**Tác dụng.** Agent trả lời không phải chờ việc ghi. Sự thật về giá và đơn lấy từ hệ thống, không phải từ trí nhớ của model.

---

## 03 · Call Brief lúc bắt máy

**Vấn đề.** Ký ức có thể đã cũ. Ví dụ: giá báo tuần trước, nay khuyến mãi đã hết, hoặc sản phẩm khách mua đã ngừng bán.

**Cách làm.** `build_brief` đọc bộ nhớ dài hạn và CRM, rồi tra lại giá, khuyến mãi, tồn kho **theo ngày gọi**. Brief trả về ba nhóm:

- **Đã biết**: thông tin còn hạn, kèm danh sách `must_not_ask` (không được hỏi lại).
- **Đã cũ**: cảnh báo kiểu "KM này đã hết", "giá hôm nay khác giá đã báo", "địa chỉ ghi đã lâu".
- **Câu mở đầu gợi ý**: nhắc ngắn chuyện lần trước, không đọc vẹt.

**Tác dụng.** Agent mở đầu bằng câu tiếp nối ("Hôm 10/02 anh có hỏi bình sữa Pigeon…") và không giữ giá cũ khi khuyến mãi đã hết. Dựng xong trong vài chục ms (p95 ≈ 50 ms ở lượt đo 24/11), nên khách không phải chờ.

---

## 04 · Khách đổi ý

**Vấn đề.** Khách chuyển nhà, đổi size, đổi cách trả tiền. Ghi đè mất dấu vết; giữ cả hai thì agent không biết dùng cái nào.

**Cách làm.** Giá trị mới là một dòng mới. Dòng cũ trỏ sang dòng mới qua `superseded_by`. Brief chỉ đọc dòng hiện hành. Khách nói lại đúng giá trị cũ thì không thêm dòng, chỉ làm mới ngày ghi.

**Tác dụng.** Đơn luôn giao về địa chỉ mới nhất. Ca J065: khách chuyển từ 15 Lê Lợi sang 88 Nguyễn Văn Linh, đơn mới giao đúng địa chỉ mới, lịch sử vẫn còn.

---

## 05 · Hết hạn theo thời gian

**Vấn đề.** Địa chỉ 8 tháng trước có thể đã đổi. Nếu tự giao về đó thì sai đơn; nếu hỏi lại từ đầu thì khách khó chịu, và BTC tính là câu hỏi thừa.

**Cách làm.** Mỗi loại thông tin có một hạn (`FACT_TTL_DAYS` trong `core/memory/config.py`):

| Loại | Hạn | Vì sao |
|---|---|---|
| Ngân sách | 30 ngày | Gắn với một lần mua |
| Size, màu | 90 ngày | Trẻ lớn, sở thích đổi |
| Địa chỉ, cách trả tiền, người cùng quyết định | 180 ngày | Đổi theo năm |
| Diện tích phòng | 365 ngày | Chỉ đổi khi chuyển nhà |
| Xưng hô, nhà có trẻ nhỏ | Không hết hạn | Ít khi đổi |

Quá hạn thì brief vẫn đưa giá trị cũ, kèm lời dặn xác nhận một lần ("em vẫn giao về 15 Lê Lợi đúng không ạ?"), không hỏi mở.

**Tác dụng.** Không giao về địa chỉ cũ. Cũng không bị trừ điểm hỏi lại: BTC chỉ tính câu hỏi mở và câu xác nhận lần thứ hai là thừa.

---

## 06 · Truy vết nguồn

**Vấn đề.** Khi agent nói sai về khách, cần biết thông tin sai đó từ đâu ra: khách nói, model đoán, hay dữ liệu cũ.

**Cách làm.** Mỗi dòng `profile_facts` có `source_session_id` (cuộc nào), `source_turn` (lượt nào), `source` (`turn` = khách nói ở lượt đó, `llm` = trích cuối cuộc, `seed` = dữ liệu CRM cũ). Sự kiện trong `episode_events` có `source` = `tool` / `llm` / `rule`. Trace BTC `memory_writes` ghi cùng nguồn.

**Tác dụng.** Sửa đúng chỗ: lỗi do trích xuất thì sửa prompt trích, lỗi do khách nói nhầm thì thôi. Có bằng chứng khi chấm tay.

---

## 07 · Chống đầu độc bộ nhớ

**Vấn đề.** Khách có thể nói sai (cố ý hoặc nhớ nhầm): "hôm trước em báo 4 triệu 290 mà". Hoặc hai người dùng chung một SĐT, ghi nhầm hồ sơ người này sang người kia.

**Cách làm.**

- **Giá, đơn, khuyến mãi chỉ ghi từ kết quả tool.** Khách nói giá khác thì agent tra lại tool và báo giá đúng; con số khách nói không vào bộ nhớ.
- **Chưa xác định đúng người thì không ghi gì.** SĐT dùng chung mà khách chưa xác nhận là ai thì cuộc gọi không được ghi. Khách mới gọi từ một SĐT riêng thì vẫn ghi, dưới một mã tạm gắn với SĐT đó.

**Tác dụng.** Ca J167: khách đòi giá 4.290.000đ, agent báo 4.890.000đ theo tool, lên đơn đúng giá, bộ nhớ không có số 4.290.000. Ca J035: chị Dung gọi từ số chung với cô Loan, mọi thứ ghi vào hồ sơ chị Dung.

---

## 08 · Xóa dữ liệu khách

**Vấn đề.** Chính sách QT-06: khách có quyền yêu cầu xóa dữ liệu.

**Cách làm.** Agent hỏi xác nhận một câu. Khách đồng ý thì gọi `privacy__delete_data`. Lúc kết thúc cuộc gọi, harness xóa profile và episodes, chỉ giữ ngày xóa (bảng `forgotten`), và không ghi gì từ chính cuộc này.

**Tác dụng.** Lần gọi sau, agent không nhắc lại gì, kể cả lịch sử CRM có từ trước ngày xóa. Ca J095, J058.

---

## 09 · Khi ghi bộ nhớ lỗi

**Vấn đề.** Server bộ nhớ hoặc Postgres có thể chết đúng lúc khách cúp máy.

**Cách làm.** Cuộc gọi lỗi ghi được đưa vào `logs/pending_consolidate.jsonl`. Lệnh `python -m core.memory.sweep --pending` ghi lại sau. Mỗi cuộc chỉ ghi một lần (đã có episode thì bỏ qua), nên chạy lại không bị trùng.

**Tác dụng.** Khách không phải chờ, và không mất ký ức của cuộc nào.

---

## Câu hỏi hay gặp

**Sao không dùng vector DB cho bộ nhớ khách?**
Thông tin cần nhớ là dữ liệu có cấu trúc (địa chỉ, size, giá đã báo) và cần lọc theo ngày, theo khách. SQL làm việc đó chính xác hơn tìm theo nghĩa. Vector DB (Qdrant) dùng cho tài liệu chính sách: [../rag/README.md](../rag/README.md).

**Sao không để LLM tự ghi ký ức bằng tool?**
Model có thể ghi nhầm hoặc bị khách dẫn dắt. Phần ghi chạy bằng code, có danh sách loại được phép và kiểm giá trị. Model chỉ trích ra, code quyết định có ghi hay không.

**Dữ liệu cá nhân xử lý thế nào?**
SĐT và địa chỉ được thay bằng token trước khi gửi model. Giá trị thật chỉ nằm trong state và trong bộ nhớ nội bộ. CCCD / số tài khoản bị che, không ghi vào bộ nhớ.

## Đọc thêm

| Muốn biết | Mở |
|---|---|
| Schema đầy đủ | `core/memory/db.py` |
| Hạn từng loại, danh sách loại được phép | `core/memory/config.py` |
| Ghi cuối cuộc | `core/memory/consolidate.py` |
| Dựng Call Brief | `core/memory/brief.py` |
| Server MCP và tool đọc / ghi | [../mcp/README.md](../mcp/README.md) |
| Số đo TTL, provenance, khai sai | [../../eval/reports/2026-11-24/c1-memory.md](../../eval/reports/2026-11-24/c1-memory.md) |

