# Giao thức đo: tập sửa, tập báo cáo và bộ đo đóng băng

> Cập nhật: 2026-11-19. Lý do: mỗi vòng "chạy eval → đọc ca lỗi → sửa → chạy lại" biến tập đang đo thành tập huấn luyện, và nếu bước trích nhãn (observer) cũng nằm trong hệ thống thì hệ thống còn học cách che lỗi của chính nó. Giao thức này giữ cho con số đưa lên báo cáo vẫn có nghĩa.

## 1. Hai thứ cần giữ độc lập

| Thứ | Bị nhiễm thế nào | Cách giữ |
|---|---|---|
| **Tập kịch bản** | Sửa agent theo từng ca lỗi của tập nào thì tập đó chỉ còn đo được "agent đã sửa cho đúng ca đó" | Tách tập sửa (đọc từng ca) và tập báo cáo (chỉ đọc số tổng), mục 2 |
| **Bộ đo** (`core/agent/observe.py`: trích claim, câu hỏi, `facts_used`; script chấm) | Cùng model với agent thì agent tự chấm; sửa luật trích theo ca lỗi thì đo được thứ mình vừa viết | Observer khác họ với agent, đóng băng bộ đo trong mỗi vòng, mục 3 |

## 2. Tập kịch bản: vai trò và hiện trạng

Tên theo vai trò (đổi 2026-11-20): `public` = tập công khai để sửa agent, `private_*` = tập giữ riêng để đo; các báo cáo cũ trong `docs/eval/` và `eval/runs/` vẫn dùng tên cũ (`dev`, `test_v1`, `test_v1_1`, `test_v2`). Vai trò ghi ở `eval/testsets/protocol.json`, khớp theo **mã băm nội dung** (`eval/protocol.py`), nên một bản sao đổi tên vẫn chung lịch sử.

| Tập | Vai trò | Lý do |
|---|---|---|
| `public` (91 journey, trước là `dev`) | **sửa** | Đọc từng ca, sửa agent theo đó |
| `private_v1` (30, trước là `test_v1`) | đã dùng | Chạy hơn 9 vòng 09–17/11, ca thất bại đã dùng để sửa |
| `private_v2` (40; gồm cả tập cũ `test_v1_1`, đã gộp 2026-11-20 vì giống nhau từng byte) | đã dùng | Bản đóng băng 16/11 của `test_v1_1`. `test_v1_1` chạy ở các vòng loopfix / newcode / jev (15–16/11) khi đang sửa |
| *(tập báo cáo sạch)* | **chưa có** | Cần sinh mới, mục 2.1 |

**Hệ quả cần nói thẳng khi trình bày:** số trên `test_v1`, `test_v1_1`, `test_v2` không phải ước lượng độc lập; số trên 10 journey dev dùng cho các đợt sửa J018 / J073 / J083 / J091 cũng vậy.

### 2.1 Tập báo cáo mới (việc cần làm)

> **Quyết định 2026-11-24: không làm.** Lượt báo cáo chính thức chạy trên `private_v2`, khi trình bày ghi rõ tập đã chạy ở các vòng sửa 15–16/11. Lý do: BTC chấm trên bộ test ẩn của BTC (`BTC-tra-loi-thac-mac-11-2026.docx`), tập báo cáo riêng chỉ là quy tắc nội bộ. Phần dưới giữ lại để tham khảo.

Sinh khoảng 40 journey mới bằng simulator (seed mới, khách mới trong `data/new_customers.json`, phủ đủ 4 loại ca khó), đóng băng, rồi thêm vào `protocol.json` với `"role": "report"`. Từ đó:
- Chạy **một lần mỗi đợt** (sau khi đóng băng agent của đợt), chỉ đọc số tổng.
- Thất bại trên tập này **không** dùng để sửa. Muốn sửa thì lấy ca tương tự ở tập `dev`.
- Đã dùng ca thất bại để sửa thì đổi vai trò sang `used` và sinh tập mới.

### 2.2 Sổ ghi lần chạy

`run_eval.py` ghi mỗi lần chạy trên tập đã đăng ký vào `eval/runs/ledger.jsonl`: ngày, tập, lần chạy thứ mấy, commit và cây làm việc có sửa chưa (`dirty`), model agent, observer, phiên bản bộ đo, chế độ Jev. Banner ở đầu lần chạy nói tập đó là sửa / báo cáo / đã dùng. Khi trình bày, sổ này là bằng chứng đã chạy bao nhiêu lần.

## 3. Bộ đo

1. **Observer khác họ với agent** (`HARNESS_OBSERVER_PROVIDER`, `HARNESS_OBSERVER_MODEL`). `run_eval` cảnh báo khi trùng.
2. **Đóng băng trong mỗi vòng.** `_observer_version` trong trace là mã băm của `observe.py` (prompt, luật, kiểm tra). Muốn sửa bộ đo thì làm ở **vòng riêng**, không sửa agent cùng vòng, và không so số trước và sau như cùng một thước.
3. **Lượt observer lỗi phải thấy được.** Observer trả JSON hỏng thì nhãn lùi về luật (`note_source = llm_failed`). `run_eval` in số lượt như vậy ở cuối lần chạy.
4. **Số kèm đủ điều kiện đo:** model agent, observer, phiên bản bộ đo, tập, lần chạy, commit.

