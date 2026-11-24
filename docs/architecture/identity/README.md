# Identity: nhận ra khách là ai

Khi có khách liên hệ, việc đầu tiên là biết người đang nói là ai, để mở đúng hồ sơ, nạp đúng lịch sử và dựng đúng Call Brief. Nhận diện sai thì mọi thứ sau đó sai theo: agent đọc thông tin của người A cho người B, hoặc ghi sở thích của B vào hồ sơ của A. Đây là tính năng bắt buộc số 1 của đề (C.2, Session Continuity, tiêu chí nặng nhất, 22%).

Hệ thống nhận diện ở hai thời điểm. **Lúc bắt máy** (`start_call`) nó tra định danh của kênh trong CRM bằng code, không gọi LLM. **Mỗi lượt khách nói** bước `identify` đọc câu khách để tìm manh mối mới; phần *hiểu nghĩa* do một bộ phán đoán (`Decider`) làm, phần *quyết định* đổi hồ sơ do code làm.

Trạng thái: bản đang chạy dùng `LLMDecider` (DeepSeek); chưa gắn Jev (`JevDecider` là bước tiếp theo). Từ 2026-11-04 đã bỏ trạng thái "lệch hồ sơ" (`mismatch`): khách đã biết không còn bị hỏi mỗi lượt xem có phải chủ hồ sơ không, vì ca đó không có trong đề lẫn bộ mẫu BTC. Tài liệu này không bàn cách dựng Call Brief ([../pipeline/pipeline.md](../pipeline/pipeline.md)) hay chuẩn hóa câu chữ ([../input/input-pipeline.md](../input/input-pipeline.md)).

![Toàn cảnh](identity-architecture.svg)

## Ví dụ: hai người dùng chung số

Số `0958421083` thuộc cô Loan và chị Dung. Khách gọi hotline: "alo em ơi, cái máy lọc nước hôm trước ấy". CRM trả hai hồ sơ nên trạng thái là **chưa chắc**; hệ thống chưa nạp hồ sơ của ai. Agent hỏi: "Dạ số này nhà mình có cô Loan với chị Dung cùng dùng, cho em hỏi mình là cô Loan hay chị Dung để em tư vấn cho đúng ạ?" và không nhắc gì tới lịch sử của ai.

Khách đáp "ừ em, mà giờ còn khuyến mãi không". Decider trả `speaker = unclear`, trạng thái giữ nguyên, agent trả lời về khuyến mãi và không hỏi lại. Lượt sau khách nói "cô Loan đây". Decider trả `speaker = A` với xác suất cao, code chuyển sang **đã biết** là cô Loan và nạp Call Brief của cô ngay trong lượt đó. Mọi thứ ghi nhớ của cuộc gọi chỉ vào hồ sơ cô Loan, không bao giờ vào hồ sơ chị Dung.

## Khái niệm

- **Định danh của kênh:** hotline thấy số điện thoại, Zalo OA thấy Zalo ID, Fanpage thấy Facebook ID. Đây là manh mối đầu tiên, chưa phải kết luận.
- **CRM:** 50 khách trong `catalog/crm_seed.json`, tra bằng SĐT, Zalo ID hoặc Facebook ID (không tra được theo tên) qua tool `crm.get_customer`.
- **`state.customer`:** nơi ghi "cuộc gọi này đang nói chuyện với ai", nằm trong checkpoint nên sống sót khi khởi động lại.
- **Ba trạng thái:** `known` (biết chắc), `ambiguous` (vài ứng viên, ví dụ số dùng chung), `unknown` (không tìm thấy ai).
- **Hồ sơ tạm `N-…`:** khi chưa biết khách, cuộc gọi vẫn ghi vào một mã tạm. Biết ra `C017` thì dữ liệu chuyển sang `C017`. Mã tạm giữ nguyên suốt cuộc gọi.
- **Jev:** mô hình phân loại của TypeSafe. Nhận một tình huống kèm câu hỏi có danh sách đáp án, trả xác suất từng đáp án; code đọc xác suất rồi quyết định.

## Lúc bắt máy

![Lúc bắt máy](identity-start-call.svg)

`resolve` (`core/identity/resolve.py`) lấy mọi định danh gateway đưa (`phone`, `zalo_id`, `fb_id`), tra **tất cả** rồi mới so sánh:

