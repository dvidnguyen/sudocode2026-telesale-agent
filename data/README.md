# Data của team

Folder này chứa **data team tự tạo** cho M1. Data gốc BTC phát (catalog, policy, CRM, persona, schema, script chấm)
nằm riêng ở `BTC-Data-Vong1-TEAMS/` và giữ nguyên như BTC đưa: khi BTC phát gói mới thì chỉ chép đè folder đó.

| File / folder | Nội dung | Ai dùng |
|---|---|---|
| `customer_journey_final.csv` | Kế hoạch journey: mỗi row là một session dự kiến (S001–S146, J001–J062), không phải transcript | `simulator` (`SIM_JOURNEY_FILE`), `eval/testsets/build_from_dev.py` |
| `customer_journey_final.json` | Cùng dữ liệu, gộp theo journey | notebook EDA |
| `journey_drafts.json` | Bản nháp journey ca khó J051–J062 trước khi duyệt | `simulator.journey_drafts`, trang review |
| `persona_profiles.json` | `customer_goal` và profile cho vai khách | `simulator` |
| `huong-dan-agent.md` | Hướng dẫn nghiệp vụ cho agent tham chiếu (team soạn từ tài liệu BTC, không phải nguồn BTC) | `simulator` |
| `dev/` | Hội thoại C-A đã sinh (mô tả và số liệu: [dataset-report.md](../docs/data-simulator/dataset-report.md)): `index.json`, `<chunk>.jsonl`, `<chunk>/Sxxx.json`, `logs/run_log.jsonl` | `eval/testsets`, `simulator.audio` |
| `asr_team/` | Bộ test ASR của team (cùng format `asr/` của BTC): `ground_truth.json`, `manifest.jsonl`, segments, `runs/`. WAV không vào git: `bash scripts/download_asr_audio.sh` | `eval/runners/run_asr.py`, `score_asr.py` |
| `EDA_cmr_journey_final.ipynb`, `customer_journey_eda_report_final.md` | EDA và kiểm tra nguồn gốc của journey | tham khảo |
| `persona_samples_review.*`, `persona_feature_summary_review.csv`, `Scenario_journey_base_on_Persona_ID.csv` | Bảng review persona / kịch bản dùng trong EDA | notebook EDA |

## Source facts

Journey bám vào source facts của BTC trong `BTC-Data-Vong1-TEAMS/`: `catalog/crm_seed.json`, `simulator/personas.json`,
`catalog/products.json`, `catalog/promotions.json`, `catalog/inventory_timeline.json`. Không tự bịa product facts, giá,
tồn kho, promo, customer ID hay channel identity.

```text
CRM + personas + catalog facts (BTC)
        ↓
customer journey (customer_journey_final.csv)
        ↓
transcripts C-A (dev/)  →  audio + ground truth (asr_team/)  →  scenario eval (eval/testsets/)
```

Các field chấm (`must_remember`, `must_not_ask`, `success_if`...) không nằm ở đây; chúng được derive trong `eval/testsets/`.
