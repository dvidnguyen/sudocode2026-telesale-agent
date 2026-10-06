# Data guide

Từ repo root, folder này nằm tại `BTC-Data-Vong1-TEAMS/data/`.

Folder này chứa data tự tạo để chuẩn bị dataset M1. Hiện tại file chính là:

- `customer_journey.csv`: bảng kế hoạch customer journey. Mỗi row là một planned session, không phải transcript cuối cùng. File này dùng để review business story, kênh, customer, persona, SKU, session role, story beats và audio coverage.
- `session_id` là ID toàn cục của session, ví dụ `S001` đến `S120`. `journey_id` dùng để gom các session thuộc cùng một customer journey.

## Source facts

Customer journey được thiết kế dựa trên các source facts trong repo:

- `catalog/crm_seed.json`: customer identity, phone, Zalo ID, Facebook ID, old sessions và old orders.
- `simulator/personas.json`: persona, speaking style và customer behavior.
- `catalog/products.json`: SKU, product name, category, price, stock, attributes và variants.
- `catalog/promotions.json`: promo code, thời gian hiệu lực và điều kiện áp dụng.
- `catalog/inventory_timeline.json`: biến động tồn kho theo ngày.

## Mental model

```text
CRM + personas + catalog facts
        ↓
customer journey
        ↓
session plans
        ↓
transcripts C-A
        ↓
audio + labels + eval scenarios
```

## Notes

- Customer journey chỉ quản lý business story để sinh hội thoại.
- Các field phục vụ test/eval như `must_remember`, `must_not_ask`, `success_if`, `ground_truth_facts` không nằm trong file này. Chúng sẽ được derive sau khi có transcript/session plan.
- Không tự bịa product facts, giá, tồn kho, promo, customer ID hoặc channel identity. Những phần này phải bám vào source facts ở trên.