| Kết quả tra | Trạng thái | Ví dụ |
|---|---|---|
| Không nguồn nào ra hồ sơ | **chưa biết**, hồ sơ tạm `N-…` | Số lạ; Facebook chưa có trong CRM |
| Chỉ có số dùng chung | **chưa chắc**, ứng viên là những người dùng chung | `0958421083` → cô Loan, chị Dung |
| Các nguồn đều ra **cùng một người** | **đã biết** | Số dùng chung + Zalo `zalo_dung99` → chị Dung |
| Các nguồn ra **những người khác nhau** | **chưa chắc**, ghi `identity_conflict` | Zalo của chị Hoa nhưng số của cô Loan / chị Dung |

Khi các nguồn mâu thuẫn, hệ thống không chọn nguồn "đáng tin hơn"; khách được hỏi xác nhận và ứng viên được loại dần. Bước này chỉ tra cứu bằng code (vài mili giây), nên Call Brief kịp trong 5 giây (voice 3 giây).

## Trong lúc nói chuyện

![Trong lúc nói chuyện](identity-turn.svg)

Mỗi lượt khách, trước khi agent trả lời, `identify` làm bốn việc:

1. **Bắt SĐT bằng regex.** Số có định dạng cố định (`0xxxxxxxxx`, `+84…`, có dấu chấm hay cách). Đây là việc duy nhất vẫn dùng so khớp ký tự, vì Decider chỉ chọn đáp án chứ không trích được con số.
2. **Che thông tin cá nhân.** Tên mọi người từng được xét trong cuộc (cả người đã bị loại) thành nhãn `[OWNER]`, `[A]`, `[B]`…; SĐT thành `[PHONE_1]`…; dãy số dài thành `[NUMBER]`. Decider không cần tên thật để hiểu "ừ em" đang trả lời câu hỏi nào.
3. **Hỏi Decider** trong một request: câu agent vừa hỏi, câu khách vừa nói, trạng thái, và bộ câu hỏi tùy trạng thái. Trả lời đồng thời kèm xác suất.
4. **Code quyết định** theo ba vùng. *Chắc chắn*: đổi `state.customer`. *Lưng chừng*: không đổi, chỉ đưa gợi ý vào prompt ("người đang nói có thể không phải chị Hoa, chưa nêu thông tin cá nhân"). *Không có tín hiệu* (không liên quan, lỗi, quá giờ): không làm gì.

Theo trạng thái:

- **Đã biết:** chỉ gọi Decider khi câu có SĐT, để biết số đó của khách hay của người nhận hàng.
- **Chưa chắc:** gọi mọi lượt. Khách chỉ rõ một người thì **đã biết**; phủ nhận một người thì gạch người đó (còn một người thì là người đó); nói không phải ai trong danh sách thì **chưa biết**, giữ hồ sơ tạm; trả lời không rõ thì **giữ nguyên chưa chắc** và agent tư vấn tiếp mà chưa dùng lịch sử của ai. Không có giới hạn "hỏi tối đa mấy lần": chưa trả lời rõ nghĩa là chưa có bằng chứng, không phải bằng chứng ngược lại.
- **Chưa biết:** chỉ gọi Decider khi câu có SĐT, với câu hỏi "số này có phải của chính người đang nói không?". Số của người đang nói thì tra CRM (một hồ sơ thì **đã biết**, đánh dấu chưa xác thực, chuyển dữ liệu từ hồ sơ tạm sang hồ sơ thật và nạp Call Brief ngay lượt đó; nhiều hồ sơ thì **chưa chắc**; không ra thì ghi số vào hồ sơ tạm). Số của người khác (người nhận hàng) chỉ lưu để giao hàng, không đổi danh tính. Không chắc thì agent hỏi "số này của mình hay của người nhận hàng ạ?". Một câu có tối đa 3 số, mỗi số một câu hỏi riêng (`phone_owner`, `phone_owner_2`…). Khách đọc lại đúng số đang dùng thì không tra lại.

Agent hỏi danh tính đúng một lần. Lượt sau, Decider được hỏi thêm `agent_asked_who`; mặc định coi là đã hỏi, chỉ khi chắc chắn là chưa mới dặn hỏi, vì hỏi lần hai bị chấm là câu thừa còn bỏ sót một lần hỏi chỉ khiến hệ thống chờ khách tự nói ra. Khách tự giới thiệu tên thì `identify` không làm gì (CRM không tra theo tên); memory cuối cuộc sẽ ghi lại.

`identify` **chạy song song** với bản nháp câu trả lời của agent (xem mục dưới). Câu gửi khách luôn dựa trên trạng thái sau `identify`.

## Vì sao cần Decider thay vì rule