### 3.1 Cái gì dính model, cái gì không

| Chỉ số | Nguồn nhãn | Dính model observer? |
|---|---|---|
| HR giá, KM, tồn kho, freeship | Luật so với kết quả tool | Không |
| HR ngày đổi trả / giao / bảo hành | Luật, thêm claim do model trích | Có, ít (hai model trích gần như y hệt, mục 4) |
| RQR | Slot câu hỏi do model trích | Có, ít (giống 96%) |
| CCR | `facts_used` do model trích | **Có nhiều nhất** (trùng 0,80 giữa hai model) |
| TSR, guardrail, latency | Tool call và trace, không qua observer | Không |

Mục này chỉ cần là một chú thích trong báo cáo, không cần báo cáo hai bản.

## 4. Đo mức đồng thuận giữa các observer

```bash
PYTHONPATH=. .venv/bin/python eval/runners/observer_agreement.py TRACE.jsonl --observers openai/gpt-4.1-mini,deepseek/deepseek-v4-flash --rules --out agreement.json
```

Cho các observer cùng trích trên **đúng văn bản** của trace, nên chênh lệch là do observer chứ không do agent nói khác đi. Kết quả 2026-11-19 trên 89 lượt (`eval/runs/2026-11-19-observer-deepseek/agreement.json`):

| Nhãn | Đồng thuận gpt-4.1-mini và deepseek-v4-flash |
|---|---|
| Claim do luật | 33/33 giống nhau |
| Claim do model thêm | 10 giống, lệch 1 |
| Slot câu hỏi | 85/89 |
| `facts_used` (Jaccard) | 0,80 |
| Intent | 70/89 (không dùng trong chỉ số nào) |

Một lượt gpt-4.1-mini trả JSON hỏng (lùi về luật) trên 89 lượt.

**Đồng thuận không phải là đúng.** Hai model cùng bỏ sót những gì schema không có trường (ví dụ "lấy lại giày trong 3-5 ngày": BTC không có trường ngày lấy hàng), hoặc khi luật không bắt (agent đọc lại giá lúc tạo đơn nhưng lượt đó không có báo giá nên không thành claim). Muốn biết đúng bao nhiêu thì cần nhãn người.

## 5. Nhãn người cho observer

```bash
PYTHONPATH=. .venv/bin/python eval/runners/observer_worksheet.py make TRACE.jsonl agreement.json --out eval/labels/observer_sample.json --n 40
PYTHONPATH=. .venv/bin/python eval/runners/observer_worksheet.py score eval/labels/observer_sample.json
```

`make` chọn 40 lượt dễ lộ khác biệt nhất (observer lệch nhau, có số liệu chính sách) và để trống khối `human`. Người gắn nhãn điền **tập đầy đủ đúng** của lượt (claim, claim không có trường, `facts_used`, slot câu hỏi), **không xem khối `observers`** trước khi điền, rồi đặt `"done": true`. `score` cho precision và recall của từng observer. Nên có 2 người gắn cùng 10 lượt để đo độ nhất quán giữa người với nhau.

Mẫu hiện có: `eval/labels/observer_sample.json` (chưa gắn nhãn).

## 6. Hạn chế

- Chưa có tập báo cáo sạch: số hiện có là số trên tập đã dùng để sửa.
- Nhãn người chưa có, nên chưa biết observer trích đúng bao nhiêu.
- Bộ đo có lỗ hổng chung của schema và luật mà đổi model không lấp được.
- Script `reference_eval.py` của BTC đọc `claims` hệ thống tự báo trong trace: đó là thiết kế của BTC, nên bước trích luôn là một phần của hệ thống nộp.

## 7. Chạy tập `report` (siết từ 2026-11-22)

- `protocol.json` gán `role: report` cho tập báo cáo. `run_eval.py` **từ chối** chạy tập này khi: cây làm việc có
  thay đổi chưa commit (`git status --untracked-files=no`), observer cùng họ với agent, hoặc `--rag none`. Mở bằng
  `--force`; ledger ghi `forced: true` và lý do phải nêu trong báo cáo.
- Mỗi dòng ledger thêm `run_id`, `rag`, `rag_via`, `parallel`, `no_closing_turn`, `forced`. Full và baseline của
  cùng một đợt dùng **cùng `run_id`** thì tính là một đợt, baseline không bị cảnh báo "chạy lần 2".
- `score.py --totals-only` in bảng A.6 và số đo thêm, **không** in danh sách ca fail: tập report chỉ đọc số tổng.
- Lượt chạy chính thức dùng `--parallel 1` (latency hợp lệ), ghi đủ commit, tag, model, observer, `_observer_version`,
  judge, RAG, ngày, số lượt và lệnh chạy vào báo cáo.
