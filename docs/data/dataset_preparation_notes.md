# Dataset preparation notes

File này ghi lại các lưu ý từ BTC/Q&A/mentor để định hướng việc chuẩn bị dataset và tránh hiểu sai phạm vi M1. Đây không phải schema, không phải data chính, và không phải answer key.

## 1. BTC-confirmed facts

- Team tự sinh dataset hội thoại của mình từ tuần 1. Không cần đợi BTC phát một bộ dataset chung.
- Dataset tự sinh phải dựa trên source facts chung trong `BTC-Data-Vong1-TEAMS/`: `catalog/`, `crm_seed.json`, `promotions.json`, `policy/`, `simulator/personas.json`.
- Hidden test của BTC dùng cùng format với `test_set/public_sample/`.
- BTC chấm hệ thống bằng trace theo `schemas/trace_log.schema.json` và `eval/reference_eval.py`.
- M1 evaluation là multi-turn và multi-session. Mỗi scenario có 2-3 cuộc gọi/chat cùng một khách, mỗi cuộc nhiều lượt.
- Các metric chính như RQR, CCR, TSR, HR chạy trên text.
- Audio dùng để chấm ASR metrics như WER/CER/Entity Accuracy. Audio không phải kênh chính để chấm RQR/CCR/TSR/HR.
- BTC sẽ cấp audio public riêng cho các mẫu ASR public. Team không cần tự TTS lại audio public của BTC để so WER.
- File `eval/mock_tools.py` là logic tham chiếu. Team có thể tự viết tool riêng, nhưng nên giữ tool name và required parameter name theo `schemas/tools.schema.json`.
- Working memory nên được ghi theo từng lượt, không cần đợi kết thúc cuộc gọi.
- Handoff được tính thành công khi agent gọi `handoff.transfer` với handoff brief hợp lệ trong các scenario có `expected_outcome: "chuyen_may"`.

## 2. M1 checklist

Những điểm M1 cần làm đúng trước khi  đến M2:

- Sinh dataset hội thoại riêng dựa trên source facts chung.
- Có ít nhất 120 transcript conversations.
- Có ít nhất 40 cuộc có audio và tổng audio ít nhất 60 phút.
- Có ít nhất 30 khách đa phiên.
- Có ít nhất 10 khách đa kênh, ví dụ chat Fanpage/Zalo rồi gọi hotline.
- Cover ít nhất 30 SKU.
- Có ít nhất 2 vùng giọng nói.
- Có ít nhất 3 persona.
- Có baseline no-memory và full system cùng model, cùng tham số, cùng test set.
- Không fine-tune model.
- ASR bắt buộc chạy local ở M1, ví dụ Whisper, PhoWhisper hoặc faster-whisper.
- LLM được dùng API.
- Agent xử lý text và trả text là đủ cho M1.
- TTS hoặc voice gần real-time là M2, chỉ làm sau khi M1 ổn.
- UI M1 tối thiểu cần khung hội thoại, Call Brief khi nhận diện khách quay lại, và memory timeline.
- Call Brief latency tính từ lúc nhận diện SĐT đến khi brief sẵn sàng/hiển thị. Có thể precompute summary cuối phiên trước, nhưng vẫn phải kiểm tra thông tin mới như khuyến mãi hết hạn, tồn kho thay đổi, hoặc kênh khác phát sinh sau phiên trước.

Practical build order cho M1:

```text
customer journey
    -> transcript generation
    -> memory write/read design
    -> tool wrapper
    -> run_eval trace output
    -> ASR local pipeline
    -> report baseline vs full
    -> improvement loop
```

## 3. Dataset generation implications