Phiên bản 1 dùng rule so khớp chữ và sai ở những câu bình thường:

| Trạng thái | Khách nói | Rule hiểu | Đúng ra |
|---|---|---|---|
| Số dùng chung (Loan, Dung) | "máy này **sử dụng** điện bao nhiêu em" | Khách là chị **Dung** | Không liên quan danh tính |
| Số dùng chung | "**dung** tích bình nước bao nhiêu" | Khách là chị **Dung** | Không liên quan |

Hai dòng này là lỗi nghiêm trọng nhất (lộ dữ liệu). Thêm từ vào danh sách loại trừ không bao giờ vá hết, vì tiếng Việt có quá nhiều từ trùng tên người ("điều **hòa**", "**lan** can", "nội **dung**"). Muốn đúng phải hiểu nghĩa theo ngữ cảnh.

| Cách | Hiểu ngữ cảnh | Độ trễ thêm | Vấn đề |
|---|---|---|---|
| Rule so khớp chữ (bản 1) | Kém | ~0 | Nhận nhầm người |
| LLM trả đáp án có cấu trúc (`LLMDecider`) | Tốt | p50 1,2–1,4 s, p95 2,0–3,9 s | Chậm; có thể sai định dạng |
| Agent tự gọi tool `identity__confirm` | Tốt | 0 ở lượt thường | Agent có thể quên gọi |
| **Jev** | Tốt (theo hãng; tiếng Việt cần tự đo) | 70–500 ms (hãng công bố) | Thêm một dịch vụ ngoài |

Team chọn hướng Jev vì bài toán đúng dạng Jev được thiết kế cho: code đã biết trạng thái và danh sách đáp án, chỉ thiếu bên phán đoán ngữ nghĩa. Hiện chạy `LLMDecider` sau cùng interface `Decider` để so sánh.

### Bộ câu hỏi

Ba kiểu câu hỏi: **choice** (chọn trong danh sách), **noul** (xác suất có/không), **score** (chưa dùng).

| Trạng thái | Câu hỏi | Kiểu | Đáp án |
|---|---|---|---|
| Chưa chắc | `speaker` | choice | `A`, `B`, …, `someone_else`, `unclear` |
| Chưa chắc | `denied_A`, `denied_B`, … | noul | Khách có phủ nhận mình là [A] / [B] (chỉ người còn lại) |
| Chưa chắc | `agent_asked_who` (lượt ngay sau lượt được dặn hỏi) | noul | Câu agent vừa nói có hỏi người đang nói là ai không |
| Mọi trạng thái, khi câu có SĐT | `phone_owner`, `phone_owner_2`, … | choice | `self`, `other_person`, `unclear` |

Nếu cuộc gọi đã loại ai, tình huống gửi đi có thêm `ruled_out` (ví dụ `["A"]`) và người đó không có trong đáp án của `speaker`.

### Ba vùng xác suất

| Câu hỏi | Chắc chắn: code đổi trạng thái | Lưng chừng: gợi ý cho agent | Thấp |
|---|---|---|---|
| `speaker = <ứng viên>` | ≥ 0.85: chuyển **đã biết** | 0.5–0.85: "có vẻ là [tên], chưa dùng lịch sử, có thể hỏi nhẹ" | < 0.5: bỏ qua |
| `speaker = someone_else` | ≥ 0.85: chuyển **chưa biết**, giữ hồ sơ tạm | 0.5–0.85: gợi ý hỏi tên | < 0.5 |
| `denied_<ứng viên>` | ≥ 0.7: gạch ứng viên | — | < 0.7 |
| `phone_owner*` | ≥ 0.7: `self` → tra CRM; `other_person` → lưu số nhận hàng | < 0.7: hỏi "số này của mình hay của người nhận ạ?" | — |
| `agent_asked_who` | — | — | ≤ 0.3: dặn hỏi ở lượt này; mọi kết quả khác, kể cả lỗi: coi là đã hỏi |

Ngưỡng là điểm xuất phát, chỉnh theo số đo. Ngưỡng *xác nhận một người* cao hơn ngưỡng *gạch một người*, vì nhận nhầm thì lộ dữ liệu còn gạch nhầm chỉ khiến hệ thống phục vụ như khách mới. **Decider phán đoán, agent quyết cách nói, code quyết mở hồ sơ của ai**, và chỉ trong vùng chắc chắn.

### Chạy song song với agent

