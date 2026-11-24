# 4. Tối ưu prompt tự động và ablation

> Đề: "Tối ưu kịch bản/prompt tự động (DSPy, TextGrad, GEPA hoặc tự viết vòng lặp) · ablation chỉ ra cơ chế cải tiến nào thực sự tạo khác biệt." Trạng thái: **chưa làm** cả hai. Vòng 1A / 1B trước đây là sửa tay.

## 4b. Ablation (làm trước, rẻ và chắc điểm hơn)

Tắt từng phần, chạy cùng bộ kịch bản, cùng model, cùng tham số:

| Dòng | Đổi gì |
|---|---|
| Đầy đủ | không đổi |
| Không memory | `baseline_no_memory` (đã có, M1 bắt buộc) |
| Không RAG | `--rag none` |
| Jev bật | `HARNESS_JUDGE=on` (mặc định tắt) |
| Bài học Playbook bật | [mục 5](05-playbook.md), sau khi chuyển |
| Sau khi bổ sung tài liệu (Knowledge Gap Loop) | trước / sau publish |

Cột: TSR, RQR, CCR, HR giá & KM, Tool-Call Accuracy, TTFT p95, chi phí. Mỗi dòng nên chạy 3 lần vì model dao động: J093, J094 đã đổi kết quả giữa hai lượt.

Số rời đã có, **không thay được** bảng trên: Jev tắt / bật trên 10 journey ([18/11](../../eval/reports/2026-11-18/jev-on-2026-11-18.md), mỗi bản một lần và có kèm sửa khác); bốn cách RAG (`eval/reports/rag_comparison_report.md`).

- [ ] Kiểm `run_eval.py` đã bật / tắt được từng phần bằng tham số hay chưa, bổ sung chỗ thiếu
- [ ] Chạy thử 10 journey, rồi cả `public`
- [ ] Báo cáo `docs/eval/reports/<ngày>/ablation-<ngày>.md`: thành phần nào tạo khác biệt, thành phần nào không

## 4a. Vòng lặp tối ưu prompt

Tự viết, không thêm framework: lấy các ca sai trên **tập sửa** (`public`) → model đề xuất sửa một đoạn `config/playbook.md` → chạy lại nhóm kịch bản liên quan và một nhóm đối chứng → giữ bản tốt hơn và không làm hỏng ca cũ → **người duyệt** rồi mới ghi phiên bản mới.

Luật: không dùng `private_v2` để tối ưu; điểm gồm cả HR và chuyển máy thừa (không chỉ TSR), để không học "hứa đại cho khách chốt"; có số trước / sau và đường quay lui. Những luật này cũng là phần còn thiếu của C.5 M2.

- [ ] Vòng lặp trên một luật hẹp trước (ví dụ agent tự hẹn lịch khi khách chỉ nói "để xem thêm": J009, J038)
- [ ] Một báo cáo gồm cả lần thay đổi gây hại đã bị loại

**Xong khi:** bảng ablation chạy lại bằng lệnh; vòng lặp có ít nhất một thay đổi được giữ và một bị loại, cả hai có số.