- `BTC-Data-Vong1-TEAMS/data/customer_journey.csv` chỉ nên mô tả business journey và session plan ở mức vừa đủ.
- Không đưa answer key hoặc eval-only labels vào customer journey sheet.
- Các field như `must_not_ask`, `must_remember`, `success_if`, `ground_truth_facts` nên derive sau khi đã có transcript/session plan.
- Khi sinh transcript, LLM không được tự bịa giá, promo, tồn kho, chính sách hoặc SKU.
- Nên inject source facts vào generator theo từng session: customer identity, persona, journey, valid SKU, valid price, valid promo, stock state, policy facts.
- Với ASR/transcript, nếu một field được nhắc nhiều lần với giá trị khác nhau, không nên gom thành một entity duy nhất kiểu overwrite. Nên giữ theo turn hoặc list nhiều giá trị.
- Audio team tự sinh nên đủ đa dạng về giọng vùng miền, kênh, nhiễu nhẹ, tốc độ nói, và teencode/ASR transcript nếu dùng cho pipeline.
- Dataset nên phục vụ improvement loop: generate -> run eval -> phân tích lỗi -> sửa prompt/memory/retrieval/tool policy -> chạy lại. Không cải tiến bằng fine-tuning.

## 4. Tool/eval contract

- Giữ tool name và required parameter name theo `schemas/tools.schema.json`.
- Nếu tự viết tool implementation, output nên tương thích logic tham chiếu trong `eval/mock_tools.py`.
- Trace output phải theo `schemas/trace_log.schema.json`.
- Hidden test sẽ thay thư mục scenarios nhưng giữ cùng format với `test_set/public_sample/`.
- `questions[]` và `claims[]` trong trace do team tự extract. BTC có thể spot-check để tránh bỏ sót câu hỏi/claim.
- Baseline và full system phải chạy cùng model, cùng parameters, cùng hardware/API setup nếu có thể.
- Handoff scenarios không yêu cầu routing đến nhân viên cụ thể. Chỉ cần chuyển đúng lúc và brief đủ cấu trúc.
- Các metric bổ sung được khuyến khích nếu có công thức và script tính, nhưng không thay thế metric bắt buộc.

## 5. ASR/audio notes

- M1 bắt buộc local ASR.
- Audio public BTC sẽ cấp riêng để team thử pipeline ASR.
- Team vẫn cần audio tự sinh cho dataset của mình.
- WER/CER tính sau normalization. Cần thống nhất cách xử lý số viết chữ/chữ số.
- Entity Accuracy nên tránh thiết kế entity aggregate làm mất thông tin khi cùng field có nhiều giá trị.
- Nếu xuất được `turns[]` trong ASR hypotheses thì có thể chấm entity theo turn chặt hơn.
- Agent pipeline chính vẫn nên text-first. Audio đi qua ASR rồi vào cùng harness text.

## 6. Open questions / risks

- Synthetic PII có bắt buộc mask như real PII không? BTC chưa trả lời rõ, nhưng nên mask để an toàn và đúng tinh thần guardrail.
- COD đúng bằng 10,000,000 VND còn mâu thuẫn: policy nói COD cho đơn `< 10 triệu`, nhưng mock hiện check `> 10 triệu`, nghĩa là đúng 10 triệu vẫn pass. Nên tránh tạo case đúng sát 10 triệu cho dataset public, hoặc ghi rõ risk.
- `SAMPLE-03` có khả năng mismatch `order_id` giữa expected `OD682761` và logic `mock_tools.order_create`. Cần theo dõi nếu BTC cập nhật.
- `eval/validate_scenarios.py` được nhắc trong README/Q&A nhưng hiện package public chưa có file này. Trong lúc chờ,
  phần việc của nó (kịch bản ↔ catalog nhất quán qua `mock_tools`) chạy bằng `python -m eval.testsets.standard`
  (R3 giá, R8 sự thật gốc, R10 SKU / khuyến mãi / giờ hẹn) và `python -m simulator.replay` (kết quả tool trong
  transcript khớp `mock_tools`). BTC phát file thì chạy thêm file đó và so kết quả.
- Tool naming có tranh luận: BTC hiện nói giữ nguyên tool name/param name để evaluator match. Nếu sau này BTC cho phép rename hoặc adapter, cập nhật lại contract.