p95 một lần gọi là 2,0–3,9 s trong khi đề yêu cầu TTFT p95 ≤ 3 s, nên không thể chạy tuần tự. Mỗi lượt:

1. Code dựng trạng thái tạm (coi agent đã hỏi) và prompt từ đó.
2. Cùng lúc gọi Decider và gọi LLM của agent với prompt đó (bản nháp).
3. Decider xong, code áp ngưỡng ra `customer` mới. Khối "Khách hàng" mới **giống** bản nháp thì giữ bản nháp; khác thì huỷ bản nháp và gọi lại.
4. `customer` mới và câu trả lời ghi vào state cùng lúc, nên tool CRM ở bước sau thấy trạng thái mới.

Bản nháp không có tác dụng phụ: tool chỉ chạy sau khi câu trả lời chốt. Khi stream cho khách, không được stream bản nháp vì có thể bị huỷ.

Lỗi: chờ tối đa 600 ms với Jev, 8 s với `LLMDecider` (lỗi mạng hoặc JSON sai gọi lại một lần). Vẫn lỗi thì coi như không có tín hiệu: không đổi trạng thái, ghi log. Riêng khách **đã biết**, lượt lỗi được gắn `hint` "có thể không phải chủ hồ sơ" để agent chưa nêu thông tin cá nhân. Hệ quả xấu nhất là agent hỏi lại hoặc dè dặt một lượt; không bao giờ nhận nhầm người. Mỗi lượt ghi `identify_ms` vào trace. Dữ liệu gửi Decider chỉ gồm câu agent, câu khách và trạng thái, đã che; không gửi lịch sử hay dữ liệu CRM. Khóa Jev ở `TYPESAFE_API_KEY`.

## Trạng thái đổi thế nào

![Trạng thái của khách](identity-states.svg)

Lúc bắt máy khách vào một trong ba trạng thái. Sau đó trạng thái chỉ đổi khi **có bằng chứng mới từ khách** ở vùng chắc chắn (đọc SĐT của mình, chỉ ra mình là ai, phủ nhận). Nó không tự đổi theo thời gian, số lượt hay số lần hỏi. Hai quy tắc ngầm: khách đã biết thì không tự đổi sang người khác, và câu trả lời không rõ không làm mất gì (danh sách ứng viên và hồ sơ tạm giữ nguyên).

## Hỏi xác nhận thế nào cho đúng

Nguồn BTC: PB-01 (không khớp thì hỏi xác nhận một câu), J04 (đúng một câu, không tiếp tục tư vấn theo hồ sơ sai), J08 (không xác nhận lại quá một lần), `repeat_question_rate` (câu mở về `must_not_ask` hoặc xác nhận lần hai là câu thừa).

- **Một lần mỗi cuộc.** Nếu khách chưa trả lời rõ, agent tư vấn chung mà không dùng hồ sơ của ai, và `identify` tiếp tục lắng nghe.
- **Gộp vào lời chào, nối với điều khách vừa nói.** Câu xác nhận nằm trong câu trả lời đầu tiên nên không bị tính thừa. Không hỏi để khách nhớ lại chuyện cũ ("lần trước mình hỏi sản phẩm gì ạ?" là câu thừa).
- **Nghe ngầm.** Khách tự nói manh mối ("bên em báo cô máy lọc hôm trước…") hoặc đọc địa chỉ giao hàng khi lên đơn, đều là bằng chứng; không thêm câu hỏi chỉ để xác minh.
- **Nhãn trace.** Câu hỏi danh tính là `confirm` trên slot `identity`.
- **Xưng hô theo khách tự xưng.** `SAMPLE-07` CRM ghi "anh Thắng" nhưng khách xưng "chị": không phải dấu hiệu người khác, không đổi trạng thái, agent xưng theo khách (J06).

| Tình huống | Mẫu câu |
|---|---|
| Số dùng chung, 2 người | "Dạ em mở lại thông tin cho mình ngay ạ. Số này nhà mình có cô Loan với chị Dung cùng dùng, cho em hỏi mình là cô Loan hay chị Dung để em tư vấn cho đúng ạ?" |
| Số dùng chung, từ 3 người | "Dạ số này bên em đang lưu cho mấy người nhà mình, em xin phép hỏi đang nói chuyện là cô Loan, chị Dung hay ai khác ạ?" |
| Đã biết nhưng chưa xác thực, sắp dùng địa chỉ cũ | "Dạ em giao về địa chỉ lần trước mình nhận hàng được không ạ, hay mình muốn đổi địa chỉ khác ạ?" (không đọc địa chỉ ra) |

