# Kế hoạch mô phỏng 120 conversation cho M1

## Mục tiêu

File này giải thích cách mình mô phỏng dataset M1 gồm 120 conversation sessions trước khi sinh transcript và audio thật.

Điểm cần tách rõ:

- CRM cho biết khách là ai và đã có lịch sử gì.
- Persona cho biết khách nói, do dự, phản ứng theo kiểu nào.
- Customer journey mô tả business story liền mạch qua nhiều session.
- Session plan mô tả một lần gọi hoặc chat trong journey.
- Transcript là phần lời thoại `C-A` được sinh sau cùng từ session plan.

Lớp customer journey là phần còn thiếu giữa CRM và persona. Nó giúp dataset không bị thành 120 đoạn hội thoại rời rạc, mà có mạch như: khách hỏi sản phẩm, còn do dự, quay lại qua kênh khác, agent nhớ context và chốt đơn.

## Source facts

Simulator phải bám vào các file BTC đã cấp trong `BTC-Data-Vong1-TEAMS/`:

- `BTC-Data-Vong1-TEAMS/catalog/crm_seed.json`: identity khách, SĐT, Zalo ID, Facebook ID, session cũ, order cũ.
- `BTC-Data-Vong1-TEAMS/simulator/personas.json`: behavior style, patience, reaction rules.
- `BTC-Data-Vong1-TEAMS/catalog/products.json`: SKU hợp lệ, category, giá, tồn kho, attributes, variants.
- `BTC-Data-Vong1-TEAMS/catalog/promotions.json`: promo code, thời gian hiệu lực, điều kiện áp dụng.
- `BTC-Data-Vong1-TEAMS/catalog/inventory_timeline.json`: biến động tồn kho theo ngày.
- `BTC-Data-Vong1-TEAMS/schemas/scenario_format.md`: các field cần tương thích với scenario/eval.
- `BTC-Data-Vong1-TEAMS/schemas/trace_log.schema.json`: các field agent phải xuất ra khi chạy eval.

Không được tự bịa product facts, giá, promo, tồn kho, customer ID, hoặc channel identity. Các fact synthetic như budget, blocker, mức do dự, decision state có thể sinh, nhưng phải gắn với một customer journey hợp lý và SKU thật.

## Customer journey sheet

Nội dung sheet hiện được sinh tại:

`BTC-Data-Vong1-TEAMS/data/customer_journey.csv`

Mỗi row là một planned session. Các ID chính được đặt ở đầu sheet để dễ lọc và review:

- `customer_id`, `persona_id`: customer và persona dùng để sinh session.
- `journey_id`: gom các session thuộc cùng một câu chuyện khách hàng.
- `session_id`, `session_no`, `session_count`: định danh session toàn cục, ví dụ `S001`, và vị trí của session trong journey.
- `customer_name`, `honorific`, `region`: thông tin hiển thị và vùng từ CRM.
- `channel`, `channel_identity`, `day_offset`: kênh, định danh kênh và thời điểm tương đối của session.
- `journey_name`: tên business story dễ đọc.
- `journey_type`: mã story ổn định cho generator.
- `from_state`, `to_state`: trạng thái bắt đầu và kết thúc của journey.
- `business_capability`: năng lực business mà journey cover, ví dụ multi-session hoặc cross-channel.
- `target_sku`, `target_product_name`: lấy từ catalog.
- `generation_facts_json`: facts compact để inject vào generator khi sinh transcript.
- `session_goal`, `session_role`, `session_outcome`: vai trò business của session trong journey.
- `beats`: các nhịp câu chuyện chính trong session.
- `customer_state`: trạng thái khách ở session này.
- `audio_required`, `target_audio_sec`: đánh dấu session sẽ sinh audio.

Sheet này chưa phải transcript. Nó là planning contract để sinh transcript đúng hướng.
Source facts được ghi một lần trong tài liệu này, không lặp lại thành cột trong từng row của sheet.

Các field phục vụ chấm điểm như `facts_to_establish`, `must_remember`, `must_not_ask`, `expected_tool`, `success_if`, hoặc `ground_truth_facts` không nằm trong customer journey sheet. Những field đó nên được derive ở bước sau, khi chuyển transcript/session plan thành scenario hoặc eval labels.

## Coverage hiện tại

Plan hiện tại cover các yêu cầu M1:

- 120 total sessions.
- 60 hotline sessions.
- 30 Facebook sessions.
- 30 Zalo sessions.
- 40 sessions được đánh dấu cần audio.
- 60 phút audio dự kiến, tính bằng 90 giây mỗi audio session.
- 33 unique SKU, vượt mức yêu cầu 30.
- 50 multi-session customers, vượt mức yêu cầu 30.
- 18 cross-channel customers, vượt mức yêu cầu 10.
- 3 vùng CRM: `bac`, `trung`, `nam`.
- 12 personas từ `simulator/personas.json`.

Plan cố ý over-cover multi-session vì điểm chính của bài là memory và session continuity.

## Simulation pipeline

Pipeline nên chạy theo các bước có kiểm soát:

```text
CRM + personas + catalog facts
        ↓
customer_journey.csv
        ↓
session plans
        ↓
Customer LLM sinh lượt khách
        ↓
Reference Agent LLM sinh lượt agent dựa trên injected facts/tool facts
        ↓
Validator kiểm catalog, promo, stock, memory, schema
        ↓
transcripts + labels + audio plan
```

Hai LLM không được tự chat tự do. Orchestrator phải inject journey đang chạy, session goal, allowed facts, product facts, policy constraints và memory state cho từng turn.

## Inject cho Customer LLM

Customer simulator nhận:

- persona prompt từ `simulator/personas.json`;
- journey name, from state, to state, session beats;
- customer identity và channel context từ CRM;
- facts khách được phép tiết lộ trong session;
- facts từ session trước mà khách nhớ.

Customer LLM chỉ sinh lời khách tự nhiên, ngắn, đúng persona. Nó không được tự thêm product fact, promo hoặc policy mới.

## Inject cho Reference Agent LLM

Reference agent nhận:

- conversation history;
- catalog/policy facts hợp lệ;
- tool results từ `eval/mock_tools.py` hoặc wrapper tương đương;
- current memory state;
- constraints như không bịa discount, không bịa tồn kho, không lộ note nội bộ, không hỏi lại thông tin cũ.

Agent LLM chỉ sinh ngôn ngữ. Correctness phải đến từ injected facts, tool result và validator.

## Validation gates

Sau khi sinh, mỗi session cần được check:

- customer ID và channel identity hợp lệ;
- SKU và variant hợp lệ nếu có;
- giá lấy từ catalog hoặc pricing tool;
- promo còn hiệu lực theo ngày session;
- tồn kho đúng theo ngày session;
- PII được mask trước khi ghi memory;
- transcript có thể map được sang schema conversation nội bộ.

Sau bước transcript mới derive các eval labels như `facts_to_establish`, `must_remember`, `must_not_ask`, `success_if`, `ground_truth_facts` nếu cần tạo scenario/test set.

Row nào fail validation thì regenerate hoặc sửa thủ công trước khi sinh transcript/audio.
