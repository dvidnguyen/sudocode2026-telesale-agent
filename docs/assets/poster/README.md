# Poster README

`../alomi-poster.png` (2400×1500) xuất từ `poster.html` trong thư mục này. Số đo lấy từ [docs/eval/bao-cao-danh-gia.md](../../eval/bao-cao-danh-gia.md); ảnh bên phải `replay.png` là khung phát lại cuộc gọi ở hero của landing (`ui/components/landing/call-replay.tsx`).

Xuất lại:

1. Chạy UI (`pnpm --dir ui dev`), chụp phần tử `.ld-replay` ở 1440×900, deviceScaleFactor 2, bật `prefers-reduced-motion` (khung hiện trọn cuộc gọi), lưu thành `replay.png`.
2. Mở `poster.html` bằng Chrome / playwright ở viewport 1600×1000, deviceScaleFactor 1.5, chụp toàn trang thành `../alomi-poster.png`.