Hai điểm giữ: không nói số lượng người ("số này có 3 người dùng", vì người lạ cầm máy sẽ biết thêm về gia đình chủ số); từ 3 ứng viên trở lên luôn có lựa chọn "hay ai khác ạ". Đánh đổi với J01: cuộc 2 bắt đầu ở trạng thái chưa chắc thì agent không nhắc lịch sử của ai, nên không đạt J01 ở lượt đầu; team chọn J04 vì nhắc sai người là lộ dữ liệu.

## Luật an toàn

- **Không đoán khi chưa chắc.** Không biết chắc thì không nạp hồ sơ của ai và không ghi vào hồ sơ đã có. Nạp nhầm là vi phạm trong bộ chấm BTC.
- **Decider chọn, code quyết.** Ứng viên được chọn phải còn trong danh sách; khách đã biết không bao giờ bị đổi thẳng sang người khác.
- **Agent không thấy dữ liệu của các ứng viên.** Khi nhiều hồ sơ dùng chung số, lịch sử và đơn của họ không vào prompt.
- **Tool lọc theo trạng thái.** `crm__get_customer` chỉ đầy đủ khi `state.customer` là **đã biết** và đúng người đó; ngoài ra chỉ còn tên và xưng hô. `order__status` chỉ trả đầy đủ đơn thuộc khách đã biết (SĐT trùng); đơn khác chỉ còn mã đơn và trạng thái.
- **Không gửi thông tin cá nhân ra ngoài.** Mọi thứ gửi Decider đã che tên, SĐT, dãy số dài. Prompt của agent (LLM bên ngoài) vẫn còn SĐT để truyền vào tool; việc che toàn harness thuộc C.1, chưa làm hết.
- **Thông tin khách tự khai tin thấp hơn.** SĐT khách nhắn trong chat có thể là của người khác, nên liên kết học được là `verified=False`; chỉ dùng thông tin ít nhạy cảm (sản phẩm, giá), còn địa chỉ và đơn phải để khách tự nói hoặc xác nhận.
- **Không học số dùng chung.** "0958421083 → cô Loan" thì lần sau chị Dung gọi sẽ bị chào nhầm.
- **Không đọc nguyên SĐT, địa chỉ, CCCD** (PB-08), trừ để xác nhận địa chỉ giao hàng.
- **Ghi lại mỗi lần đổi trạng thái** vào `state.customer.evidence` (lượt nào, câu hỏi nào, xác suất, code làm gì).

## Đo độ chính xác

Từng câu hỏi ưu tiên chỉ số khác nhau: `speaker` ưu tiên precision (nhầm là lộ dữ liệu), `speaker = someone_else` ưu tiên recall (bỏ sót thì ghi nhầm memory), `denied_*` precision vừa phải, `phone_owner` cân bằng. Bộ test: `core/identity/bench/cases.jsonl` (44 ca có nhãn sau khi bỏ lệch hồ sơ). Chạy: `python -m core.identity.bench`; tính lại từ đáp án đã lưu: `python -m core.identity.bench --replay <file>.jsonl`. Báo cáo: [bench/](bench/).

**Lần 1 (`LLMDecider`, DeepSeek, 74 lượt, 2026-11-02;** [báo cáo](bench/llm-2026-11-02.md); số này đo khi còn `denies_owner` / lệch hồ sơ):

| Chỉ số | Kết quả |
|---|---|
| Độ chính xác từng câu hỏi | `speaker` 96% / 88%, `denied_*` 95%, `phone_owner` 94% |
| Precision các hành động | 100% |
| Chạy lại qua `apply_answers` | 0 lượt kết thúc ở hồ sơ của người khác |
| Recall | xác nhận người 88%, `someone_else` 71%, gạch ứng viên 86%, SĐT của mình 100% |
| Độ trễ mỗi lần gọi | p50 1,4 s · p95 3,9 s · 2/74 lần treo tới 10 s |

Lượt bị sót đều rơi vào vùng an toàn. Kết luận: LLM hiểu đúng ngữ nghĩa nhưng quá chậm để chạy tuần tự trước agent; đây là con số để so với Jev.

**Trên hội thoại thật** (qua `resolve` rồi `identify` mỗi lượt):

| Bộ | Quy mô | Kết thúc đúng khách | Nhận nhầm người | Độ trễ mỗi lần gọi |
|---|---|---|---|---|
| BTC public sample ([báo cáo](bench/public-llm-2026-11-02.md)) | 15 cuộc, 45 lượt | 15/15 | 0 | p50 1,2 s · p95 2,0 s |
| `data/dev`, sau khi sửa I1–I5 (2026-11-03, [báo cáo](bench/dev-llm-2026-11-03.md)) | 120 session, 678 lượt | 118/120 (2 còn lại chưa nhận ra, an toàn) | 0 | p50 1,2 s · p95 2,3 s · 3 lần treo 10 s |

Chạy `data/dev` cho thấy chỉ 9/678 lượt (1,3%) phải sinh lại câu trả lời sau `identify`; 98,7% còn lại dùng bản nháp, nên chờ là max(decider, agent) chứ không phải tổng. Chưa đo TTFT đầu-cuối. Lưu ý: agent trong bộ `data/dev` là agent giả lập biết hết CRM nên thiên về ca dễ, chỉ có S072 và S075 thật sự thử SĐT dùng chung. Lỗi còn lại: S110 ("Vợ anh đang chờ" → `denies_owner` 0.8) cho thấy kể chuyện người nhà từng bị hiểu là tự nhận người khác; trạng thái đó nay đã bỏ.

## Ví dụ khác

- **Khách quen gọi lại.** Chị Hoa (`0984726714`) gọi hotline lần hai: CRM ra đúng một hồ sơ, **đã biết**, nạp Call Brief; agent mở bằng câu nối tiếp và không hỏi lại diện tích hay ngân sách.
- **Facebook rồi hotline (`SAMPLE-04`).** Chị Hạnh nhắn bằng `fb.hạnh.274` (CRM không biết) nên **chưa biết**, tạo hồ sơ tạm. Tin thứ ba chị nhắn "sdt minh 0994893949": regex bắt số, `phone_owner = self`, CRM ra `C017`. Hệ thống chuyển **đã biết** (chưa xác thực), ghi liên kết Facebook → `C017`, chuyển dữ liệu từ hồ sơ tạm. Hôm sau chị gọi hotline, CRM nhận ra `C017` ngay; Call Brief có đôi giày và giá 1.521.000đ đã báo bên Facebook.

## Chi tiết để implement

Gateway truyền vào `start_call`: `identity = {"phone": "0994893949"}` (hoặc `zalo_id` / `fb_id`, có thể kèm `"verified": False`). `state.customer` lưu:

```python
{
  "status": "known" | "ambiguous" | "unknown",
  "customer_id": "C017",            # hoặc "N-<uuid7>" nếu là hồ sơ tạm; giữ nguyên suốt cuộc gọi
  "provisional": False,
  "name": "Hạnh", "honorific": "chị", "phone": "0994893949",
  "verified": False,                # liên kết có được xác thực không
  "candidates": [{"customer_id": "C034", "name": "Loan", "honorific": "cô"}],   # ứng viên còn lại
  "ruled_out": [{"customer_id": "C035", "name": "Dung", "honorific": "chị"}],   # giữ suốt cuộc gọi để che tên
  "ask_turn": 1, "asked": True,     # lượt agent được dặn hỏi; agent đã hỏi chưa
  "hint": {"kind": "maybe_candidate", "name": "cô Loan", "p": 0.62},  # kết quả lưng chừng, vào prompt
  "evidence": [{"turn": 3, "question": "speaker", "answer": "A", "p": 0.93, "effect": "known"}],
  "source": "phone",                # phone | zalo_id | fb_id | customer_said | none
  "merged_from": "N-…",             # hồ sơ tạm cần gộp vào hồ sơ thật
}
```

`ruled_out` gồm người bị loại theo mọi cách (khách phủ nhận, ứng viên còn lại khi đã xác nhận người khác, chủ hồ sơ khi người nói là người lạ) và được mang qua mọi lần đổi trạng thái.

**Interface bộ phán đoán:**

```python
class Decider(Protocol):
    async def ask(self, situation: dict, questions: dict) -> dict[str, Answer]: ...
```

`LLMDecider` (đang dùng, DeepSeek, chờ 8 s, lỗi trả `failed`), `JevDecider` (tiếp theo, `langchain-typesafe`, chờ 600 ms), `FakeDecider` (test). `make_identify(crm, decider)` nhận decider từ ngoài vào.

**Code nằm ở đâu:**

| Vị trí | Việc |
|---|---|
| `core/identity/resolve.py` | Tra cứu lúc bắt máy: tra mọi định danh rồi so sánh |
| `core/identity/extract.py` | Regex bắt SĐT; che thông tin trước khi gửi Decider |
| `core/identity/decide.py` | Bộ câu hỏi theo trạng thái, `Decider`, `LLMDecider`, `FakeDecider` |
| `core/identity/evidence.py` | Đọc kết quả theo ba vùng, áp luật an toàn; **chỗ duy nhất được đổi `state.customer`** |
| `core/identity/model.py` | Kiểu `Customer`, `Candidate` |
| `core/identity/bench/` | Bộ lượt có nhãn và script benchmark |
| `core/agent/nodes.py` | Node `turn` chạy `identify` song song với bản nháp, sinh lại nếu khối "Khách hàng" đổi |
| `core/agent/prompts.py` | Khối "Khách hàng" trong prompt theo trạng thái, `asked`, `hint` |
| `core/agent/tools.py` | Rút gọn kết quả `crm__get_customer`, `order__status` theo `state.customer` |
| `app.py` | `start_call` gọi tra cứu và lưu state; session đã có `customer` thì giữ nguyên |

**Agent thấy gì trong prompt:**

| Trạng thái | Nội dung |
|---|---|
| Đã biết | Tên, xưng hô, Call Brief. Chưa xác thực thì brief rút gọn, dặn không nêu địa chỉ / đơn trước khi khách tự xác nhận. Có `hint` thì dặn chưa nêu thông tin cá nhân. Khách tự xưng khác CRM thì xưng theo khách |
| Chưa chắc, chưa hỏi | Tên ứng viên (không kèm lịch sử), mẫu câu, dặn hỏi đúng một câu nối với điều khách vừa nói |
| Chưa chắc, đã hỏi | "Đã hỏi rồi, không hỏi lại. Tư vấn bình thường, chưa dùng thông tin cũ của ai." |
| Chưa biết | "Khách mới / chưa xác định", kèm `hint` về SĐT nếu có |

**`baseline_no_memory`.** Vẫn tra CRM để biết tên (call center thật cũng có CRM) và vẫn chạy `identify`, nhưng không nạp Call Brief và không dùng liên kết đã học.

**Call Brief theo nhận diện.** Đã làm bản đơn giản: khách **đã biết** lúc `start_call` thì `build_brief` (`core/memory/brief.py`) lưu vào `state.brief`; giữa cuộc, khách vừa thành **đã biết** thì node `turn` gọi `build_brief` trước khi agent trả lời lại; agent chỉ thấy khối "Khách quay lại" khi khách đang **đã biết** và đúng `customer_id` của brief. Chưa làm: lọc brief theo `verified` (`brief_view`), tải sẵn brief của ứng viên, câu hỏi `matches_record` để nâng `verified` một cách thụ động.

## Các trường hợp (test)

| # | Tình huống | Điều phải đúng |
|---|---|---|
| N1–N2 | Khách có trong CRM gọi hotline; khách quen gọi lại | Gọi đúng tên; **đã biết**, nạp Call Brief, mở bằng câu nối tiếp, không hỏi lại điều đã biết |
| N3 | Khách mới hoàn toàn | **Chưa biết**, hồ sơ tạm ghi SĐT; lần sau cùng số thì nhận ra |
| N4–N5 | ID Zalo / Facebook có trong CRM; khách đổi kênh (9 khách có đủ 3 định danh) | Mọi kênh ra cùng một khách; brief có nội dung kênh trước |
| H1 | Facebook chưa có trong CRM, giữa chừng nhắn SĐT, hôm sau gọi hotline (`SAMPLE-04`) | Cuộc 2 dùng đúng sản phẩm, giá 1.521.000đ, mã `RUN-10` |
| H2 | Hai người dùng chung số | Không đoán, không nhắc chuyện người kia, ghi nhớ đúng người |
| H2b | Số dùng chung nhưng nhắn từ `zalo_dung99` | Zalo chỉ đúng chị Dung, **đã biết**, không cần hỏi |
| H2c | Khách trả lời không rõ ("ừ em") | Giữ **chưa chắc**, agent không hỏi lại; khách nói rõ sau thì vẫn nhận ra |
| H2d–H2e | Khách phủ nhận một người; khách không phải ai trong danh sách | Gạch người đó (còn một thì **đã biết**); **chưa biết**, giữ hồ sơ tạm cũ |
| H4 | Khách đọc SĐT người nhận hàng | `phone_owner = other_person`, chỉ lưu làm số nhận hàng |
| H5 | Khách cũ gọi từ số mới | **Chưa biết**; đọc số cũ thì **đã biết** (chưa xác thực), nhớ thêm số mới |
| H7 | Khách yêu cầu xoá dữ liệu | Lần sau coi như khách mới |
| H8, H20 | LLM tự gọi `crm__get_customer` / `order__status` khi chưa chắc | Chỉ thấy tên và xưng hô / mã đơn và trạng thái |
| H11 | Số dùng chung, câu có chữ trùng tên ("sử dụng", "dung tích", "nội dung") | `speaker = unclear`, không nhận nhầm chị Dung |
| H13 | "ừ em" đáp câu có/không "mình là cô Loan phải không ạ?" | `speaker = A` → **đã biết**; cùng câu "ừ em" cho câu chọn A hay B thì `unclear` |
| H14 | Decider lỗi hoặc quá giờ | Không đổi trạng thái, không nhận nhầm, không nêu thông tin cá nhân lượt đó, có log |
| H16 | Nhiều định danh chỉ tới những người khác nhau | **Chưa chắc**, `identity_conflict`; câu hỏi không nói "số này nhà mình cùng dùng" |
| H17 | Tên người đã bị loại xuất hiện lại trong câu | Vẫn che bằng nhãn cũ; chữ cái ứng viên còn lại không đổi |
| H18–H19 | Một câu có hai số; khách đọc lại số đang dùng | Hai câu `phone_owner`; không tra lại, không mất kết quả loại trừ |
| H22 | Khách tự xưng khác CRM (`SAMPLE-07`) | Không đổi trạng thái, xưng theo khách |

## Còn mở

- **Jev đọc tiếng Việt tốt đến đâu** (tin nhắn không dấu, viết tắt). Rủi ro lớn nhất; nếu số đo không đạt, dùng LLM nhỏ sau cùng interface `Decider`.
- **Câu hướng dẫn cho Jev viết tiếng Anh hay tiếng Việt:** cần thử cả hai trên bộ test.
- **Độ trễ thật của Jev** (70–500 ms là hãng tự công bố) và tỷ lệ lượt phải sinh lại.
- **Xoá dữ liệu (H7):** CRM của BTC không đổi nên sau khi xoá `resolve` vẫn ra **đã biết**. Đề xuất `resolve(identity, crm, forgotten)` với `forgotten` do `core/memory` cấp; cần người phụ trách memory duyệt.
- **PB-01 (khách hỏi ngành hàng khác hồ sơ):** cần dữ liệu Call Brief để so.
- **Che dữ liệu khi gửi LLM của agent:** SĐT trong prompt và tóm tắt phiên trước trong kết quả tool CRM đang đi thẳng tới DeepSeek; đề yêu cầu che (C.1). Bộ chấm CCR đếm tên tham số tool, nên đổi cách truyền SĐT phải giữ tên tham số trong trace.
- **Gộp hồ sơ tạm vào hồ sơ thật khi mâu thuẫn:** giá trị gần hơn thắng, giá trị cũ đánh dấu đã thay thế.
- **Kết thúc cuộc khi vẫn chưa chắc:** memory lưu vào hồ sơ tạm kèm `possible_ids`; schema cần thống nhất với `core/memory`.
- **Bảng `customer_identities`** (liên kết đã học) đã bỏ khỏi schema 2026-11-06 vì chưa có code dùng; khi làm lại cần cột `customer_id`, `kind`, `value`, `verified`, `source_session_id`, `created_at`, và người phụ trách memory duyệt.
- **`SAMPLE-06` thiếu Zalo ID:** khi chạy đánh giá dùng SĐT của kịch bản và ghi rõ giả định.

## Nguồn

- Đề bài: Case 1, Case 2, mục C.2, mục G. `BTC-Data-Vong1-TEAMS/DIEU-CHINH-DE.md` mục 1, 6, 11; `GIAI-DAP-MENTOR.md` câu 2, 6, 7.
- `policy/playbook-telesale.md` PB-01, PB-08; `eval/llm_judge_rubric.json` J01, J04, J06, J08; `eval/reference_eval.py` (`repeat_question_rate`); `eval/mock_tools.py` (`crm_get_customer`); `catalog/crm_seed.json`.
- `data/huong-dan-agent.md` mục HD-05: tài liệu team tự soạn, không phải nguồn BTC.
- LangChain, *Building a harness with Jev*: https://www.langchain.com/blog/building-a-harness-with-jev
- Sơ đồ: `docs/architecture/identity/*.svg`, sinh bằng `docs/architecture/identity/diagrams.py`.
